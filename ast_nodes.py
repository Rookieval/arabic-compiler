class Node:
    def __init__(self, line, col):
        self.line = line
        self.col = col

    @property
    def label(self):
        return self.__class__.__name__


class Program(Node):

    def __init__(self, statements, line=1, col=1):
        Node.__init__(self, line, col)
        self.statements = statements

    @property
    def label(self):
        return "Program (%d أوامر)" % len(self.statements)

    @property
    def children(self):
        return self.statements


class Declare(Node):

    def __init__(self, name, line, col, name_col=None, value=None):
        Node.__init__(self, line, col)
        self.name = name
        self.name_col = name_col if name_col is not None else col
        self.value = value

    @property
    def label(self):
        if self.value is None:
            return "Declare (عرف %s)" % self.name
        return "Declare (عرف %s = %d)" % (self.name, self.value)


class Assign(Node):

    def __init__(self, name, value, line, col, name_col=None):
        Node.__init__(self, line, col)
        self.name = name
        self.value = value
        self.name_col = name_col if name_col is not None else col

    @property
    def label(self):
        return "Assign (%s = %d)" % (self.name, self.value)


class Add(Node):

    def __init__(self, dest, src, line, col, dest_col=None, src_col=None):
        Node.__init__(self, line, col)
        self.dest = dest
        self.src = src
        self.dest_col = dest_col if dest_col is not None else col
        self.src_col = src_col if src_col is not None else col

    @property
    def label(self):
        return "Add (%s = %s + %s)" % (self.dest, self.dest, self.src)


class Sub(Node):

    def __init__(self, dest, src, line, col, dest_col=None, src_col=None):
        Node.__init__(self, line, col)
        self.dest = dest
        self.src = src
        self.dest_col = dest_col if dest_col is not None else col
        self.src_col = src_col if src_col is not None else col

    @property
    def label(self):
        return "Sub (%s = %s - %s)" % (self.dest, self.dest, self.src)


class Mul(Node):

    def __init__(self, dest, src, line, col, dest_col=None, src_col=None):
        Node.__init__(self, line, col)
        self.dest = dest
        self.src = src
        self.dest_col = dest_col if dest_col is not None else col
        self.src_col = src_col if src_col is not None else col

    @property
    def label(self):
        return "Mul (%s = %s * %s)" % (self.dest, self.dest, self.src)


class Div(Node):

    def __init__(self, dest, src, line, col, dest_col=None, src_col=None):
        Node.__init__(self, line, col)
        self.dest = dest
        self.src = src
        self.dest_col = dest_col if dest_col is not None else col
        self.src_col = src_col if src_col is not None else col

    @property
    def label(self):
        return "Div (%s = %s / %s)" % (self.dest, self.dest, self.src)


class Mod(Node):

    def __init__(self, dest, src, line, col, dest_col=None, src_col=None):
        Node.__init__(self, line, col)
        self.dest = dest
        self.src = src
        self.dest_col = dest_col if dest_col is not None else col
        self.src_col = src_col if src_col is not None else col

    @property
    def label(self):
        return "Mod (%s = %s - (%s * (%s / %s)))" % (
            self.dest, self.dest, self.src, self.dest, self.src
        )


class Pow(Node):

    def __init__(self, dest, src, line, col, dest_col=None, src_col=None):
        Node.__init__(self, line, col)
        self.dest = dest
        self.src = src
        self.dest_col = dest_col if dest_col is not None else col
        self.src_col = src_col if src_col is not None else col

    @property
    def label(self):
        return "Pow (%s = pow(%s, %s))" % (self.dest, self.dest, self.src)


class Abs(Node):

    def __init__(self, name, line, col, name_col=None):
        Node.__init__(self, line, col)
        self.name = name
        self.name_col = name_col if name_col is not None else col

    @property
    def label(self):
        return "Abs (abs(%s))" % self.name


class Print(Node):

    def __init__(self, name, line, col, name_col=None):
        Node.__init__(self, line, col)
        self.name = name
        self.name_col = name_col if name_col is not None else col

    @property
    def label(self):
        return "Print (اطبع %s)" % self.name


class End(Node):

    @property
    def label(self):
        return "End (انتهى)"

    @property
    def children(self):
        return []


def render_tree(node, indent=0):
    lines = ["  " * indent + node.label]
    for child in getattr(node, "children", []):
        lines.extend(render_tree(child, indent + 1))
    return lines
