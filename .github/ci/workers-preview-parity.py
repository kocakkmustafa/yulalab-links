"""YL-034: every address of the links site on a real local Worker, compared with the Netlify rules.

    python3 .github/ci/workers-preview-parity.py                 # local Worker, no account, no login
    python3 .github/ci/workers-preview-parity.py --self-test     # one break per kind, each must go red
    python3 .github/ci/workers-preview-parity.py --base https://<preview>.workers.dev    # a real preview, GET/HEAD only

What Netlify answers is derived from the shared files (_redirects, _headers, the package) and
.github/ci/url-matrix.json, never from the staged Workers copies, so a fault in workers_stage.py is
seen too. Netlify's documented rules used here: a rule matches with and without a trailing slash,
paths are case-sensitive, a 302 passes the query on, 404.html answers every unknown path with 404.
It is a model of those rules; nothing here reads the live site. Two things are decided for Workers alone:
WORKERS_ONLY (forms Netlify does not document) and repository files outside the package, which must be 404
here (netlify.toml publishes the repository root, so there a public file like README.md is reachable).
Kinds of difference: package, status, location, header, robots, type, content, extra-header.
wrangler: .github/cloudflare/node_modules (npm ci --ignore-scripts there) or WRANGLER_BIN; the version
must be the one pinned in .github/cloudflare/package.json. Exit 0 same, 1 different, 2 could not run.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import http.client
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_links  # noqa: E402
import workers_stage  # noqa: E402

root = workers_stage.root
LIVE_NAME, PREVIEW_NAME = "links.yulalab.com", "yulalab-links-preview.example.workers.dev"
CACHE = "public, max-age=0, must-revalidate"
LOCALES = ("tr", "en", "es-419", "pt-BR", "de", "fr", "ja", "ar", "it", "ko", "id", "pl", "hi", "zh-Hans")
TYPES = {"index.html": "text/html; charset=utf-8", "404.html": "text/html; charset=utf-8",
         "robots.txt": "text/plain; charset=utf-8", "sitemap.xml": "application/xml",
         app_links.AASA: "application/json", app_links.ASSETLINKS: "application/json", app_links.PAGE: "text/html; charset=utf-8"}
CACHES = {app_links.AASA: "public, max-age=3600", app_links.ASSETLINKS: "public, max-age=3600", app_links.PAGE: "no-store"}
# Headers of the local Worker that are compared elsewhere or say nothing. Anything else (a cookie, CORS ...) is a
# difference. Cloudflare's own edge adds EDGE; they are allowed only when a real preview is read.
NEUTRAL = {"date", "etag", "content-length", "transfer-encoding", "connection", "keep-alive", "cf-cache-status",
           "location", "content-type", "cache-control", "x-robots-tag"}
EDGE = {"vary", "server", "age", "accept-ranges", "last-modified", "content-encoding", "cf-ray", "alt-svc", "nel",
        "report-to", "server-timing"}
# Forms that Netlify does not document. Pinned as Workers answers them: path -> (status, exact Location, file).
# All stay on the same host; /404 is the 404 page asked for by its own name (it carries noindex).
WORKERS_ONLY = {
    "/404": (200, None, "404.html"),
    "/404.html": (307, "/404", None),
    "/404/": (307, "/404", None),
    "/index": (307, "/", None),
    "//lifeos": (307, "/lifeos", None),
    "//bf": (307, "/bf", None),
    "/%6cifeos": (307, "/lifeos", None),
    "//example.com/lifeos": (307, "/example.com/lifeos", None),
}
RUN = "x-parity-run"  # every local answer must carry this run's token: proof that our own Worker answered


class CannotRun(Exception):
    pass


class NoAnswer(CannotRun):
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
        if rules.get(parts.path) != row["location"]:
            raise CannotRun(f"url-matrix.json and _redirects disagree about {row['path']}")
        rows[row["path"]] = (row["status"], target, {200: files.get(parts.path), 404: "404.html"}.get(row["status"]))
    for source, to in rules.items():
        fragment = urlsplit(to).fragment
        for path, query in ((source, ""), (source + "/", ""), (source + "?lang=en", "lang=en"), (source + "/?lang=en", "lang=en"),
                            (source + "?lang=ar&utm_source=a%20b&u=//example.com", "lang=ar&utm_source=a%20b&u=//example.com")):
            rows[path] = (302, (query, fragment), None)
        rows[source.upper()] = (404, None, "404.html")
    for code in LOCALES:  # each language of the page itself: 200, HTML, and the bytes with all 14 noscript lists
        rows["/?lang=" + code] = (200, None, "index.html")
    for path, name in files.items():
        rows[path] = rows[path + "?lang=en"] = (200, None, name)
    for path in ("/burunfarki", "/burunfark", "/bf"):  # removed for good (WEB-036)
        for form in (path, path + "/", path + ".html", path + "?lang=en"):
            rows[form] = (404, None, "404.html")
    for path in ("/_headers", "/_redirects", "/README.md", "/LICENSE", "/netlify.toml", "/.github/ci/url-matrix.json",
                 "/.git/HEAD", "/lifeos/x", "/lifeos.html", "/constructor"):
        rows[path] = (404, None, "404.html")
    # YL-095: a phone asks for these addresses exactly so; a switched-off file is an unknown address.
    app = app_links.served()
    for name in (app_links.AASA, app_links.ASSETLINKS, app_links.PAGE):
        path = "/" + name.removesuffix(".html")
        for form in (path, path + "?lang=en", path + "?token_hash=made-up_1&type=signup"):
            rows[form] = (200, None, name) if name in app else (404, None, "404.html")
    for path in ("/.well-known/", "/.well-known/x", "/.well-known/apple-app-site-association.json", "/apple-app-site-association",
                 "/en/.well-known/assetlinks.json", "/tr/.well-known/apple-app-site-association"):
        rows[path] = (404, None, "404.html")
    rows["/lifeos/auth/x"] = (404, None, "404.html")
    out = [("GET", path, *want) for path, want in rows.items()]
    return out + [("HEAD", path, *rows[path]) for path in ("/", "/robots.txt", "/lifeos", "/bf", "/" + app_links.AASA, "/" + app_links.ASSETLINKS)]


def staged_types(package):
    """path -> the Content-Type the staged `_headers` sets by itself (None: no rule), read as Workers reads it:
    blocks of one address are one rule, rules apply in byte order, `!` goes first, a second value is joined."""
    rules, rule = {}, None
    for line in filter(str.strip, (package / "_headers").read_text(encoding="utf-8").splitlines()):
        if not line.startswith(" "):
            rule = rules.setdefault(line.strip(), {"unset": False, "set": []})
        elif line.strip().lower() == "! content-type":
            rule["unset"] = True
        elif line.strip().lower().startswith("content-type:"):
            rule["set"].append(line.split(":", 1)[1].strip())
    ordered = sorted(((a, r) for a, r in rules.items() if r["unset"] or r["set"]), key=lambda pair: pair[0].encode())
    for address, _rule in ordered:  # an exact address or one `*` at the end: all that this reader knows
        assert address.startswith("/") and "*" not in address[:-1] and ":" not in address, f"unknown form: {address}"

    def of(path):
        values = []
        for address, rule in ordered:
            if path == address or (address.endswith("*") and path.startswith(address[:-1])):
                values = ([] if rule["unset"] else values) + rule["set"]
        return ", ".join(values) or None
    return of


def type_rule_diffs(package):
    """Cloudflare answers without a charset, the local Worker adds one: local answers alone cannot show that a rule
    is missing (green here, 79 differences on the first real preview). So every type must come from our own rules."""
    of, diffs = staged_types(package), []
    for method, path, _status, _target, file in expectations():
        want, got = TYPES[file] if file else None, of(urlsplit(path).path)
        if got != want:
            diffs.append(("type", f"rule for {method} {path}", want, got))
    lines = (package / "_headers").read_text(encoding="utf-8").splitlines()
    count, longest = sum(bool(line) and not line.startswith(" ") for line in lines), max(map(len, lines))
    if count > 100 or longest > 2000:  # Cloudflare's limits; wrangler only warns and leaves the rest out
        diffs.append(("package", "_headers", "at most 100 rules, 2000 characters a line", f"{count} rules, {longest} characters"))
    return diffs


def package_diffs(package):
    """The staged package holds exactly the known files and rules, also those no request would find."""
    diffs = []
    want = {"404.html", "_headers", "_redirects", "index.html", "robots.txt", "sitemap.xml", *app_links.served()}
    got = {str(p.relative_to(package)) for p in package.rglob("*") if not p.is_dir()}
    if got != want:
        diffs.append(("package", "files", sorted(want), sorted(got)))
    shared = [line.split() for line in (root / "_redirects").read_text(encoding="utf-8").splitlines() if line.strip()]
    rules = sorted(shared + [[s + "/", t, c] for s, t, c in shared] + [["/index.html", "/", "200"]])
    staged = sorted(line.split() for line in (package / "_redirects").read_text(encoding="utf-8").splitlines() if line.strip())
    if staged != rules:
        diffs.append(("package", "_redirects", [r for r in rules if r not in staged], [r for r in staged if r not in rules]))
    return diffs + type_rule_diffs(package)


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
    except (OSError, http.client.HTTPException) as problem:
        raise NoAnswer(f"{method} {path}: {problem!r}") from problem
    finally:
        conn.close()


def compare(base, name=None, token=None):
    """Differences as (kind, method + path, wanted, got). `name` = the host name the Worker is asked for."""
    diffs, security = [], security_headers()
    host = name or urlsplit(base).hostname
    robots = workers_stage.NOINDEX if host.endswith(".workers.dev") else None
    rows = expectations()
    allowed = NEUTRAL | set(security) | (set() if token else EDGE)

    def common(where, headers):
        if token and headers.pop(RUN, None) != token:
            raise CannotRun(f"{where}: answered by something else than this run's Worker")
        for key, value in security.items():
            if headers.get(key) != value:
                diffs.append(("header", f"{where} {key}", value, headers.get(key)))
        if headers.get("x-robots-tag") != robots:
            diffs.append(("robots", where, robots, headers.get("x-robots-tag")))
        for key in sorted(set(headers) - allowed):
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
            if headers.get("cache-control") not in (None, CACHE):
                diffs.append(("header", f"{where} cache-control", CACHE, headers["cache-control"]))
            if "content-type" in headers:
                diffs.append(("type", where, None, headers["content-type"]))
        common(where, headers)
        if file:
            if (headers.get("content-type") or "").lower() != TYPES[file]:
                diffs.append(("type", where, TYPES[file], headers.get("content-type")))
            private = path.startswith("/lifeos/auth/") and app_links.PATH in app_links.header_rules()
            cache = app_links.PAGE_RULE["Cache-Control"] if private else CACHES.get(file, CACHE)
            if headers.get("cache-control") != cache:
                diffs.append(("header", f"{where} cache-control", cache, headers.get("cache-control")))
            if method == "GET" and body != (root / file).read_bytes():
                diffs.append(("content", where, f"bytes of {file}", f"{len(body)} other bytes"))
    for path, (status, location, file) in WORKERS_ONLY.items():
        got, headers, body = ask(base, "GET", path, name)
        if got != status:
            diffs.append(("status", f"GET {path}", status, got))
        if headers.get("location") != location:
            diffs.append(("location", f"GET {path}", location, headers.get("location")))
        common(f"GET {path}", headers)
        if file and (headers.get("content-type") or "").lower() != TYPES[file]:
            diffs.append(("type", f"GET {path}", TYPES[file], headers.get("content-type")))
        if file and body != (root / file).read_bytes():
            diffs.append(("content", f"GET {path}", f"bytes of {file}", f"{len(body)} other bytes"))
    etag = ask(base, "GET", "/", name)[1].get("etag")
    got, headers, _ = ask(base, "GET", "/", name, {"If-None-Match": etag or '"none"'})
    if got != 304:
        diffs.append(("status", "GET / (known etag)", 304, got))
    common("GET / (known etag)", headers)
    return diffs, len(rows) + len(WORKERS_ONLY) + 1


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


def on_worker(binary, change=None, worker=workers_stage.PREVIEW):
    """Stage, optionally break the package or config, start a local Worker, compare under both host names."""
    tmp = Path(tempfile.mkdtemp(prefix="links-workers-parity-"))
    proc = None
    try:
        package, cfg = tmp / "stage", workers_stage.load_config(worker)
        workers_stage.stage(package)
        if change:
            change(package, cfg)
        diffs, token = package_diffs(package), secrets.token_hex(8)
        headers_file = package / "_headers"
        headers_file.write_text(headers_file.read_text(encoding="utf-8") + f"\n/*\n  {RUN}: {token}\n", encoding="utf-8")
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
            except NoAnswer:
                time.sleep(0.3)
        checks = 0
        for name in (LIVE_NAME, PREVIEW_NAME):
            found, count = compare(base, name, token)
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
    ("a rule to another host is added", append("_redirects", "/old https://example.com/ 302\n"), "package", "_redirects"),
    ("a file is added", append("secret.txt", "x"), "package", "files"),
    ("a short link is cached for a year", append("_headers", "\n/lo\n  Cache-Control: public, max-age=31536000, immutable\n"),
     "header", "GET /lo cache-control"),
    ("visitor reports go to another host", append("_headers", "\n/robots.txt\n  Report-To: {}\n"),
     "extra-header", "GET /robots.txt report-to"),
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
    ("no rule names the type of a page", edit("_headers", f"  Content-Type: {workers_stage.HTML}\n", ""), "type", "rule for GET /"),
    ("the rule names another charset", edit("_headers", workers_stage.HTML, "text/html; charset=iso-8859-9"), "type", "GET /"),
    ("a redirect gets a type", edit("_headers", "/lo\n  ! Content-Type\n", ""), "type", "GET /lo"),
    ("a header line that Cloudflare ignores", append("_headers", f"\n/x\n  X-Long: {'x' * 2000}\n"), "package", "_headers"),
    ("one byte more", append("index.html", "\n"), "content", "GET /"),
    ("no 404 page", not_found("none"), "content", "GET /bf"),
    ("an unexpected header", edit("_headers", "/*\n", "/*\n  Access-Control-Allow-Origin: *\n"),
     "extra-header", "GET / access-control-allow-origin"),
]


def self_test(binary):
    if not __debug__:
        raise CannotRun("the self-test needs assertions (no python -O)")
    preview, production = workers_stage.PREVIEW, workers_stage.PRODUCTION
    assert set(workers_stage.WORKERS) == {preview, production} == {"yulalab-links-preview", "yulalab-links"}
    # Each Worker: every added key, the other Worker's name or address rule, and any third name is refused.
    for name, other in ((preview, production), (production, preview)):
        good = workers_stage.load_config(name)
        for extra in ({"main": "x.js"}, {"account_id": "0"}, {"routes": ["links.yulalab.com/*"]}, {"route": "links.yulalab.com/*"},
                      {"vars": {}}, {"name": other}, {"name": "yulalab-web"}, {"preview_urls": True},
                      {"workers_dev": not good["workers_dev"]}, {"compatibility_date": "2026-12-02"},
                      {"assets": {**good["assets"], "not_found_handling": "none"}}):
            try:
                workers_stage.check_config({**good, **extra}, name)
            except SystemExit:
                continue
            raise AssertionError(f"{name}: config with {extra} must be refused")
    # Production is the preview with another name and without the workers.dev address; nothing else.
    assert workers_stage.load_config(production) == {**workers_stage.load_config(preview), "name": production, "workers_dev": False}
    clean, checks = on_worker(binary)
    for script, name, other in ((["preview.sh"], preview, production), (["deploy.sh", "preview"], preview, production),
                                (["deploy.sh", "production"], production, preview)):
        command = ["sh", str(root / ".github/cloudflare" / script[0]), *script[1:], "--dry-run"]
        for wrong in (other, "yulalab-web"):
            refused = subprocess.run(command, env=dict(os.environ, WRANGLER_CI_OVERRIDE_NAME=wrong), capture_output=True, text=True)
            assert refused.returncode == 2 and refused.stderr.rstrip().endswith(f"the Worker {name}"), f"{script} must refuse the Worker {wrong}"
    for wrong in ([], ["yulalab-links"], ["production", "--force"], ["preview", "--dry-run", "x"]):
        refused = subprocess.run(["sh", str(root / ".github/cloudflare/deploy.sh"), *wrong], capture_output=True, text=True)
        assert refused.returncode == 2 and "usage" in refused.stderr, f"deploy.sh must refuse the arguments {wrong}"
    assert not clean, f"the unbroken package must be green: {clean[:3]}"
    assert {b[2] for b in BREAKS} == {"package", "status", "location", "header", "robots", "type", "content", "extra-header"}
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda b: on_worker(binary, b[1])[0], BREAKS))
    missed = []
    for (what, _change, kind, where), diffs in zip(BREAKS, results):
        hit = any(k == kind and where in (w, w.split("] ", 1)[-1]) for k, w, _, _ in diffs)
        print(f"{'red as it must' if hit else 'MISSED'}: {what} -> {kind} at {where} ({len(diffs)} differences)")
        if not hit:
            missed.append(what)
    assert not missed, f"not noticed: {missed}"
    print(f"workers-preview-parity self-test: PASS ({len(BREAKS)} breaks red, unbroken package green, {checks} answers)")


def main(argv):
    if argv[:1] == ["--base"] and len(argv) == 2:
        parts = urlsplit(argv[1])
        if parts.scheme != "https" or not (parts.hostname or "").endswith(".workers.dev") or parts.path not in ("", "/"):
            raise CannotRun("--base must be https://<preview>.workers.dev")
        source = argv[1]
        diffs, checks = compare(source)
    elif argv == ["--self-test"]:
        self_test(wrangler_bin())
        return 0
    elif not argv:
        source, binary, diffs, checks = "local Worker, preview and production", wrangler_bin(), [], 0
        for worker in workers_stage.WORKERS:  # both against the same Netlify package, byte for byte
            found, count = on_worker(binary, worker=worker)
            diffs += [(kind, f"{worker}: {where}", want, got) for kind, where, want, got in found]
            checks += count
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
