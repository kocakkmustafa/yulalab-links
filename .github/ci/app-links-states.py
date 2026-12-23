"""YL-095: every state of the app link files, with made-up values, in throwaway copies of this repository.

    python3 .github/ci/app-links-states.py            # files, header rules and all contracts; no server
    python3 .github/ci/app-links-states.py --worker   # the switched-on states on a real local Worker

Each copy gets made-up values in app-links.json and one run of app_links.py, exactly as a release does.
Then the repository's own contracts must be green there, so switching on needs no change of a test.
wrangler as in workers-preview-parity.py. Exit 0 = every state as it must be.
"""
from pathlib import Path
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[2]
TEAM = "MADEUPTEAM"
KEY = ":".join(f"{n:02X}" for n in range(32))
STATES = {"off": (None, None), "apple only": (TEAM, None), "android only": (None, KEY), "both": (TEAM, KEY)}
AASA, ASSETLINKS = ".well-known/apple-app-site-association", ".well-known/assetlinks.json"
PAGE = "lifeos/auth/confirm.html"
REFUSED = [("team", value) for value in ("", "<TEAM>", "madeupteam", "MADEUPTEA", TEAM + "1", 0, 1234567890)] + [
    ("key", value) for value in ("", "<PLAY_APP_SIGNING_SHA256>", KEY.lower(), KEY[:-3], KEY + ":00", KEY.replace(":", ""), [KEY])]


def run(copy, *command, ok=True):
    done = subprocess.run(command, cwd=copy, capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    assert (done.returncode == 0) == ok, f"{' '.join(command)} -> {done.returncode}\n{done.stdout[-1500:]}{done.stderr[-1500:]}"
    return done.stdout + done.stderr


def fill(copy, team, key):
    path = copy / ".github/ci/app-links.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["apple"]["teamId"], cfg["android"]["playAppSigningSha256"] = team, key
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def make_copy(target):
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root,
                           capture_output=True, text=True, check=True).stdout.split("\0")
    for name in filter(None, names):
        if (root / name).is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, target / name)
    run(target, "git", "init", "-q")
    run(target, "git", "add", "-A")
    return target


def snapshot(copy):
    return {str(p.relative_to(copy)): p.read_bytes() for p in copy.rglob("*") if p.is_file() and ".git/" not in str(p)}


def check_files(copy, team, key):
    """What a phone must find, written out here by hand and not taken from app_links.py."""
    headers = (copy / "_headers").read_text(encoding="utf-8")
    assert (copy / AASA).is_file() == bool(team) and (copy / ASSETLINKS).is_file() == bool(key)
    assert (copy / PAGE).is_file() == bool(team or key)
    rule = "/%s\n  Content-Type: application/json\n  Cache-Control: public, max-age=3600\n"
    for name, value in ((AASA, team), (ASSETLINKS, key)):
        assert (rule % name in headers) == bool(value) and (name in headers) == bool(value), name
    assert ("/lifeos/auth/*\n  Cache-Control: no-store\n" in headers) == bool(team or key)
    if team:
        assert json.loads((copy / AASA).read_text()) == {"applinks": {"details": [
            {"appIDs": ["MADEUPTEAM.com.mustafakaankocak.lifeos"], "components": [{"/": "/lifeos/auth/*"}]}]}}
    if key:
        assert json.loads((copy / ASSETLINKS).read_text()) == [{
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {"namespace": "android_app", "package_name": "com.mustafakaankocak.lifeos",
                       "sha256_cert_fingerprints": [KEY]}}]
    for line in (copy / "_redirects").read_text(encoding="utf-8").splitlines():
        source = line.split()[0]
        assert not source.startswith(("/.well-known", "/lifeos/")) and "*" not in source and ":" not in source, line


def contracts(copy, out):
    python, ci = sys.executable, ".github/ci/"
    for command in ((python, ci + "app_links.py", "--check"), (python, "-I", ci + "build-embedded.py", "--check"),
                    (python, ci + "verify-published-source.py"), (python, ci + "static-contract.py"),
                    (python, ci + "url-matrix-contract.py"), (python, ci + "locale-html-contract.py"),
                    (python, ci + "netlify-contract.py", str(out)),
                    ("node", "--test", ci + "locale-contract.test.cjs", ci + "links-contract.test.cjs", ci + "app-links-page.test.cjs")):
        run(copy, *command)


