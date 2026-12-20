# CUSTOMIZING — 입맛대로 고치기

자주 하는 수정을 "무엇을, 어디서, 무엇으로 확인하는지" 순서로 적었습니다. 구조 설명은 [ARCHITECTURE.md](ARCHITECTURE.md), AI 에이전트용 요약은 [../AGENTS.md](../AGENTS.md) 에 있습니다.

AI 코딩 도구에게 맡길 때는 이렇게 시작하면 편합니다:

> "AGENTS.md 와 docs/ARCHITECTURE.md 를 먼저 읽고, docs/CUSTOMIZING.md 의 '<레시피 이름>' 절차대로 ○○를 바꿔 줘. 끝나면 테스트를 돌려 줘."

**모든 수정 뒤 공통 확인**

```
PYTHONIOENCODING=utf-8 python -m unittest discover -s tests     # 파이썬·카탈로그·CSS 정적 검사 (네트워크 없음)
node --check static/js/<고친 파일>.js                            # JS 문법 (Node 22 이상)
python server.py                                                 # 실제로 띄워 https://localhost:7777/ 확인
```

Windows PowerShell 에서는 첫 줄을 `$env:PYTHONIOENCODING="utf-8"; python -m unittest discover -s tests` 로 씁니다(안 하면 한글 출력에서 `UnicodeEncodeError` 가 날 수 있음).

---

## 1. 빌드 추가·수정 (builds/catalog.json)

### 절차

