import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from errors import CompilerError
from icode import CodeGenerator
from interpreter import Interpreter
from lexer import Lexer
from parser import Parser
from semantic import SemanticAnalyzer

passed = 0
failed = 0


def check(name, condition):
    global passed, failed
    if condition:
        passed += 1
        print("  نجح   " + name)
    else:
        failed += 1
        print("  فشل   " + name)


def build(source):
    tokens = Lexer(source).tokenize()
    program = Parser(tokens, source).parse()
    analyzer = SemanticAnalyzer()
    table, errors = analyzer.analyze(program)
    return program, table, errors


def run(source):
    program, table, errors = build(source)
    if errors:
        return None, errors
    code = CodeGenerator().generate(program)
    output, values = Interpreter(code).run()
    return output, values


print("التحليل اللفظي")
tokens = Lexer("عرف س\nس = 10\nانتهى").tokenize()
check("عدد الرموز صح", len(tokens) == 7)
check("أول رمز كلمة محجوزة عرف", tokens[0].kind == "DECLARE")
check("اسم المتغير س", tokens[1].kind == "ID" and tokens[1].value == "س")
check("علامة التساوي", tokens[3].kind == "ASSIGN")
check("الرقم 10", tokens[4].kind == "NUMBER" and tokens[4].value == 10)
check("آخر رمز EOF", tokens[-1].kind == "EOF")

tokens = Lexer("س = ١٢").tokenize()
check("الأرقام العربية ١٢ = 12", tokens[2].value == 12)

try:
    Lexer("س = @").tokenize()
    check("رمز غير معروف بيرمي خطأ", False)
except CompilerError:
    check("رمز غير معروف بيرمي خطأ", True)

print("التحليل النحوي")
program, table, errors = build("عرف س\nس = 10\nاجمع س س\nاطبع س\nانتهى")
check("البرنامج فيه 5 أوامر", len(program.statements) == 5)
check("مفيش أخطاء دلالية", errors == [])

try:
    build("عرف س\nس = 10")
    check("برنامج بدون انتهى بيرمي خطأ", False)
except CompilerError:
    check("برنامج بدون انتهى بيرمي خطأ", True)

try:
    build("س = 10\nانتهى")
    check("إسناد بدون عرف يعدي نحوياً", True)
except CompilerError:
    check("إسناد بدون عرف يعدي نحوياً", False)

print("جدول الرموز")
program, table, errors = build("عرف س\nعرف ص\nس = 3\nانتهى")
check("المتغيرين موجودين في الجدول", table.exists("س") and table.exists("ص"))
check("الجدول فيه صفين", len(table.rows()) == 2)
check("النوع عدد صحيح", table.lookup("س").type == "عدد صحيح")

print("التحليل الدلالي")
program, table, errors = build("عرف س\nس = 10\nاطبع ص\nانتهى")
check("متغير غير معرّف بيتمسك", len(errors) == 1 and "غير معرّف" in errors[0].message)

program, table, errors = build("عرف س\nعرف س\nانتهى")
check("تعريف متكرر بيتمسك", len(errors) == 1 and "قبل كده" in errors[0].message)

program, table, errors = build("عرف س\nاطبع ص\nاجمع س ك\nانتهى")
check("بيجمع أكتر من خطأ", len(errors) == 2)

print("الكود الوسيط")
program, table, errors = build("عرف س\nس = 10\nعرف ص\nص = 5\nاجمع س ص\nانتهى")
code = CodeGenerator().generate(program)
texts = [instr.text() for instr in code]
check("فيه تعليمة DECLARE", "DECLARE س" in texts)
check("فيه تعليمة إسناد", "س = 10" in texts)
check("فيه عملية جمع بمؤقت", "t1 = س + ص" in texts)
check("فيه نسخ النتيجة للمتغير", "س = t1" in texts)
check("آخر تعليمة HALT", texts[-1] == "HALT")

print("التنفيذ")
output, values = run("عرف س\nس = 10\nعرف ص\nص = 5\nاجمع س ص\nاطبع س\nانتهى")
check("جمع 10 + 5 = 15", output == ["س = 15"])

output, values = run("عرف ر\nر = 100\nعرف م\nم = 30\nاطرح ر م\nاطبع ر\nانتهى")
check("طرح 100 - 30 = 70", output == ["ر = 70"])

output, values = run("عرف س\nس = 7\nعرف ص\nص = 2\nاجمع س ص\nاجمع س ص\nاطبع س\nانتهى")
check("جمع متكرر 7+2+2 = 11", output == ["س = 11"])

output, values = run("عرف س\nس = ٠\nانتهى")
check("إسناد صفر بالأرقام العربية", values["س"] == 0)

