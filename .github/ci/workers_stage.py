"""YL-034, YL-110: stage the one Cloudflare Workers package of the links site (preview and production).

    python3 .github/ci/workers_stage.py <new directory outside the repository>

The files are the exact Netlify package (netlify-contract.py is their only source). Netlify and
Workers read `_redirects` and `_headers` slightly differently; the staged copies carry the extra
rules that make Workers answer like Netlify, so the shared files stay untouched:
  * Netlify matches a rule with or without a trailing slash, Workers only literally
    -> every short link also gets its `/x/` form;
  * Netlify serves /index.html itself, Workers would answer 307 -> `/index.html / 200`;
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


def stage(target):
    for name in WORKERS:
        load_config(name)
    subprocess.run([sys.executable, str(root / ".github/ci/netlify-contract.py"), str(target)],
                   check=True, stdout=subprocess.DEVNULL)
    rules = [line.split() for line in (target / "_redirects").read_text(encoding="utf-8").splitlines() if line.strip()]
    with (target / "_redirects").open("a", encoding="utf-8") as f:
        f.write("".join(f"{source}/ {to} {status}\n" for source, to, status in rules) + "/index.html / 200\n")
    with (target / "_headers").open("a", encoding="utf-8") as f:
        f.write(f"\nhttps://:worker.:account.workers.dev/*\n  X-Robots-Tag: {NOINDEX}\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    stage(Path(sys.argv[1]).resolve())
    print("workers package staged")
