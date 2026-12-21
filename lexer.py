from errors import CompilerError

IGNORED_CHARS = set("\u0640\u0670")
for _code in range(0x064B, 0x0660):
    IGNORED_CHARS.add(chr(_code))
del _code

LETTER_FOLD = {
    "\u0623": "\u0627",
    "\u0625": "\u0627",
    "\u0622": "\u0627",
    "\u0649": "\u064a",
}


def digit_value(ch):
    code = ord(ch)
    if 0x0660 <= code <= 0x0669:
        return code - 0x0660
    if 0x06F0 <= code <= 0x06F9:
        return code - 0x06F0
    if 0x30 <= code <= 0x39:
        return code - 0x30
    return None


def is_digit(ch):
    return ch != "" and digit_value(ch) is not None


def normalize_text(text):
    result = []
    for ch in text:
        if ch in IGNORED_CHARS:
            continue
        ch = LETTER_FOLD.get(ch, ch)
        value = digit_value(ch)
        result.append(str(value) if value is not None else ch)
    return "".join(result)


KEYWORDS = {
    "عرف": "DECLARE",
    "اجمع": "ADD",
    "اطرح": "SUB",
    "اضرب": "MUL",
    "اقسم": "DIV",
    "باقي": "MOD",
    "قوة": "POW",
    "مطلق": "ABS",
    "اطبع": "PRINT",
    "انتهى": "END",
}

KEYWORDS = dict((normalize_text(name), kind) for name, kind in KEYWORDS.items())


class Token:
    def __init__(self, kind, value, line, col):
        self.kind = kind
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self):
        return "Token(%s, %r, %d:%d)" % (self.kind, self.value, self.line, self.col)


def to_int(text):
    result = 0
    for ch in text:
        result = result * 10 + digit_value(ch)
    return result


def is_letter(ch):
    return ch.isalpha() or ch == "_"


class Lexer:
    def __init__(self, text):
        self.text = text
        self.pos = 0
        self.line = 1
        self.col = 1

    def peek(self, offset=0):
        index = self.pos + offset
        if index < len(self.text):
            return self.text[index]
        return ""

    def advance(self):
        ch = self.text[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def skip_ignored(self):
        while self.peek() and (self.peek() in IGNORED_CHARS or self.peek().isspace()):
            self.advance()

    def tokenize(self):
        tokens = []
        while self.pos < len(self.text):
            ch = self.peek()

            if ch in IGNORED_CHARS or ch.isspace():
                self.skip_ignored()
                continue

            if ch == "#":
                while self.peek() and self.peek() != "\n":
                    self.advance()
                continue

            start_line, start_col = self.line, self.col

            if ch == "=":
                self.advance()
                tokens.append(Token("ASSIGN", "=", start_line, start_col))
                continue

            if is_digit(ch) or (ch == "-" and is_digit(self.peek(1))):
                sign = 1
                if ch == "-":
                    self.advance()
                    sign = -1
                digits = ""
                while is_digit(self.peek()):
                    digits += self.advance()
                tokens.append(Token("NUMBER", sign * to_int(digits),
                                    start_line, start_col))
                continue

            if is_letter(ch):
                typed = ""
                while True:
                    nxt = self.peek()
                    if not nxt:
                        break
                    if nxt in IGNORED_CHARS:
                        self.advance()
                        continue
                    if is_letter(nxt) or is_digit(nxt):
                        typed += self.advance()
                        continue
                    break
                word = normalize_text(typed)
                kind = KEYWORDS.get(word, "ID")
                value = typed if kind != "ID" else word
                tokens.append(Token(kind, value, start_line, start_col))
                continue

            raise CompilerError("التحليل اللفظي", "رمز غير معروف: %s" % ch,
                                start_line, start_col, self.text)

        tokens.append(Token("EOF", None, self.line, self.col))
        return tokens
