# AGENTS.md — guide for AI coding agents

D2 Fireteam ("분대 현황") is an unofficial Destiny 2 companion web app with a Korean UI. A stdlib-only Python server talks to the Bungie API; the front end is vanilla ES modules with no build step. Deeper docs (Korean): `docs/ARCHITECTURE.md` (structure, schemas, module map) and `docs/CUSTOMIZING.md` (recipes, pitfalls). Read them before non-trivial changes.

## Project map

```
server.py            HTTP(S) server: routing (do_GET/do_POST), auth cookies, CSRF, rate limits, SSE, static files
d2/bungie.py         Bungie API client, config loading (CFG_PATH), throttling, paths WEB/ROOT/DATA
d2/auth.py           users/sessions/tokens (data/users.json, data/sessions.json), invite cookie, Fernet encryption
d2/hub.py            player snapshots, polling thread, diff -> SSE "patch", visibility (hosted = same fireteam only)
d2/manifest.py       builds/caches the slim Korean manifest (FORMAT constant)
d2/model.py          Bungie GetProfile -> browser snapshot; weapon verdicts attached here
d2/wishlist.py       DIM voltron wishlist download + weapon roll judging
d2/judge.py          armor judging per build profile, recommendations, infusion
d2/builds.py         build catalog loading/resolution, per-inventory analysis, trust, socket targets
d2/farmcard.py, advice.py, howto.py, codex.py, best.py, upgrade.py, usage.py, lightgg.py, dimcheck.py
d2/actions.py        the only module that WRITES to Bungie (transfer/equip/postmaster/InsertSocketPlugFree)
d2/sockets.py        socket plans (no API calls)
static/index.html    shell; static/js/main.js is the entry (hash routing, tabs, shortcuts)
static/js/*.js       one module per screen/fragment; store.js = state + SSE; util.js = h(), api()
static/css/app.css   single stylesheet; design tokens in :root at the top
builds/catalog.json  1,120 sourced builds (English game names, Korean prose) — schema in docs/ARCHITECTURE.md §9
builds/lightgg.json, usage.json, usage-builds.json   read-only stats data
tools/               manual maintenance scripts (catalog_fix, dim_verify, collect_usage, collect_builds; catalog_lib = shared)
tests/               unittest suite, no network
data/                runtime files incl. tokens & certs (gitignored, never commit)
```

## Commands

Run from the repository root.

```bash
python server.py                       # local mode -> https://localhost:7777/ (127.0.0.1 only, self-signed cert)
python server.py --prepare             # download manifest + wishlist into data/ and exit
python server.py --hosted              # hosted mode (needs env vars, plain HTTP behind a TLS proxy)
PYTHONIOENCODING=utf-8 python -m unittest discover -s tests     # full test suite (~337 tests, <2 s)
node --check static/js/<file>.js       # JS syntax check (Node 22+; there is no JS test runner)
python tools/catalog_fix.py --check    # catalog lint dry-run (needs data/manifest/)
```

On Windows PowerShell: `$env:PYTHONIOENCODING="utf-8"; python -m unittest discover -s tests`.

Local config: `config.json` with `api_key`, `client_id`, `client_secret` is read from the repo folder, falling back to its parent directory (`d2/bungie.py`: `CFG_PATH`). See `config.example.json`. Hosted mode reads only env vars: `PUBLIC_URL`, `BUNGIE_API_KEY`, `BUNGIE_CLIENT_ID`, `BUNGIE_CLIENT_SECRET`, `INVITE_CODE` (>=16 chars), `TOKEN_KEY` (>=24 chars).

## Conventions

- **Python stdlib only.** The single optional dependency is `cryptography` (hosted token encryption, `requirements.txt`). Do not add packages, frameworks or a build step.
- **No front-end build.** Plain ES modules loaded by the browser. Create DOM with `h()` from `util.js`. Never use `innerHTML` or `style="..."` strings (CSP is `style-src 'self'; script-src 'self'`); set styles via `el.style.setProperty`.
- **Korean UI strings** are inline in JS and in server-generated sentences (`d2/*.py`). There is no i18n layer. Keep new UI text in Korean unless the user asks otherwise.
- **CRLF line endings** in almost every text file (`.py`, `.js`, `.css`, `.html`, `.md`, `catalog.json`). Preserve them; do not reformat whole files.
- `builds/catalog.json` format: indent 1, `ensure_ascii=False`, CRLF, no trailing newline (`tools/catalog_lib.dump_catalog`). Prefer editing via the tools or keep that exact shape.
- Catalog names are **English in-game names**; the server maps them to Korean via the manifest. Prose fields use `{English Name}` placeholders.
- Secrets (API key, client secret, tokens) must never reach the browser or logs. Request logging is intentionally disabled.
- Every new `/api/*` GET that takes `mid`/`cid` must go through `Handler._target()` (enforces visibility in hosted mode). State-changing endpoints go in `do_POST` (same-origin + `X-D2: 1` header check is automatic).
- Only `d2/actions.py` may call Bungie write endpoints, and only for the logged-in user's own items.
- Comments and docstrings are in Korean; follow the surrounding style.

