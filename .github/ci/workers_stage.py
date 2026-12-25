"""YL-034, YL-110: stage the one Cloudflare Workers package of the links site (preview and production).

    python3 .github/ci/workers_stage.py <new directory outside the repository>

The files are the exact Netlify package (netlify-contract.py is their only source). Netlify and
Workers read `_redirects` and `_headers` slightly differently; the staged copies carry the extra
rules that make Workers answer like Netlify, so the shared files stay untouched:
  * Netlify matches a rule with or without a trailing slash, Workers only literally
    -> every short link also gets its `/x/` form;
  * Netlify serves /index.html itself, Workers would answer 307 -> `/index.html / 200`;
  * Netlify names the charset. Wrangler uploads it and the local Worker shows it, but Cloudflare answers with
    a bare `text/html` (read on a real Worker, 2026-12-25) -> content_type_rules() sets every type. A rule in
    `_headers` may "override what Cloudflare ordinarily sends"; at most 100 rules, 2,000 characters a line
    (https://developers.cloudflare.com/workers/static-assets/headers/);
  * the preview must not be indexed -> `X-Robots-Tag` bound to *.workers.dev host names only,
    so it can never apply to links.yulalab.com.
Standard library only; no network, no account.
"""
from pathlib import Path
import json
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
# The only two Workers: name -> (config file, answers on workers.dev).
PREVIEW, PRODUCTION = "yulalab-links-preview", "yulalab-links"
WORKERS = {PREVIEW: ("wrangler.jsonc", True), PRODUCTION: ("wrangler.production.jsonc", False)}
COMPATIBILITY_DATE = "2026-12-01"  # one date for both, so that they answer alike
NOINDEX = "noindex, nofollow"
HTML = "text/html; charset=utf-8"
# Files of the package that are no page. None: the shared `_headers` names the type itself (app_links.py).
OTHER_TYPES = {"robots.txt": "text/plain; charset=utf-8", "sitemap.xml": "application/xml",
               ".well-known/apple-app-site-association": None, ".well-known/assetlinks.json": None}


def check_config(cfg, name=PREVIEW):
    """Exact shape for that Worker: any added key (main, route, account_id, vars, a binding ...) is refused."""
    file, workers_dev = WORKERS[name]
    expected = {
        "name": name,
        "compatibility_date": COMPATIBILITY_DATE,
        "workers_dev": workers_dev,
        "preview_urls": False,
        "assets": {"not_found_handling": "404-page", "html_handling": "auto-trailing-slash"},
    }
    if cfg != expected:
        raise SystemExit(f"{file}: only the shape of {name} is allowed (see workers_stage.py check_config)")
    return cfg


def load_config(name=PREVIEW):
    lines = (root / ".github/cloudflare" / WORKERS[name][0]).read_text(encoding="utf-8").splitlines()
    return check_config(json.loads("\n".join(line for line in lines if not line.strip().startswith("//"))), name)


def content_type_rules(headers, names, redirects):
    """`headers` (text of `_headers`) with a type for every address. `/*` is HTML, because every unknown address answers
    with 404.html. Workers applies all matching rules in byte order of their address and joins a header set twice, so
    each exception first takes that type away (`!`). Our own redirects get no type; those Workers makes by itself
    (/404.html, /index ...) keep the one of `/*`, without a body. An address that has a block keeps its one block."""
    rules = {"/*": [f"  Content-Type: {HTML}"]}
    for name in sorted(names):
        if name.endswith(".html") or name in ("_headers", "_redirects"):
            continue
        if name not in OTHER_TYPES:
            raise SystemExit(f"workers_stage.py: no Content-Type is known for {name}, it would be served as HTML")
        kind = OTHER_TYPES[name]
        rules["/" + name] = ["  ! Content-Type"] + ([f"  Content-Type: {kind}"] if kind else [])
    rules.update((source, ["  ! Content-Type"]) for source in redirects)
    lines = headers.rstrip("\n").split("\n")
    for address, new in rules.items():
        if address not in lines:
            lines.append(address)
        end = lines.index(address) + 1
        while end < len(lines) and lines[end].startswith(" "):
            end += 1
        lines[end:end] = new
    return "\n".join(lines) + "\n"


def stage(target):
    for name in WORKERS:
        load_config(name)
    subprocess.run([sys.executable, str(root / ".github/ci/netlify-contract.py"), str(target)],
                   check=True, stdout=subprocess.DEVNULL)
    rules = [line.split() for line in (target / "_redirects").read_text(encoding="utf-8").splitlines() if line.strip()]
    with (target / "_redirects").open("a", encoding="utf-8") as f:
        f.write("".join(f"{source}/ {to} {status}\n" for source, to, status in rules) + "/index.html / 200\n")
    names = [str(p.relative_to(target)) for p in target.rglob("*") if p.is_file()]
    headers = content_type_rules((target / "_headers").read_text(encoding="utf-8"), names,
                                 [source + end for source, _to, _status in rules for end in ("", "/")])
    (target / "_headers").write_text(
        headers + f"\nhttps://:worker.:account.workers.dev/*\n  X-Robots-Tag: {NOINDEX}\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    stage(Path(sys.argv[1]).resolve())
    print("workers package staged")
