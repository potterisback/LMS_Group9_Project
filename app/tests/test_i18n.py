"""NFR-17: every message key used in the code and the templates exists in English and Vietnamese,
with the same {placeholders} in both languages."""
import re
import string
from pathlib import Path

from lms.i18n.messages import MESSAGES

ROOT = Path(__file__).resolve().parents[1] / "lms"
PATTERNS = [
    re.compile(r"""\bt\(\s*['"]([a-z_]+\.[a-z0-9_.]+)['"]"""),
    re.compile(r"""(?:BusinessError|NotFound|AccessDenied|translate|ok)\(\s*['"]([a-z_]+\.[a-z0-9_.]+)['"]"""),
    re.compile(r"""reason\s*=\s*['"]((?:kiosk|elig)\.[a-z_]+)['"]"""),
]


def used_keys():
    keys = set()
    for path in list(ROOT.rglob("*.py")) + list(ROOT.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        for p in PATTERNS:
            keys.update(p.findall(text))
    dynamic = {k for k in keys if k.endswith("_")}                 # t('search.by_' ~ c)
    keys -= dynamic
    keys |= {"search.by_" + c for c in ("title", "author", "subject", "isbn")}
    keys |= {"search.sort_" + c for c in ("name", "author", "year")}
    return keys


def fields(text):
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


def test_all_used_keys_exist():
    missing = sorted(k for k in used_keys() if k not in MESSAGES)
    assert not missing, missing
    assert len(used_keys()) > 150


def test_both_languages_present_and_placeholders_match():
    for key, (en, vi) in MESSAGES.items():
        assert en.strip() and vi.strip(), key
        assert fields(en) == fields(vi), key


def test_vietnamese_page_has_no_english_fallback(client):
    client.get("/lang/vi")
    html = client.get("/search").get_data(as_text=True)
    assert "Tìm" in html and 'lang="vi"' in html
