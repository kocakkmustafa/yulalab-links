"""Validate local hosting files and stage the exact static artifact: six files, plus the app link files that are switched on."""
import base64
import hashlib
import json
import re
import shutil
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_links  # noqa: E402  (YL-095)

root = Path(__file__).resolve().parents[2]
config = tomllib.loads((root / "netlify.toml").read_text())
assert config == {"build": {"publish": ".", "ignore": "sh .github/netlify/ignore-build.sh"}}, "static build must stay command/plugin-free (WEB-057: only the release-trigger ignore is allowed)"
redirects = []
for line in (root / "_redirects").read_text().splitlines():
    source, destination, status = line.split()
    assert status == "302"
    redirects.append({"source": source, "destination": destination, "permanent": False})
assert len(redirects) == 16  # WEB-036: 19 minus the three Burun Farki short links

rules = {}
current = None
for line in (root / "_headers").read_text().splitlines():
    if not line.strip():
        continue
    if not line.startswith(" "):
        current = line
        assert current not in rules, "duplicate header rule"
        rules[current] = {}
    else:
        assert current is not None
        key, value = line.strip().split(":", 1)
        assert key not in rules[current], "duplicate header"
        rules[current][key] = value.strip()
# vercel.json no longer exists to mirror: pin the global header set here instead (CSP is
# additionally pinned to the inline script hashes below and by static/locale contracts).
expected = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
}
assert set(rules["/*"]) == set(expected) | {"Content-Security-Policy"}, "global hosting header set diverged"
assert {k: v for k, v in rules["/*"].items() if k != "Content-Security-Policy"} == expected, "global hosting headers diverged"
cache = {"Cache-Control": "public, max-age=0, must-revalidate"}
assert rules["/"] == rules["/index.html"] == cache
app_rules = app_links.header_rules()  # YL-095: empty while the app links are switched off
assert set(rules) == {"/*", "/", "/index.html"} | set(app_rules)
assert {address: rules[address] for address in app_rules} == app_rules, "app link header rules diverged"


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.scripts = []
        self.inside = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            assert "src" not in dict(attrs), "unexpected external script"
            self.inside = True
            self.scripts.append("")

    def handle_data(self, data):
        if self.inside:
            self.scripts[-1] += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.inside = False


parser = Scripts()
parser.feed((root / "index.html").read_text())
# The appearance bootstrap and the hub each ship as one inline script. Every
# inline script must be hash-allowed, and script-src must allow nothing else.
assert parser.scripts, "expected inline scripts"
script_hashes = [base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in parser.scripts]
script_src = next(d.split()[1:] for d in rules["/*"]["Content-Security-Policy"].split(";")
                  if d.split() and d.split()[0] == "script-src")
assert sorted(script_src) == sorted([f"'sha256-{h}'" for h in script_hashes] + app_links.script_digests()), "script-src must list exactly the inline script hashes"
script_hash = script_hashes[0] if len(script_hashes) == 1 else script_hashes

# YL-034: 404.html answers every unknown or removed address (status 404) with the same bytes on every
# host. It must work under the shared CSP: no script, nothing loaded, only links back to the hub.
missing = (root / "404.html").read_text(encoding="utf-8")
assert '<meta name="robots" content="noindex">' in missing
assert not re.search(r"<script|<link|<img|<iframe|<form|@import|url\(|https?:|http-equiv|\son\w+=", missing, re.I), "404.html must stay self-contained"
assert set(re.findall(r'href="([^"]*)"', missing)) == {"/", "/?lang=tr"}, "404.html links only to the hub"

assert not app_links.differences(), "app link files differ from app-links.json"
files = ("index.html", "404.html", "_headers", "_redirects", "robots.txt", "sitemap.xml", *app_links.served())
destination = Path(sys.argv[1]).resolve()
assert destination != root and root not in destination.parents, "artifact must be outside publish root"
destination.mkdir(parents=True, exist_ok=False)
manifest = []
for name in files:
    source = root / name
    target = destination / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    assert source.read_bytes() == target.read_bytes()
    manifest.append({"path": name, "bytes": target.stat().st_size,
                     "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})
assert {str(p.relative_to(destination)) for p in destination.rglob("*") if not p.is_dir()} == set(files)
print(json.dumps({"status": "PASS", "redirects": len(redirects), "headerRules": len(rules),
                  "inlineScriptHash": script_hash, "files": manifest}, indent=2))
