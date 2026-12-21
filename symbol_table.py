class Symbol:
    def __init__(self, name, line, col):
        self.name = name
        self.type = "عدد صحيح"
        self.value = None
        self.line = line
        self.col = col


class SymbolTable:
    def __init__(self):
        self.symbols = {}

    def exists(self, name):
        return name in self.symbols

    def declare(self, name, line, col):
        if self.exists(name):
            return False
        self.symbols[name] = Symbol(name, line, col)
        return True

    def lookup(self, name):
        return self.symbols.get(name)

    def set_value(self, name, value):
        self.symbols[name].value = value

    def get_value(self, name):
        return self.symbols[name].value

    def rows(self):
        result = []
        for symbol in self.symbols.values():
            value = "-" if symbol.value is None else str(symbol.value)
            result.append((symbol.name, symbol.type, value, str(symbol.line)))
        return result
