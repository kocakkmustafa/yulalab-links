"""WEB-174 / LIFE-239: Universal Link + App Link hosting files contract.

Default run  : structure, header and no-redirect checks (must be green on every branch).
--check-placeholders : placeholder guard. RED while any `<<...>>` placeholder is still in the
                       three files, so a draft with missing founder values can never ship.
"""
import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
AASA = root / ".well-known/apple-app-site-association"
ASSETLINKS = root / ".well-known/assetlinks.json"
PAGE = root / "lifeos/auth/confirm/index.html"
PLACEHOLDER = re.compile(r"<<.*?>>", re.S)


def parse_headers():
    rules, current = {}, None
    for line in (root / "_headers").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        if not line.startswith(" "):
            current = line.strip()
            assert current not in rules, f"duplicate header rule: {current}"
            rules[current] = {}
        else:
            key, value = line.strip().split(":", 1)
            rules[current][key.strip()] = value.strip()
    return rules


def test_files_exist_and_aasa_has_no_extension():
    for path in (AASA, ASSETLINKS, PAGE):
        assert path.is_file() and not path.is_symlink(), f"missing or symlink: {path}"
    assert AASA.suffix == "" and AASA.name == "apple-app-site-association"


def test_aasa_content():
    data = json.loads(AASA.read_text(encoding="utf-8"))
    details = data["applinks"]["details"]
    assert len(details) == 1
    assert details[0]["appIDs"] == ["T5HZGYBWK8.com.mustafakaankocak.lifeos"]
    assert [c["/"] for c in details[0]["components"]] == ["/lifeos/auth/*"]


def test_assetlinks_content():
    data = json.loads(ASSETLINKS.read_text(encoding="utf-8"))
    assert len(data) == 1 and data[0]["relation"] == ["delegate_permission/common.handle_all_urls"]
    target = data[0]["target"]
    assert target["namespace"] == "android_app" and target["package_name"] == "com.mustafakaankocak.lifeos"
    assert len(target["sha256_cert_fingerprints"]) == 1


def test_json_files_get_application_json_and_no_wildcard_override():
    rules = parse_headers()
    for path in ("/.well-known/apple-app-site-association", "/.well-known/assetlinks.json"):
        assert rules[path]["Content-Type"] == "application/json", path
        assert rules[path]["Cache-Control"] == "public, max-age=3600", path
        assert set(rules[path]) == {"Content-Type", "Cache-Control"}, path


def test_auth_page_headers_keep_token_out_of_caches_and_referrers():
    auth = parse_headers()["/lifeos/auth/*"]
    assert auth == {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def test_no_redirect_touches_well_known_or_auth_paths():
    sources = []
    for line in (root / "_redirects").read_text(encoding="utf-8").splitlines():
        if line.strip():
            sources.append(line.split()[0])
    for source in sources:
        assert not source.startswith("/.well-known"), f"redirect touches /.well-known: {source}"
        assert not source.startswith("/lifeos/"), f"redirect touches /lifeos/ subpaths: {source}"
        assert not any(ch in source for ch in "*:"), f"wildcard/placeholder redirect: {source}"
    assert "/lifeos" in sources  # existing short link stays (exact path only)
    # No language/short-link redirect can answer for the new paths: exact sources never equal them.
    for path in ("/.well-known/apple-app-site-association", "/.well-known/assetlinks.json",
                 "/lifeos/auth/confirm", "/lifeos/auth/confirm/"):
        assert path not in sources


def test_no_netlify_toml_redirects_or_headers_blocks():
    text = (root / "netlify.toml").read_text(encoding="utf-8")
    assert "[[redirects]]" not in text and "[[headers]]" not in text


def test_existing_short_links_unchanged():
    expected = {"/yulalab", "/holding", "/braavolabs", "/bl", "/lifeos", "/lo", "/lissom", "/li",
                "/jablab", "/jb", "/gravita", "/gr", "/ostinato", "/os", "/choreia", "/ch"}
    got = {line.split()[0] for line in (root / "_redirects").read_text(encoding="utf-8").splitlines() if line.strip()}
    assert got == expected


def test_page_is_plain_and_csp_compatible():
    html = PAGE.read_text(encoding="utf-8")
    assert '<html lang="tr">' in html and 'name="robots" content="noindex"' in html
    assert len(re.findall(r"<script>", html)) == 1 and "<script src" not in html
    assert "on" + "click=" not in html and "javascript:" not in html
    assert 'href="https://play.google.com/store/apps/details?id=com.mustafakaankocak.lifeos"' in html
    assert 'href="io.supabase.lifeos://login-callback"' in html


TESTS = [value for name, value in sorted(globals().items()) if name.startswith("test_")]


def placeholder_guard():
    found = []
    for path in (AASA, ASSETLINKS, PAGE):
        for match in PLACEHOLDER.finditer(path.read_text(encoding="utf-8")):
            found.append(f"{path.relative_to(root)}: {match.group(0)[:60]}")
    if found:
        raise SystemExit("PLACEHOLDER GUARD RED (founder values still missing; do not merge or publish):\n  "
                         + "\n  ".join(found))
    print("placeholder-guard: PASS (0 placeholders)")


if __name__ == "__main__":
    if "--check-placeholders" in sys.argv:
        placeholder_guard()
    else:
        for test in TESTS:
            test()
            print(f"PASS {test.__name__}")
        print(f"well-known-contract: PASS ({len(TESTS)} checks)")
