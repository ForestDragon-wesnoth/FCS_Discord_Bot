# working.py: `!eval show` (#695), a formula worked out step by step.
#
#   roll('1d20') + str + 2  →  14 + 3 + 2  →  19
#
# Working reads the source of the formula's last statement and numbers the
# places a value comes out of (calls, reads, names, operations). The engine
# runs the formula as ever (FormulaEngine.working), with those places
# wrapped so each value it computes is noted (`wrap`), once, in the order
# Python computes them: nothing is evaluated a second time, so a die is
# rolled once and a write happens once. `steps` then prints the source with
# more and more of it replaced by its values, innermost first.
import ast
from typing import Any, Dict, List, Optional, Tuple

# The longest value written into a step, and the most steps printed.
VALUE_CHARS = 60
MAX_STEPS = 12
_UNSET = object()

# A run of these without parentheses reads as one operation (14 + 3 - 2).
_SUM_OPS = (ast.Add, ast.Sub)
_PRODUCT_OPS = (ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)


class _Place:
    """One spot of the source a value comes out of."""

    __slots__ = ("start", "end", "kids", "own", "value", "level")

    def __init__(self, start: int, end: int, kids: List["_Place"],
                 own: bool) -> None:
        self.start, self.end, self.kids = start, end, kids
        self.own = own              # its value replaces its text
        self.value: Any = _UNSET
        self.level = 0


class Working:
    """The values one run of `src` computes in its last statement."""

    def __init__(self, src: str) -> None:
        self.src = src
        self._lines = src.split("\n")
        self._starts = [0]
        for ln in self._lines:
            self._starts.append(self._starts[-1] + len(ln) + 1)
        self._at: Dict[Tuple[int, int, int, int], _Place] = {}
        self.top: Optional[_Place] = None
        self.span = (0, 0)
        try:
            body = ast.parse(src).body
        except SyntaxError:
            return                  # the engine words the refusal
        node = getattr(body[-1], "value", None) if body else None
        if isinstance(body[-1] if body else None, (
                ast.Expr, ast.Return, ast.Assign, ast.AugAssign)) \
                and node is not None:
            self.top = self._place(node)
            self.span = self._chars(node)

    # -- reading the source -------------------------------------------
    def _offset(self, line: int, col: int) -> int:
        text = self._lines[line - 1]
        return self._starts[line - 1] + len(
            text.encode("utf-8")[:col].decode("utf-8", "ignore"))

    def _chars(self, node: ast.AST) -> Tuple[int, int]:
        return (self._offset(node.lineno, node.col_offset),
                self._offset(node.end_lineno, node.end_col_offset))

    def _place(self, node: ast.AST) -> Optional[_Place]:
        """The place of `node` with those inside it; None for a constant."""
        own = True
        parts: List[Optional[ast.AST]] = []
        if isinstance(node, ast.Constant):
            return None
        if isinstance(node, ast.UnaryOp) \
                and isinstance(node.op, (ast.USub, ast.UAdd)) \
                and isinstance(node.operand, ast.Constant):
            return None
        if isinstance(node, ast.BinOp):
            parts = self._run_of(node)
        elif isinstance(node, ast.UnaryOp):
            parts = [node.operand]
        elif isinstance(node, ast.BoolOp):
            parts = list(node.values)
        elif isinstance(node, ast.Compare):
            parts = [node.left, *node.comparators]
        elif isinstance(node, ast.IfExp):
            parts = [node.body, node.test, node.orelse]
        elif isinstance(node, ast.Call):
            parts = [a.value if isinstance(a, ast.Starred) else a
                     for a in node.args] + [k.value for k in node.keywords]
        elif isinstance(node, (ast.List, ast.Tuple)):
            own, parts = False, list(node.elts)
        elif isinstance(node, ast.Dict):
            own, parts = False, [*node.keys, *node.values]
        elif isinstance(node, ast.Subscript):
            parts = [node.value, node.slice]
        elif isinstance(node, ast.Attribute):
            root: ast.AST = node
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Subscript):
                # `entity[<unit>].path`: only a computed unit is a part.
                if not isinstance(root.slice, (ast.Name, ast.Constant)):
                    parts = [root.slice]
            elif not isinstance(root, ast.Name):
                parts = [root]
        elif not isinstance(node, (ast.Name, ast.JoinedStr)):
            return None                                  # a lambda
        kids = [p for p in (self._place(n) for n in parts if n is not None)
                if p is not None]
        kids.sort(key=lambda p: p.start)
        start, end = self._chars(node)
        place = _Place(start, end, kids, own)
        if own:
            self._at[(node.lineno, node.col_offset, node.end_lineno,
                      node.end_col_offset)] = place
        return place

    def _run_of(self, node: ast.BinOp) -> List[ast.AST]:
        """The operands of a + b - c, read as one operation."""
        ops = next((o for o in (_SUM_OPS, _PRODUCT_OPS)
                    if isinstance(node.op, o)), None)
        left, right = node.left, [node.right]
        while ops is not None and isinstance(left, ast.BinOp) \
                and isinstance(left.op, ops) \
                and (left.lineno, left.col_offset) == (
                    node.lineno, node.col_offset):
            right.insert(0, left.right)
            left = left.left
        return [left, *right]

    # -- running --------------------------------------------------------
    def wrap(self, tree: ast.AST, ns: Dict[str, Any]) -> ast.AST:
        """`tree`, ready to compile, with each place's value noted."""
        ns["__show"] = self._note
        self._ids = list(self._at.values())
        tree = _Wrap({k: i for i, k in enumerate(self._at)}).visit(tree)
        ast.fix_missing_locations(tree)
        return tree

    def _note(self, i: int, value: Any) -> Any:
        self._ids[i].value = value
        return value

    # -- printing -------------------------------------------------------
    def _levels(self, p: _Place) -> int:
        """In which step `p` is replaced by its value."""
        inner = max((self._levels(k) for k in p.kids), default=0)
        p.level = inner + (1 if p.own and p.value is not _UNSET else 0)
        return p.level

    def _text(self, p: _Place, step: int) -> str:
        if p.own and p.value is not _UNSET and p.level <= step:
            return short(p.value)
        out, pos = [], p.start
        for k in p.kids:
            a, b = k.start, k.end
            text = self._text(k, step)
            if k.own and k.value is not _UNSET and k.level <= step \
                    and not text.startswith("-"):
                a, b = self._bare(a, b, p)
            out += [self.src[pos:a], text]
            pos = b
        return "".join(out) + self.src[pos:p.end]

    def _bare(self, a: int, b: int, within: _Place) -> Tuple[int, int]:
        """The span of a value with the parentheses that only held its
        operation together: `(3 + 4) * 2` goes on as `7 * 2`."""
        s = self.src
        while True:
            i, j = a - 1, b
            while i >= within.start and s[i].isspace():
                i -= 1
            while j < within.end and s[j].isspace():
                j += 1
            if i < within.start or j >= within.end or s[i] != "(" \
                    or s[j] != ")" or (i > 0 and (
                        s[i - 1].isalnum() or s[i - 1] in "_])")):
                return a, b
            a, b = i, j + 1

    def steps(self) -> List[str]:
        """The source, then each step with more of it worked out."""
        if self.top is None:
            return []
        self._levels(self.top)
        out = [_flat(self.src[self.span[0]:self.span[1]])]
        for n in range(1, self.top.level + 1):
            text = _flat(self._text(self.top, n))
            if text != out[-1]:
                out.append(text)
        if len(out) > MAX_STEPS:
            cut = len(out) - MAX_STEPS
            out[MAX_STEPS - 1:-1] = [f"... ({cut} more steps)"]
        return out


