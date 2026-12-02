"""Architecture guard: the business rules stay free of frameworks and adapters.

Stage 1 design §4.1 puts the business rules behind ports. This test reads the
source of `app/domain` and `app/ports` (without importing it) and fails if any
module there imports a web framework, the ORM, a database driver, or the outer
layers of this application.
"""

import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"

PURE_LAYERS = ["domain", "ports"]
FORBIDDEN_PREFIXES = (
    "fastapi",
    "starlette",
    "sqlalchemy",
    "alembic",
    "psycopg",
    "app.api",
    "app.adapters",
    "app.main",
)


def _module_name(path: Path) -> str:
    parts = path.relative_to(APP_DIR.parent).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _imports(path: Path) -> list[str]:
    """Absolute names of every module that `path` imports (relative ones resolved)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = _module_name(path)
    if path.name != "__init__.py":
        package = package.rpartition(".")[0]
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[: len(package.split(".")) - (node.level - 1)]
                module = ".".join([*base, node.module] if node.module else base)
            else:
                module = node.module or ""
            names.append(module)
            names.extend(f"{module}.{alias.name}" for alias in node.names)
    return names


def _is_forbidden(module: str) -> bool:
    return any(module == p or module.startswith(p + ".") for p in FORBIDDEN_PREFIXES)


@pytest.mark.parametrize("layer", PURE_LAYERS)
def test_pure_layers_do_not_import_frameworks_or_outer_layers(layer: str) -> None:
    violations = [
        f"{path.relative_to(APP_DIR.parent)} imports {module}"
        for path in sorted((APP_DIR / layer).rglob("*.py"))
        for module in _imports(path)
        if _is_forbidden(module)
    ]
    assert violations == []
