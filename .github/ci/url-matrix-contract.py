"""WEB-181: provider-independent URL matrix (address x first status x Location x Worker calls 0).

Layer 1 (always, no server, no network): checks .github/ci/url-matrix.json against the
files (_redirects, _headers, index.html). Layer 2 (only when BASE_URL is set): replays the
same matrix against a real base (e.g. a Cloudflare preview), first response only, no redirect
following. CI never sets BASE_URL; live reads are manual:  BASE_URL=https://... python3 <this file>
"""
from pathlib import Path
from urllib.parse import urlsplit
import base64
import hashlib
import http.client
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_links  # noqa: E402  (YL-095)

root = Path(__file__).resolve().parents[2]
matrix = json.loads((root / ".github/ci/url-matrix.json").read_text(encoding="utf-8"))
assert matrix["schemaVersion"] == 1
rows = matrix["rows"]
paths = [r["path"] for r in rows]
assert len(paths) == len(set(paths)), "duplicate matrix address"
for r in rows:
    assert r["workerCalls"] == 0, f"{r['path']}: static assets must not invoke a Worker"
    assert r["status"] in (200, 302, 404), r["path"]
    assert (r["status"] == 302) == bool(r["location"]), f"{r['path']}: Location only on 302"

redirects = {}
for line in (root / "_redirects").read_text(encoding="utf-8").splitlines():
    source, destination, status = line.split()
    redirects[source] = (destination, int(status))
published = {"/": "index.html", "/robots.txt": "robots.txt", "/sitemap.xml": "sitemap.xml"}


def expected_from_files(path):
    """First response the static package yields for a path (query ignored by rule matching)."""
    bare = urlsplit(path).path
    if bare in redirects:
        destination, status = redirects[bare]
        return status, destination
    if bare in published:
        assert (root / published[bare]).is_file(), bare
        return 200, None
    return 404, None  # exact-match rules only (asserted below): nothing else answers


# --- Layer 1 -------------------------------------------------------------------------------
assert all(not any(ch in s for ch in "*:") for s in redirects), "wildcard/placeholder rule would answer removed paths"
assert not any(ch in d for d, _ in redirects.values() for ch in "?"), "redirect targets must not pin a query (lang rides the provider's query pass-through)"
matrix_redirects = {urlsplit(r["path"]).path: r["location"] for r in rows if r["status"] == 302 and "?" not in r["path"]}
assert matrix_redirects == {s: d for s, (d, _) in redirects.items()}, "matrix 302 rows must equal _redirects exactly"
assert len(matrix_redirects) == 16
for r in rows:
    if r.get("layer") == 2:
        continue  # provider-only behaviour (query pass-through)
    status, location = expected_from_files(r["path"])
    assert (status, location) == (r["status"], r["location"]), f"{r['path']}: files give {status} {location}"
for removed in ("/burunfarki", "/burunfark", "/bf"):
    row = next(r for r in rows if r["path"] == removed)
    assert row["status"] == 404 and row["location"] is None
    assert removed not in redirects
    for candidate in (removed.lstrip("/"), removed.lstrip("/") + ".html", removed.lstrip("/") + "/index.html"):
        assert not (root / candidate).exists(), f"file would answer removed short link: {candidate}"
# Language carry: the hub reads ?lang= and the redirect target holds only the hash route, so
# the provider's query pass-through (layer-2 row) delivers /?lang=xx#slug.
page = (root / "index.html").read_text(encoding="utf-8")
assert "new URLSearchParams(window.location.search).get('lang')" in page
assert any(r.get("locationQueryKeeps") for r in rows), "matrix must carry a language pass-through row"
# No Worker / function / server runtime in the package.
tracked = {p.name for p in root.iterdir()}
assert not tracked & {"wrangler.toml", "wrangler.jsonc", "wrangler.json", "_worker.js", "functions"}, "a Worker entry would break 'Worker calls 0'"
# Header / CSP consistency: the real inline scripts, header CSP and meta CSP agree.
inline = re.findall(r"<script>([\s\S]*?)</script>", page)
digests = sorted("'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in inline)
assert len(digests) == 2
header_csp = next(l.split(":", 1)[1].strip() for l in (root / "_headers").read_text(encoding="utf-8").splitlines()
                  if l.strip().startswith("Content-Security-Policy:"))
meta_csp = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"', page).group(1)
for name, csp, extra in (("_headers", header_csp, app_links.script_digests()), ("meta", meta_csp, [])):
    script_src = next(d.split()[1:] for d in csp.split(";") if d.split()[:1] == ["script-src"])
    assert sorted(script_src) == sorted(digests + extra), f"{name}: script-src does not match the inline scripts"
assert "unsafe-inline" not in header_csp.split("style-src")[0], "script-src must stay hash-only"
print(f"url-matrix layer 1: PASS ({len(rows)} rows)")

# --- Layer 2 (opt-in) ---------------------------------------------------------------------
base = os.environ.get("BASE_URL", "").strip()
if not base:
    print("url-matrix layer 2: SKIPPED (BASE_URL not set)")
    raise SystemExit(0)
parts = urlsplit(base)
assert parts.scheme in ("http", "https") and parts.hostname, "BASE_URL must be http(s)://host"
failures = []
for r in rows:
    conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(parts.hostname, parts.port, timeout=15)
    conn.request("GET", r["path"], headers={"User-Agent": "yulalab-url-matrix/1"})
    resp = conn.getresponse()
    resp.read()
    location = resp.getheader("Location")
    ok = resp.status == r["status"]
    if r["status"] == 302:
        loc = urlsplit(location or "")
        want = urlsplit(r["location"])
        ok = ok and loc.fragment == want.fragment and loc.path in ("", "/") and (loc.netloc in ("", parts.netloc))
        if r.get("locationQueryKeeps"):
            ok = ok and r["locationQueryKeeps"] in loc.query
    else:
        ok = ok and not location
    if any(h.lower() in ("cf-worker", "x-worker", "x-worker-name") for h, _ in resp.getheaders()):
        ok = False  # a Worker marker header means a Worker answered
    conn.close()
    if not ok:
        failures.append(f"{r['path']}: got {resp.status} {location!r}, want {r['status']} {r['location']!r}")
assert not failures, "url-matrix layer 2 FAIL:\n" + "\n".join(failures)
print(f"url-matrix layer 2: PASS against {base} ({len(rows)} rows; Worker count itself is not observable over HTTP, only marker headers)")