class _Wrap(ast.NodeTransformer):
    """Wraps the outermost expression at each noted location into
    `__show(<number>, <expression>)`."""

    def __init__(self, at: Dict[Tuple[int, int, int, int], int]) -> None:
        self.at = at

    def visit(self, node: ast.AST) -> ast.AST:
        i = None
        if isinstance(node, ast.expr) and isinstance(
                getattr(node, "ctx", ast.Load()), ast.Load) \
                and not isinstance(node, (ast.Constant, ast.Starred)):
            i = self.at.pop((node.lineno, node.col_offset, node.end_lineno,
                             node.end_col_offset), None)
        if isinstance(node, ast.Call):
            # The function's own name isn't a value.
            node.args = [self.visit(a) for a in node.args]
            for k in node.keywords:
                k.value = self.visit(k.value)
        else:
            self.generic_visit(node)
        if i is None:
            return node
        return ast.copy_location(ast.Call(
            func=ast.Name(id="__show", ctx=ast.Load()),
            args=[ast.Constant(value=i), node], keywords=[]), node)


def short(v: Any) -> str:
    """A value as a step shows it."""
    text = repr(v)
    return text if len(text) <= VALUE_CHARS else text[:VALUE_CHARS - 3] + "..."


def _flat(text: str) -> str:
    """A step on one line."""
    return " ".join(ln.strip() for ln in text.split("\n"))
