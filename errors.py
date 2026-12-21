class CompilerError(Exception):

    def __init__(self, phase, message, line, col, source=""):
        self.phase = phase
        self.message = message
        self.line = line
        self.col = col
        self.source = source
        super().__init__(self.format())

    def format(self):
        head = "خطأ في %s — السطر %d، العمود %d: %s" % (
            self.phase, self.line, self.col, self.message)
        lines = self.source.splitlines()
        if 1 <= self.line <= len(lines):
            src = lines[self.line - 1]
            caret = " " * max(self.col - 1, 0) + "^"
            return head + "\n    " + src + "\n    " + caret
        return head


class SemanticError:

    def __init__(self, message, line, col):
        self.message = message
        self.line = line
        self.col = col

    def __str__(self):
        return "خطأ في التحليل الدلالي — السطر %d، العمود %d: %s" % (
            self.line, self.col, self.message)
