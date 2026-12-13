"""WEB-190: Netlify <-> Cloudflare Workers statik varlik YEREL onizleme esdegerlik olcumu.

Kullanim (depo kokunden; hesap, giris, yayin YOK):
    python3 .github/ci/workers-preview-parity.py [--live] [--port N]

Ne yapar:
  1. `netlify-contract.py <gecici dizin>` ile yayin paketini sahneler (paket icerigi onun tek kaynagi).
  2. Sabit surumlu wrangler'i depo DISI gecici dizinde `npm exec --yes --package=wrangler@<surum>
     -- wrangler dev` ile 127.0.0.1:33xx'te baslatir (yalniz yerel; `--remote`, deploy, versions, pages YOK).
     Durum `--persist-to` ile gecici dizine gider; depoya dosya yazilmaz.
  3. `_headers` kurallarini (/, /index.html, /robots.txt, /sitemap.xml, bir 302, bir 404), yanit kodlarini
     (url-matrix-contract.py varsa onu BASE_URL ile kosar; yoksa `_redirects`ten turetilen 16 kisayol 302 +
     Location, /burunfarki /burunfark /bf ve uydurma yol 404) ve paket disi dosyalarin 404'unu olcer.
  4. Netlify'dan ayrilan davranislar `fark` olarak listelenir. Kabul edilenler asagidaki IZIN listesinde
     gerekceyle durur; listede olmayan fark KIRMIZI (cikis 1).
  5. `--live`: ayni yollari https://links.yulalab.com'dan yalniz GET ile okur, baslik farkini BILGI olarak
     yazar (kirmizi degil; canli eski surumde olabilir).
Cikti: tek JSON ozeti (stdout). wrangler `login`/hesap isterse cikis 2 ve `ENGEL` yazar.
"""
import base64
import hashlib
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path

WRANGLER_VERSION = "4.173.1"  # sabit; lisans: wrangler MIT OR Apache-2.0, workerd Apache-2.0
HOST = "127.0.0.1"
LIVE_HOST = "links.yulalab.com"
root = Path(__file__).resolve().parents[2]
CONFIG = root / ".github" / "cloudflare" / "wrangler.jsonc"
FORBIDDEN_KEYS = ("main", "run_worker_first", "account_id", "routes", "route", "vars", "kv_namespaces",
                  "d1_databases", "r2_buckets", "services", "durable_objects", "queues", "ai", "binding",
                  "triggers", "workers_dev")

# Kabul edilen Netlify <-> Workers farklari: (yol, tur) -> gerekce. Burada olmayan fark kirmizidir.
IZIN = {
    ("/index.html", "durum"): "Workers html_handling auto-trailing-slash /index.html'i 307 ile / adresine yonlendirir (Netlify 200); "
                              "html_handling none secilirse / 404 olur (olculdu), bu yuzden fark kabul. Location / olmak zorunda.",
}


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def parse_headers():
    rules, current = {}, None
    for line in (root / "_headers").read_text().splitlines():
        if not line.strip():
            continue
        if not line.startswith(" "):
            current = line
            rules[current] = {}
        else:
            key, value = line.strip().split(":", 1)
            rules[current][key.strip()] = value.strip()
    return rules


def inline_script_hashes():
    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.s, self.inside = [], False

        def handle_starttag(self, tag, attrs):
            if tag == "script":
                self.inside = True
                self.s.append("")

        def handle_data(self, data):
            if self.inside:
                self.s[-1] += data

        def handle_endtag(self, tag):
            if tag == "script":
                self.inside = False

    p = P()
    p.feed((root / "index.html").read_text())
    return sorted(f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in p.s)


def check_config():
    text = "\n".join(l for l in CONFIG.read_text().splitlines() if not l.strip().startswith("//"))
    cfg = json.loads(text)
    bad = [k for k in FORBIDDEN_KEYS if k in cfg]
    assert not bad, f"yasak anahtar: {bad}"
    assert set(cfg) == {"name", "compatibility_date", "assets"}, f"beklenmeyen anahtar: {sorted(cfg)}"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", cfg["compatibility_date"])
    assert cfg["assets"].get("not_found_handling") == "none" and cfg["assets"].get("html_handling")
    assert "directory" not in cfg["assets"] or cfg["assets"]["directory"]
    return cfg


def free_port(start):
    for p in range(start, 3400):
        with socket.socket() as s:
            if s.connect_ex((HOST, p)) != 0:
                return p
    fail("ENGEL: 3300-3399 araliginda bos port yok", 2)


def get(host, port, path, tls=False):
    c = (http.client.HTTPSConnection(host, timeout=20) if tls else http.client.HTTPConnection(host, port, timeout=20))
    c.request("GET", path, headers={"User-Agent": "yulalab-parity/1"})
    r = c.getresponse()
    r.read()
    out = {"status": r.status, "headers": {k.lower(): v for k, v in r.getheaders()}}
    c.close()
    return out


def expected_headers(rules, path):
    h = dict(rules["/*"])
    h.update(rules.get(path, {}))
    return h


