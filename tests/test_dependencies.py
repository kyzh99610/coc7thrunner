"""Everything the program imports has to be installed with it, not only on a developer's computer."""

import ast
from importlib.metadata import packages_distributions
from pathlib import Path
import re
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]


def test_every_library_the_program_imports_is_a_declared_dependency() -> None:
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    names = {re.match(r"[\w.-]+", line).group().lower() for line in declared}
    own = {path.name for path in (ROOT / "src").iterdir()}
    owners = packages_distributions()
    missing = set()
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                modules = [node.module or ""]
            else:
                continue
            for module in {name.partition(".")[0] for name in modules} - own - sys.stdlib_module_names:
                if not names & {owner.lower() for owner in owners.get(module, [])}:
                    missing.add(module)
    assert not missing
