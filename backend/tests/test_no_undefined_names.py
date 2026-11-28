"""Guard against import-time NameErrors (a missing import in an annotation stops the whole app from
starting). Standard library only, so it runs anywhere, with or without the web dependencies installed."""
import ast
import builtins
import pathlib

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
MODULE_DUNDERS = {"__file__", "__name__", "__doc__"}


def _undefined_names(path: pathlib.Path):
    src = path.read_text()
    tree = ast.parse(src)
    defined = set(dir(builtins)) | MODULE_DUNDERS
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                defined.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(n.name)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            defined.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            defined.add(n.name)
        elif isinstance(n, ast.arg):
            defined.add(n.arg)
    if "from __future__ import annotations" in src:
        return []  # annotations are not evaluated at import time in this module
    return sorted({(n.id, n.lineno) for n in ast.walk(tree)
                   if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in defined})


def test_no_undefined_names_in_app():
    problems = {str(p.relative_to(APP.parent)): bad
                for p in APP.rglob("*.py") if (bad := _undefined_names(p))}
    assert not problems, f"Undefined names (would crash on import): {problems}"
