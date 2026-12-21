class Interpreter:
    def __init__(self, code):
        self.code = code
        self.values = {}
        self.temps = {}
        self.output = []
        self.error = None
        self.pc = 0

    def execute_instruction(self, instr):
        kind = instr.kind

        if kind == "DECLARE":
            self.values[instr.args[0]] = None

        elif kind == "ASSIGN":
            name, value = instr.args
            self.values[name] = value

        elif kind == "BINOP":
            temp, op, left, right = instr.args
            a = self.temps[left] if "left" in instr.temp_args else self.values[left]
            b = self.temps[right] if "right" in instr.temp_args else self.values[right]
            if a is None or b is None:
                line_part = (" — السطر %d" % instr.line) if instr.line else ""
                self.error = (
                    "خطأ وقت التنفيذ%s: المتغير «%s» أو «%s» لسه من غير قيمة"
                    % (line_part, left, right)
                )
                self.output.append(self.error)
                return False
            if op == "+":
                self.temps[temp] = a + b
            elif op == "-":
                self.temps[temp] = a - b
            elif op == "*":
                self.temps[temp] = a * b
            elif op == "/":
                if b == 0:
                    line_part = (" — السطر %d" % instr.line) if instr.line else ""
                    self.error = (
                        "خطأ وقت التنفيذ%s: لا يمكن القسمة على صفر (المقسوم عليه «%s» = 0)"
                        % (line_part, right)
                    )
                    self.output.append(self.error)
                    return False
                self.temps[temp] = a // b
            elif op == "**":
                if b < 0:
                    line_part = (" — السطر %d" % instr.line) if instr.line else ""
                    self.error = (
                        "خطأ وقت التنفيذ%s: الأس لا يمكن أن يكون سالباً (الأس «%s» = %d)"
                        % (line_part, right, b)
                    )
                    self.output.append(self.error)
                    return False
                self.temps[temp] = a ** b

        elif kind == "ABS":
            temp, name = instr.args
            value = self.values[name]
            if value is None:
                line_part = (" — السطر %d" % instr.line) if instr.line else ""
                self.error = (
                    "خطأ وقت التنفيذ%s: المتغير «%s» لسه من غير قيمة"
                    % (line_part, name)
                )
                self.output.append(self.error)
                return False
            self.temps[temp] = abs(value)

        elif kind == "COPY":
            name, temp = instr.args
            self.values[name] = self.temps[temp]

        elif kind == "PRINT":
            name = instr.args[0]
            value = self.values.get(name)
            if value is None:
                line_part = (" — السطر %d" % instr.line) if instr.line else ""
                self.error = (
                    "خطأ وقت التنفيذ%s: المتغير «%s» لسه من غير قيمة"
                    % (line_part, name)
                )
                self.output.append(self.error)
                return False
            else:
                self.output.append("%s = %d" % (name, value))

        elif kind == "HALT":
            return False

        return True

    def run(self):
        while self.pc < len(self.code):
            instr = self.code[self.pc]
            self.pc += 1
            if not self.execute_instruction(instr):
                break
        return self.output, self.values
