from ast_nodes import Program, Declare, Assign, Add, Sub, Mul, Div, Mod, Pow, Abs, Print, End
from errors import CompilerError


class Parser:
    def __init__(self, tokens, source=""):
        self.tokens = tokens
        self.pos = 0
        self.source = source


    def peek(self, offset=0):
        index = self.pos + offset
        if index < len(self.tokens):
            return self.tokens[index]
        return self.tokens[-1]

    def advance(self):
        token = self.tokens[self.pos]
        if token.kind != "EOF":
            self.pos += 1
        return token

    def expect(self, kind, message):
        token = self.peek()
        if token.kind != kind:
            raise CompilerError("التحليل النحوي", message, token.line, token.col,
                                self.source)
        return self.advance()


    def parse(self):
        statements = []
        while self.peek().kind != "END":
            if self.peek().kind == "EOF":
                token = self.peek()
                raise CompilerError("التحليل النحوي",
                                    "البرنامج لازم ينتهي بكلمة «انتهى»",
                                    token.line, token.col, self.source)
            statements.append(self.statement())

        end_token = self.advance()
        statements.append(End(end_token.line, end_token.col))

        if self.peek().kind != "EOF":
            token = self.peek()
            raise CompilerError("التحليل النحوي",
                                "توجد أوامر بعد كلمة «انتهى»",
                                token.line, token.col, self.source)

        return Program(statements)

    def statement(self):
        token = self.peek()

        if token.kind == "DECLARE":
            self.advance()
            name = self.expect("ID", "بعد «عرف» لازم يجي اسم متغير")
            value = None
            if self.peek().kind == "ASSIGN":
                self.advance()
                value = self.expect("NUMBER", "بعد = لازم يجي رقم").value
            return Declare(name.value, token.line, token.col, name.col, value)

        if token.kind == "ID":
            self.advance()
            self.expect("ASSIGN", "بعد اسم المتغير لازم تجي علامة =")
            number = self.expect("NUMBER", "بعد = لازم يجي رقم")
            return Assign(token.value, number.value, token.line, token.col, token.col)

        if token.kind == "ADD":
            self.advance()
            dest = self.expect("ID", "بعد «اجمع» لازم يجي اسم متغيرين")
            src = self.expect("ID", "أمر «اجمع» محتاج متغيرين: اجمع س ص")
            return Add(dest.value, src.value, token.line, token.col, dest.col, src.col)

        if token.kind == "SUB":
            self.advance()
            dest = self.expect("ID", "بعد «اطرح» لازم يجي اسم متغيرين")
            src = self.expect("ID", "أمر «اطرح» محتاج متغيرين: اطرح س ص")
            return Sub(dest.value, src.value, token.line, token.col, dest.col, src.col)

        if token.kind == "MUL":
            self.advance()
            dest = self.expect("ID", "بعد «اضرب» لازم يجي اسم متغيرين")
            src = self.expect("ID", "أمر «اضرب» محتاج متغيرين: اضرب س ص")
            return Mul(dest.value, src.value, token.line, token.col, dest.col, src.col)

        if token.kind == "DIV":
            self.advance()
            dest = self.expect("ID", "بعد «اقسم» لازم يجي اسم متغيرين")
            src = self.expect("ID", "أمر «اقسم» محتاج متغيرين: اقسم س ص")
            return Div(dest.value, src.value, token.line, token.col, dest.col, src.col)

        if token.kind == "MOD":
            self.advance()
            dest = self.expect("ID", "بعد «باقي» لازم يجي اسم متغيرين")
            src = self.expect("ID", "أمر «باقي» محتاج متغيرين: باقي س ص")
            return Mod(dest.value, src.value, token.line, token.col, dest.col, src.col)

        if token.kind == "POW":
            self.advance()
            dest = self.expect("ID", "بعد «قوة» لازم يجي اسم متغيرين")
            src = self.expect("ID", "أمر «قوة» محتاج متغيرين: قوة س ص")
            return Pow(dest.value, src.value, token.line, token.col, dest.col, src.col)

        if token.kind == "ABS":
            self.advance()
            name = self.expect("ID", "بعد «مطلق» لازم يجي اسم متغير")
            return Abs(name.value, token.line, token.col, name.col)

        if token.kind == "PRINT":
            self.advance()
            name = self.expect("ID", "بعد «اطبع» لازم يجي اسم متغير")
            return Print(name.value, token.line, token.col, name.col)

        raise CompilerError("التحليل النحوي",
                            "أمر غير معروف: %s" % token.value,
                            token.line, token.col, self.source)
