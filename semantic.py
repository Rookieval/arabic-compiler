from ast_nodes import Declare, Assign, Add, Sub, Mul, Div, Mod, Pow, Abs, Print
from errors import SemanticError
from symbol_table import SymbolTable


class SemanticAnalyzer:
    def __init__(self):
        self.table = SymbolTable()
        self.errors = []

    def analyze(self, program):
        for statement in program.statements:
            self.visit(statement)
        return self.table, self.errors

    def visit(self, node):
        if isinstance(node, Declare):
            if not self.table.declare(node.name, node.line, node.name_col):
                self.errors.append(SemanticError(
                    "المتغير «%s» معرّف قبل كده" % node.name,
                    node.line, node.name_col))

        elif isinstance(node, Assign):
            self.require(node.name, node.line, node.name_col)

        elif isinstance(node, (Add, Sub, Mul, Div, Mod, Pow)):
            self.require(node.dest, node.line, node.dest_col)
            self.require(node.src, node.line, node.src_col)

        elif isinstance(node, (Abs, Print)):
            self.require(node.name, node.line, node.name_col)

    def require(self, name, line, col):
        if not self.table.exists(name):
            self.errors.append(SemanticError(
                "متغير غير معرّف: «%s»" % name, line, col))
