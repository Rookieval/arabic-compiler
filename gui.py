import io
import os
import sys
import tempfile
import contextlib
import traceback
import unicodedata

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import main as driver
from ast_nodes import render_tree
from errors import CompilerError
from icode import CodeGenerator
from interpreter import Interpreter
from lexer import Lexer
from parser import Parser
from semantic import SemanticAnalyzer


_ARABIC_BLOCKS = (
    (0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF), (0xFE70, 0xFEFF),
)


def _is_arabic(ch):
    code = ord(ch)
    for low, high in _ARABIC_BLOCKS:
        if low <= code <= high:
            return True
    return False


def _build_forms():
    forms = {}
    for code in range(0xFE70, 0xFEFD):
        char = chr(code)
        try:
            name = unicodedata.name(char)
        except ValueError:
            continue
        for form in ("ISOLATED", "FINAL", "INITIAL", "MEDIAL"):
            suffix = " " + form + " FORM"
            if name.endswith(suffix):
                try:
                    base = unicodedata.lookup(name[:-len(suffix)])
                except KeyError:
                    break
                forms.setdefault(base, {})[form.lower()] = char
                break
    return forms


def _build_lam_alef():
    bases = {
        "ARABIC LIGATURE LAM WITH ALEF": "\u0627",
        "ARABIC LIGATURE LAM WITH ALEF WITH MADDA ABOVE": "\u0622",
        "ARABIC LIGATURE LAM WITH ALEF WITH HAMZA ABOVE": "\u0623",
        "ARABIC LIGATURE LAM WITH ALEF WITH HAMZA BELOW": "\u0625",
    }
    ligatures = {}
    for code in range(0xFEF5, 0xFEFD):
        char = chr(code)
        try:
            name = unicodedata.name(char)
        except ValueError:
            continue
        for form in ("ISOLATED", "FINAL"):
            suffix = " " + form + " FORM"
            if name.endswith(suffix):
                alef = bases.get(name[:-len(suffix)])
                if alef:
                    ligatures.setdefault(alef, {})[form.lower()] = char
                break
    return ligatures


_FORMS = _build_forms()
_LAM_ALEF = _build_lam_alef()
_LAM = "\u0644"


def _joins_forward(char):
    forms = _FORMS.get(char)
    return bool(forms) and ("initial" in forms or "medial" in forms)


def _joins_backward(char):
    forms = _FORMS.get(char)
    return bool(forms) and ("final" in forms or "medial" in forms)


def _is_mark(char):
    return unicodedata.combining(char) != 0


def _previous_letter(text, index):
    i = index - 1
    while i >= 0 and _is_mark(text[i]):
        i -= 1
    return text[i] if i >= 0 else ""


def _next_letter(text, index):
    i = index + 1
    while i < len(text) and _is_mark(text[i]):
        i += 1
    return text[i] if i < len(text) else ""


def shape_arabic(text):
    out = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == _LAM:
            after = index + 1
            while after < length and _is_mark(text[after]):
                after += 1
            ligature = _LAM_ALEF.get(text[after]) if after < length else None
            if ligature:
                joins = _joins_forward(_previous_letter(text, index))
                out.append(ligature.get("final" if joins else "isolated", char))
                out.extend(text[index + 1:after])
                index = after + 1
                continue
        forms = _FORMS.get(char)
        if not forms:
            out.append(char)
            index += 1
            continue
        joins_before = _joins_forward(_previous_letter(text, index))
        joins_after = _joins_backward(_next_letter(text, index))
        if joins_before:
            pick = "medial" if (joins_after and "medial" in forms) else "final"
        elif joins_after and "initial" in forms:
            pick = "initial"
        else:
            pick = "isolated"
        out.append(forms.get(pick) or forms.get("isolated") or char)
        index += 1
    return "".join(out)


def _char_class(char):
    if char.isdigit():
        return "L"
    if _is_arabic(char):
        return "R"
    if char.isalpha():
        return "L"
    return "N"


MIRRORED = {
    "(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{",
    "<": ">", ">": "<", "\u00ab": "\u00bb", "\u00bb": "\u00ab",
    "\u2039": "\u203a", "\u203a": "\u2039",
}


def _reverse_clusters(chars):
    clusters = []
    for char in chars:
        if clusters and _is_mark(char):
            clusters[-1] += char
        else:
            clusters.append(char)
    clusters.reverse()
    return "".join(MIRRORED.get(char, char) for char in "".join(clusters))


def bidi_visual(line, base=None):
    if not line:
        return line
    classes = []
    for char in line:
        cls = _char_class(char)
        if cls == "N" and _is_mark(char) and classes and classes[-1] in ("R", "L"):
            cls = classes[-1]
        classes.append(cls)

    if base is None:
        base = "L"
        for cls in classes:
            if cls in ("R", "L"):
                base = cls
                break

    i = 0
    while i < len(classes):
        if classes[i] == "N":
            j = i
            while j < len(classes) and classes[j] == "N":
                j += 1
            before = classes[i - 1] if i > 0 else base
            after = classes[j] if j < len(classes) else base
            fill = before if before == after else base
            for k in range(i, j):
                classes[k] = fill
            i = j
        else:
            i += 1

    runs = []
    for char, cls in zip(line, classes):
        if runs and runs[-1][0] == cls:
            runs[-1][1].append(char)
        else:
            runs.append([cls, [char]])
    if base == "R":
        runs.reverse()
    out = []
    for cls, chars in runs:
        if cls == "R":
            out.append(_reverse_clusters(chars))
        else:
            out.append("".join(chars))
    return "".join(out)


def visual(text, base=None):
    return "\n".join(bidi_visual(shape_arabic(line), base)
                     for line in text.split("\n"))


import re
import time

EXAMPLE_FILES = [
    ("prog1.txt", "prog1 add"),
    ("prog2.txt", "prog2 sub"),
    ("prog3.txt", "prog3 semantic"),
    ("prog4.txt", "prog4 syntax"),
    ("prog5.txt", "prog5 diacritics"),
    ("prog6.txt", "prog6 mul/div"),
    ("prog7.txt", "prog7 abs"),
    ("prog8.txt", "prog8 mod"),
    ("prog9.txt", "prog9 pow"),
    ("prog10.txt", "prog10 init"),
]

EXAMPLES_DIR = os.path.join(HERE, "examples")

TEXT_CANDIDATES = (
    "Tahoma", "Segoe UI", "Arial", "Microsoft Sans Serif",
    "DejaVu Sans", "Noto Sans Arabic", "Noto Sans",
)

MONO_CANDIDATES = (
    "Cascadia Code", "Consolas", "Tahoma", "DejaVu Sans Mono", "Courier New",
)

ARABIC_KEYWORDS = ("عرف", "اجمع", "اطرح", "اضرب", "اقسم", "باقي", "قوة", "مطلق", "اطبع", "انتهى", "انتهي")

THEMES = {
    "dark": {
        "name": "dark",
        "bg": "#090d16",
        "surface": "#0f172a",
        "card": "#162032",
        "card_hover": "#24324a",
        "tab_idle": "#1e293b",
        "tab_fg": "#cbd5e1",
        "border": "#334155",
        "fg": "#f8fafc",
        "fg_muted": "#94a3b8",
        "accent": "#38bdf8",
        "accent_hover": "#0ea5e9",
        "accent_fg": "#082f49",
        "purple": "#8b5cf6",
        "purple_hover": "#7c3aed",
        "ok": "#34d399",
        "ok_bg": "#064e3b",
        "ok_hover": "#047857",
        "warn": "#fbbf24",
        "warn_bg": "#451a03",
        "err": "#f87171",
        "err_bg": "#450a0a",
        "gutter_bg": "#0b1220",
        "gutter_fg": "#64748b",
        "editor_bg": "#0f172a",
        "row_even": "#131c2e",
        "row_odd": "#192438",
        "select_bg": "#2563eb",
        "select_fg": "#ffffff",
        "kw": "#c084fc",
        "num": "#fbbf24",
        "comment": "#64748b",
        "op": "#38bdf8",
        "pipe_idle": "#1e293b",
        "pipe_line": "#334155",
        "folder": "#fbbf24",
        "folder_dark": "#d97706",
        "step_bg": "#1e3a5f",
    },
    "light": {
        "name": "light",
        "bg": "#e2e8f0",
        "surface": "#f8fafc",
        "card": "#ffffff",
        "card_hover": "#e2e8f0",
        "tab_idle": "#e2e8f0",
        "tab_fg": "#334155",
        "border": "#cbd5e1",
        "fg": "#0f172a",
        "fg_muted": "#475569",
        "accent": "#0284c7",
        "accent_hover": "#0369a1",
        "accent_fg": "#ffffff",
        "purple": "#7c3aed",
        "purple_hover": "#6d28d9",
        "ok": "#059669",
        "ok_bg": "#d1fae5",
        "ok_hover": "#a7f3d0",
        "warn": "#b45309",
        "warn_bg": "#fef3c7",
        "err": "#dc2626",
        "err_bg": "#fee2e2",
        "gutter_bg": "#f1f5f9",
        "gutter_fg": "#64748b",
        "editor_bg": "#ffffff",
        "row_even": "#f8fafc",
        "row_odd": "#ffffff",
        "select_bg": "#0284c7",
        "select_fg": "#ffffff",
        "kw": "#7c3aed",
        "num": "#d97706",
        "comment": "#64748b",
        "op": "#0284c7",
        "pipe_idle": "#e2e8f0",
        "pipe_line": "#94a3b8",
        "folder": "#f59e0b",
        "folder_dark": "#d97706",
        "step_bg": "#fef08a",
    },
}


def pick_family(root, candidates):
    available = set(tkfont.families(root))
    for name in candidates:
        if name in available:
            return name
    return tkfont.nametofont("TkDefaultFont").actual("family")


