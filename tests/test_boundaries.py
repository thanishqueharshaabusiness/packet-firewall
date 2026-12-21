"""packages/ must never import evals/ (the answer key), and the two packages stay independent."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {
    "packet_verifier": {"synthetic_packets", "agent_firewall", "fastapi", "starlette", "mcp"},
    "agent_firewall": {"synthetic_packets", "packet_verifier", "fastapi", "starlette", "mcp"},
}


def imported_roots(path: Path) -> set[str]:
    roots = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("package", sorted(FORBIDDEN))
def test_package_imports_stay_inside_boundaries(package):
    files = list((ROOT / "packages").glob(f"*/src/{package}/**/*.py"))
    assert files, f"no source files found for {package}"
    for path in files:
        bad = imported_roots(path) & FORBIDDEN[package]
        assert not bad, f"{path.relative_to(ROOT)} imports {sorted(bad)}"