## Must stay green

- `python -m unittest discover -s tests` must pass. 8 tests skip without real `data/manifest` + `data/wishlist` files — that is expected.
- `tests/test_css_clash.py` and `tests/test_codex.py` contain **static checks** on JS/CSS: imports must resolve, no inline style/innerHTML, no fixed-height class reuse, keyframes animate only transform/opacity/filter/clip-path, no glows/`backdrop-filter`, specific tab labels/routes. If a user deliberately changes design or wording, update those assertions too — do not silently delete unrelated tests.
- `tests/test_catalog.py` enforces catalog schema rules (unique ids, every mode present, weapon list rules, `old` flag vs. source dates, `issues`/`partial` consistency, DIM verification records for every dim.gg source).

## Never commit

`config.json`, `tokens.json`, `.env`, anything under `data/` (tokens, sessions, certs, manifest cache), `*.pem`, `shots/` (screenshots with account names), `__pycache__/`. All are in `.gitignore`.

## Where to start for common tasks

| Task | Start here |
| --- | --- |
| Add/edit a build | `builds/catalog.json` → `python tools/catalog_fix.py` → `tests/test_catalog.py` (CUSTOMIZING §1) |
| Change weapon roll grading | `d2/wishlist.py` `Wishlist.judge`, `_strength`; labels in `static/js/util.js` `V_LABEL` |
| Change armor judging | `d2/judge.py` (`KEEP`, `priority_weights`, `auto_weights`) |
| New page/tab | `d2/<new>.py` + route in `server.py` + `static/js/<new>.js` + wire in `main.js` (`VIEWS`, tab button, `init*`) + CSS section (CUSTOMIZING §3) |
| Colours/theme | `:root` tokens at top of `static/css/app.css`; per-view colour `body[data-view=…]` |
| Build detail screen | `static/js/recommend.js` (+ `farm.js`, `howto.js`, `trust.js`, `advice.js`) ↔ `d2/builds.py analyze()` |
| Codex (item database) | `static/js/codex.js`, `item.js` ↔ `d2/codex.py`, `builds.item_detail` |
| Move/equip behaviour | `d2/actions.py` (`Mover`), `static/js/actions.js` |
| Add a manifest field | `d2/manifest.py` `_slim_item`/`_build` **and bump `FORMAT`** |
| Deploy | `render.yaml`, README "Render 에 올리기", CUSTOMIZING §6 |

## Gotchas

- Put `config.json` in the repo folder (copy `config.example.json`); a `config.json` one directory above is used only as a fallback.
- The "이 PC의 기존 로그인" button and `tools/collect_*.py`'s `latest_id()` depend on the original author's private `sync.py`/`tokens.json` (not included). The button hides itself when absent; pass `--from-id` to the collectors.
- `bungie.DATA` is fixed at import time; `--data` is handled in `server.py` by setting `D2_DATA` before importing `d2`. Tests set `D2_DATA` to a temp dir before importing.
- `tools/catalog_lib.py` always reads `data/manifest/` inside the repo (ignores `D2_DATA`).
- Bumping `manifest.FORMAT` forces every install to rebuild the slim manifest (~1 min, large download).
- Bungie throttling pauses *all* API calls 30 s–10 min (`bungie._throttle`). Don't add tight polling loops; respect `--poll` minimums (10 local / 20 hosted).
- OAuth app must be **Confidential** with scopes "Read your Destiny 2 information" and "Move or equip Destiny gear"; redirect `https://localhost:7777/callback` locally.
- Local mode refuses to bind anything but 127.0.0.1; HTTPS is required because Bungie redirect URLs must be https.
- Hosted mode trusts `X-Forwarded-*` headers and must sit behind a TLS proxy; run a single instance (sessions/rate limits are in memory).
