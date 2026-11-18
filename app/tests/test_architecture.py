"""Architecture test of report 5.1.3 / NFR-21: the layers of 4.2.1 only depend downwards.

Presentation (lms/web) -> Business (catalog, member, circulation, finance, admin, rules)
-> Persistence (lms/persistence) and Integration (lms/integration); cross-cutting
(common, security, i18n) may be used by every layer."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "lms"
BUSINESS = ("catalog", "member", "circulation", "finance", "admin", "rules")


def imports(path):
    """Absolute dotted names of the modules imported by one file."""
    pkg = ["lms"] + list(path.relative_to(ROOT).parent.parts)
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = pkg[:len(pkg) - node.level + 1] if node.level else []
            names.add(".".join(base + ([node.module] if node.module else [])))
    return names


def files(*parts):
    return sorted(p for part in parts for p in (ROOT / part).rglob("*.py"))


@pytest.mark.parametrize("path", files("web"), ids=lambda p: p.name)
def test_presentation_does_not_reach_persistence_or_integration(path):
    bad = {m for m in imports(path)
           if m.startswith(("lms.persistence", "lms.integration", "sqlite3"))}
    assert not bad, f"{path.name} imports {bad}"


# mock_gateway_web.py is excluded: it plays the external gateway's own pages, not the library system.
LOWER = [p for p in files(*BUSINESS, "persistence", "integration", "common") if p.name != "mock_gateway_web.py"]


@pytest.mark.parametrize("path", LOWER, ids=lambda p: p.name)
def test_lower_layers_do_not_import_presentation(path):
    bad = {m for m in imports(path) if m.startswith(("lms.web", "flask"))}
    assert not bad, f"{path.name} imports {bad}"


@pytest.mark.parametrize("path", files("persistence"), ids=lambda p: p.name)
def test_persistence_does_not_call_services(path):
    bad = {m for m in imports(path) if m.endswith(".service") or m.startswith("lms.integration")}
    assert not bad


@pytest.mark.parametrize("path", sorted(ROOT.rglob("domain.py")), ids=lambda p: p.parent.name)
def test_domain_model_is_framework_free(path):
    bad = {m for m in imports(path) if m.startswith(("flask", "sqlite3", "lms.persistence", "lms.integration", "lms.web"))}
    assert not bad


def test_every_business_package_has_a_facade():
    for pkg in ("catalog", "member", "circulation", "finance", "admin"):
        assert (ROOT / pkg / "service.py").exists()
