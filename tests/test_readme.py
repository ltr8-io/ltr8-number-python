"""
The README's examples, run as they are written. In one, an expression with a comment after it has
the value whose ``repr`` the comment is.
"""

import ast
import re
from pathlib import Path
from typing import Any

import ltr8.number as library

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
# A block within a list is indented, and so is its fence.
_BLOCK = re.compile(r"^( *)```python\n(.*?)^\1```$", re.MULTILINE | re.DOTALL)
_STATED = re.compile(r"  # (.*)$")
BLOCKS = 22
CHECKS = 68


class _Stated(ast.NodeTransformer):
    """Passes each expression that has a comment to ``check``, with the comment."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self.count = 0

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        assert node.end_lineno is not None
        comment = _STATED.search(self._lines[node.end_lineno - 1])
        if comment is None:
            return node
        self.count += 1
        arguments = [node.value, ast.Constant(comment[1])]
        return ast.Expr(ast.Call(ast.Name("check", ast.Load()), arguments, []))


def test_the_examples_answer_as_written() -> None:
    ran: list[str] = []

    def check(value: object, stated: str) -> None:
        assert repr(value) == stated
        ran.append(stated)

    # One after another, as a reader meets them, so a later one uses the names of an earlier.
    names: dict[str, Any] = {"check": check}
    blocks = _BLOCK.findall(README)
    assert len(blocks) == README.count("```python") == BLOCKS
    written = 0
    for indent, block in blocks:
        source = "".join(line.removeprefix(indent) for line in block.splitlines(keepends=True))
        transformer = _Stated(source.splitlines())
        tree = ast.fix_missing_locations(transformer.visit(ast.parse(source)))
        exec(compile(tree, "README.md", "exec"), names)
        # A comment after anything but an expression would not be checked.
        assert transformer.count == len(re.findall(_STATED.pattern, source, re.MULTILINE))
        written += transformer.count
    # Every check written ran: one in an ``except`` that is never entered would not.
    assert len(ran) == written == CHECKS


def test_names_every_public_name_and_the_conformance_counts() -> None:
    for name in library.__all__:
        assert f"`{name}" in README, name
    for name in ("read", "try_read", "read_str", "is_valid", "write", "write_str", "is_writable"):
        assert f"`fmt.{name}" in README, name
    assert "It skips the 779 cases of the capability `octets`" in README
    assert "runs the other 7,223. Of those, the 576 that" in README


def test_the_limits_are_as_stated() -> None:
    assert re.search(r"hexadecimal float \| +128 \| +1,024 \|\n", README)
    assert "2\\*\\*29 - 24 code points" in README
