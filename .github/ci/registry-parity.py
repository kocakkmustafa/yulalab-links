"""YL-023: the same registry version summary on both sides (site and links).

Version summary = (sha256 of the bytes, asOf, per-product updatedAt). It is read from:
  * the vendored copy  .github/ci/portfolio-registry.json   (links side),
  * the README snapshot lines and the embedded fallback in index.html (what visitors get),
  * optionally the site file, passed as an argument or as YULALAB_WEB_REGISTRY (read only).

    python3 -I .github/ci/registry-parity.py                  # links internal parity (CI, no network)
    python3 -I .github/ci/registry-parity.py <site>/public/portfolio-registry.json   # also compare to the site
    python3 -I .github/ci/registry-parity.py --self-test      # prove the check goes red when older or different

Without the site file the cross-repo half is reported as SKIPPED, never as passed.
Standard library only; no network. Never writes to the site.
"""
from pathlib import Path
import hashlib
import json
import os
import re
import sys
import tempfile

root = Path(__file__).resolve().parents[2]


def summary(raw):
    data = json.loads(raw)
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "asOf": data["asOf"],
        "generatedAt": data.get("generatedAt"),
        "products": {p["slug"]: p["updatedAt"] for p in data["products"]},
    }


def compare(links, site):
    """Problems (empty list = same version). Order: bytes, then which side is older."""
    if links["sha256"] == site["sha256"]:
        return []
    problems = []
    if links["asOf"] < site["asOf"]:
        problems.append(f"links copy is OLDER: asOf {links['asOf']} < site {site['asOf']}")
    elif links["asOf"] > site["asOf"]:
        problems.append(f"links copy is NEWER than the site: asOf {links['asOf']} > {site['asOf']}")
    for slug in sorted(set(links["products"]) | set(site["products"])):
        a, b = links["products"].get(slug), site["products"].get(slug)
        if a != b:
            problems.append(f"{slug}: updatedAt links {a} vs site {b}")
    problems.append(f"bytes differ: links {links['sha256'][:12]} vs site {site['sha256'][:12]}")
    return problems


def internal(raw, readme, page):
    """The links side agrees with itself: README digest/date and the embedded fallback."""
    s = summary(raw)
    problems = []
    m = re.search(r"verifiedAt: (\d{4}-\d{2}-\d{2})\nsource registry SHA-256: ([0-9a-f]{64})", readme)
    if not m:
        return ["README snapshot lines missing"]
    if m.group(2) != s["sha256"]:
        problems.append("README digest differs from the vendored registry")
    if m.group(1) != s["asOf"]:
        problems.append("README snapshot date differs from asOf")
    emb = re.search(r"sha256:'([0-9a-f]{64})',\s*verifiedAt:'(\d{4}-\d{2}-\d{2})'", page)
    if not emb:
        return problems + ["embedded fallback digest missing"]
    if emb.group(1) != s["sha256"] or emb.group(2) != s["asOf"]:
        problems.append("embedded fallback is not built from the vendored registry")
    embedded = dict(re.findall(r"\{slug:'([a-z]+)',name:'[^']*',lifecycle:'[a-z]+',updatedAt:'(\d{4}-\d{2}-\d{2})'", page))
    live = {k: v for k, v in s["products"].items() if k in embedded}
    if embedded != live or len(embedded) != sum(1 for p in json.loads(raw)["products"] if p["lifecycle"] != "archived"):
        problems.append("embedded product versions differ from the vendored registry")
    return problems


def self_test():
    base = {"asOf": "2026-12-04", "generatedAt": "static", "schema": {}, "products": [{"slug": "a", "updatedAt": "2026-12-04"}]}
    enc = lambda d: json.dumps(d, sort_keys=True).encode()
    same = summary(enc(base))
    assert compare(same, summary(enc(base))) == [], "identical copies must be green"
    newer = dict(base, asOf="2026-12-10", products=[{"slug": "a", "updatedAt": "2026-12-10"}])
    older_problems = compare(same, summary(enc(newer)))
    assert any("OLDER" in p for p in older_problems), "older copy must be red"
    assert any("a: updatedAt" in p for p in older_problems)
    assert any("NEWER" in p for p in compare(summary(enc(newer)), same))
    different = dict(base, products=[{"slug": "a", "updatedAt": "2026-12-04"}, {"slug": "b", "updatedAt": "2026-12-04"}])
    assert compare(same, summary(enc(different))), "same asOf but different bytes must be red"
    assert compare(same, summary(enc(dict(base, generatedAt="other")))), "any byte difference must be red"
    raw = (root / ".github/ci/portfolio-registry.json").read_bytes()
    readme, page = (root / "README.md").read_text(encoding="utf-8"), (root / "index.html").read_text(encoding="utf-8")
    assert internal(raw, readme, page) == []
    assert internal(raw, readme.replace(summary(raw)["sha256"], "0" * 64), page), "README digest drift must be red"
    assert internal(raw, readme, page.replace(summary(raw)["sha256"], "0" * 64)), "embedded digest drift must be red"
    drift = re.sub(r"(slug:'lifeos',name:'[^']*',lifecycle:'[a-z]+',updatedAt:')[\d-]+", r"\g<1>2020-01-01", page)
    assert internal(raw, readme, drift), "embedded updatedAt drift must be red"
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "r.json").write_bytes(enc(newer))
        assert main([str(Path(tmp) / "r.json")], quiet=True) == 1, "older copy against a real file must exit 1"
    print("registry-parity self-test: PASS (identical green; older, newer, different, README and embedded drift red)")


def main(argv, quiet=False):
    raw = (root / ".github/ci/portfolio-registry.json").read_bytes()
    problems = internal(raw, (root / "README.md").read_text(encoding="utf-8"), (root / "index.html").read_text(encoding="utf-8"))
    site_path = argv[0] if argv else os.environ.get("YULALAB_WEB_REGISTRY", "")
    links = summary(raw)
    if site_path:
        problems += compare(links, summary(Path(site_path).read_bytes()))
    if not quiet:
        print(f"links registry version: asOf {links['asOf']} sha256 {links['sha256']}")
        print("site parity: " + (f"compared with {site_path}" if site_path else "SKIPPED (no site file given; not proven)"))
    for problem in problems:
        if not quiet:
            print("FAIL:", problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        raise SystemExit(0)
    raise SystemExit(main(sys.argv[1:]))