def value_text(value):
    return "-" if value is None else str(value)


def make_pill_button(parent, text, command, bg, fg, hover_bg, font,
                     padx=12, pady=5, border=None):
    btn = tk.Button(
        parent, text=text, command=command,
        bg=bg, fg=fg, activebackground=hover_bg, activeforeground=fg,
        relief="flat", bd=0, padx=padx, pady=pady, font=font,
        cursor="hand2", highlightthickness=1 if border else 0,
        highlightbackground=border or bg, highlightcolor=hover_bg,
    )
    btn._base_bg = bg
    btn._hover_bg = hover_bg
    btn.bind("<Enter>", lambda _e: btn.configure(bg=btn._hover_bg))
    btn.bind("<Leave>", lambda _e: btn.configure(bg=btn._base_bg))
    return btn


class SaveAnimationOverlay(tk.Canvas):

    def __init__(self, root, theme, filename, font_title, font_sub):
        self.w = 300
        self.h = 112
        super().__init__(
            root, width=self.w, height=self.h,
            bg=theme["card"], highlightthickness=2,
            highlightbackground=theme["accent"],
        )
        self.root = root
        self.theme = theme
        self.filename = filename
        self.font_title = font_title
        self.font_sub = font_sub
        self.step = 0
        self.total_steps = 38
        self._alive = True

        self.place(relx=0.5, y=88, anchor="n")
        tk.Misc.lift(self)
        self._tick()

    def _round_rect(self, x1, y1, x2, y2, r, **kwargs):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return self.create_polygon(pts, smooth=True, **kwargs)

    def _draw_file(self, cx, cy, scale=1.0):
        t = self.theme
        fw = 28 * scale
        fh = 34 * scale
        x1, y1 = cx - fw / 2, cy - fh / 2
        x2, y2 = cx + fw / 2, cy + fh / 2
        fold = 8 * scale
        pts = [
            x1, y1, x2 - fold, y1, x2, y1 + fold,
            x2, y2, x1, y2,
        ]
        self.create_polygon(pts, fill=t["surface"], outline=t["accent"], width=2)
        self.create_polygon(
            [x2 - fold, y1, x2 - fold, y1 + fold, x2, y1 + fold],
            fill=t["accent"], outline=""
        )
        if scale > 0.55:
            for dy in (10, 17, 24):
                self.create_line(
                    x1 + 5 * scale, y1 + dy * scale,
                    x2 - 6 * scale, y1 + dy * scale,
                    fill=t["fg_muted"], width=2
                )

    def _draw_folder(self, cx, cy, open_flap=True, bounce=0.0):
        t = self.theme
        cy = cy + bounce
        self._round_rect(cx - 28, cy - 22, cx - 4, cy - 12, 4,
                         fill=t["folder_dark"], outline="")
        self._round_rect(cx - 28, cy - 16, cx + 28, cy + 20, 6,
                         fill=t["folder_dark"], outline="")
        if open_flap:
            pts = [
                cx - 32, cy - 4, cx + 32, cy - 4,
                cx + 26, cy + 20, cx - 26, cy + 20,
            ]
            self.create_polygon(pts, fill=t["folder"], outline=t["folder_dark"], width=1)
        else:
            self._round_rect(cx - 28, cy - 10, cx + 28, cy + 20, 6,
                             fill=t["folder"], outline=t["folder_dark"], width=1)

    def _tick(self):
        if not self._alive or not self.winfo_exists():
            return
        self.delete("all")
        t = self.theme
        p = self.step / float(self.total_steps)

        self.create_text(
            16, 16, text="Saving file...", fill=t["fg_muted"],
            font=self.font_sub, anchor="w"
        )

        folder_x, folder_y = 225, 62

        if p < 0.55:
            u = p / 0.55
            ease = 1 - (1 - u) ** 2
            fx = 55 + (folder_x - 55) * ease
            fy = 64 - 34 * (4 * u * (1 - u))
            self._draw_folder(folder_x, folder_y, open_flap=True)
            self._draw_file(fx, fy, scale=1.0 - 0.15 * u)
        elif p < 0.78:
            u = (p - 0.55) / 0.23
            fy = 48 + 14 * u
            self._draw_folder(folder_x, folder_y, open_flap=True)
            self._draw_file(folder_x, fy, scale=0.85 * (1.0 - 0.35 * u))
        else:
            u = (p - 0.78) / 0.22
            bounce = -5 * (1 - u) if u < 0.5 else 0
            self._draw_folder(folder_x, folder_y, open_flap=False, bounce=bounce)
            self.create_oval(
                folder_x + 12, folder_y - 24, folder_x + 34, folder_y - 2,
                fill=t["ok"], outline=t["card"], width=2
            )
            self.create_text(
                folder_x + 23, folder_y - 13, text="✓",
                fill="#ffffff", font=self.font_title
            )
            self.create_text(
                16, 56, text="Saved!", fill=t["ok"],
                font=self.font_title, anchor="w"
            )
            self.create_text(
                16, 76, text=self.filename, fill=t["fg"],
                font=self.font_sub, anchor="w"
            )

        if self.step < self.total_steps:
            self.step += 1
            self.root.after(22, self._tick)
        else:
            self.root.after(650, self._close)

    def _close(self):
        self._alive = False
        if self.winfo_exists():
            self.destroy()