def static():
    for state, (team, key) in STATES.items():
        with tempfile.TemporaryDirectory() as tmp:
            copy = make_copy(Path(tmp) / "repo")
            fill(copy, None, None)
            run(copy, sys.executable, ".github/ci/app_links.py")
            before = snapshot(copy)
            fill(copy, team, key)
            if team or key:
                run(copy, sys.executable, ".github/ci/app_links.py", "--check", ok=False)
            run(copy, sys.executable, ".github/ci/app_links.py")
            check_files(copy, team, key)
            contracts(copy, Path(tmp) / "package")
            for name, value in ((AASA, team), (ASSETLINKS, key)):
                assert (Path(tmp) / "package" / name).is_file() == bool(value), name
            fill(copy, None, None)  # the way back: switched off again, not one byte is left
            run(copy, sys.executable, ".github/ci/app_links.py")
            assert snapshot(copy) == before, "switching off must restore every byte"
            print(f"as it must be: {state}")
    with tempfile.TemporaryDirectory() as tmp:
        copy = make_copy(Path(tmp) / "repo")
        for kind, value in REFUSED:
            fill(copy, value if kind == "team" else TEAM, value if kind == "key" else KEY)
            before = snapshot(copy)
            assert "app-links.json: " in run(copy, sys.executable, ".github/ci/app_links.py", ok=False), value
            assert snapshot(copy) == before, f"a refused value must write nothing: {value!r}"
        # A change of `_headers` that nobody reviewed stays red: this script never puts it into the receipt.
        fill(copy, TEAM, KEY)
        headers = copy / "_headers"
        for old, new in (("connect-src https://yulalab.com", "connect-src *"), ("  X-Frame-Options: DENY\n", "")):
            good = headers.read_text(encoding="utf-8")
            assert old in good
            headers.write_text(good.replace(old, new), encoding="utf-8")
            before = snapshot(copy)
            run(copy, sys.executable, ".github/ci/app_links.py", ok=False)
            assert snapshot(copy) == before, "an unreviewed _headers must stay as it is, and so must the receipt"
            headers.write_text(good, encoding="utf-8")
        print("as it must be: an unreviewed change of _headers is refused")
        print(f"as it must be: {len(REFUSED)} values of the wrong form refused, nothing written")


def worker():
    for state, (team, key) in list(STATES.items())[1:]:
        with tempfile.TemporaryDirectory() as tmp:
            copy = make_copy(Path(tmp) / "repo")
            fill(copy, team, key)
            run(copy, sys.executable, ".github/ci/app_links.py")
            for name in ("app_links", "workers_stage"):
                sys.modules.pop(name, None)
            spec = importlib.util.spec_from_file_location("parity", copy / ".github/ci/workers-preview-parity.py")
            parity = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(parity)
            assert parity.root == copy.resolve()
            os.environ.setdefault("WRANGLER_BIN", str(root / ".github/cloudflare/node_modules/.bin/wrangler"))
            os.environ.setdefault("NODE_PATH", str(root / ".github/cloudflare/node_modules"))
            binary = parity.wrangler_bin()
            diffs, checks = parity.on_worker(binary)
            assert not diffs, f"{state}: {diffs[:5]}"
            print(f"as it must be: {state} ({checks} answers of a local Worker)")
            if state != "both":
                continue
            plain = "/%s\n  Content-Type: application/json\n"
            for what, change, kind, where in (
                    ("no JSON type", parity.edit("_headers", plain % AASA, f"/{AASA}\n"), "type", f"GET /{AASA}"),
                    ("a text type", parity.edit("_headers", plain % ASSETLINKS, f"/{ASSETLINKS}\n  Content-Type: text/plain\n"),
                     "type", f"GET /{ASSETLINKS}"),
                    ("a redirect", parity.append("_redirects", f"/{AASA} /en/{AASA} 302\n"), "status", f"GET /{AASA}"),
                    ("the page is cached", parity.edit("_headers", "no-store", "public, max-age=3600"),
                     "header", "GET /lifeos/auth/confirm cache-control")):
                found = parity.on_worker(binary, change)[0]
                assert any(k == kind and w.split("] ", 1)[-1] == where for k, w, _, _ in found), f"not noticed: {what}: {found[:5]}"
                print(f"red as it must: {what}")
        sys.path.remove(str(copy.resolve() / ".github/ci"))


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--worker"]) or not __debug__:
        raise SystemExit(__doc__)
    worker() if sys.argv[1:] else static()
    print("app-links-states: PASS")
