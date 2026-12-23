"""YL-095: the two files that let a phone open an app from a links.yulalab.com address.

    python3 .github/ci/app_links.py            # write the state that app-links.json describes
    python3 .github/ci/app_links.py --check    # CI: fail if any file differs from that state

.github/ci/app-links.json is the one place for the values. A value that is null switches its file off:
the file does not exist, no header rule names it, the address answers 404 like any unknown address.
There is no half file: a value of the wrong form stops this script before anything is written.
  apple.teamId                  -> /.well-known/apple-app-site-association
  android.playAppSigningSha256  -> /.well-known/assetlinks.json   (Play Console, app signing key
                                   certificate; NOT the upload key and NOT a debug key)
With at least one file on, the page behind the link is served too (/lifeos/auth/confirm, for a phone
without the app); its source is .github/app-links/confirm.html. Both hosts read the same `_headers`.
Standard library only; no network.
"""
from pathlib import Path
import base64
import hashlib
import json
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
SOURCE = root / ".github/ci/app-links.json"
TEMPLATE = root / ".github/app-links/confirm.html"
RECEIPT = root / ".github/ci/reviewed-source-changes.json"
AASA, ASSETLINKS = ".well-known/apple-app-site-association", ".well-known/assetlinks.json"
PAGE = "lifeos/auth/confirm.html"  # answers at /lifeos/auth/confirm, without a redirect to a trailing slash
PATH = "/lifeos/auth/*"
JSON_RULE = {"Content-Type": "application/json", "Cache-Control": "public, max-age=3600"}
PAGE_RULE = {"Cache-Control": "no-store"}  # the address carries a one-time code


def refuse(message):
    raise SystemExit("app-links.json: " + message)


def load():
    cfg = json.loads(SOURCE.read_text(encoding="utf-8"))
    apple, android = cfg.get("apple"), cfg.get("android")
    if (set(cfg) != {"schemaVersion", "path", "apple", "android"} or cfg["schemaVersion"] != 1 or cfg["path"] != PATH
            or set(apple) != {"bundleId", "teamId"} or set(android) != {"package", "playAppSigningSha256"}):
        refuse("unknown shape")
    for name in (apple["bundleId"], android["package"]):
        if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", str(name)):
            refuse("not an app id")
    team, key = apple["teamId"], android["playAppSigningSha256"]
    if team is not None and not (isinstance(team, str) and re.fullmatch(r"[A-Z0-9]{10}", team)):
        refuse("teamId must be null or the 10 characters of the Apple team")
    if key is not None and not (isinstance(key, str) and re.fullmatch(r"[0-9A-F]{2}(:[0-9A-F]{2}){31}", key)):
        refuse("playAppSigningSha256 must be null or 32 upper-case hex pairs, AA:BB:...")
    return cfg


def served():
    """{file: bytes} of the present state; empty while every value is missing."""
    cfg, out = load(), {}
    apple, android = cfg["apple"], cfg["android"]
    if apple["teamId"]:
        out[AASA] = {"applinks": {"details": [{"appIDs": [f"{apple['teamId']}.{apple['bundleId']}"],
                                               "components": [{"/": cfg["path"]}]}]}}
    if android["playAppSigningSha256"]:
        out[ASSETLINKS] = [{"relation": ["delegate_permission/common.handle_all_urls"],
                            "target": {"namespace": "android_app", "package_name": android["package"],
                                       "sha256_cert_fingerprints": [android["playAppSigningSha256"]]}}]
    out = {name: (json.dumps(data, indent=2) + "\n").encode() for name, data in out.items()}
    if out:
        out[PAGE] = TEMPLATE.read_bytes()
    return out


def header_rules():
    """{address: {header: value}} that `_headers` carries besides the rules of the hub."""
    files = served()
    rules = {"/" + name: JSON_RULE for name in (AASA, ASSETLINKS) if name in files}
    return {**rules, PATH: PAGE_RULE} if files else {}


def script_digests():
    """CSP sources of the page's inline script; empty while the page is not served."""
    if PAGE not in served():
        return []
    scripts = re.findall(r"<script>([\s\S]*?)</script>", TEMPLATE.read_text(encoding="utf-8"))
    assert len(scripts) == 1, "the page has exactly one inline script"
    return ["'sha256-%s'" % base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()]


def with_rules(headers):
    """`_headers` without any earlier rule of this script, then the rules of the present state."""
    kept, skip = [], False
    for line in headers.splitlines():
        if line and not line.startswith(" "):
            skip = line.startswith("/.well-known/") or line == PATH
        if not skip:
            kept.append(line)
    for address, values in header_rules().items():
        kept += [address, *(f"  {key}: {value}" for key, value in values.items())]
    return "\n".join(kept).rstrip("\n") + "\n"


def differences():
    want, headers = served(), (root / "_headers").read_text(encoding="utf-8")
    out = [name for name in (AASA, ASSETLINKS, PAGE)
           if ((root / name).read_bytes() if (root / name).is_file() else None) != want.get(name)]
    known = {root / name for name in (AASA, ASSETLINKS, PAGE)}
    out += [str(p.relative_to(root)) for top in (".well-known", "lifeos") for p in sorted((root / top).rglob("*"))
            if not p.is_dir() and p not in known]
    return out + (["_headers"] if with_rules(headers) != headers else [])


def write():
    want, path = served(), root / "_headers"
    receipt = RECEIPT.read_text(encoding="utf-8")
    old = next(c["candidateSha256"] for c in json.loads(receipt)["changes"] if c["path"] == "_headers")
    if hashlib.sha256(path.read_bytes()).hexdigest() != old:
        raise SystemExit("_headers differs from its reviewed receipt; review that change or take it back with git first")
    for name in (AASA, ASSETLINKS, PAGE):
        target = root / name
        if name in want:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(want[name])
        else:
            target.unlink(missing_ok=True)
    path.write_text(with_rules(path.read_text(encoding="utf-8")), encoding="utf-8")
    # The digests in `_headers` belong to build-embedded.py; the receipt then names the new bytes.
    subprocess.run([sys.executable, "-I", str(root / ".github/ci/build-embedded.py")], check=True, stdout=subprocess.DEVNULL)
    RECEIPT.write_text(receipt.replace(old, hashlib.sha256(path.read_bytes()).hexdigest()), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--check"]):
        raise SystemExit(__doc__)
    if not sys.argv[1:]:
        write()
    stale = differences()
    if stale:
        raise SystemExit("app links differ from app-links.json (run python3 .github/ci/app_links.py): " + ", ".join(stale))
    print("app-links: PASS (served: " + (", ".join(served()) or "nothing, all switched off") + ")")