output, values = run("عرف س\nعرف ص\nص = 4\nاجمع س ص\nانتهى")
check("متغير من غير قيمة بيدي خطأ تنفيذ", "خطأ وقت التنفيذ" in output[0])

print("توحيد الحروف والأرقام")
check("التشكيل بيتشال من الكلمة المحجوزة", Lexer("عرَف س").tokenize()[0].kind == "DECLARE")
check("التطويل بيتشال من الكلمة المحجوزة", Lexer("عـــرف س").tokenize()[0].kind == "DECLARE")
check("الألف بأشكالها بتتوحّد", Lexer("عرف أس").tokenize()[1].value == "اس")
check("الياء المقصورة بتتوحّد", Lexer("عرف على").tokenize()[1].value == "علي")
check("انتهى بالياء المقصورة", Lexer("انتهى").tokenize()[0].kind == "END")
check("انتهي بالياء", Lexer("انتهي").tokenize()[0].kind == "END")
check("الأرقام الفارسية ۱۲ = 12", Lexer("س = ۱۲").tokenize()[2].value == 12)
check("الرقم السالب -5", Lexer("س = -5").tokenize()[2].value == -5)
check("التعليق بيتشال", len(Lexer("عرف س # ده تعليق\nانتهى").tokenize()) == 4)

try:
    Lexer("س = -").tokenize()
    check("شرطة لوحدها بترمي خطأ", False)
except CompilerError:
    check("شرطة لوحدها بترمي خطأ", True)

output, values = run("عرف س\nس = -7\nاطبع س\nانتهى")
check("الرقم السالب بيوصل للتنفيذ", output == ["س = -7"])

program, table, errors = build("عرف اس\nعرف أس\nانتهى")
check("أس و اس نفس المتغير", len(errors) == 1 and "قبل كده" in errors[0].message)

output, values = run("عرَف أس\nأس = ١٠\nعرَف ص\nص = -3\nاجمَع أس ص\nاطبع اس\nانتهى")
check("برنامج كامل بالتشكيل والأرقام العربية", output == ["اس = 7"])

print("الضرب والقسمة")
tok_mul = Lexer("اضرب س ص").tokenize()
check("الرمز اضرب نوعه MUL", tok_mul[0].kind == "MUL")

tok_div = Lexer("اقسم س ص").tokenize()
check("الرمز اقسم نوعه DIV", tok_div[0].kind == "DIV")

program, table, errors = build("عرف س\nس = 6\nعرف ص\nص = 4\nاضرب س ص\nانتهى")
ir_texts = [ins.text() for ins in CodeGenerator().generate(program)]
check("الكود الوسيط للضرب فيه *", "t1 = س * ص" in ir_texts)

program, table, errors = build("عرف س\nس = 17\nعرف ص\nص = 5\nاقسم س ص\nانتهى")
ir_texts = [ins.text() for ins in CodeGenerator().generate(program)]
check("الكود الوسيط للقسمة فيه /", "t1 = س / ص" in ir_texts)

output, values = run("عرف س\nس = 6\nعرف ص\nص = 4\nاضرب س ص\nاطبع س\nانتهى")
check("ضرب 6 * 4 = 24", output == ["س = 24"])

output, values = run("عرف س\nس = 17\nعرف ص\nص = 5\nاقسم س ص\nاطبع س\nانتهى")
check("قسمة صحيحة 17 / 5 = 3", output == ["س = 3"])

output, values = run("عرف س\nس = 10\nعرف ص\nص = 0\nاقسم س ص\nاطبع س\nانتهى")
check("القسمة على صفر بترجع خطأ تنفيذ من غير crash",
      len(output) == 1 and "خطأ وقت التنفيذ" in output[0] and "القسمة على صفر" in output[0] and "السطر 5" in output[0])

output, values = run(
    "عرف س\nس = 10\nعرف ص\nص = 5\n"
    "اجمع س ص\n"
    "اطرح س ص\n"
    "اضرب س ص\n"
    "اقسم س ص\n"
    "اطبع س\nانتهى"
)
check("برنامج يستخدم الأربعة عمليات بالترتيب", output == ["س = 10"] and values["س"] == 10)

print("القيمة المطلقة")
tok_abs = Lexer("مطلق س").tokenize()
check("الرمز مطلق نوعه ABS", tok_abs[0].kind == "ABS")

program, table, errors = build("عرف س\nس = -15\nمطلق س\nانتهى")
ir_texts = [ins.text() for ins in CodeGenerator().generate(program)]
check("الكود الوسيط للقيمة المطلقة يحتوي ABS", any("ABS س" in line for line in ir_texts))

