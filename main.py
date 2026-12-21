import os
import sys

from errors import CompilerError
from icode import CodeGenerator
from interpreter import Interpreter
from lexer import Lexer
from parser import Parser
from semantic import SemanticAnalyzer
from ast_nodes import render_tree

LINE = "=" * 58
SUB = "-" * 58


def header(title):
    print(LINE)
    print(title)
    print(LINE)


def stage(number, title):
    print()
    print("[%d] %s" % (number, title))
    print(SUB)


def compile_program(source):
    stage(1, "النص المصدر")
    for line in source.rstrip("\n").splitlines():
        print("   " + line)

    tokens = Lexer(source).tokenize()
    stage(2, "الرموز (Tokens)")
    for token in tokens:
        value = "" if token.value is None else str(token.value)
        print("   %-8s %-10s %s" % ("(%d,%d)" % (token.line, token.col), token.kind, value))

    program = Parser(tokens, source).parse()
    stage(3, "شجرة التحليل النحوي")
    for line in render_tree(program):
        print("   " + line)

    analyzer = SemanticAnalyzer()
    table, errors = analyzer.analyze(program)
    stage(4, "جدول الرموز")
    print("   %-10s %-12s %-8s %s" % ("الاسم", "النوع", "القيمة", "سطر التعريف"))
    for row in table.rows():
        print("   %-10s %-12s %-8s %s" % row)

    if errors:
        print()
        print("   أخطاء دلالية (%d):" % len(errors))
        for error in errors:
            print("   - " + str(error))
        print()
        print("   النتيجة: البرنامج فيه أخطاء، مفيش توليد كود.")
        return False

    code = CodeGenerator().generate(program)
    stage(5, "الكود الوسيط (Three-Address Code)")
    for index, instr in enumerate(code, start=1):
        print("   %2d: %s" % (index, instr.text()))

    output, values = Interpreter(code).run()
    stage(6, "خرج البرنامج")
    if output:
        for line in output:
            print("   " + line)
    else:
        print("   (مفيش طباعة)")

    stage(7, "قيم المتغيرات بعد التنفيذ")
    print("   %-10s %s" % ("الاسم", "القيمة"))
    for name, value in values.items():
        print("   %-10s %s" % (name, "-" if value is None else value))

    print()
    print("   النتيجة: تمت الترجمة والتنفيذ بنجاح.")
    return True


def run_file(path):
    header("البرنامج: " + path)
    with open(path, encoding="utf-8-sig") as handle:
        source = handle.read()
    source = source.rstrip("\n")
    try:
        return compile_program(source)
    except CompilerError as error:
        print()
        print("   " + str(error).replace("\n", "\n   "))
        print()
        print("   النتيجة: توقفت الترجمة عند الخطأ اللي فوق.")
        return False


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = sys.argv[1:]

    if args:
        files = args
    else:
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")
        files = [os.path.join(folder, name) for name in sorted(os.listdir(folder))
                 if name.endswith(".txt")]

    results = []
    for path in files:
        ok = run_file(path)
        results.append((os.path.basename(path), ok))
        print()

    print(LINE)
    print("الملخص")
    print(LINE)
    for name, ok in results:
        print("   %-22s %s" % (name, "نجح" if ok else "فيه أخطاء"))

    return 0


if __name__ == "__main__":
    sys.exit(main())
