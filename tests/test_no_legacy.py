"""The pre-fix first-night logic is kept only in a private gate; nothing in the library may define or import it."""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
NAME = "index_nights_legacy"


def test_nothing_under_src_mentions_the_legacy_index_nights_function():
    offenders = [str(p.relative_to(SRC)) for p in SRC.rglob("*.py") if NAME in p.read_text()]
    assert offenders == []


def test_nothing_under_src_defines_or_imports_it():
    for p in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(p.read_text())):
            names = []
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names = [node.name]
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + [a.asname or "" for a in node.names]
            elif isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            assert NAME not in names, f"{p} defines or imports {NAME}"