output, values = run("عرف س\nس = -15\nمطلق س\nاطبع س\nانتهى")
check("القيمة المطلقة لـ -15 تساوي 15", output == ["س = 15"] and values["س"] == 15)

output, values = run("عرف س\nس = 15\nمطلق س\nاطبع س\nانتهى")
check("القيمة المطلقة للعدد الموجب لا تغيره", output == ["س = 15"] and values["س"] == 15)

program, table, errors = build("مطلق س\nانتهى")
check("مطلق لمتغير غير معرّف ينتج خطأ دلالي",
      len(errors) == 1 and "غير معرّف" in errors[0].message)

print("باقي القسمة")
tok_mod = Lexer("باقي س ص").tokenize()
check("الرمز باقي نوعه MOD", tok_mod[0].kind == "MOD")
check("باقى بالياء المقصورة نوعه MOD", Lexer("باقى س ص").tokenize()[0].kind == "MOD")

program, table, errors = build("عرف س\nس = 17\nعرف ص\nص = 5\nباقي س ص\nانتهى")
ir_texts = [ins.text() for ins in CodeGenerator().generate(program)]
check("الكود الوسيط لباقي القسمة فيه القسمة (Quotient)", "t1 = س / ص" in ir_texts)
check("الكود الوسيط لباقي القسمة فيه الضرب (Divisor * Quotient)", "t2 = ص * t1" in ir_texts)
check("الكود الوسيط لباقي القسمة فيه الطرح (Dividend - (Divisor * Quotient))", "t3 = س - t2" in ir_texts)
check("الكود الوسيط لباقي القسمة ينسخ الباقي للمتغير", "س = t3" in ir_texts)

output, values = run("عرف س\nس = 17\nعرف ص\nص = 5\nباقي س ص\nاطبع س\nانتهى")
check("باقي قسمة 17 على 5 = 2", output == ["س = 2"] and values["س"] == 2)

output, values = run("عرف س\nس = 15\nعرف ص\nص = 5\nباقي س ص\nاطبع س\nانتهى")
check("باقي قسمة 15 على 5 = 0", output == ["س = 0"] and values["س"] == 0)

output, values = run("عرف س\nس = 3\nعرف ص\nص = 5\nباقي س ص\nاطبع س\nانتهى")
check("باقي قسمة 3 على 5 = 3", output == ["س = 3"] and values["س"] == 3)

output, values = run("عرف س\nس = -17\nعرف ص\nص = 5\nباقي س ص\nاطبع س\nانتهى")
check("باقي قسمة -17 على 5 يطابق -17 % 5", output == ["س = 3"] and values["س"] == (-17 % 5))

output, values = run("عرف س\nس = 17\nعرف ص\nص = -5\nباقي س ص\nاطبع س\nانتهى")
check("باقي قسمة 17 على -5 يطابق 17 % -5", output == ["س = -3"] and values["س"] == (17 % -5))

output, values = run("عرف س\nس = 17\nباقي س س\nاطبع س\nانتهى")
check("باقي قسمة المتغير على نفسه = 0", output == ["س = 0"] and values["س"] == 0)

output, values = run("عرف t1\nt1 = 10\nعرف س\nس = 7\nباقي س t1\nاطبع س\nانتهى")
check("اسم متغير t1 لا يتعارض مع المتغيرات المؤقتة", output == ["س = 7"] and values["س"] == 7)

output, values = run("عرف س\nس = 10\nعرف ص\nص = 0\nباقي س ص\nاطبع س\nانتهى")
check("باقي القسمة على صفر بيدي خطأ تنفيذ مع رقم السطر",
      len(output) == 1 and "خطأ وقت التنفيذ" in output[0] and "القسمة على صفر" in output[0] and "السطر 5" in output[0])

output, values = run("عرف س\nعرف ص\nص = 4\nباقي س ص\nانتهى")
check("باقي القسمة بمتغير غير مسند بيدي خطأ تنفيذ",
      len(output) == 1 and "خطأ وقت التنفيذ" in output[0])

program, table, errors = build("عرف س\nباقي س ص\nانتهى")
check("باقي لمتغير غير معرّف ينتج خطأ دلالي",
      len(errors) == 1 and "غير معرّف" in errors[0].message)

try:
    build("عرف س\nباقي س\nانتهى")
    check("باقي بمعامل واحد يرمي خطأ نحوي", False)
except CompilerError:
    check("باقي بمعامل واحد يرمي خطأ نحوي", True)

print("الرفع للأس")
check("الرمز قوة نوعه POW", Lexer("قوة س ص").tokenize()[0].kind == "POW")
check("قوه بالتاء المربوطة بدون تشكيل", Lexer("قـُوَّة س ص").tokenize()[0].kind == "POW")

