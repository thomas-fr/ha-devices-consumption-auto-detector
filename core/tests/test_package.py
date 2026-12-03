"""Package-level contracts for watt_detective_core."""

import ast
import sys
from pathlib import Path

import watt_detective_core

SRC_DIR = Path(watt_detective_core.__file__).parent
ALLOWED_THIRD_PARTY = {"numpy"}


def _imported_top_level_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    return modules


def test_version_is_exposed() -> None:
    assert isinstance(watt_detective_core.__version__, str)
    assert watt_detective_core.__version__


def test_package_is_typed() -> None:
    assert (SRC_DIR / "py.typed").is_file()


def test_core_only_imports_stdlib_and_numpy() -> None:
    """The core must stay independent of Home Assistant and heavy dependencies."""
    sources = sorted(SRC_DIR.rglob("*.py"))
    assert sources
    for path in sources:
        third_party = (
            _imported_top_level_modules(path)
            - set(sys.stdlib_module_names)
            - {"watt_detective_core"}
        )
        assert third_party <= ALLOWED_THIRD_PARTY, f"{path.name} imports {third_party}"
