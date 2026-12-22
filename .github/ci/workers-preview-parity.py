"""YL-034: every address of the links site on a real local Worker, compared with the Netlify rules.

    python3 .github/ci/workers-preview-parity.py                 # local Worker, no account, no login
    python3 .github/ci/workers-preview-parity.py --self-test     # one break per kind, each must go red
    python3 .github/ci/workers-preview-parity.py --base https://<preview>.workers.dev    # a real preview, GET/HEAD only

What Netlify answers is derived from the shared files (_redirects, _headers, the package) and
.github/ci/url-matrix.json, never from the staged Workers copies, so a fault in workers_stage.py is
seen too. Netlify's documented rules used here: a rule matches with and without a trailing slash,
paths are case-sensitive, a 302 passes the query on, 404.html answers every unknown path with 404.
It is a model of those rules; nothing here reads the live site.
Kinds of difference: status, location, header, robots, type, content, extra-header.
wrangler: .github/cloudflare/node_modules (npm ci --ignore-scripts there) or WRANGLER_BIN; the version
must be the one pinned in .github/cloudflare/package.json. Exit 0 same, 1 different, 2 could not run.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import workers_stage  # noqa: E402

root = workers_stage.root
LIVE_NAME, PREVIEW_NAME = "links.yulalab.com", "yulalab-links-preview.example.workers.dev"
CACHE = "public, max-age=0, must-revalidate"
TYPES = {"index.html": "text/html; charset=utf-8", "404.html": "text/html; charset=utf-8",
         "robots.txt": "text/plain; charset=utf-8", "sitemap.xml": "application/xml"}
# Transport and cache headers a host may add. Anything else (a cookie, CORS ...) is a difference.
NEUTRAL = {"date", "etag", "content-length", "transfer-encoding", "connection", "keep-alive", "vary", "server", "age",
           "accept-ranges", "last-modified", "content-encoding", "cf-cache-status", "cf-ray", "alt-svc", "nel", "report-to",
           "server-timing", "location", "content-type", "cache-control", "x-robots-tag"}


class CannotRun(Exception):
    pass


def security_headers():
    out, inside = {}, False
    for line in (root / "_headers").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith(" "):
            inside = line == "/*"
        elif line.strip() and inside:
            name, value = line.strip().split(":", 1)
            out[name.lower()] = value.strip()
    assert len(out) == 6, "the six global security headers are the contract"
    return out


def expectations():
    """[(method, path, status, target as (query, fragment) or None, file whose bytes answer or None)]"""
    lines = (root / "_redirects").read_text(encoding="utf-8").splitlines()
    rules = {source: to for source, to, _status in (line.split() for line in lines if line.strip())}
    files = {"/": "index.html", "/index.html": "index.html", "/robots.txt": "robots.txt", "/sitemap.xml": "sitemap.xml"}
    rows = {}
    for row in json.loads((root / ".github/ci/url-matrix.json").read_text(encoding="utf-8"))["rows"]:
        parts = urlsplit(row["path"])
        target = (parts.query, urlsplit(row["location"]).fragment) if row["status"] == 302 else None
        rows[row["path"]] = (row["status"], target, {200: files.get(parts.path), 404: "404.html"}.get(row["status"]))
    for source, to in rules.items():
        fragment = urlsplit(to).fragment
        for path, query in ((source, ""), (source + "/", ""), (source + "?lang=en", "lang=en"), (source + "/?lang=en", "lang=en")):
            rows[path] = (302, (query, fragment), None)
        rows[source.upper()] = (404, None, "404.html")
    for path, name in files.items():
        rows[path] = rows[path + "?lang=en"] = (200, None, name)
    for path in ("/burunfarki", "/burunfark", "/bf"):  # removed for good (WEB-036)
        for form in (path, path + "/", path + ".html", path + "?lang=en"):
            rows[form] = (404, None, "404.html")
    for path in ("/_headers", "/_redirects", "/README.md", "/LICENSE", "/netlify.toml", "/.github/ci/url-matrix.json",
                 "/.git/HEAD", "/lifeos/x", "/lifeos.html", "/constructor"):
        rows[path] = (404, None, "404.html")
    out = [("GET", path, *want) for path, want in rows.items()]
    return out + [("HEAD", path, *rows[path]) for path in ("/", "/robots.txt", "/lifeos", "/bf")]


def ask(base, method, path, name=None, extra=None):
    parts = urlsplit(base)
    cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = cls(parts.hostname, parts.port, timeout=30)
    try:
        conn.request(method, path, headers={"User-Agent": "yulalab-parity/2", **({"Host": name} if name else {}), **(extra or {})})
        r = conn.getresponse()
        body, headers = r.read(), {}
        for key, value in r.getheaders():
            key = key.lower()
            headers[key] = f"{headers[key]} | {value}" if key in headers else value
        return r.status, headers, body
    finally:
        conn.close()


def compare(base, name=None):
    """Differences as (kind, method + path, wanted, got). `name` = the host name the Worker is asked for."""
    diffs, security = [], security_headers()
    host = name or urlsplit(base).hostname
    robots = workers_stage.NOINDEX if host.endswith(".workers.dev") else None
    rows = expectations()

    def common(where, headers):
        for key, value in security.items():
            if headers.get(key) != value:
                diffs.append(("header", f"{where} {key}", value, headers.get(key)))
        if headers.get("x-robots-tag") != robots:
            diffs.append(("robots", where, robots, headers.get("x-robots-tag")))
        for key in sorted(set(headers) - NEUTRAL - set(security)):
            diffs.append(("extra-header", f"{where} {key}", None, headers[key]))

    for method, path, status, target, file in rows:
        where = f"{method} {path}"
        got, headers, body = ask(base, method, path, name)
        if got != status:
            diffs.append(("status", where, status, got))
        location = headers.get("location")
        if target is None:
            if location is not None:
                diffs.append(("location", where, None, location))
        else:
            own = f"https://{host}"
            to = urlsplit(urljoin(own + path, location or "missing:"))
            if (f"{to.scheme}://{to.netloc}", to.path, to.query, to.fragment) != (own, "/", *target):
                diffs.append(("location", where, f"/?{target[0]}#{target[1]}", location))
        common(where, headers)
        if file:
            if (headers.get("content-type") or "").lower() != TYPES[file]:
                diffs.append(("type", where, TYPES[file], headers.get("content-type")))
            if headers.get("cache-control") != CACHE:
                diffs.append(("header", f"{where} cache-control", CACHE, headers.get("cache-control")))
            if method == "GET" and body != (root / file).read_bytes():
                diffs.append(("content", where, f"bytes of {file}", f"{len(body)} other bytes"))
    etag = ask(base, "GET", "/", name)[1].get("etag")
    got, headers, _ = ask(base, "GET", "/", name, {"If-None-Match": etag or '"none"'})
    if got != 304:
        diffs.append(("status", "GET / (known etag)", 304, got))
    common("GET / (known etag)", headers)
    return diffs, len(rows) + 1


def clean_env(tmp):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLOUDFLARE_", "CF_", "WRANGLER_"))}
    return dict(env, CI="1", NO_COLOR="1", WRANGLER_SEND_METRICS="false", CLOUDFLARE_CF_FETCH_ENABLED="false",
                XDG_CONFIG_HOME=str(tmp / "xdg"), WRANGLER_LOG_PATH=str(tmp / "logs"))


def wrangler_bin():
    found = Path(os.environ.get("WRANGLER_BIN") or root / ".github/cloudflare/node_modules/.bin/wrangler").absolute()
    if not found.exists():
        raise CannotRun("wrangler is missing: run `npm ci --ignore-scripts` in .github/cloudflare, or set WRANGLER_BIN")
    pinned = json.loads((root / ".github/cloudflare/package.json").read_text())["devDependencies"]["wrangler"]
    with tempfile.TemporaryDirectory() as tmp:
        got = subprocess.run([str(found), "--version"], capture_output=True, text=True, env=clean_env(Path(tmp)), check=True).stdout
    if pinned not in got.split():
        raise CannotRun(f"wrangler {pinned} is pinned, found: {got.strip()}")
    return str(found)


def free_ports():
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        return a.getsockname()[1], b.getsockname()[1]


def on_worker(binary, change=None):
    """Stage, optionally break the package or config, start a local Worker, compare under both host names."""
    tmp = Path(tempfile.mkdtemp(prefix="links-workers-parity-"))
    proc = None
    try:
        package, cfg = tmp / "stage", workers_stage.load_config()
        workers_stage.stage(package)
        if change:
            change(package, cfg)
        config = tmp / "wrangler.json"
        config.write_text(json.dumps(cfg))
        port, inspector = free_ports()
        log = tmp / "wrangler.log"
        with log.open("w") as out:
            proc = subprocess.Popen([binary, "dev", "--config", str(config), "--assets", str(package), "--ip", "127.0.0.1",
                                     "--port", str(port), "--inspector-port", str(inspector), "--persist-to", str(tmp / "state")],
                                    cwd=tmp, env=clean_env(tmp), stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        base, deadline = f"http://127.0.0.1:{port}", time.time() + 120
        while True:
            if proc.poll() is not None or time.time() > deadline:
                raise CannotRun("the local Worker did not start:\n" + log.read_text()[-1500:])
            try:
                ask(base, "GET", "/")
                break
            except OSError:
                time.sleep(0.3)
        diffs, checks = [], 0
        for name in (LIVE_NAME, PREVIEW_NAME):
            found, count = compare(base, name)
            diffs += [(kind, f"[{name}] {where}", want, got) for kind, where, want, got in found]
            checks += count
        return diffs, checks
    finally:
        if proc:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(proc.pid, sig)
                    proc.wait(timeout=15)
                    break
                except ProcessLookupError:
                    break
                except subprocess.TimeoutExpired:
                    pass
        shutil.rmtree(tmp, ignore_errors=True)


def edit(name, old, new):
    def change(package, _cfg):
        text = (package / name).read_text(encoding="utf-8")
        assert old in text, f"break does not apply: {old!r} not in {name}"
        (package / name).write_text(text.replace(old, new, 1), encoding="utf-8")
    return change


def append(name, text):
    def change(package, _cfg):
        with (package / name).open("a", encoding="utf-8") as f:
            f.write(text)
    return change


def not_found(value):
    return lambda _package, cfg: cfg["assets"].update(not_found_handling=value)


# (what is broken, how, the kind and the address that must go red)
BREAKS = [
    ("a short link is missing", edit("_redirects", "/lo /#lifeos 302\n", ""), "status", "GET /lo"),
    ("the trailing-slash form is missing", edit("_redirects", "/lo/ /#lifeos 302\n", ""), "status", "GET /lo/"),
    ("301 instead of 302", edit("_redirects", "/lo /#lifeos 302", "/lo /#lifeos 301"), "status", "GET /lo"),
    ("a removed link answers again", append("_redirects", "/bf / 302\n"), "status", "GET /bf"),
    ("unknown addresses get a page with 200", not_found("single-page-application"), "status", "GET /bf"),
    ("a file outside the package is served", append("README.md", "x"), "status", "GET /README.md"),
    ("/index.html moves away", edit("_redirects", "/index.html / 200\n", ""), "status", "GET /index.html"),
    ("wrong target", edit("_redirects", "/lifeos /#lifeos", "/lifeos /#gravita"), "location", "GET /lifeos"),
    ("target on another host", edit("_redirects", "/lifeos /#lifeos", "/lifeos https://example.com/#lifeos"),
     "location", "GET /lifeos"),
    ("a security header is missing", edit("_headers", "  X-Frame-Options: DENY\n", ""), "header", "GET / x-frame-options"),
    ("the CSP is looser", edit("_headers", "frame-src 'none'", "frame-src *"), "header", "GET /bf content-security-policy"),
    ("another cache rule", append("_headers", "\n/robots.txt\n  ! Cache-Control\n  Cache-Control: public, max-age=3600\n"),
     "header", "GET /robots.txt cache-control"),
    ("the preview can be indexed", edit("_headers", "X-Robots-Tag: noindex, nofollow", "X-Robots-Tag: all"),
     "robots", f"[{PREVIEW_NAME}] GET /"),
    ("the live name cannot be indexed", edit("_headers", "https://:worker.:account.workers.dev/*", "https://:any.yulalab.com/*"),
     "robots", f"[{LIVE_NAME}] GET /"),
    ("another content type", append("_headers", "\n/robots.txt\n  ! Content-Type\n  Content-Type: text/html\n"),
     "type", "GET /robots.txt"),
    ("one byte more", append("index.html", "\n"), "content", "GET /"),
    ("no 404 page", not_found("none"), "content", "GET /bf"),
    ("an unexpected header", edit("_headers", "/*\n", "/*\n  Access-Control-Allow-Origin: *\n"),
     "extra-header", "GET / access-control-allow-origin"),
]


def self_test(binary):
    good = workers_stage.load_config()
    for extra in ({"main": "x.js"}, {"account_id": "0"}, {"routes": ["links.yulalab.com/*"]}, {"vars": {}},
                  {"name": "yulalab-links"}, {"preview_urls": True}):
        try:
            workers_stage.check_config({**good, **extra})
        except SystemExit:
            continue
        raise AssertionError(f"config with {extra} must be refused")
    clean, checks = on_worker(binary)
    assert not clean, f"the unbroken package must be green: {clean[:3]}"
    assert {b[2] for b in BREAKS} == {"status", "location", "header", "robots", "type", "content", "extra-header"}
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda b: on_worker(binary, b[1])[0], BREAKS))
    missed = []
    for (what, _change, kind, where), diffs in zip(BREAKS, results):
        hit = any(k == kind and where in (w, w.split("] ", 1)[1]) for k, w, _, _ in diffs)
        print(f"{'red as it must' if hit else 'MISSED'}: {what} -> {kind} at {where} ({len(diffs)} differences)")
        if not hit:
            missed.append(what)
    assert not missed, f"not noticed: {missed}"
    print(f"workers-preview-parity self-test: PASS ({len(BREAKS)} breaks red, unbroken package green, {checks} answers)")


def main(argv):
    if argv[:1] == ["--base"] and len(argv) == 2:
        parts = urlsplit(argv[1])
        if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/"):
            raise CannotRun("--base must be https://host")
        source = argv[1]
        diffs, checks = compare(source)
    elif argv == ["--self-test"]:
        self_test(wrangler_bin())
        return 0
    elif not argv:
        source = "local Worker"
        diffs, checks = on_worker(wrangler_bin())
    else:
        raise CannotRun(__doc__)
    for kind, where, want, got in diffs:
        print(f"DIFFERENT {kind}: {where}: want {want!r}, got {got!r}")
    print(f"workers-preview-parity: {'FAIL' if diffs else 'PASS'} ({source}; {checks} answers, {len(diffs)} differences)")
    return 1 if diffs else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except CannotRun as problem:
        print(f"CANNOT RUN: {problem}", file=sys.stderr)
        sys.exit(2)