program, table, errors = build("عرف س\nس = 2\nعرف ص\nص = 10\nقوة س ص\nانتهى")
ir_texts = [ins.text() for ins in CodeGenerator().generate(program)]
check("الكود الوسيط للأس فيه **", "t1 = س ** ص" in ir_texts)
check("الكود الوسيط للأس ينسخ الناتج للمتغير", "س = t1" in ir_texts)

output, values = run("عرف س\nس = 2\nعرف ص\nص = 10\nقوة س ص\nاطبع س\nانتهى")
check("2 أس 10 = 1024", output == ["س = 1024"] and values["س"] == 1024)

output, values = run("عرف س\nس = 5\nعرف ص\nص = 0\nقوة س ص\nاطبع س\nانتهى")
check("أي رقم أس 0 = 1", output == ["س = 1"])

output, values = run("عرف س\nس = 0\nعرف ص\nص = 0\nقوة س ص\nاطبع س\nانتهى")
check("0 أس 0 = 1 زي pow في بايثون", output == ["س = 1"])

output, values = run("عرف س\nس = -3\nعرف ص\nص = 3\nقوة س ص\nاطبع س\nانتهى")
check("-3 أس 3 = -27", output == ["س = -27"])

output, values = run("عرف س\nس = 3\nقوة س س\nاطبع س\nانتهى")
check("3 أس 3 (المتغير مع نفسه) = 27", output == ["س = 27"])

output, values = run("عرف س\nس = 2\nعرف ص\nص = -1\nقوة س ص\nاطبع س\nانتهى")
check("الأس السالب بيدي خطأ تنفيذ مع رقم السطر",
      len(output) == 1 and "خطأ وقت التنفيذ" in output[0] and "سالباً" in output[0] and "السطر 5" in output[0])

output, values = run("عرف س\nس = 2\nعرف ص\nقوة س ص\nانتهى")
check("الأس بمتغير غير مسند بيدي خطأ تنفيذ", len(output) == 1 and "خطأ وقت التنفيذ" in output[0])

program, table, errors = build("عرف س\nقوة س ص\nانتهى")
check("قوة لمتغير غير معرّف ينتج خطأ دلالي", len(errors) == 1 and "غير معرّف" in errors[0].message)

try:
    build("عرف س\nقوة س\nانتهى")
    check("قوة بمعامل واحد يرمي خطأ نحوي", False)
except CompilerError:
    check("قوة بمعامل واحد يرمي خطأ نحوي", True)

print("التعريف مع القيمة")
program, table, errors = build("عرف س = 10\nانتهى")
check("عرف س = 10 بتتحلل لأمر واحد + انتهى", len(program.statements) == 2 and program.statements[0].value == 10)
check("مفيش أخطاء دلالية للتعريف مع قيمة", errors == [] and table.exists("س"))

ir_texts = [ins.text() for ins in CodeGenerator().generate(program)]
check("الكود الوسيط: DECLARE ثم ASSIGN", ir_texts[:2] == ["DECLARE س", "س = 10"])

output, values = run("عرف س = 10\nاطبع س\nانتهى")
check("عرف س = 10 ثم اطبع", output == ["س = 10"] and values["س"] == 10)

output, values = run("عرف س = ١٢\nعرف ص = -3\nاجمع س ص\nاطبع س\nانتهى")
check("أرقام عربية وسالب في التعريف", output == ["س = 9"])

output, values = run("عرف س = 2\nعرف ص = 5\nقوة س ص\nاطبع س\nانتهى")
check("التعريف مع قيمة مع عملية قوة", output == ["س = 32"])

output, values = run("عرف س\nس = 4\nعرف ص = 6\nاجمع س ص\nاطبع س\nانتهى")
check("الشكل القديم والجديد مع بعض", output == ["س = 10"])

program, table, errors = build("عرف س = 1\nعرف س = 2\nانتهى")
check("تعريف متكرر مع قيمة بيتمسك", len(errors) == 1 and "قبل كده" in errors[0].message)

try:
    build("عرف س =\nانتهى")
    check("عرف س = من غير رقم بيرمي خطأ نحوي", False)
except CompilerError:
    check("عرف س = من غير رقم بيرمي خطأ نحوي", True)

try:
    build("عرف س = ص\nانتهى")
    check("عرف س = متغير بيرمي خطأ نحوي (رقم بس)", False)
except CompilerError:
    check("عرف س = متغير بيرمي خطأ نحوي (رقم بس)", True)

print()
print("النتيجة: %d نجح، %d فشل" % (passed, failed))
sys.exit(1 if failed else 0)
