"""Validate local hosting files and stage the exact five-file static artifact."""
import base64
import hashlib
import json
import shutil
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path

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
# WEB-174 / LIFE-239: well-known files + app-confirm path rules (details pinned by well-known-contract.py)
assert set(rules) == {"/*", "/", "/index.html", "/.well-known/apple-app-site-association",
                      "/.well-known/assetlinks.json", "/lifeos/auth/*"}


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
confirm = Scripts()
confirm.feed((root / "lifeos/auth/confirm/index.html").read_text())
assert len(confirm.scripts) == 1, "app-confirm page must ship exactly one inline script"
# The appearance bootstrap and the hub each ship as one inline script. Every
# inline script must be hash-allowed, and script-src must allow nothing else.
assert parser.scripts, "expected inline scripts"
script_hashes = [base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in parser.scripts]
script_src = next(d.split()[1:] for d in rules["/*"]["Content-Security-Policy"].split(";")
                  if d.split() and d.split()[0] == "script-src")
confirm_hash = base64.b64encode(hashlib.sha256(confirm.scripts[0].encode()).digest()).decode()
assert sorted(script_src) == sorted(f"'sha256-{h}'" for h in script_hashes + [confirm_hash]), "script-src must list exactly the inline script hashes (hub + app-confirm page)"
script_hash = script_hashes[0] if len(script_hashes) == 1 else script_hashes

files = ("index.html", "_headers", "_redirects", "robots.txt", "sitemap.xml",
         ".well-known/apple-app-site-association", ".well-known/assetlinks.json", "lifeos/auth/confirm/index.html")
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
assert {str(p.relative_to(destination)) for p in destination.rglob("*") if p.is_file()} == set(files)
print(json.dumps({"status": "PASS", "redirects": len(redirects), "headerRules": len(rules),
                  "inlineScriptHash": script_hash, "files": manifest}, indent=2))
