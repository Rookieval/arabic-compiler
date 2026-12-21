from ast_nodes import Declare, Assign, Add, Sub, Mul, Div, Mod, Pow, Abs, Print


class Instr:

    def __init__(self, kind, *args, line=None, temp_args=()):
        self.kind = kind
        self.args = args
        self.line = line
        self.temp_args = temp_args

    def text(self):
        if self.kind == "DECLARE":
            return "DECLARE %s" % self.args[0]
        if self.kind == "ASSIGN":
            return "%s = %d" % (self.args[0], self.args[1])
        if self.kind == "BINOP":
            temp, op, left, right = self.args
            return "%s = %s %s %s" % (temp, left, op, right)
        if self.kind == "ABS":
            temp, name = self.args
            return "%s = ABS %s" % (temp, name)
        if self.kind == "COPY":
            name, temp = self.args
            return "%s = %s" % (name, temp)
        if self.kind == "PRINT":
            return "PRINT %s" % self.args[0]
        if self.kind == "HALT":
            return "HALT"
        return self.kind

    def __repr__(self):
        return self.text()


class CodeGenerator:
    def __init__(self):
        self.code = []
        self.temp_count = 0

    def new_temp(self):
        self.temp_count += 1
        return "t%d" % self.temp_count

    def emit(self, kind, *args, line=None, temp_args=()):
        self.code.append(Instr(kind, *args, line=line, temp_args=temp_args))

    def generate(self, program):
        for statement in program.statements:
            self.emit_statement(statement)
        self.emit("HALT")
        return self.code

    def emit_statement(self, node):
        if isinstance(node, Declare):
            self.emit("DECLARE", node.name, line=node.line)
            if node.value is not None:
                self.emit("ASSIGN", node.name, node.value, line=node.line)

        elif isinstance(node, Assign):
            self.emit("ASSIGN", node.name, node.value, line=node.line)

        elif isinstance(node, Add):
            temp = self.new_temp()
            self.emit("BINOP", temp, "+", node.dest, node.src, line=node.line)
            self.emit("COPY", node.dest, temp, line=node.line)

        elif isinstance(node, Sub):
            temp = self.new_temp()
            self.emit("BINOP", temp, "-", node.dest, node.src, line=node.line)
            self.emit("COPY", node.dest, temp, line=node.line)

        elif isinstance(node, Mul):
            temp = self.new_temp()
            self.emit("BINOP", temp, "*", node.dest, node.src, line=node.line)
            self.emit("COPY", node.dest, temp, line=node.line)

        elif isinstance(node, Div):
            temp = self.new_temp()
            self.emit("BINOP", temp, "/", node.dest, node.src, line=node.line)
            self.emit("COPY", node.dest, temp, line=node.line)

        elif isinstance(node, Mod):
            t_quot = self.new_temp()
            t_prod = self.new_temp()
            t_rem = self.new_temp()
            self.emit("BINOP", t_quot, "/", node.dest, node.src, line=node.line)
            self.emit("BINOP", t_prod, "*", node.src, t_quot, line=node.line, temp_args=("right",))
            self.emit("BINOP", t_rem, "-", node.dest, t_prod, line=node.line, temp_args=("right",))
            self.emit("COPY", node.dest, t_rem, line=node.line)

        elif isinstance(node, Pow):
            temp = self.new_temp()
            self.emit("BINOP", temp, "**", node.dest, node.src, line=node.line)
            self.emit("COPY", node.dest, temp, line=node.line)

        elif isinstance(node, Abs):
            temp = self.new_temp()
            self.emit("ABS", temp, node.name, line=node.line)
            self.emit("COPY", node.name, temp, line=node.line)

        elif isinstance(node, Print):
            self.emit("PRINT", node.name, line=node.line)