def main():
    live = "--live" in sys.argv
    port0 = 3350
    if "--port" in sys.argv:
        port0 = int(sys.argv[sys.argv.index("--port") + 1])
    check_config()
    rules = parse_headers()
    hashes = inline_script_hashes()
    csp = rules["/*"]["Content-Security-Policy"]
    script_src = next(d.split()[1:] for d in csp.split(";") if d.split() and d.split()[0] == "script-src")
    assert sorted(script_src) == hashes, "CSP script-src ozetleri index.html satir ici betiklerle ayni degil"

    tmp = Path(tempfile.mkdtemp(prefix="links-workers-parity-"))
    assert tmp != root and root not in tmp.parents
    stage = tmp / "stage"
    subprocess.run([sys.executable, str(root / ".github/ci/netlify-contract.py"), str(stage)],
                   check=True, stdout=subprocess.DEVNULL)
    staged = sorted(p.name for p in stage.iterdir())
    port, inspector = free_port(port0), None
    inspector = free_port(port + 1)
    env = dict(os.environ, WRANGLER_SEND_METRICS="false", CI="1", XDG_CONFIG_HOME=str(tmp / "xdg"),
               WRANGLER_LOG_PATH=str(tmp / "logs"), WRANGLER_HIDE_BANNER="true", NO_COLOR="1")
    for k in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_KEY", "CLOUDFLARE_EMAIL"):
        env.pop(k, None)
    cmd = ["npm", "exec", "--yes", f"--package=wrangler@{WRANGLER_VERSION}", "--", "wrangler", "dev",
           "--config", str(CONFIG), "--assets", str(stage), "--ip", HOST, "--port", str(port),
           "--inspector-port", str(inspector), "--persist-to", str(tmp / "state")]
    assert "--remote" not in cmd
    logf = open(tmp / "wrangler.log", "w")
    proc = subprocess.Popen(cmd, cwd=tmp, env=env, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
    results = {"checks": 0, "fark": [], "hata": [], "bilgi": []}
    try:
        deadline = time.time() + 420
        while True:
            if proc.poll() is not None:
                fail("ENGEL: wrangler cikti:\n" + (tmp / "wrangler.log").read_text()[-800:], 2)
            log = (tmp / "wrangler.log").read_text()
            if re.search(r"(?i)wrangler login|not logged in|CLOUDFLARE_API_TOKEN|select an account|authenticat", log):
                fail("ENGEL: wrangler giris/hesap istedi:\n" + log[-600:], 2)
            try:
                get(HOST, port, "/")
                break
            except OSError:
                if time.time() > deadline:
                    fail("ENGEL: wrangler zamaninda hazir olmadi:\n" + log[-600:], 2)
                time.sleep(2)

        def record(path, kind, expect, got, live_side=False):
            results["checks"] += 1
            if expect == got:
                return
            item = {"yol": path, "tur": kind, "beklenen": expect, "gelen": got}
            if live_side:
                results["bilgi"].append(item)
            elif (path, kind) in IZIN:
                item["gerekce"] = IZIN[(path, kind)]
                results["fark"].append(item)
            else:
                results["hata"].append(item)

        def measure(host, p, tls, live_side):
            specs = [("/", 200), ("/index.html", 200), ("/robots.txt", 200), ("/sitemap.xml", 200),
                     ("/lifeos", 302), ("/yok-boyle-bir-yol", 404)]
            for path, status in specs:
                r = get(host, p, path, tls)
                record(path, "durum", status, r["status"], live_side)
                want = expected_headers(rules, path)
                for name, value in want.items():
                    record(path, f"baslik:{name}", value, r["headers"].get(name.lower()), live_side)
                if path == "/index.html" and r["status"] == 307 and not live_side:
                    record(path, "yonlendirme-Location", "/", r["headers"].get("location"))
                if status == 302:
                    record(path, "Location", "/#lifeos", r["headers"].get("location"), live_side)

        measure(HOST, port, False, False)

        # Yanit kodu matrisi
        matrix = root / ".github/ci/url-matrix-contract.py"
        redirects = [l.split() for l in (root / "_redirects").read_text().splitlines() if l.strip()]
        assert len(redirects) == 16
        if matrix.exists():
            r = subprocess.run([sys.executable, str(matrix)], env=dict(env, BASE_URL=f"http://{HOST}:{port}"),
                               capture_output=True, text=True, cwd=root)
            results["checks"] += 1
            results["urlMatrix"] = "url-matrix-contract.py"
            if r.returncode != 0:
                results["hata"].append({"yol": "*", "tur": "url-matrix-contract", "gelen": (r.stdout + r.stderr)[-400:]})
        else:
            results["urlMatrix"] = "_redirects turetimi"
            for src, dst, status in redirects:
                r = get(HOST, port, src)
                record(src, "durum", int(status), r["status"])
                record(src, "Location", dst, r["headers"].get("location"))
            for path in ("/burunfarki", "/burunfark", "/bf", "/uydurma-yol-1234"):
                r = get(HOST, port, path)
                record(path, "durum", 404, r["status"])
                record(path, "Location", None, r["headers"].get("location"))

        # Paket disi dosyalar
        for path in ("/README.md", "/netlify.toml", "/.github/ci/static-contract.py", "/.git/HEAD"):
            r = get(HOST, port, path)
            record(path, "durum", 404, r["status"])
            record(path, "Location", None, r["headers"].get("location"))

        if live:
            try:
                measure(LIVE_HOST, 443, True, True)
                results["canli"] = "okundu"
            except OSError as e:
                results["canli"] = f"okunamadi: {e}"
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=20)
        except Exception:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
        logf.close()
        shutil.rmtree(tmp, ignore_errors=True)

    summary = {"status": "PASS" if not results["hata"] else "FAIL", "wrangler": WRANGLER_VERSION,
               "port": port, "stagedFiles": staged, "html_handling": json.loads(
                   "\n".join(l for l in CONFIG.read_text().splitlines() if not l.strip().startswith("//")))["assets"]["html_handling"],
               **results}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    sys.exit(0 if not results["hata"] else 1)


if __name__ == "__main__":
    main()