class PipelineBar(tk.Canvas):

    STAGES = [
        ("tokens", "1. Lexer"),
        ("tree", "2. Parser"),
        ("syms", "3. Symbols"),
        ("sem", "4. Semantic"),
        ("ir", "5. IR Code"),
        ("out", "6. Execute"),
    ]

    def __init__(self, parent, theme, on_select_stage, font_title, font_sub):
        super().__init__(parent, height=74, highlightthickness=0,
                         bg=theme["surface"])
        self.theme = theme
        self.on_select_stage = on_select_stage
        self.font_title = font_title
        self.font_sub = font_sub
        self.states = {key: "idle" for key, _ in self.STAGES}
        self.counts = {key: "" for key, _ in self.STAGES}
        self.hover_key = None
        self.pulse_pos = None
        self._node_boxes = {}

        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def set_theme(self, theme):
        self.theme = theme
        self.configure(bg=theme["surface"])
        self.redraw()

    def reset(self):
        for key, _ in self.STAGES:
            self.states[key] = "idle"
            self.counts[key] = ""
        self.pulse_pos = None
        self.redraw()

    def set_stage(self, key, state, badge=""):
        self.states[key] = state
        if badge is not None:
            self.counts[key] = badge
        self.redraw()

    def set_pulse(self, from_idx, to_idx, t):
        self.pulse_pos = (from_idx, to_idx, t)
        self.redraw()

    def clear_pulse(self):
        self.pulse_pos = None
        self.redraw()

    def _round_rect(self, x1, y1, x2, y2, r, **kwargs):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return self.create_polygon(pts, smooth=True, **kwargs)

    def redraw(self):
        self.delete("all")
        self._node_boxes.clear()
        w = max(self.winfo_width(), 640)
        h = max(self.winfo_height(), 74)
        t = self.theme

        n = len(self.STAGES)
        pad_x = 18
        gap = max(14, min(36, (w - 2 * pad_x - n * 130) // max(1, n - 1)))
        box_w = min(175, max(108, (w - 2 * pad_x - (n - 1) * gap) // n))
        total_w = n * box_w + (n - 1) * gap
        start_x = max(pad_x, (w - total_w) // 2)
        y1, y2 = 12, h - 12
        cy = (y1 + y2) // 2

        for i in range(n - 1):
            lx1 = start_x + i * (box_w + gap) + box_w
            lx2 = lx1 + gap
            k_left = self.STAGES[i][0]
            k_right = self.STAGES[i + 1][0]
            if self.states[k_left] == "ok" and self.states[k_right] in ("ok", "running", "err"):
                line_col = t["ok"] if self.states[k_right] != "err" else t["err"]
                width = 3
            else:
                line_col = t["pipe_line"]
                width = 2
            self.create_line(lx1, cy, lx2, cy, fill=line_col, width=width)
            self.create_polygon(
                lx2 - 6, cy - 4, lx2, cy, lx2 - 6, cy + 4,
                fill=line_col, outline=""
            )

        if self.pulse_pos is not None:
            from_idx, to_idx, frac = self.pulse_pos
            lx1 = start_x + from_idx * (box_w + gap) + box_w
            lx2 = start_x + to_idx * (box_w + gap)
            px = lx1 + (lx2 - lx1) * frac
            self.create_oval(px - 6, cy - 6, px + 6, cy + 6,
                             fill=t["accent"], outline=t["fg"], width=1)

        for i, (key, label) in enumerate(self.STAGES):
            x1 = start_x + i * (box_w + gap)
            x2 = x1 + box_w
            state = self.states[key]
            is_hover = (self.hover_key == key)

            if state == "ok":
                fill_c = t["ok_bg"]
                outline_c = t["ok"]
                dot_c = t["ok"]
                icon = "✓"
            elif state == "running":
                fill_c = t["warn_bg"]
                outline_c = t["accent"]
                dot_c = t["accent"]
                icon = "◉"
            elif state == "err":
                fill_c = t["err_bg"]
                outline_c = t["err"]
                dot_c = t["err"]
                icon = "✕"
            else:
                fill_c = t["pipe_idle"]
                outline_c = t["accent"] if is_hover else t["border"]
                dot_c = t["fg_muted"]
                icon = "○"

            bw = 2 if (is_hover or state in ("running", "err")) else 1
            self._round_rect(x1, y1, x2, y2, 12,
                             fill=fill_c, outline=outline_c, width=bw)
            self._node_boxes[key] = (x1, y1, x2, y2)

            self.create_text(x1 + 14, cy - 8, text=icon, fill=dot_c,
                             font=self.font_title, anchor="w")
            self.create_text(x1 + 30, cy - 8, text=label, fill=t["fg"],
                             font=self.font_title, anchor="w")
            sub = self.counts[key] or ("ready" if state == "idle" else state)
            self.create_text(x1 + 30, cy + 10, text=sub, fill=t["fg_muted"],
                             font=self.font_sub, anchor="w")

    def _hit(self, x, y):
        for key, (x1, y1, x2, y2) in self._node_boxes.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return key
        return None

    def _on_motion(self, event):
        hit = self._hit(event.x, event.y)
        if hit != self.hover_key:
            self.hover_key = hit
            self.configure(cursor="hand2" if hit else "")
            self.redraw()

    def _on_leave(self, _event):
        if self.hover_key is not None:
            self.hover_key = None
            self.configure(cursor="")
            self.redraw()

    def _on_click(self, event):
        hit = self._hit(event.x, event.y)
        if hit and self.on_select_stage:
            self.on_select_stage(hit)


class CompilerGUI(object):

    def __init__(self, root):
        self.root = root
        self.source = ""
        self.source_path = None
        self.editing = False
        self.theme_name = "dark"
        self.theme = THEMES[self.theme_name]
        self._run_id = 0
        self._example_buttons = {}
        self._active_example = None
        self._pulse_phase = 0
        self._step_state = None

        root.title("مترجم الأوامر العربية  -  AASTMT CS 321")
        root.geometry("1280x820")
        root.minsize(980, 640)
        root.configure(bg=self.theme["bg"])

        family = pick_family(root, TEXT_CANDIDATES)
        mono = pick_family(root, MONO_CANDIDATES)
        self.font_ui = (family, 10)
        self.font_ui_bold = (family, 10, "bold")
        self.font_small = (family, 9)
        self.font_code = (mono, 11)
        self.font_source = (family, 13)
        self.font_header = (family, 15, "bold")

        self.style = ttk.Style(self.root)
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass

        self._build_header()
        self._build_pipeline()
        self._build_body()
        self._build_status()
        self._apply_theme()

        root.bind("<F5>", lambda _e: self.run())
        root.bind("<Control-Return>", lambda _e: self.run())
        root.bind("<Control-s>", lambda _e: self.save_file())
        root.bind("<Control-S>", lambda _e: self.save_file())
        self._animate_idle_dot()
        self.load_example("prog1.txt")
        self.root.after(140, self.run)

    def _build_header(self):
        t = self.theme
        self.header_frame = tk.Frame(self.root, bg=t["surface"], padx=14, pady=10)
        self.header_frame.pack(fill="x")

        self.title_row = tk.Frame(self.header_frame, bg=t["surface"])
        self.title_row.pack(fill="x")

        self.status_dot = tk.Canvas(self.title_row, width=14, height=14,
                                    highlightthickness=0, bg=t["surface"])
        self.status_dot.pack(side="left", padx=(0, 8), pady=4)
        self._dot_id = self.status_dot.create_oval(2, 2, 12, 12,
                                                   fill=t["ok"], outline="")

        self.lbl_title = tk.Label(
            self.title_row, text="Arabic Command Compiler Studio",
            font=self.font_header, bg=t["surface"], fg=t["fg"]
        )
        self.lbl_title.pack(side="left")

        self.lbl_subtitle = tk.Label(
            self.title_row, text="   AASTMT CS 321  •  6-Phase Interactive Pipeline",
            font=self.font_small, bg=t["surface"], fg=t["fg_muted"]
        )
        self.lbl_subtitle.pack(side="left", pady=(3, 0))

        self.btn_theme = make_pill_button(
            self.title_row, "☀ Light Mode", self.toggle_theme,
            t["card"], t["fg"], t["card_hover"], self.font_small,
            padx=10, pady=3, border=t["border"]
        )
        self.btn_theme.pack(side="right")

        self.bar_frame = tk.Frame(self.root, bg=t["surface"], padx=14, pady=6)
        self.bar_frame.pack(fill="x")

        self.examples_row = tk.Frame(self.bar_frame, bg=t["surface"])
        self.examples_row.pack(fill="x", pady=(0, 6))

        self.actions_row = tk.Frame(self.bar_frame, bg=t["surface"])
        self.actions_row.pack(fill="x")

        self.lbl_load = tk.Label(
            self.examples_row, text="Examples:", font=self.font_small,
            bg=t["surface"], fg=t["fg_muted"]
        )
        self.lbl_load.pack(side="left", padx=(0, 6))

        for filename, label in EXAMPLE_FILES:
            btn = make_pill_button(
                self.examples_row, label,
                lambda f=filename: self.load_example(f),
                t["card"], t["fg"], t["card_hover"], self.font_small,
                padx=8, pady=3, border=t["border"]
            )
            btn.pack(side="left", padx=(0, 4))
            self._example_buttons[filename] = btn

        self.btn_new = make_pill_button(
            self.actions_row, "✨ New", self.new_program,
            t["purple"], "#ffffff", t["purple_hover"], self.font_small,
            padx=10, pady=4, border=t["purple"]
        )
        self.btn_new.pack(side="left", padx=(0, 6))

        self.btn_open = make_pill_button(
            self.actions_row, "📂 Open file...", self.open_file,
            t["card"], t["fg"], t["card_hover"], self.font_small,
            padx=10, pady=4, border=t["border"]
        )
        self.btn_open.pack(side="left", padx=(0, 6))

        self.btn_export = make_pill_button(
            self.actions_row, "📄 Export", self.export_report,
            t["card"], t["fg"], t["card_hover"], self.font_small,
            padx=10, pady=4, border=t["border"]
        )
        self.btn_export.pack(side="left", padx=(0, 6))

        self.btn_run = make_pill_button(
            self.actions_row, "▶  Run  (F5)", self.run,
            t["accent"], t["accent_fg"], t["accent_hover"], self.font_ui_bold,
            padx=16, pady=5
        )
        self.btn_run.pack(side="right")

        self.btn_step = make_pill_button(
            self.actions_row, "⏭  Step", self.step_run,
            t["warn_bg"], t["warn"], t["card_hover"], self.font_ui_bold,
            padx=12, pady=4, border=t["warn"]
        )
        self.btn_step.pack(side="right", padx=(0, 8))

        self.btn_edit = make_pill_button(
            self.actions_row, "✎  Edit source", self.toggle_edit,
            t["card"], t["fg"], t["card_hover"], self.font_small,
            padx=12, pady=4, border=t["border"]
        )
        self.btn_edit.pack(side="right", padx=(0, 8))

        self.sep_top = tk.Frame(self.root, height=1, bg=t["border"])
        self.sep_top.pack(fill="x")

    def _build_pipeline(self):
        self.pipeline = PipelineBar(
            self.root, self.theme,
            on_select_stage=self._on_pipeline_click,
            font_title=self.font_ui_bold,
            font_sub=self.font_small,
        )
        self.pipeline.pack(fill="x")
        self.sep_pipe = tk.Frame(self.root, height=1, bg=self.theme["border"])
        self.sep_pipe.pack(fill="x")

    def _build_body(self):
        t = self.theme
        self.body_frame = tk.Frame(self.root, bg=t["bg"], padx=12, pady=10)
        self.body_frame.pack(fill="both", expand=True)

        self.pane = ttk.PanedWindow(self.body_frame, orient="horizontal")
        self.pane.pack(fill="both", expand=True)

        self.left_card = tk.Frame(self.pane, bg=t["card"],
                                  highlightthickness=1, highlightbackground=t["border"])
        self.pane.add(self.left_card, weight=2)

        self.left_head = tk.Frame(self.left_card, bg=t["card"], padx=10, pady=8)
        self.left_head.pack(fill="x")
        self.lbl_prog = tk.Label(
            self.left_head, text="Source Program", font=self.font_ui_bold,
            bg=t["card"], fg=t["fg"]
        )
        self.lbl_prog.pack(side="left")

        self.btn_save = make_pill_button(
            self.left_head, "💾 Save", self.save_file,
            t["ok_bg"], t["ok"], t["ok_hover"], self.font_small,
            padx=10, pady=2, border=t["ok"]
        )
        self.btn_save.pack(side="right", padx=(8, 0))

        self.lbl_mode = tk.Label(
            self.left_head, text="rendered view", font=self.font_small,
            bg=t["ok_bg"], fg=t["ok"], padx=8, pady=2
        )
        self.lbl_mode.pack(side="right")

        box = tk.Frame(self.left_card, bg=t["editor_bg"])
        box.pack(fill="both", expand=True, padx=1, pady=(0, 1))

        self.gutter = tk.Text(
            box, width=4, padx=6, pady=8, takefocus=0, border=0,
            background=t["gutter_bg"], foreground=t["gutter_fg"],
            font=self.font_source, state="disabled", wrap="none",
            highlightthickness=0
        )
        self.gutter.tag_configure("num", justify="right")

        self.src_text = tk.Text(
            box, wrap="none", font=self.font_source, undo=True,
            relief="flat", borderwidth=0, padx=10, pady=8,
            background=t["editor_bg"], foreground=t["fg"],
            insertbackground=t["accent"], selectbackground=t["select_bg"],
            highlightthickness=0
        )
        vsb = ttk.Scrollbar(box, orient="vertical", command=self._on_editor_scroll)
        hsb = ttk.Scrollbar(box, orient="horizontal", command=self.src_text.xview)
        self.src_text.configure(
            yscrollcommand=lambda f, l: self._sync_gutter_scroll(vsb, f, l),
            xscrollcommand=hsb.set
        )
        self.src_text.bind("<KeyRelease>", lambda _e: self._on_source_edit())
        self.src_text.bind("<MouseWheel>", lambda _e: self.root.after(1, self._sync_gutter_yview))

        self.gutter.grid(row=0, column=0, sticky="ns")
        self.src_text.grid(row=0, column=1, sticky="nsew")
        vsb.grid(row=0, column=2, sticky="ns")
        hsb.grid(row=1, column=1, sticky="ew")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(1, weight=1)

        self.right_card = tk.Frame(self.pane, bg=t["card"],
                                   highlightthickness=1, highlightbackground=t["border"])
        self.pane.add(self.right_card, weight=3)

        self.tab_bar = tk.Frame(self.right_card, bg=t["surface"], padx=8, pady=7)
        self.tab_bar.pack(fill="x")
        self.tab_sep = tk.Frame(self.right_card, height=1, bg=t["border"])
        self.tab_sep.pack(fill="x")

        self.tab_container = tk.Frame(self.right_card, bg=t["card"])
        self.tab_container.pack(fill="both", expand=True)
        self.tab_container.rowconfigure(0, weight=1)
        self.tab_container.columnconfigure(0, weight=1)

        self._tab_buttons = {}
        self._tab_base_titles = {}
        self._tab_errors = set()
        self._active_tab = None

        self.tab_tokens, self.tv_tokens, self.err_tokens = self._tree_tab(
            "Tokens", [("Line", 55), ("Col", 50), ("Kind", 110), ("Value", 160)])
        self.tab_tree, self.tv_tree, self.err_tree = self._parse_tab()
        self.tab_syms, self.tv_syms, self.err_syms = self._tree_tab(
            "Symbols", [("Name", 90), ("Type", 110), ("Value", 80), ("Defined", 80)])
        self.tab_sem, self.txt_sem = self._text_tab("Semantic")
        self.tab_ir, self.txt_ir = self._text_tab("IR code")
        self.tab_out, self.txt_out = self._text_tab("Output")
        self.tab_vars, self.tv_vars, self.err_vars = self._tree_tab(
            "Variables", [("Name", 110), ("Value", 110)])
        self.tab_cli, self.txt_cli = self._text_tab("CLI text", wrap="none")

        self._stage_tabs = {
            "tokens": self.tab_tokens,
            "tree": self.tab_tree,
            "syms": self.tab_syms,
            "sem": self.tab_sem,
            "ir": self.tab_ir,
            "out": self.tab_out,
        }
        self.select_tab(self.tab_tokens)

        self._ai_fixed_source = None
        self.ai_card = tk.Frame(
            self.right_card, bg=t["surface"], padx=12, pady=10,
            highlightthickness=2, highlightbackground=t["purple"]
        )
        ai_head = tk.Frame(self.ai_card, bg=t["surface"])
        ai_head.pack(fill="x")
        self.ai_head = ai_head

        self.lbl_ai_title = tk.Label(
            ai_head, text="🤖 AI Error Advisor", font=self.font_ui_bold,
            bg=t["surface"], fg=t["purple"]
        )
        self.lbl_ai_title.pack(side="left")

        self.btn_ai_fix = make_pill_button(
            ai_head, "✨ Generate Fix", self._apply_ai_fix,
            t["purple"], "#ffffff", t["purple_hover"], self.font_ui_bold,
            padx=12, pady=4
        )
        self.btn_ai_fix.pack(side="right")

        self.lbl_ai_msg = tk.Label(
            self.ai_card, text="", font=self.font_small,
            bg=t["surface"], fg=t["fg"], justify="left", anchor="w",
            wraplength=580
        )
        self.lbl_ai_msg.pack(fill="x", pady=(6, 0))

    def _add_tab_button(self, frame, title):
        t = self.theme
        self._tab_base_titles[frame] = title
        btn = tk.Button(
            self.tab_bar, text=title,
            command=lambda f=frame: self.select_tab(f),
            bg=t["tab_idle"], fg=t["tab_fg"],
            activebackground=t["card_hover"], activeforeground=t["fg"],
            relief="flat", bd=0, padx=10, pady=5,
            font=self.font_small, cursor="hand2", takefocus=0
        )
        btn.pack(side="left", padx=(0, 4))
        btn.bind("<Enter>", lambda _e, f=frame: self._on_tab_hover(f, True))
        btn.bind("<Leave>", lambda _e, f=frame: self._on_tab_hover(f, False))
        self._tab_buttons[frame] = btn
        frame.grid(row=0, column=0, sticky="nsew")

    def _on_tab_hover(self, frame, entering):
        if frame == self._active_tab:
            return
        t = self.theme
        btn = self._tab_buttons[frame]
        if entering:
            btn.configure(bg=t["card_hover"], fg=t["fg"])
        else:
            self._style_tab_button(frame)

    def _style_tab_button(self, frame):
        t = self.theme
        btn = self._tab_buttons[frame]
        if frame == self._active_tab:
            if frame in self._tab_errors:
                btn.configure(bg=t["err"], fg="#ffffff", font=self.font_ui_bold)
            else:
                btn.configure(bg=t["accent"], fg=t["accent_fg"], font=self.font_ui_bold)
        elif frame in self._tab_errors:
            btn.configure(bg=t["err_bg"], fg=t["err"], font=self.font_ui_bold)
        else:
            btn.configure(bg=t["tab_idle"], fg=t["tab_fg"], font=self.font_small)

    def _tree_tab(self, title, columns):
        frame = tk.Frame(self.tab_container, bg=self.theme["card"], padx=8, pady=8)
        self._add_tab_button(frame, title)

        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings")
        for position, (name, width) in enumerate(columns):
            tree.heading(name, text=name)
            tree.column(name, width=width, anchor="w",
                        stretch=(position == len(columns) - 1))
        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        err = tk.Text(frame, height=5, wrap="word", font=self.font_small,
                      relief="flat", borderwidth=0, padx=10, pady=8,
                      state="disabled")
        err.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        err.grid_remove()
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return frame, tree, err

    def _parse_tab(self):
        frame = tk.Frame(self.tab_container, bg=self.theme["card"], padx=8, pady=8)
        self._add_tab_button(frame, "Parse tree")

        tree = ttk.Treeview(frame, show="tree")
        tree.column("#0", width=440, stretch=True)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        err = tk.Text(frame, height=5, wrap="word", font=self.font_small,
                      relief="flat", borderwidth=0, padx=10, pady=8,
                      state="disabled")
        err.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        err.grid_remove()
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return frame, tree, err

    def _text_tab(self, title, wrap="word"):
        frame = tk.Frame(self.tab_container, bg=self.theme["card"], padx=8, pady=8)
        self._add_tab_button(frame, title)
        text = tk.Text(frame, wrap=wrap, font=self.font_code, relief="flat",
                       borderwidth=0, padx=12, pady=10, state="disabled")
        vsb = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=vsb.set)
        text.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        if wrap == "none":
            hsb = ttk.Scrollbar(frame, orient="horizontal", command=text.xview)
            text.configure(xscrollcommand=hsb.set)
            hsb.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return frame, text

    def _build_status(self):
        t = self.theme
        self.sep_bot = tk.Frame(self.root, height=1, bg=t["border"])
        self.sep_bot.pack(fill="x")
        self.status_frame = tk.Frame(self.root, bg=t["surface"], padx=14, pady=6)
        self.status_frame.pack(fill="x")

        self.lbl_status = tk.Label(
            self.status_frame, text="Ready", font=self.font_small,
            bg=t["surface"], fg=t["fg_muted"]
        )
        self.lbl_status.pack(side="left")

        self.lbl_metrics = tk.Label(
            self.status_frame, text="", font=self.font_small,
            bg=t["surface"], fg=t["accent"]
        )
        self.lbl_metrics.pack(side="right")

    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.theme = THEMES[self.theme_name]
        self.btn_theme.configure(
            text="🌙 Dark Mode" if self.theme_name == "light" else "☀ Light Mode"
        )
        self._apply_theme()

    def _apply_theme(self):
        t = self.theme
        self.root.configure(bg=t["bg"])
        for w in (self.header_frame, self.title_row, self.bar_frame,
                  self.examples_row, self.actions_row,
                  self.status_frame, self.status_dot, self.tab_bar):
            w.configure(bg=t["surface"])
        self.lbl_title.configure(bg=t["surface"], fg=t["fg"])
        self.lbl_subtitle.configure(bg=t["surface"], fg=t["fg_muted"])
        self.lbl_load.configure(bg=t["surface"], fg=t["fg_muted"])
        self.lbl_status.configure(bg=t["surface"], fg=t["fg_muted"])
        self.lbl_metrics.configure(bg=t["surface"], fg=t["accent"])
        for sep in (self.sep_top, self.sep_pipe, self.sep_bot, self.tab_sep):
            sep.configure(bg=t["border"])

        self.body_frame.configure(bg=t["bg"])
        for card in (self.left_card, self.right_card):
            card.configure(bg=t["card"], highlightbackground=t["border"])
        self.tab_container.configure(bg=t["card"])
        for frame in self._tab_buttons:
            frame.configure(bg=t["card"])
            self._style_tab_button(frame)
        self.left_head.configure(bg=t["card"])
        self.lbl_prog.configure(bg=t["card"], fg=t["fg"])
        self._update_mode_badge()

        self.ai_card.configure(bg=t["surface"], highlightbackground=t["purple"])
        self.ai_head.configure(bg=t["surface"])
        self.lbl_ai_title.configure(bg=t["surface"], fg=t["purple"])
        self.lbl_ai_msg.configure(bg=t["surface"], fg=t["fg"])
        self.btn_ai_fix._base_bg = t["purple"]
        self.btn_ai_fix._hover_bg = t["purple_hover"]
        self.btn_ai_fix.configure(bg=t["purple"], fg="#ffffff",
                                  activebackground=t["purple_hover"],
                                  activeforeground="#ffffff")

        for btn in (self.btn_theme, self.btn_open, self.btn_export, self.btn_edit):
            btn._base_bg = t["card"]
            btn._hover_bg = t["card_hover"]
            btn.configure(bg=t["card"], fg=t["fg"], activebackground=t["card_hover"],
                          activeforeground=t["fg"], highlightbackground=t["border"],
                          highlightcolor=t["accent"])
        self.btn_step._base_bg = t["warn_bg"]
        self.btn_step._hover_bg = t["card_hover"]
        self.btn_step.configure(bg=t["warn_bg"], fg=t["warn"],
                                activebackground=t["card_hover"],
                                activeforeground=t["warn"],
                                highlightbackground=t["warn"])
        self.btn_new._base_bg = t["purple"]
        self.btn_new._hover_bg = t["purple_hover"]
        self.btn_new.configure(bg=t["purple"], fg="#ffffff",
                               activebackground=t["purple_hover"],
                               activeforeground="#ffffff",
                               highlightbackground=t["purple"])
        self.btn_save._base_bg = t["ok_bg"]
        self.btn_save._hover_bg = t["ok_hover"]
        self.btn_save.configure(bg=t["ok_bg"], fg=t["ok"],
                                activebackground=t["ok_hover"],
                                activeforeground=t["ok"],
                                highlightbackground=t["ok"])
        self.btn_run._base_bg = t["accent"]
        self.btn_run._hover_bg = t["accent_hover"]
        self.btn_run.configure(bg=t["accent"], fg=t["accent_fg"],
                               activebackground=t["accent_hover"],
                               activeforeground=t["accent_fg"])
        self._refresh_example_buttons()

        self.gutter.configure(bg=t["gutter_bg"], fg=t["gutter_fg"])
        self.src_text.configure(bg=t["editor_bg"], fg=t["fg"],
                                insertbackground=t["accent"],
                                selectbackground=t["select_bg"])
        self.src_text.tag_configure("kw", foreground=t["kw"], font=(self.font_source[0], self.font_source[1], "bold"))
        self.src_text.tag_configure("num", foreground=t["num"])
        self.src_text.tag_configure("comment", foreground=t["comment"])
        self.src_text.tag_configure("op", foreground=t["op"])
        self.src_text.tag_configure("step_line", background=t["step_bg"])
        self._highlight_source()

        self.style.configure("TFrame", background=t["card"])
        self.style.configure("TPanedwindow", background=t["bg"])
        self.style.configure("TNotebook", background=t["card"], borderwidth=0)
        self.style.configure("TNotebook.Tab", background=t["tab_idle"],
                             foreground=t["tab_fg"], padding=(12, 6),
                             font=self.font_small, borderwidth=0)
        self.style.map("TNotebook.Tab",
                       background=[("selected", t["accent"]), ("active", t["card_hover"])],
                       foreground=[("selected", t["accent_fg"]), ("active", t["fg"])])

        self.style.configure("Treeview", background=t["editor_bg"],
                             fieldbackground=t["editor_bg"], foreground=t["fg"],
                             rowheight=28, borderwidth=0, font=self.font_ui)
        self.style.configure("Treeview.Heading", background=t["surface"],
                             foreground=t["accent"], font=self.font_ui_bold,
                             relief="flat", padding=(6, 6))
        self.style.map("Treeview",
                       background=[("selected", t["select_bg"])],
                       foreground=[("selected", t["select_fg"])])
        self.style.configure("Vertical.TScrollbar", background=t["card"],
                             troughcolor=t["editor_bg"], bordercolor=t["border"],
                             arrowcolor=t["fg_muted"])
        self.style.configure("Horizontal.TScrollbar", background=t["card"],
                             troughcolor=t["editor_bg"], bordercolor=t["border"],
                             arrowcolor=t["fg_muted"])

        for tree in (self.tv_tokens, self.tv_syms, self.tv_vars, self.tv_tree):
            tree.tag_configure("even", background=t["row_even"])
            tree.tag_configure("odd", background=t["row_odd"])

        for err in (self.err_tokens, self.err_tree, self.err_syms, self.err_vars):
            err.configure(bg=t["err_bg"], fg=t["err"])
            err.tag_configure("error", foreground=t["err"])

        for txt in (self.txt_sem, self.txt_ir, self.txt_out, self.txt_cli):
            txt.configure(bg=t["editor_bg"], fg=t["fg"],
                          selectbackground=t["select_bg"])
            txt.tag_configure("error", foreground=t["err"])
            txt.tag_configure("warn", foreground=t["warn"])
            txt.tag_configure("ok", foreground=t["ok"])

        self.pipeline.set_theme(t)

    def _refresh_example_buttons(self):
        t = self.theme
        for fname, btn in self._example_buttons.items():
            if fname == self._active_example:
                btn._base_bg = t["purple"]
                btn._hover_bg = t["purple"]
                btn.configure(bg=t["purple"], fg="#ffffff",
                              highlightbackground=t["purple"])
            else:
                btn._base_bg = t["card"]
                btn._hover_bg = t["card_hover"]
                btn.configure(bg=t["card"], fg=t["fg"],
                              highlightbackground=t["border"])

    def _update_mode_badge(self):
        t = self.theme
        if self.editing:
            self.lbl_mode.configure(text="editing • raw text", bg=t["warn_bg"], fg=t["warn"])
        else:
            self.lbl_mode.configure(text="rendered view", bg=t["ok_bg"], fg=t["ok"])

    def _on_editor_scroll(self, *args):
        self.src_text.yview(*args)
        self.gutter.yview(*args)

    def _sync_gutter_scroll(self, vsb, first, last):
        vsb.set(first, last)
        self.gutter.yview_moveto(first)

    def _sync_gutter_yview(self):
        first, _ = self.src_text.yview()
        self.gutter.yview_moveto(first)

    def _update_gutter(self):
        lines = int(self.src_text.index("end-1c").split(".")[0])
        nums = "\n".join(str(i) for i in range(1, lines + 1))
        self.gutter.configure(state="normal")
        self.gutter.delete("1.0", "end")
        self.gutter.insert("1.0", nums, "num")
        self.gutter.configure(state="disabled")
        self._sync_gutter_yview()

    def _on_source_edit(self):
        self._update_gutter()
        self._highlight_source()

    def _highlight_source(self):
        for tag in ("kw", "num", "comment", "op"):
            self.src_text.tag_remove(tag, "1.0", "end")
        content = self.src_text.get("1.0", "end-1c")
        if not content:
            return
        lines = content.split("\n")
        kw_forms = set(ARABIC_KEYWORDS)
        if not self.editing:
            kw_forms.update(visual(kw) for kw in ARABIC_KEYWORDS)
            kw_forms.update(shape_arabic(kw) for kw in ARABIC_KEYWORDS)

        for row_idx, line in enumerate(lines, start=1):
            hash_pos = line.find("#")
            if hash_pos != -1:
                self.src_text.tag_add("comment", f"{row_idx}.{hash_pos}", f"{row_idx}.end")
            for m in re.finditer(r"[-+]?[\d\u0660-\u0669\u06F0-\u06F9]+", line):
                self.src_text.tag_add("num", f"{row_idx}.{m.start()}", f"{row_idx}.{m.end()}")
            for m in re.finditer(r"=", line):
                self.src_text.tag_add("op", f"{row_idx}.{m.start()}", f"{row_idx}.{m.end()}")
            for kw in kw_forms:
                start = 0
                while True:
                    idx = line.find(kw, start)
                    if idx == -1:
                        break
                    end = idx + len(kw)
                    before_ok = (idx == 0 or line[idx - 1].isspace())
                    after_ok = (end == len(line) or line[end].isspace())
                    if before_ok and after_ok:
                        self.src_text.tag_add("kw", f"{row_idx}.{idx}", f"{row_idx}.{end}")
                    start = end

    def _animate_idle_dot(self):
        self._pulse_phase = (self._pulse_phase + 1) % 20
        t = self.theme
        if self._pulse_phase < 10:
            self.status_dot.itemconfigure(self._dot_id, fill=t["ok"])
        else:
            self.status_dot.itemconfigure(self._dot_id, fill=t["accent"])
        self.root.after(700, self._animate_idle_dot)

    def _on_pipeline_click(self, key):
        tab = self._stage_tabs.get(key)
        if tab:
            self.select_tab(tab)

    def new_program(self):
        self.source = ""
        self.source_path = None
        self._active_example = None
        self._refresh_example_buttons()
        self._clear()
        self.editing = True
        self.btn_edit.configure(text="✓  Done editing")
        self._update_mode_badge()
        self.src_text.configure(state="normal")
        self.set_source_widget("")
        self._on_source_edit()
        self.src_text.focus_set()
        self.set_status("New program ready — write your Arabic commands and press Run (F5)")

    def save_file(self):
        if self.editing:
            self.source = self.src_text.get("1.0", "end-1c").rstrip("\n")
        path = self.source_path
        if not path:
            path = filedialog.asksaveasfilename(
                title="Save program",
                initialdir=EXAMPLES_DIR,
                defaultextension=".txt",
                filetypes=[("Program files", "*.txt"), ("All files", "*.*")]
            )
            if not path:
                return "break"
            self.source_path = path

        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(self.source.rstrip("\n") + "\n")
        except OSError as exc:
            messagebox.showerror("Cannot save file",
                                 "Could not save %s\n\n%s" % (path, exc))
            return "break"

        fname = os.path.basename(path)
        self.set_status("Saved %s" % fname)
        SaveAnimationOverlay(
            self.root, self.theme, fname,
            self.font_ui_bold, self.font_small
        )
        return "break"

    def load_example(self, filename):
        self._active_example = filename
        self._refresh_example_buttons()
        path = os.path.join(EXAMPLES_DIR, filename)
        self.load_path(path)

    def open_file(self):
        path = filedialog.askopenfilename(
            title="Open a program",
            initialdir=EXAMPLES_DIR,
            filetypes=[("Program files", "*.txt"), ("All files", "*.*")])
        if path:
            self._active_example = None
            self._refresh_example_buttons()
            self.load_path(path)

    def load_path(self, path):
        try:
            with open(path, encoding="utf-8-sig") as handle:
                self.source = handle.read().rstrip("\n")
        except OSError as exc:
            messagebox.showerror("Cannot open file",
                                 "Could not open %s\n\n%s" % (path, exc))
            return
        self.source_path = path
        self.show_source()
        self.set_status("Loaded %s" % os.path.basename(path))

    def toggle_edit(self):
        if self.editing:
            self.adopt_source()
        else:
            self.editing = True
            self.btn_edit.configure(text="✓  Done editing")
            self._update_mode_badge()
            self.src_text.configure(state="normal")
            self.set_source_widget(self.source)
            self._on_source_edit()
            self.src_text.focus_set()
        return "break"

    def adopt_source(self):
        self.editing = False
        self.btn_edit.configure(text="✎  Edit source")
        self.source = self.src_text.get("1.0", "end-1c").rstrip("\n")
        self._active_example = None
        self._refresh_example_buttons()
        self.show_source()

    def set_source_widget(self, text):
        self.src_text.delete("1.0", "end")
        self.src_text.insert("1.0", text)

    def show_source(self):
        self.editing = False
        self.btn_edit.configure(text="✎  Edit source")
        self._update_mode_badge()
        self.src_text.configure(state="normal")
        self.set_source_widget(visual(self.source))
        self._on_source_edit()
        self.src_text.configure(state="disabled")

    def set_status(self, text, metrics=""):
        self.lbl_status.configure(text=text)
        self.lbl_metrics.configure(text=metrics)

    def select_tab(self, widget):
        self._active_tab = widget
        widget.tkraise()
        for frame in self._tab_buttons:
            self._style_tab_button(frame)

    def _reset_tab_titles(self):
        self._tab_errors.clear()
        for tab, title in self._tab_base_titles.items():
            self._tab_buttons[tab].configure(text=title)
            self._style_tab_button(tab)

    def _set_tab_badge(self, tab, count_text=None, is_error=False):
        base = self._tab_base_titles[tab]
        label = "%s • %s" % (base, count_text) if count_text is not None else base
        if is_error:
            self._tab_errors.add(tab)
        else:
            self._tab_errors.discard(tab)
        self._tab_buttons[tab].configure(text=label)
        self._style_tab_button(tab)

    def _hide_ai_advisor(self):
        self._ai_fixed_source = None
        self.ai_card.pack_forget()

    def _show_ai_advisor(self, source, phase, error_obj):
        msg, fixed = self._build_ai_suggestion(source, phase, error_obj)
        self._ai_fixed_source = fixed
        self.lbl_ai_msg.configure(text=visual(msg, base=None))
        if fixed is not None and fixed != source:
            self.btn_ai_fix.pack(side="right")
        else:
            self.btn_ai_fix.pack_forget()
        self.ai_card.pack(side="bottom", fill="x", padx=8, pady=(0, 8),
                          before=self.tab_container)

    def _apply_ai_fix(self):
        if self._ai_fixed_source is None:
            return
        self.source = self._ai_fixed_source
        self._active_example = None
        self._refresh_example_buttons()
        self.show_source()
        self.run()

    def _build_ai_suggestion(self, source, phase, error_obj):
        lines = source.splitlines() if source else []
        err_text = "\n".join(str(e) for e in error_obj) if isinstance(error_obj, list) else str(error_obj)

        if not source.strip():
            fixed = "عرف س\nس = 10\nاطبع س\nانتهى"
            return ("البرنامج فاضي! تقدر تضغط Generate Fix لإنشاء برنامج جاهز.", fixed)

        if phase == "tokens":
            m_line = re.search(r"السطر\s+(\d+)", err_text)
            m_col = re.search(r"العمود\s+(\d+)", err_text)
            if m_line and m_col:
                ln = int(m_line.group(1)) - 1
                col = int(m_col.group(1)) - 1
                if 0 <= ln < len(lines) and 0 <= col < len(lines[ln]):
                    bad_ch = lines[ln][col]
                    new_lines = list(lines)
                    new_lines[ln] = lines[ln][:col] + lines[ln][col + 1:]
                    return (
                        f"يوجد رمز غير مدعوم «{bad_ch}» في السطر {ln + 1}، العمود {col + 1}. "
                        "اضغط Generate Fix لحذفه تلقائياً.",
                        "\n".join(new_lines)
                    )
            return ("خطأ لفظي في الكود. راجع الرموز المكتوبة.", None)

        if phase == "tree":
            if "انتهى" in err_text or not any(l.strip() in ("انتهى", "انتهي") for l in lines):
                fixed = (source.rstrip() + "\nانتهى").strip()
                return (
                    "البرنامج ناقصه كلمة «انتهى» في آخر الكود لإنهاء البرنامج. "
                    "اضغط Generate Fix لإضافتها تلقائياً.",
                    fixed
                )
            m_line = re.search(r"السطر\s+(\d+)", err_text)
            if m_line:
                ln = int(m_line.group(1)) - 1
                if 0 <= ln < len(lines):
                    cur = lines[ln].strip()
                    new_lines = list(lines)
                    if cur.endswith("="):
                        new_lines[ln] = lines[ln] + " 0"
                        return (f"في السطر {ln + 1}: علامة «=» ناقصها قيمة. اضغط Generate Fix لإكمالها بـ 0.", "\n".join(new_lines))
                    if cur in ("عرف", "اطبع", "مطلق"):
                        new_lines[ln] = lines[ln] + " س"
                        return (f"في السطر {ln + 1}: الأمر «{cur}» ناقصه اسم المتغير. اضغط Generate Fix لإكماله.", "\n".join(new_lines))
                    if cur in ("اجمع", "اطرح", "اضرب", "اقسم", "باقي", "قوة"):
                        new_lines[ln] = lines[ln] + " س 1"
                        return (f"في السطر {ln + 1}: الأمر «{cur}» محتاج متغيرين أو متغير ورقم. اضغط Generate Fix لإكماله.", "\n".join(new_lines))
            return ("خطأ نحوي في صياغة الأوامر. راجع السطر الموضح.", None)

        if phase == "sem":
            new_lines = list(lines)
            undeclared = re.findall(r"متغير غير معرّف:\s*«([^»]+)»", err_text)
            duplicates = re.findall(r"متغير معرّف أكتر من مرة:\s*«([^»]+)»", err_text)
            notes = []

            if undeclared:
                seen = []
                for v in undeclared:
                    if v not in seen:
                        seen.append(v)
                inserts = []
                for v in seen:
                    inserts.append(f"عرف {v}")
                    has_assign = any(re.match(rf"^\s*{re.escape(v)}\s*=", l) for l in new_lines)
                    if not has_assign:
                        inserts.append(f"{v} = 0")
                new_lines = inserts + new_lines
                notes.append("المتغير (%s) مستخدم بدون تعريف «عرف»" % "، ".join(seen))

            if duplicates:
                for v in set(duplicates):
                    kept_first = False
                    filtered = []
                    for l in new_lines:
                        if re.match(rf"^\s*عرف\s+{re.escape(v)}\s*$", l):
                            if not kept_first:
                                kept_first = True
                                filtered.append(l)
                            continue
                        filtered.append(l)
                    new_lines = filtered
                notes.append("يوجد تعريف مكرر للمتغير (%s)" % "، ".join(set(duplicates)))

            if notes:
                return (
                    "التحليل الدلالي اكتشف: " + " و ".join(notes) +
                    ". اضغط Generate Fix لتعريف المتغير وإكمال الفراغ تلقائياً.",
                    "\n".join(new_lines)
                )
            return ("خطأ دلالي في المتغيرات.", None)

        if phase == "out":
            if "القسمة على صفر" in err_text:
                m_var = re.search(r"«([^»]+)»", err_text)
                if m_var:
                    v = m_var.group(1)
                    new_lines = [
                        (f"{v} = 1" if re.match(rf"^\s*{re.escape(v)}\s*=\s*0\s*$", l) else l)
                        for l in lines
                    ]
                    if new_lines == lines:
                        new_lines.insert(0, f"{v} = 1")
                    return (
                        f"لا يمكن القسمة على صفر (المتغير «{v}» قيمته 0). "
                        "اضغط Generate Fix لتغيير قيمته إلى 1.",
                        "\n".join(new_lines)
                    )
            m_var = re.search(r"«([^»]+)»", err_text)
            if m_var:
                v = m_var.group(1)
                new_lines = []
                inserted = False
                for l in lines:
                    new_lines.append(l)
                    if not inserted and re.match(rf"^\s*عرف\s+{re.escape(v)}\s*$", l):
                        new_lines.append(f"{v} = 0")
                        inserted = True
                if not inserted:
                    new_lines.insert(0, f"{v} = 0")
                return (
                    f"المتغير «{v}» متعرّف لكن ملوش قيمة قبل استخدامه. "
                    "اضغط Generate Fix لإسناد قيمة مبدئية (0).",
                    "\n".join(new_lines)
                )
        return ("حدث خطأ أثناء التنفيذ.", None)

    def _clear(self):
        self._step_state = None
        self.src_text.tag_remove("step_line", "1.0", "end")
        self._reset_tab_titles()
        self._hide_ai_advisor()
        self.pipeline.reset()
        for tree in (self.tv_tokens, self.tv_syms, self.tv_vars):
            for item in tree.get_children():
                tree.delete(item)
        for item in self.tv_tree.get_children():
            self.tv_tree.delete(item)
        for text in (self.err_tokens, self.err_tree, self.err_syms, self.err_vars):
            text.configure(state="normal")
            text.delete("1.0", "end")
            text.configure(state="disabled")
            text.grid_remove()
        for text in (self.txt_sem, self.txt_ir, self.txt_out, self.txt_cli):
            self.write(text, "")

    def write(self, widget, text, tag=None, base="L"):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        if text:
            widget.insert("1.0", visual(text, base), tag or ())
        widget.configure(state="disabled")

    def fill(self, tree, rows):
        for idx, row in enumerate(rows):
            tag = "even" if idx % 2 == 0 else "odd"
            tree.insert("", "end", values=row, tags=(tag,))

    def fill_tree(self, node, parent="", depth=0):
        tag = "even" if depth % 2 == 0 else "odd"
        item = self.tv_tree.insert(parent, "end", text=visual(node.label),
                                   open=True, tags=(tag,))
        for child in getattr(node, "children", []):
            self.fill_tree(child, item, depth + 1)

    def show_compiler_error(self, frame, widget, error):
        self.write(widget, str(error), "error", base=None)
        widget.grid()
        self.select_tab(frame)

    def run(self):
        self._run_id += 1
        run_id = self._run_id

        if self.editing:
            self.adopt_source()
        self._clear()
        source = self.source.rstrip("\n")

        t0 = time.perf_counter()
        steps = []

        try:
            tokens = Lexer(source).tokenize()
        except CompilerError as error:
            steps.append(("tokens", "err", "error", lambda err=error: (
                self.show_compiler_error(self.tab_tokens, self.err_tokens, err),
                self._set_tab_badge(self.tab_tokens, "!", is_error=True),
                self._show_ai_advisor(source, "tokens", err),
                self.set_status("Stopped at phase 1: lexical error - see the Tokens tab")
            )))
            self._animate_steps(run_id, steps, 0)
            return "break"
        except Exception as exc:
            self.pipeline.set_stage("tokens", "err", "crash")
            self.crash("1) Lexical Analysis", self.tab_tokens, self.err_tokens, exc)
            return "break"

        tok_rows = [
            (token.line, token.col, token.kind, visual(value_text(token.value)))
            for token in tokens
        ]
        steps.append(("tokens", "ok", "%d tokens" % len(tokens), lambda: (
            self.fill(self.tv_tokens, tok_rows),
            self._set_tab_badge(self.tab_tokens, len(tokens)),
        )))

        try:
            program = Parser(tokens, source).parse()
        except CompilerError as error:
            steps.append(("tree", "err", "error", lambda err=error: (
                self.show_compiler_error(self.tab_tree, self.err_tree, err),
                self._set_tab_badge(self.tab_tree, "!", is_error=True),
                self._show_ai_advisor(source, "tree", err),
                self.set_status("Stopped at phase 2: syntax error - see the Parse tree tab")
            )))
            self._animate_steps(run_id, steps, 0)
            return "break"
        except Exception as exc:
            self.pipeline.set_stage("tree", "err", "crash")
            self.crash("2) Syntax Analysis", self.tab_tree, self.err_tree, exc)
            return "break"

        stmt_count = len(program.statements)
        steps.append(("tree", "ok", "%d stmts" % stmt_count, lambda: (
            self.fill_tree(program),
            self._set_tab_badge(self.tab_tree, stmt_count),
        )))

        try:
            table, sem_errors = SemanticAnalyzer().analyze(program)
        except Exception as exc:
            self.pipeline.set_stage("sem", "err", "crash")
            self.crash("3) Symbol table / 4) Semantic Analysis", self.tab_sem,
                       self.txt_sem, exc)
            return "break"

        sym_rows = [
            (visual(row[0]), visual(row[1]), visual(row[2]), row[3])
            for row in table.rows()
        ]
        steps.append(("syms", "ok", "%d vars" % len(sym_rows), lambda: (
            self.fill(self.tv_syms, sym_rows),
            self._set_tab_badge(self.tab_syms, len(sym_rows)),
        )))

        if sem_errors:
            lines = ["Semantic errors (%d):" % len(sem_errors)]
            lines.extend(str(error) for error in sem_errors)
            steps.append(("sem", "err", "%d error(s)" % len(sem_errors), lambda: (
                self.write(self.txt_sem, "\n".join(lines), "error", base=None),
                self._set_tab_badge(self.tab_sem, len(sem_errors), is_error=True),
                self.select_tab(self.tab_sem),
                self._show_ai_advisor(source, "sem", sem_errors),
                self.set_status("Stopped at phase 4: %d semantic error(s) - see the "
                                "Semantic tab" % len(sem_errors)),
            )))
            self._animate_steps(run_id, steps, 0)
            return "break"

        steps.append(("sem", "ok", "passed", lambda: (
            self.write(self.txt_sem, "No semantic errors.", "ok"),
            self._set_tab_badge(self.tab_sem, "✓"),
        )))

        try:
            code = CodeGenerator().generate(program)
        except Exception as exc:
            self.pipeline.set_stage("ir", "err", "crash")
            self.crash("5) Intermediate Code", self.tab_ir, self.txt_ir, exc)
            return "break"

        ir_text = "\n".join(
            "%3d: %s" % (index, instruction.text())
            for index, instruction in enumerate(code, start=1)
        )
        steps.append(("ir", "ok", "%d instrs" % len(code), lambda: (
            self.write(self.txt_ir, ir_text),
            self._set_tab_badge(self.tab_ir, len(code)),
        )))

        try:
            interp = Interpreter(code)
            output, values = interp.run()
        except CompilerError as error:
            steps.append(("out", "err", "error", lambda err=error: (
                self.write(self.txt_out, str(err), "error", base=None),
                self._set_tab_badge(self.tab_out, "!", is_error=True),
                self.select_tab(self.tab_out),
                self._show_ai_advisor(source, "out", err),
                self.set_status("Stopped at phase 6: runtime error - see the Output tab")
            )))
            self._animate_steps(run_id, steps, 0)
            return "break"
        except Exception as exc:
            self.pipeline.set_stage("out", "err", "crash")
            self.crash("6) Execution", self.tab_out, self.txt_out, exc)
            return "break"

        if interp.error:
            err_msg = interp.error
            out_text = "\n".join(output)
            var_rows = [(visual(name), value_text(value)) for name, value in values.items()]
            cli_text = self.cli_output()
            steps.append(("out", "err", "error", lambda: (
                self.write(self.txt_out, out_text, "error", base=None),
                self._set_tab_badge(self.tab_out, "!", is_error=True),
                self.fill(self.tv_vars, var_rows),
                self._set_tab_badge(self.tab_vars, len(var_rows)),
                self.write(self.txt_cli, cli_text, base="L"),
                self.select_tab(self.tab_out),
                self._show_ai_advisor(source, "out", err_msg),
                self.set_status("Stopped at phase 6: runtime error - see the Output tab")
            )))
            self._animate_steps(run_id, steps, 0)
            return "break"

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        out_text = "\n".join(output) if output else "(مفيش طباعة)"
        var_rows = [(visual(name), value_text(value)) for name, value in values.items()]
        cli_text = self.cli_output()

        steps.append(("out", "ok", "%d line(s)" % len(output), lambda: (
            self.write(self.txt_out, out_text),
            self._set_tab_badge(self.tab_out, len(output)),
            self.fill(self.tv_vars, var_rows),
            self._set_tab_badge(self.tab_vars, len(var_rows)),
            self.write(self.txt_cli, cli_text, base="L"),
            self.set_status(
                "Compiled %d statement(s)  •  %d printed line(s)  •  execution finished"
                % (stmt_count, len(output)),
                "⚡ %.2f ms  |  %d tokens  |  %d IR" % (elapsed_ms, len(tokens), len(code))
            ),
        )))

        self._animate_steps(run_id, steps, 0)
        return "break"

    def step_run(self):
        if self.editing:
            self.adopt_source()

        if self._step_state is None:
            self._clear()
            source = self.source.rstrip("\n")

            try:
                tokens = Lexer(source).tokenize()
            except CompilerError as error:
                self.pipeline.set_stage("tokens", "err", "error")
                self.show_compiler_error(self.tab_tokens, self.err_tokens, error)
                self._set_tab_badge(self.tab_tokens, "!", is_error=True)
                self._show_ai_advisor(source, "tokens", error)
                self.set_status("Stopped at phase 1: lexical error - see the Tokens tab")
                return "break"
            self.fill(self.tv_tokens, [
                (t.line, t.col, t.kind, visual(value_text(t.value)))
                for t in tokens
            ])
            self._set_tab_badge(self.tab_tokens, len(tokens))
            self.pipeline.set_stage("tokens", "ok", "%d tokens" % len(tokens))

            try:
                program = Parser(tokens, source).parse()
            except CompilerError as error:
                self.pipeline.set_stage("tree", "err", "error")
                self.show_compiler_error(self.tab_tree, self.err_tree, error)
                self._set_tab_badge(self.tab_tree, "!", is_error=True)
                self._show_ai_advisor(source, "tree", error)
                self.set_status("Stopped at phase 2: syntax error - see the Parse tree tab")
                return "break"
            self.fill_tree(program)
            self._set_tab_badge(self.tab_tree, len(program.statements))
            self.pipeline.set_stage("tree", "ok", "%d stmts" % len(program.statements))

            table, sem_errors = SemanticAnalyzer().analyze(program)
            self.fill(self.tv_syms, [
                (visual(row[0]), visual(row[1]), visual(row[2]), row[3])
                for row in table.rows()
            ])
            self._set_tab_badge(self.tab_syms, len(table.rows()))
            self.pipeline.set_stage("syms", "ok", "%d vars" % len(table.rows()))

            if sem_errors:
                lines = ["Semantic errors (%d):" % len(sem_errors)]
                lines.extend(str(e) for e in sem_errors)
                self.write(self.txt_sem, "\n".join(lines), "error", base=None)
                self._set_tab_badge(self.tab_sem, len(sem_errors), is_error=True)
                self.pipeline.set_stage("sem", "err", "%d error(s)" % len(sem_errors))
                self.select_tab(self.tab_sem)
                self._show_ai_advisor(source, "sem", sem_errors)
                self.set_status("Stopped at phase 4: %d semantic error(s)" % len(sem_errors))
                return "break"

            self.write(self.txt_sem, "No semantic errors.", "ok")
            self._set_tab_badge(self.tab_sem, "✓")
            self.pipeline.set_stage("sem", "ok", "passed")

            code = CodeGenerator().generate(program)
            self.write(self.txt_ir, "\n".join(
                "%3d: %s" % (i, ins.text()) for i, ins in enumerate(code, start=1)
            ))
            self._set_tab_badge(self.tab_ir, len(code))
            self.pipeline.set_stage("ir", "ok", "%d instrs" % len(code))

            self._step_state = {
                "source": source,
                "program": program,
                "table": table,
                "code": code,
                "interp": Interpreter(code),
                "stmt_idx": 0,
            }
            self.select_tab(self.tab_vars)

        st = self._step_state
        program = st["program"]
        interp = st["interp"]
        code = st["code"]
        idx = st["stmt_idx"]

        if idx >= len(program.statements) or interp.pc >= len(code):
            self._step_state = None
            self.src_text.tag_remove("step_line", "1.0", "end")
            return "break"

        stmt = program.statements[idx]
        self.src_text.tag_remove("step_line", "1.0", "end")
        self.src_text.tag_add("step_line", "%d.0" % stmt.line, "%d.end" % stmt.line)
        self.src_text.see("%d.0" % stmt.line)

        if interp.pc < len(code):
            first = code[interp.pc]
            interp.pc += 1
            ok = interp.execute_instruction(first)
            if (ok and first.kind == "DECLARE"
                    and getattr(stmt, "value", None) is not None
                    and interp.pc < len(code)):
                interp.pc += 1
                ok = interp.execute_instruction(code[interp.pc - 1])
            if ok and first.kind in ("BINOP", "ABS"):
                while ok and interp.pc < len(code):
                    nxt = code[interp.pc]
                    if nxt.line != first.line:
                        break
                    interp.pc += 1
                    ok = interp.execute_instruction(nxt)
                    if nxt.kind == "COPY":
                        break

        for item in self.tv_vars.get_children():
            self.tv_vars.delete(item)
        var_rows = [(visual(n), value_text(v)) for n, v in interp.values.items()]
        self.fill(self.tv_vars, var_rows)
        self._set_tab_badge(self.tab_vars, len(var_rows))

        for item in self.tv_syms.get_children():
            self.tv_syms.delete(item)
        self.fill(self.tv_syms, [
            (visual(r[0]), visual(r[1]),
             visual(value_text(interp.values.get(r[0]))), r[3])
            for r in st["table"].rows()
        ])

        if interp.error:
            self.write(self.txt_out, "\n".join(interp.output), "error", base=None)
            self._set_tab_badge(self.tab_out, "!", is_error=True)
            self.pipeline.set_stage("out", "err", "error")
            self.select_tab(self.tab_out)
            self._show_ai_advisor(st["source"], "out", interp.error)
            self.set_status("Step %d/%d: runtime error on line %d"
                            % (idx + 1, len(program.statements), stmt.line))
            self._step_state = None
            return "break"

        out_text = "\n".join(interp.output) if interp.output else "(مفيش طباعة)"
        self.write(self.txt_out, out_text)
        self._set_tab_badge(self.tab_out, len(interp.output))

        st["stmt_idx"] += 1
        total = len(program.statements)
        if st["stmt_idx"] >= total:
            self.pipeline.set_stage("out", "ok", "%d line(s)" % len(interp.output))
            self.write(self.txt_cli, self.cli_output(), base="L")
            self.src_text.tag_remove("step_line", "1.0", "end")
            self.set_status(
                "Step-by-step finished (%d/%d statements)" % (total, total),
                "✓ Done"
            )
            self._step_state = None
        else:
            self.pipeline.set_stage("out", "running", "step %d/%d" % (idx + 1, total))
            self.set_status(
                "Step %d/%d  •  Line %d: %s" % (idx + 1, total, stmt.line, stmt.label),
                "Click ⏭ Step for next"
            )
        return "break"

    def export_report(self):
        if self.editing:
            self.adopt_source()
        source = self.source.rstrip("\n")

        path = filedialog.asksaveasfilename(
            title="تصدير تقرير الترجمة",
            initialdir=HERE,
            initialfile="compiler_report.txt",
            defaultextension=".txt",
            filetypes=[("Text report", "*.txt"), ("Markdown", "*.md"), ("All files", "*.*")]
        )
        if not path:
            return "break"

        lines = ["=" * 60, "تقرير مترجم الأوامر العربية", "=" * 60, ""]
        lines.append("[1] النص المصدر:")
        lines.append("-" * 60)
        lines.append(source or "(فارغ)")
        lines.append("")

        try:
            tokens = Lexer(source).tokenize()
            lines.append("[2] الرموز (Tokens) (%d):" % len(tokens))
            lines.append("-" * 60)
            for tok in tokens:
                val = "" if tok.value is None else str(tok.value)
                lines.append("  (%d,%d)  %-10s  %s" % (tok.line, tok.col, tok.kind, val))
            lines.append("")

            program = Parser(tokens, source).parse()
            lines.append("[3] شجرة التحليل النحوي (Parse Tree):")
            lines.append("-" * 60)
            lines.extend("  " + ln for ln in render_tree(program))
            lines.append("")

            table, sem_errors = SemanticAnalyzer().analyze(program)
            lines.append("[4] جدول الرموز (Symbol Table):")
            lines.append("-" * 60)
            for r in table.rows():
                lines.append("  %-10s %-12s %-8s سطر %s" % r)
            lines.append("")

            lines.append("[5] التحليل الدلالي (Semantic Analysis):")
            lines.append("-" * 60)
            if sem_errors:
                for err in sem_errors:
                    lines.append("  - " + str(err))
                lines.append("")
            else:
                lines.append("  لا توجد أخطاء دلالية.")
                lines.append("")

                code = CodeGenerator().generate(program)
                lines.append("[6] الكود الوسيط (Intermediate Code):")
                lines.append("-" * 60)
                for idx, ins in enumerate(code, start=1):
                    lines.append("  %3d: %s" % (idx, ins.text()))
                lines.append("")

                output, values = Interpreter(code).run()
                lines.append("[7] خرج البرنامج (Output):")
                lines.append("-" * 60)
                lines.extend(("  " + o) for o in output) if output else lines.append("  (مفيش طباعة)")
                lines.append("")

                lines.append("[8] قيم المتغيرات النهائية (Variables):")
                lines.append("-" * 60)
                for name, val in values.items():
                    lines.append("  %-10s = %s" % (name, value_text(val)))
                lines.append("")

        except CompilerError as err:
            lines.append("[خطأ أثناء الترجمة]:")
            lines.append(str(err))
            lines.append("")

        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines))
        except OSError as exc:
            messagebox.showerror("Cannot export report",
                                 "Could not write %s\n\n%s" % (path, exc))
            return "break"

        fname = os.path.basename(path)
        self.set_status("Exported report to %s" % fname)
        SaveAnimationOverlay(
            self.root, self.theme, fname,
            self.font_ui_bold, self.font_small
        )
        return "break"

    def _animate_steps(self, run_id, steps, index):
        if run_id != self._run_id or index >= len(steps):
            self.pipeline.clear_pulse()
            return
        key, final_state, badge, action = steps[index]
        self.pipeline.set_stage(key, "running", "running...")
        self.set_status("Running phase: %s..." % key)

        def finish_stage():
            if run_id != self._run_id:
                return
            action()
            self.pipeline.set_stage(key, final_state, badge)
            if index + 1 < len(steps):
                self._animate_connector(run_id, steps, index, 0)
            else:
                self.pipeline.clear_pulse()

        self.root.after(70, finish_stage)

    def _animate_connector(self, run_id, steps, index, frame):
        if run_id != self._run_id:
            return
        if frame <= 3:
            self.pipeline.set_pulse(index, index + 1, frame / 3.0)
            self.root.after(20, lambda: self._animate_connector(run_id, steps, index, frame + 1))
        else:
            self.pipeline.clear_pulse()
            self._animate_steps(run_id, steps, index + 1)

    def cli_output(self):
        buffer = io.StringIO()
        saved_argv = sys.argv[:]
        saved_cwd = os.getcwd()
        temp_dir = None
        try:
            if self.source_path:
                path = self.source_path
                try:
                    relative = os.path.relpath(path, HERE)
                except ValueError:
                    relative = path
                if relative.startswith(".."):
                    relative = path
                os.chdir(HERE)
                sys.argv = ["main.py", relative]
            else:
                temp_dir = tempfile.gettempdir()
                with open(os.path.join(temp_dir, "gui_program.txt"),
                          "w", encoding="utf-8") as handle:
                    handle.write(self.source.rstrip("\n") + "\n")
                os.chdir(temp_dir)
                sys.argv = ["main.py", "gui_program.txt"]
            with contextlib.redirect_stdout(buffer):
                driver.main()
        except Exception:
            buffer.write("\n" + traceback.format_exc())
        finally:
            sys.argv = saved_argv
            os.chdir(saved_cwd)
        return buffer.getvalue()

    def crash(self, title, frame, widget, exc):
        detail = traceback.format_exc()
        self.write(widget, "Unexpected error in %s:\n\n%s" % (title, detail),
                   "error", base="L")
        widget.grid()
        self.select_tab(frame)
        self.set_status("Unexpected error in %s" % title)


def main():
    root = tk.Tk()
    try:
        CompilerGUI(root)
    except Exception:
        messagebox.showerror("Arabic Command Compiler",
                             "The window could not start:\n\n%s"
                             % traceback.format_exc())
        raise
    root.mainloop()


if __name__ == "__main__":
    main()