1. `builds/catalog.json` 의 `builds` 배열에서 비슷한 빌드 하나를 복사해 새 항목을 만듭니다. 필드 설명은 [ARCHITECTURE.md 9절](ARCHITECTURE.md#9-builds-데이터-파일과-형식)과 README 의 "카탈로그 파일" 표.
2. 꼭 지킬 것:
   - `id` 는 전체에서 고유, 영문·숫자·`_`·`.`·`-` 80자 이하(주소 `#build/<id>` 로 쓰임).
   - 장비·능력·상·조각·개조 부품 이름은 **게임 속 영어 이름** 그대로. 서버가 슬림 매니페스트의 영어 이름(`items[h].e`)으로 찾아 한국어 이름·아이콘으로 바꿉니다. 못 찾으면 화면에 영어 그대로 표시됩니다.
   - 경이 무기는 `exotic_weapons` 에만, 전설 무기는 `weapons` 에만, 같은 무기를 두 번 적지 않기.
   - `element: "prismatic"` 이면 `requires` 에 `"final_shape"`.
   - `sources` 에 최소 하나: `title`, `url`(https), `date`(YYYY-MM-DD), `author`, `kind`(`mobalytics`/`builders.gg`/`video`/`DIM`/`guide`/`secondary`/`official`/`usage`). PvE 가 아닌 빌드는 테스트가 `url`·`author` 를 검사합니다.
   - 가장 최근 출처 날짜가 2025-07-15(`catalog_lib.LAST_SEASON`) 이전이면 `"old": true`, 아니면 `old` 키를 두지 않습니다(도구가 맞춰 줌).
   - `summary`, `loop` 의 `{영어 이름}` 은 빌드 구성에 실제로 있는 이름이어야 합니다(없는 이름을 언급하면 `issues` 표시 대상).
   - `loop_kind` 는 `catalog_lib.loop_kind(b)` 결과와 같아야 합니다(`app`/`list`/`none`).
3. 분류·표시를 도구로 맞춥니다(네트워크 없음, 여러 번 돌려도 같은 결과):
   ```
   python tools/catalog_fix.py --check    # 바뀔 내용만 보기
   python tools/catalog_fix.py            # 고쳐서 저장 (catalog.json 을 정해진 모양으로 다시 씀)
   ```
   `catalog_fix` 는 슬림 매니페스트(`data/manifest/web-ko-<FORMAT>.json`)가 있어야 게임 데이터 대조를 합니다. 없으면 서버를 한 번 띄우거나 `python server.py --prepare` 로 받아 두세요. 이 도구는 `--data` 옵션을 따르지 않고 항상 저장소의 `data/manifest/` 를 봅니다.
4. 출처에 `https://dim.gg/<id>/` DIM 공유 링크가 있으면 해시로 대조해 `verify.dim` 을 기록합니다(DIM 공개 조회, 키 불필요, 초당 2건 이하):
   ```
   python tools/dim_verify.py --only <빌드 id>          # 기록
   python tools/dim_verify.py --only <빌드 id> --check  # 기록 없이 결과만
   ```
   **dim.gg 링크가 출처에 있는데 `verify.dim` 이 없으면 `test_catalog.py` 가 실패합니다.**
5. 테스트: `tests/test_catalog.py`(카탈로그 규칙), `tests/test_integrate.py`(실제 매니페스트가 있으면 모든 빌드를 4개 모드로 끝까지 분석), `tests/test_howto.py`.
6. 서버는 파일 mtime 을 보고 다시 읽으므로 재시작 없이 새로고침하면 반영됩니다.

### 파일 모양

`catalog.json` 은 **들여쓰기 1칸, 한글 그대로, CRLF, 파일 끝 줄바꿈 없음**입니다(`catalog_lib.dump_catalog`). 손으로 고친 뒤 `catalog_fix.py` 를 한 번 돌리면 이 모양으로 정리되어 diff 가 작아집니다. JSON 이 깨지면 서버의 빌드 화면이 비고 테스트가 바로 실패합니다.

### 빌드 삭제

항목을 지우면 끝입니다. 단 `test_catalog.py` 의 `test_every_build_has_a_mode` 는 4개 모드(`pve`, `crucible`, `gambit`, `ironbanner`) 각각에 빌드가 하나 이상 있기를 요구하고, `test_dim_verification_shape` 는 DIM 대조 기록이 30개를 넘기를 요구합니다. 대량으로 줄이면 이 숫자들을 의도에 맞게 고치세요.

---

## 2. 판정 기준·위시리스트 바꾸기

### 무기 롤 판정 (d2/wishlist.py)

- **위시리스트 출처**: `wishlist.SRC`(기본 DIM 커뮤니티 `voltron.txt`). DIM 위시리스트 형식(`dimwishlist:item=<해시>&perks=<해시,...>#notes:...`) 파일이면 다른 주소로 바꿔도 됩니다. 받은 파일은 `data/wishlist/` 에 7일(`MAX_AGE`) 보관. 바꾼 뒤 `data/wishlist/voltron.txt` 를 지우면 바로 다시 받습니다.
- **등급 규칙**: `Wishlist.judge()` 의 docstring 에 등급 정의가 있습니다. "연계 조합"의 기준은 `_strength()` 의 `sup >= 2 and (god or sup / n_notes >= 0.3)` — 이 숫자를 바꾸면 갓롤/준갓롤 비율이 바뀝니다.
- 판정 순위(`god 5 … trash 0`, 추정 판정은 0.5 낮춤)는 `d2/model.py` 의 `vrank()`.
- 화면 이름표(갓롤·준갓롤·쓸만함·애매·분해)는 `static/js/util.js` 의 `V_LABEL` 과 `main.js` 의 판정 칩 목록.

### 방어구 판정 (d2/judge.py)

- 능력치 키 순서: `STAT_KEYS = ["health", "melee", "grenade", "super", "class", "weapons"]`(= `model.ARMOR_STATS` 해시 순서).
- 부위별로 남길 개수: `KEEP = 2`. 어느 빌드(프로필)에서든 상위 `KEEP` 안이면 분해로 표시하지 않습니다.
- 가중치: 빌드는 `stats` 순서대로 3·2·1(`priority_weights`), 사용자가 안 정하면 현재 캐릭터 능력치 높은 순 3·2·1(`auto_weights`). "내 설정"(`#build/user`)에서 정한 값은 브라우저 `localStorage` 의 `d2w:<mid>:<cid>` 에 `weapons:3,health:2` 꼴로 저장되어 `/api/armor?w=` 로 갑니다(값 범위 0~3, `parse_weights`).

### 앱 규칙 조언 (d2/advice.py)

롤 점수 `ROLL_PTS`·`TIER_PTS` 등, 기원 특성 `ORIGIN_RULES`·`ORIGIN_BASE`, 무기 개조 부품 `MOD_RULES`, 유물 점수 `ART_*` 가 모두 모듈 상단 상수입니다. 모듈 설명대로 **숫자를 바꾸면 README 의 "빌드 조언" 설명도 같이 고치세요.**

### 확인

`tests/test_advice.py`, `test_farmcard.py`, `test_gamedata.py`, `test_integrate.py` 가 기존 숫자를 기대값으로 갖고 있을 수 있습니다. 실패하면 "의도한 변경인지" 보고 기대값을 고치세요.

---

## 3. 새 화면(탭) 추가

예: "통계" 탭(`#stats`)을 만든다고 할 때.

1. **서버 계산** — `d2/stats.py` 같은 새 모듈에 순수 함수를 만듭니다(스냅샷 `snap`, 매니페스트 `M`, 캐릭터 `cid` 를 받아 dict 를 돌려주는 식). 번지 호출이 필요하면 `bungie.platform()` 을 쓰고, 계정과 무관한 계산은 모듈 안에서 메모하세요(`builds.static`, `codex.listing_bytes` 참고).
2. **라우트** — `server.py` 의 `do_GET` 에서 `if path.startswith("/api/"):` 블록 안(로그인·요청 제한 검사 뒤)에 추가:
   ```python
   if path == "/api/stats":
       return self._stats(mid, q)
   ```
   그리고 `Handler` 에 메서드를 만듭니다. 다른 플레이어의 자료를 받을 때는 반드시 `self._target(viewer, q)` 로 볼 수 있는지 확인하세요(호스팅 모드의 보이는 범위가 여기서 지켜짐).
   ```python
   def _stats(self, viewer, q):
       p, snap, cid = self._target(viewer, q)
       if not snap:
           return self._err(404, "캐릭터 없음")
       self._send(200, dict(stats.summary(snap, HUB.M, cid), mid=p.mid, version=p.version))
   ```
   상태를 바꾸는 요청이면 `do_POST` 에 넣습니다(같은 출처 + `X-D2` 검사가 자동으로 걸림).
3. **화면 모듈** — `static/js/stats.js`:
   ```js
   // 통계 화면
   import { h, api, reveal, entering } from "./util.js";
   import { S, selChar, on } from "./store.js";
   let root = null;
   async function render() {
     if (S.view !== "stats" || !S.me) return;
     const mid = S.me.mid, d = await api(`/api/stats?mid=${mid}&cid=${selChar(mid)}`);
     root.replaceChildren(h("section", { class: "stats" }, h("h2", null, "통계"), /* ... */));
     if (entering()) reveal(root);
   }
   export function initStats(container) { root = container; on("view", render); on("player", render); }
   ```
   `innerHTML` 과 `style: "..."` 문자열은 쓰지 마세요(CSP `style-src 'self'`, 테스트가 일부 파일에서 검사). 스타일 값은 `el.style.setProperty()` 로.
4. **main.js 연결**
   - `import { initStats } from "./stats.js";`
   - `VIEWS` 에 `stats: "v-stats"` 추가.
   - `shell()` 에서 `const stats = h("div", { id: "v-stats", class: "view", hidden: true });` 를 만들고 `app.replaceChildren(...)` 의 보기 목록(`party, insp, rec, tidy, item, …`)에 넣기.
   - 탭 버튼: `h("button", { type: "button", class: "tab", dataset: { view: "stats" }, onclick: () => setView("stats") }, "통계", h("kbd", null, "S"))`.
   - 단축키가 필요하면 `keydown` 처리기에 `else if (k === "s" || k === "ㄴ") { e.preventDefault(); setView("stats"); }` (한글 자판 글자도 같이).
   - `initStats(stats);` 를 다른 `init*` 호출 옆에.
5. **CSS** — `static/css/app.css` 에 `/* ---------- 통계 ---------- */` 구획을 만들고 토큰(`var(--space-md)`, `var(--color-ink-2)` 등)만 써서 스타일. 화면 색을 주려면 `body[data-view="stats"] { --view-c: var(--el-strand); }` 를 v3 구획의 다른 화면 색 옆에 추가.
   주의: 높이를 px 로 고정한 기존 클래스(`.stat` 등)와 같은 이름을 새 블록에 쓰면 `test_css_clash.py` 가 잡습니다. 새 접두어(`st-…`)를 쓰세요.
6. **테스트** — 서버 함수는 `tests/test_<이름>.py` 에 unittest 로(다른 테스트처럼 파일 맨 위에서 `os.environ.setdefault("D2_DATA", tempfile.mkdtemp())` 후 `d2` import). `node --check static/js/stats.js`, `node --check static/js/main.js`. `test_css_clash.test_modules_exist_and_import_only_known_files` 가 import 경로 오타를 잡아 줍니다.

---

## 4. 색·테마 바꾸기

- 거의 모든 색은 `static/css/app.css` 맨 위 `:root` 토큰입니다. 바탕(`--color-paper*`, `--color-card`), 글자(`--color-ink*`, `--color-muted`), 강조(`--color-accent`, `--color-focus`), 등급(`--tier-*`), 속성(`--el-*`), 판정(`--v-god` … `--v-trash`) 순서로 모여 있습니다. 여기만 바꿔도 대부분 따라옵니다.
- 화면(탭)별 강조색: `body[data-view="party"] { --view-c: var(--mw); }` 등 5줄(파일 뒤쪽 "색과 움직임 v3" 구획).
- 글꼴: `--font-body`. 다른 웹폰트를 쓰려면 `static/fonts/` 에 넣고 `@font-face` 를 바꾸세요(CSP 가 `font-src 'self'` 라 외부 CDN 글꼴은 막힙니다).
- 모서리: `--r-card`, `--r-ctl`, `--r-badge`, `--r-panel`(전부 0 = 각진 모서리).
- 밝은 테마: `index.html` 의 `<meta name="color-scheme" content="dark">` 와 토큰 값을 함께 바꿔야 합니다. 밝은 테마는 만들어 본 적이 없어 대비 등은 확인 필요.
- **디자인 규칙 테스트**: `tests/test_css_clash.py` 의 `test_destiny_fixed`, `test_motion_is_light_and_gated`, `test_colour_ripple` 은 원작자의 디자인 결정(글로우 없음, `backdrop-filter` 없음, 키프레임은 transform/opacity/filter/clip-path 만 등)을 고정합니다. 일부러 디자인을 바꾸는 것이면 그 테스트를 고치거나 지워도 됩니다(기능 테스트는 아님).
- 외부 이미지: CSP `img-src 'self' https://www.bungie.net data:`. 다른 이미지 호스트를 쓰려면 `server.py` 의 `CSP` 상수를 바꿔야 합니다.

---

## 5. 문구(언어) 바꾸기

- 화면 문구는 **번역 파일 없이** 각 JS 모듈(`static/js/*.js`)과 서버가 만드는 문장(`d2/*.py` 의 판정 이유, 오류 메시지 `actions.ERR`, `hub.ERR_TEXT` 등)에 한국어로 직접 들어 있습니다. 문구 하나를 바꾸려면 그 글자를 검색해 고치면 됩니다.
- 낱말 통일 테스트: `test_css_clash.py` 의 `test_wording_*` 는 "큐레이터 n/m명" 같은 표현을 막습니다(위시리스트 지지 단위는 사람이 아니라 "추천 메모"). 또 몇몇 테스트는 탭 이름 "도감" 같은 문자열을 직접 확인합니다(`test_codex.test_tab_and_routes`). 문구를 바꾸면 해당 테스트의 기대 문자열도 같이 바꾸세요.
- **게임 데이터 언어**: 아이템 이름·설명은 번지 매니페스트의 한국어판(`manifest.py` 의 `cp["ko"]`)에서 오고, OAuth 주소도 `/ko/OAuth/Authorize` 입니다(`bungie.authorize_url`). 영어 등으로 바꾸려면 `cp["ko"]` 를 바꾸고 **`FORMAT` 을 올려** 저장본을 다시 만들게 해야 합니다. 다만 코드 곳곳이 한국어 이름·문구를 정규식으로 읽습니다(`advice.WEAPON_WORDS`, `advice.VERBS`, `gamedata._REQ_KO`·`SOURCE_RULES`, `usage.VARIANT`, `sockets.SLOT_BUCKET`, `upgrade` 의 단계 이름 등). 언어 전환은 큰 작업이며 어디까지 영향이 있는지는 확인 필요입니다.

---

## 6. 배포: Render 또는 다른 호스트

### Render

README 의 "Render 에 올리기" 절차 그대로입니다. 요약:

1. 이 저장소를 자기 GitHub 로 포크/업로드 → Render 에서 Blueprint(`render.yaml`)로 만들기.
2. 환경 변수 6개: `PUBLIC_URL`(예: `https://your-app.onrender.com`), `BUNGIE_API_KEY`, `BUNGIE_CLIENT_ID`, `BUNGIE_CLIENT_SECRET`, `INVITE_CODE`(16자 이상), `TOKEN_KEY`(24자 이상). 만들기: `python -c "import secrets;print(secrets.token_urlsafe(24))"`.
3. 번지 앱 Redirect URL 을 `PUBLIC_URL/callback` 으로.
4. 친구에게 `PUBLIC_URL/?invite=<INVITE_CODE>` 링크를 줍니다.

무료 인스턴스는 디스크가 재시작 때 비므로 로그인이 풀릴 수 있습니다(토큰·세션이 `data/` 에 있음).

### 다른 호스트 (VPS, Docker, Fly.io 등)

- 실행: `pip install -r requirements.txt && python server.py --hosted --prepare` 한 번, 그 뒤 `python server.py --hosted`. 포트는 `$PORT`(없으면 10000) 또는 `--port`.
- **반드시 TLS 를 처리하는 리버스 프록시 뒤에** 두세요. 호스팅 모드는 평문 HTTP 로 받고, `X-Forwarded-Proto`·`X-Forwarded-Host`·`X-Forwarded-For` 를 믿습니다. 프록시가 `X-Forwarded-Proto: https` 를 넘기지 않으면 기본값을 https 로 보지만, `http` 로 넘기면 `PUBLIC_URL` 로 301 합니다.
- `Host`(또는 `X-Forwarded-Host`)가 `PUBLIC_URL` 의 호스트와 다르면 421 로 거절합니다.
- 인스턴스는 **하나만**(세션·요청 제한이 메모리와 로컬 파일 기준). `data/` 를 영구 볼륨에 두면 재시작해도 로그인이 유지됩니다(`--data <경로>` 로 위치 지정 가능).
- Docker 이미지·Procfile 은 이 저장소에 없습니다.

### 로컬 모드를 다른 PC 에서

로컬 모드는 127.0.0.1 에만 열리고(`--host` 를 다른 값으로 주면 종료), 같은 네트워크의 다른 기기에서 접속하는 기능은 없습니다. 여러 명이 쓰려면 호스팅 모드를 쓰세요.

---

## 7. 데이터 새로 고치기 (tools/)

모두 **손으로 PC 에서 돌리는** 스크립트이고 서버 기능이 아닙니다. 저장소 폴더에서 실행합니다.

| 스크립트 | 하는 일 | 필요한 것 | 결과 |
| --- | --- | --- | --- |
| `tools/catalog_fix.py [--check] [--log 기록.json] [--catalog 경로]` | 카탈로그 분류 정리(경이 무기 → `exotic_weapons`, 능력 칸의 상 → `aspects`, 프리즘 `requires`, 중복 제거, `old`·`issues`·`partial`·`loop_kind` 표시). 지어내지 않고 확실한 것만 옮기고 나머지는 `issues` 로 표시 | 슬림 매니페스트(`data/manifest/`). 네트워크 없음 | `builds/catalog.json` |
| `tools/dim_verify.py [--check] [--only id] [--cache 폴더] [--date YYYY-MM-DD]` | 출처의 `dim.gg/<id>` 공유 로드아웃을 DIM 공개 조회로 받아 해시로 대조, `verify.dim` 기록 | 슬림 매니페스트, 인터넷(`api.destinyitemmanager.com`, 키 불필요) | `builds/catalog.json` |
| `tools/collect_usage.py --count 15000 [--new] [--from-id N] [--rate 10] [--span N]` | 번지 활동 결과 보고서(PGCR)를 무작위로 뽑아 무기 × 모드 사용 횟수 집계 | `config.json`(API 키), 인터넷, 25분 이상 | `builds/usage.json` (이어하기 `data/usage-state.json`) |
| `tools/collect_builds.py --minutes 60 [--new] [--from-id N] [--window N] [--hours N]` | 최근 경기 참가자의 공개 장착 상태로 직업 × 하위 직업 × 경이 → 무기·특성 집계 | 위와 같음 | `builds/usage-builds.json` (이어하기 `data/usage-builds-state.json`) |
| `tools/catalog_lib.py` | 위 도구들과 `tests/test_catalog.py` 가 같이 쓰는 함수(직접 실행하지 않음) | — | — |

주의:

- **`--from-id` 를 꼭 주세요** (`collect_usage.py`, `collect_builds.py` 를 처음 시작할 때). 주지 않으면 `latest_id()` 가 원작자 환경의 `sync.py`(상위 폴더, 이 저장소에 없음)로 자기 계정의 최근 활동 번호를 찾으려 해서 `ModuleNotFoundError` 로 멈춥니다. 최근 PGCR 번호는 자기 최근 활동의 instanceId(예: 번지 API `GetActivityHistory` 결과, 또는 활동 기록 사이트의 주소에 있는 번호)를 쓰면 됩니다.
- 두 수집 도구를 **동시에 돌리지 마세요**(같은 API 키의 요청 제한을 함께 씀). 초당 10건이 상한(`--rate` 최대 10). 끊기면 `--new` 없이 같은 명령으로 이어집니다.
- 플레이어 이름·ID·보고서 번호는 결과 파일에 남기지 않도록 만들어져 있습니다(`tests/test_usage.py` 가 검사).
- `builds/lightgg.json` 을 만드는 도구는 이 저장소에 없습니다(브라우저로 모은 자료). 다시 모을 때는 light.gg 의 이용 약관을 직접 확인하세요.
- 매니페스트·위시리스트는 서버가 알아서 갱신합니다(매니페스트 3시간마다 버전 확인, 위시리스트 7일). 강제로 다시 만들려면 서버를 끄고 `data/manifest/` 또는 `data/wishlist/` 를 지우세요.

---

## 8. 자주 걸리는 함정

| 증상·상황 | 원인과 해결 |
| --- | --- |
| `config.json 이 없습니다` | `config.example.json` 을 저장소 폴더에 `config.json` 으로 복사하고 값을 채우세요(README 빠른 시작 3번). |
| `openssl 을 찾을 수 없습니다` | 첫 실행에 인증서를 만들 openssl 이 PATH 에 필요. Windows 는 Git for Windows 의 `usr/bin` 을 PATH 에 추가하거나, 아무 곳에서 만든 `cert.pem`/`key.pem` 을 `data/` 에 넣기. |
| 로그인 후 번지가 "redirect_uri mismatch" 류 오류 | 번지 앱의 Redirect URL 이 정확히 `https://localhost:<포트>/callback` 인지(포트 포함, https). |
| 옮기기·장착이 거절됨 | 번지 앱 Scope 에 "Move or equip Destiny gear and other items" 가 없거나, 게임에서 활동 중(장착 제한). 소켓 적용(`InsertSocketPlugFree`)도 같은 권한을 씁니다. Scope 를 바꾼 뒤에는 로그아웃 후 다시 로그인해야 새 토큰에 반영됩니다(확인 필요: 번지가 기존 토큰의 권한을 바로 갱신하는지). |
| **CRLF 줄바꿈** | 저장소의 거의 모든 텍스트 파일(`.py`, `.js`, `.css`, `.html`, `.md`, `catalog.json`)이 CRLF 입니다. 편집기·AI 도구가 LF 로 바꾸면 diff 가 파일 전체로 커집니다. 기존 줄바꿈을 유지하세요. `catalog.json` 은 `catalog_lib.dump_catalog` 가 CRLF 로 씁니다. 저장소에 `.gitattributes` 는 없으니 git 의 `core.autocrlf` 설정에 따라 체크아웃 결과가 다를 수 있습니다. |
| 매니페스트 필드를 추가했는데 반영이 안 됨 | `d2/manifest.py` 의 **`FORMAT` 을 올리세요.** 형식 번호가 같으면 저장된 `web-ko-<FORMAT>.json` 을 그대로 씁니다. 올리면 다음 시작 때 다시 만들고(1분 안팎, 메모리 사용 증가) 옛 파일은 지웁니다. `tests/test_manifest11.py` 등 형식 테스트도 확인. |
| "요청이 너무 많습니다" / 한동안 갱신이 멈춤 | 앱 자체 제한(`server.py` 의 `LIMITS`) 또는 번지 제한. 번지가 제한 코드를 주면 전체 호출을 30초~10분 멈춥니다(`bungie._throttle`). 폴링 주기를 줄이려면 `--poll`(로컬 최소 10, 호스팅 최소 20). |
| 화면이 통째로 안 뜸 | JS import 경로 오타나 문법 오류. 브라우저 콘솔 + `node --check`. `test_css_clash` 의 import 검사도 돌려 보세요. |
| 인라인 스타일이 적용 안 됨 | CSP `style-src 'self'`. `style="..."`/`innerHTML` 대신 `el.style.setProperty()` 와 DOM 생성(`util.js` 의 `h()`)을 쓰세요. |
| 테스트 8개 skipped | 실제 슬림 매니페스트·위시리스트(`data/`)가 없어서입니다. 정상. 받으려면 `python server.py --prepare`. |
| 한글이 깨지거나 `UnicodeEncodeError` | 테스트·스크립트 실행 시 `PYTHONIOENCODING=utf-8`. |
| 호스팅에서 재시작하면 로그아웃됨 | `data/` 가 휘발성 디스크에 있거나 `cryptography` 가 없어 토큰을 메모리에만 둔 경우. |
| 다른 PC 의 브라우저로 접속이 안 됨 | 로컬 모드는 127.0.0.1 전용(의도). 호스팅 모드를 쓰세요. |
