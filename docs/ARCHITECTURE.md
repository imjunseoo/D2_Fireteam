# ARCHITECTURE — 분대 현황 / D2 Fireteam 구조

이 문서는 코드를 처음 여는 사람(과 AI 코딩 도구)이 "어디를 고치면 되는지" 빨리 찾게 하려고 씁니다. 모든 내용은 2026-12-20 시점의 코드를 읽고 적었습니다. 코드와 어긋나면 코드가 맞습니다.

- 서버: `server.py` 하나 + `d2/` 패키지. **파이썬 표준 라이브러리만** 씁니다(`cryptography` 는 호스팅 모드 토큰 암호화에만, 없으면 메모리 보관으로 대체).
- 화면: `static/index.html` + `static/js/*.js`(ES 모듈, 번들러 없음) + `static/css/app.css` 한 파일.
- 자료: `builds/*.json`(저장소에 포함), `data/`(실행 중 생김, 비밀 포함, gitignore).

---

## 1. Overview: 프로세스 하나의 구성

```
브라우저 ──HTTPS(로컬) / HTTP(호스팅, 앞단 프록시가 TLS)──▶ server.py (ThreadingHTTPServer)
   │  GET /api/*  POST /api/action/*  SSE /api/events          │
   │                                                             ├─ AUTH = d2.auth.Auth   (사용자·세션·토큰)
   │                                                             ├─ HUB  = d2.hub.Hub     (플레이어 스냅샷, 폴링 스레드, SSE 발행)
   │                                                             │     ├─ HUB.M  = 슬림 매니페스트 (d2.manifest.load)
   │                                                             │     └─ HUB.wl = 위시리스트 (d2.wishlist.Wishlist)
   └──── 이미지: https://www.bungie.net (CSP img-src 로 이것만 허용)
                                                                 └─ 외부 접속: www.bungie.net(API·매니페스트), raw.githubusercontent.com(위시리스트 등)
```

시작 순서 (`server.py` 의 `main()`):

1. 인수 해석 → `bungie.configure(hosted=...)`. 호스팅이면 `hosted_env()` 가 환경 변수 6개(`BUNGIE_API_KEY`, `BUNGIE_CLIENT_ID`, `BUNGIE_CLIENT_SECRET`, `INVITE_CODE`(16자+), `TOKEN_KEY`(24자+), `PUBLIC_URL`(https, 경로 없음))를 검사.
2. `bungie.cfg()` 로 설정 확인(로컬: 저장소 폴더의 `config.json`, 없으면 상위 폴더, 키 `api_key`·`client_id`·`client_secret`).
3. `--prepare` 면 매니페스트·위시리스트만 받고 종료(Render 빌드 단계용).
4. 로컬이면 `ensure_cert()` — `data/cert.pem`·`data/key.pem` 이 없으면 `openssl req -x509 …` 로 만듦(CN=localhost, SAN localhost·127.0.0.1).
5. `Auth`, `Hub` 생성 → `Server((host, port), Handler)`. 로컬은 127.0.0.1:7777 + TLS 1.2 이상으로 소켓을 감쌈, 호스팅은 0.0.0.0:`$PORT`(기본 10000) 평문.
6. `HUB.boot` 를 스레드로 시작(매니페스트·위시리스트 로드 → 폴링 루프 `Hub.run`).

`--data <폴더>` 는 d2 모듈을 import 하기 **전에** `D2_DATA` 환경 변수로 넘깁니다(`bungie.DATA` 가 import 시점에 정해지기 때문).

---

## 2. Request flow: server.py 라우트

`Handler` 의 공통 처리: Host 헤더 검사(`_host_ok`, 421), 호스팅에서 `X-Forwarded-Proto: http` 면 301, 모든 응답에 CSP·nosniff·no-referrer(호스팅은 HSTS), 1KB 넘는 응답 gzip, 요청 로그는 남기지 않음(쿼리의 `code=`·`invite=` 보호).

### GET

| 경로 | 로그인 | 하는 일 → 호출 모듈 |
| --- | --- | --- |
| `/healthz` | 아니오 | `ok` (Host 검사 전에 응답) |
| `/`, `/index.html` | 아니오 | `static/index.html`. 호스팅에서 `?invite=` 가 있으면 `_invite` → 초대 쿠키 `d2inv`(90일) |
| `/static/<경로>` | 아니오 | 정적 파일(확장자 화이트리스트 `STATIC_TYPES`, ETag, woff2 는 1년 캐시) |
| `/auth/login` | 초대 | `AUTH.new_state()` → 번지 OAuth 로 302 (`bungie.authorize_url`) |
| `/callback` | 초대 | `state` 쿠키 대조 → `AUTH.complete_login(code)` → 세션 쿠키 `d2sid` |
| `/api/me` | 아니오 | 로그인 상태, 모드, 준비 여부(`HUB.ready`), 폴링 주기 |
| `/api/defs` | 예 | 매니페스트 중 화면 공통 정의(능력치·직업·속성·칸·세트 등) + 위시리스트 정보. ETag = 매니페스트 버전 |
| `/api/roster` | 예 | `HUB.roster(mid)` — 보이는 플레이어 목록 |
| `/api/player/<mid>` | 예 | `HUB.player_payload` — 스냅샷 전체 + 쓰인 정의(`defs`) |
| `/api/armor?mid&cid&w` | 예 | `judge.parse_weights`/`auto_weights` → `builds.profiles` → `judge.judge_armor`, `judge.recommend`, `judge.infusion` |
| `/api/builds?mid&cid` | 예 | `builds.listing` — 그 직업의 빌드 목록(잠금 사유 포함) |
| `/api/build?mid&cid&id&lo` | 예 | `builds.analyze` + 본인이면 `actions.plan_loadout`, `builds.socket_wants`, `sockets.plan_steps`, `sockets.artifact_steps` (장착 계획) |
| `/api/item?mid&cid&id&w` | 예 | 보유 장비 하나: `best.detail` (1위와 비교, 업그레이드) |
| `/api/item?mid&cid&h&mode` | 예 | 장비 정의 하나: `builds.item_detail` + `codex.detail` (도감 상세) |
| `/api/codex` | 예 | `codex.listing_bytes` — 도감 목록(미리 눌러 둔 gzip, ETag) |
| `/api/find?q` | 예 | `lightgg.find` — 무기 이름 검색. 지금 `static/js` 에서는 부르지 않습니다(도감 목록으로 흡수됨) |
| `/api/events` | 예 | SSE. `HUB.subscribe` → `roster`/`patch`/`tick`/`reload` 이벤트, 15초마다 하트비트 |

### POST (모두 같은 출처 `Origin` + `X-D2: 1` 헤더 필수, 본문 JSON 16KB 이하)

| 경로 | 하는 일 |
| --- | --- |
| `/auth/local` | 로컬 전용 "이 PC의 기존 로그인"(원작자 환경 전용, 상위 폴더 `tokens.json` + `sync.py` 필요) |
| `/auth/paste` | 로컬 전용. 붙여 넣은 콜백 주소로 로그인 마무리 |
| `/auth/logout` | 세션 종료(호스팅은 토큰까지 삭제) |
| `/auth/forget` | 토큰·세션 삭제(지금 화면에서는 호출하지 않음) |
| `/api/refresh` | 즉시 다시 불러오기(사용자당 5초에 한 번) |
| `/api/action/move` | `actions.Mover.move` / `.equip` (본문 `id`, `to`, `equip`). 되돌리기 정보 `undo` 를 돌려줌 |
| `/api/action/loadout` | 빌드 장착: `Mover.loadout` → (선택) `apply_sockets`, `apply_artifact`. 소켓 목표는 서버가 빌드 id 로 다시 계산(요청의 해시를 믿지 않음) |
| `/api/dimcheck` | DIM 로드아웃 주소/JSON 을 `dimcheck.parse` → `dimcheck.compare` (네트워크 없음) |

요청 제한(`LIMITS`, 메모리 미닫이 창): `api` 240/분(사용자), `act` 40/분, `auth` 20/분(IP), `inv` 10/분(IP, 틀린 초대), `inv-all` 60/분(전체). 옮기기·장착은 사용자당 잠금 하나(`_action_locks`).

---

## 3. d2/ 모듈 (전부)

| 모듈 | 역할 |
| --- | --- |
| `bungie.py` | 번지 API 클라이언트. `cfg()`(로컬: 저장소 폴더 → 상위 폴더 순서로 `config.json`, 호스팅: 환경 변수), `platform()`(X-API-Key + Bearer), `token_request()`, `authorize_url()`, 큰 파일 `download()`·`iter_json_object()`(흘려 읽기). 요청 제한 오류 코드(`THROTTLE_CODES`)나 429 면 `_throttle` 로 30초~10분 전체 정지. 경로 상수 `WEB`(저장소), `ROOT`(상위 폴더), `DATA`(`D2_DATA` 또는 `data/`). |
| `auth.py` | 사용자·세션·토큰 보관(`data/users.json`, `data/sessions.json` 에 세션 id 의 SHA-256). `TOKEN_KEY` + `cryptography` 가 있으면 Fernet 암호화, 호스팅인데 없으면 메모리만. 초대 코드·쿠키(HMAC) 검사, OAuth state, 토큰 갱신. 로컬의 "이 PC의 기존 로그인"은 상위 폴더의 `tokens.json`/`sync.py` 를 씀(없으면 비활성). |
| `hub.py` | 플레이어 상태 보관 + 폴링 스레드 + SSE. 4절 참고. 호스팅(`scoped=True`)에서는 자기 자신과 지금 같은 분대원만 보이게 함. |
| `manifest.py` | 한국어 슬림 매니페스트를 만들고 캐시. 5절 참고. |
| `gamedata.py` | 매니페스트를 만들 때 쓰는 순수 함수(특성 소켓·plug set 정리, 확장팩 필요 여부 판단, 시즌표, 유물 소켓)와, 화면용 계산(`perk_pool`, `expansion`, `season`, `vendors`, `base_stats`, `item_extras`). 워터마크→시즌 표를 DIM `d2-additional-info` 에서 7일마다 받음. |
| `model.py` | 번지 `GetProfile` 응답 → 브라우저용 스냅샷(`build()`). 아이템 행(`id, h, loc, b, eq, pm, pw, sk, ms, st, v, ab …`), 무기는 여기서 `wishlist.judge` 로 판정(`v`)하고 롤 점수(`qs`), 중복 표시. 컴포넌트 목록 `COMPONENTS_FULL`/`COMPONENTS_PUBLIC`, 칸 상수(`WEAPON_BUCKETS`, `ARMOR_BUCKETS`, `ARMOR_STATS`), 판정 순위 `vrank`. |
| `wishlist.py` | DIM 커뮤니티 위시리스트(`voltron.txt`)와 강화 특성 대응표를 7일마다 받아 `data/wishlist/` 에 저장. `judge()` 가 무기 판정 등급(god/great/ok/meh/trash/na)과 이유를 냄, `estimate()`(위시리스트에 없는 무기 추정 판정), `top_rolls()`, `compare_top()`, 걸작 추천(`masterwork*`). |
| `judge.py` | 방어구 판정: 빌드 카탈로그의 모든 빌드(프로필)마다 부위별 순위를 매기고 어느 하나에서라도 상위 `KEEP`(=2) 안이면 분해 아님. 가중치 파싱(`parse_weights`, `priority_weights`, `auto_weights`), 세트 우선 조합(`set_pick`), 추천(`recommend`), 주입 재료(`infusion`). |
| `builds.py` | 빌드 카탈로그(`builds/catalog.json`)를 읽어 영어 이름 → 한국어 이름·아이콘으로 바꾼 `resolved()`(파일·매니페스트가 바뀔 때만 다시 만듦), 목록 `listing()`, 잠금 판단 `locks()`, 인벤토리 분석 `analyze()`, 신뢰도 `trust()`, 장착 목표 `socket_wants()`, 도감 상세 `item_detail()`, 방어구 판정용 `profiles()`. 인벤토리와 무관한 결과(카드·사용법·유물 기본 추천)는 메모(`STATIC_MAX`=96). |
| `farmcard.py` | 무기 파밍 카드: 빌드의 무기 칸 3개마다 "무엇을, 어떤 롤로, 어디서, 못 얻으면 무엇을". 스냅샷 없이 만들고 보유 정보는 `attach_owned()` 가 덧붙임. 도감도 `endgame`(종결 롤)·`acquire`(획득처)·`exotic_perks` 를 씀. |
| `advice.py` | 앱 규칙 조언(외부 통계 없음): 빌드 특징·연계 점수(`features`, `synergy`), 유물 2.0 추천(`artifact`, `fill_slots`), 세트 효과(`set_wants`), 무기 개조 부품(`weapon_mod`, `MOD_RULES`), 기원 특성 순위(`origin_rank`, `ORIGIN_RULES`), 롤 점수(`roll_quality`, `ROLL_PTS`), 비슷한 무기(`equivalents`). |
| `howto.py` | 빌드 사용법 구조: `loop` 글을 문장 단위 단계로(`{영어 이름}` → 구성 요소 토큰), 구성 요소의 게임 속 설명을 역할별 묶음(`groups`)으로. `loop_kind` 판정(app/list/none). |
| `codex.py` | 도감: 전설·경이 무기·방어구 목록(`listing_bytes`, 원본+gzip+ETag 메모)과 장비 상세에 붙이는 계정 무관 값(`detail`: 판본별 획득처, 플레이버, 세트·고유 효과, 종결 롤, 같이 쓰면 좋은 무기 `mates`). |
| `best.py` | 장비검사 "1위와 비교": 무기는 위시리스트 1위 롤과 열 단위 비교(`weapon_best`), 방어구는 같은 부위 1위(`armor_best`). `detail()` 이 `/api/item?id=` 응답을 만들고 업그레이드(`upgrade.detail`)도 붙임. |
| `upgrade.py` | 업그레이드 예상치(읽기 전용 계산): 무기 걸작 후보·단계별 표시값(번지 환산표 `curve`), 원하는 걸작 능력치(`ideal`), 방어구 3.0 원형 비교(`archetypes`, `best_shape`). |
| `actions.py` | 실제 번지 쓰기 호출: `TransferItem`, `EquipItem(s)`, `PullFromPostmaster`, `InsertSocketPlugFree`. `Mover` 가 한 요청 동안 단계(`steps`)를 쌓고 실패 시 `ActionError`. 사전 차단(가득 찬 칸 `BUCKET_ROOM`=9, 다른 직업 장착 등), 번지 오류 → 한국어(`ERR`, `SOCKET_ERR`), `plan_loadout()`(실행 전 계획 문장). |
| `sockets.py` | 빌드 장착의 소켓 계획(번지 호출 없음): 방어구 개조 부품 배치와 에너지(`armor_plan`), 하위 직업 구성(`subclass_plan`), 유물(`artifact_plan`). 소켓 배치는 매니페스트 `sockLayouts`, plug 는 "한국어 이름 + 허용 plug 분류"로 찾음. |
| `dimcheck.py` | DIM 로드아웃 주소(`…/loadouts?loadout=<JSON>`)를 네트워크 없이 풀어 카탈로그 빌드와 비교. `dim.gg` 짧은 링크는 DIM API 키가 필요해 풀지 않고 안내만. |
| `lightgg.py` | `builds/lightgg.json`(light.gg Popular Trait Combos 수집본) 읽기. 무기별 인기 조합(`for_weapon`, `pct_of`, `for_pool`)과 무기 이름 검색(`find`). 서버는 light.gg 에 접속하지 않음. |
| `usage.py` | 무기 사용 기록 통계(`builds/usage.json`, `builds/usage-builds.json`) 집계 규칙과 읽기. 모드 묶기(`mode_table`, `group_of`), 판본 합치기, 표본 부족 기준, 빌드 조합별 무기(`for_build`, `for_view`). 모으기는 `tools/collect_*.py`. |
| `__init__.py` | 빈 파일. |

---

## 4. Snapshot & polling (hub.py)

- `Hub.boot()` → `manifest.load()` + `Wishlist.load()` → `ready=True` → `run()` 스레드. 실패하면 `boot_error` 를 화면에 보이고 20초마다 다시 시도.
- `run()` 루프(1초 간격): 보는 사람이 없으면(SSE 연결 없음, 60초간 요청 없음) 쉼. `_sync_players()` 로 폴링 대상을 맞춤(로그인 사용자 + 그 분대원). 분대원은 스냅샷의 `party`(컴포넌트 1000, 게임 접속 중일 때만)에서 옴.
- 플레이어마다 `poll_s`(로컬 최소 10초, 호스팅 최소 20초, 기본 20) 간격, 손님(로그인 안 한 분대원)은 최소 30초, 실패하면 지수 백오프(최대 180초). `bungie.paused()` 동안은 새 요청을 보내지 않음.
- `_fetch()`: 로그인 사용자는 자기 토큰 + `COMPONENTS_FULL`, 손님은 토큰 없이 `COMPONENTS_PUBLIC`. → `model.build()` → `_apply()`.
- `_apply()`: 이전 스냅샷과 비교해 바뀐 아이템·캐릭터·메타만 `patch` 이벤트로 발행(`from`/`to` 버전), 없으면 `tick`. 방금 옮긴 장비는 `expect()` 로 45초(`PENDING_S`) 동안 번지가 옛 위치를 돌려줘도 우리 결과를 유지.
- 3시간마다 `_check_manifest()`: 번지 매니페스트 버전이 바뀌면 다시 만들고 모든 스냅샷을 비운 뒤 `reload` 이벤트(브라우저가 새로고침). 위시리스트 파일이 7일보다 오래됐으면 다시 받음.
- SSE 연결은 사용자당 `MAX_STREAMS`=3.

---

## 5. Manifest: 다운로드·슬림 형식·캐시 (manifest.py)

- `load()`: `/Destiny2/Manifest/` 로 버전 확인 → `data/manifest/version-<FORMAT>.json` 의 `version`·`format` 이 같고 `web-ko-<FORMAT>.json` 이 있으면 그 파일을 읽음. 아니면 `_build()` 로 새로 만듦. 버전 확인이 실패해도 저장본이 있으면 그것을 씀.
- `_build()`: 한국어 `jsonWorldComponentContentPaths["ko"]` 의 표를 받음. 100MB 넘는 `DestinyInventoryItemDefinition` 은 디스크로 받아 `iter_json_object` 로 한 항목씩 읽음(메모리 작은 서버용). 영어 이름은 `en` 표에서 `items[h]["e"]` 로 붙임(로컬 모드는 상위 폴더 `manifest/slim-en.json` 이 있으면 그것을 먼저 씀 — 없으면 내려받음).
- **`FORMAT = 12`**: 슬림 파일의 형식 번호. 슬림 파일에 넣는 필드를 바꾸면 **반드시 올려야** 기존 사용자의 저장본이 다시 만들어집니다. 저장 후 더 낮은 번호의 옛 파일은 `_cleanup_old()` 가 지움. `tools/catalog_lib.manifest_path()` 는 가장 높은 번호의 파일을 찾음.
- 슬림 매니페스트(`M`)의 주요 키: `items`(해시 → 짧은 키 객체), `sockLayouts`, `plugSets`, `modSets`, `artifacts`, `stats`, `statGroups`, `mwCurve`, `seasons`, `classes`, `damage`, `buckets`, `socketCats`, `sets`, `vendors`, `expansions`, `version`, `w2s`(워터마크→시즌).
- `items[h]` 의 짧은 키(일부): `n` 이름, `e` 영어 이름, `i` 아이콘, `t` 종류 이름, `tt` 등급(6=경이, 5=전설, 3=강화 특성 판별에도 씀), `it` itemType(2 방어구, 3 무기, 16 하위 직업, 19 plug), `b` 칸(bucket), `c` 직업, `st` 하위 종류, `w` 워터마크, `src` 획득처 문구, `fl` 플레이버, `a` 탄약, `dm` 속성, `ps` 특성 소켓, `wm` 무기 개조 부품 plug set, `pc` plug 분류, `d` 설명, `iv` 투자 능력치, `ec` 개조 부품 에너지, `cap` 상의 조각 칸, `sl` 소켓 배치 번호, `rq` 필요한 확장팩. 정확한 목록은 `_slim_item()` 과 `_build()` 를 보세요.
- 실행 중에는 메모리의 `_cache` 하나만 씀(같은 버전이면 다시 읽지 않음).

---

## 6. 판정·빌드 계산 한눈에

| 기능 | 입력 | 계산 | 출력(어디로) |
| --- | --- | --- | --- |
| 무기 판정 | 사본의 특성 소켓 | `wishlist.judge` (연계 조합 = 큐레이터 2명 이상 + 갓롤 표기 또는 30% 이상 동의, `_strength`) | 스냅샷 아이템의 `v` → 타일 표시, 카드 |
| 방어구 판정 | 능력치 6종(`ab`) | `judge.judge_armor` (빌드 프로필마다 `score = Σ 능력치×가중치`, 상위 `KEEP`) | `/api/armor` 의 `verdicts` |
| 빌드 분석 | 카탈로그 빌드 + 스냅샷 | `builds.analyze` (슬롯별 최고점·보유 대체, 방어구 조합, 파밍 카드, 사용법, 신뢰도, 조언) | `/api/build` |
| 파밍 카드 | 빌드 + 매니페스트 + 위시리스트 + 사용 통계 + light.gg | `farmcard.cards` → `attach_owned` | `/api/build` 의 `cards` |
| 도감 | 매니페스트 + 카탈로그 + light.gg | `codex.listing_bytes`, `codex.detail` | `/api/codex`, `/api/item?h=` 의 `codex` |
| 사용 통계 | `builds/usage*.json` | `usage.for_view`, `usage.weapon` | 빌드·도감 화면의 "실사용 통계" |
| light.gg | `builds/lightgg.json` | `lightgg.for_weapon`, `pct_of` | 파밍 카드·도감 "많이 쓰는 조합" |

---

## 7. Front-end module map (static/js)

진입점은 `index.html` → `js/main.js`(type=module). 화면 전환은 해시 주소입니다: (빈 값)=분대 현황, `#inspect`, `#recommend`, `#build/<빌드 id>`(`#build/user`=내 설정), `#tidy`, `#codex`, `#item/<해시>`. 탭과 보기 칸의 대응은 `main.js` 의 `VIEWS`. 모든 요청은 `util.js` 의 `api()`(POST 면 `X-D2: 1` 자동)로 갑니다.

| 파일 | 그리는 것 / 역할 | 부르는 API |
| --- | --- | --- |
| `main.js` | 시작점: 로그인 화면(`gate`), 앱 껍데기(상단 바·탭·판정 칩·검색), 해시 라우팅(`setView`), 단축키(1·G·R·T·F·I·/·Esc) | `/api/me`, `/api/defs`, `/api/roster`, `/auth/local`, `/auth/paste`, `/auth/logout` |
| `store.js` | 상태 `S`, 이벤트(`on`/`emit`), 플레이어 로드·SSE 연결(`connect`)과 `patch` 적용, 빌드·아이템 응답 캐시(스냅샷 버전 기준), 방어구 가중치(`localStorage` `d2w:<mid>:<cid>`) | `/api/player/<mid>`, `/api/armor`, `/api/builds`, `/api/build`, `/api/item`, `/api/events`(EventSource), `/api/me` |
| `util.js` | DOM 도우미 `h()`, `api()`, 아이콘·판정 이름표(`V_LABEL`), 접기·애니메이션 도우미(`reveal`, `enterView`, `headIn`, `entering`). CSP 때문에 style 은 CSSOM 으로만 | — |
| `party.js` | 분대 현황: 플레이어마다 한 열(캐릭터·장착·소지품·보관함), 바뀐 칸만 다시 그림 | `/api/refresh` |
| `tile.js` | 아이템 타일(아이콘·전투력·판정 표시), 검색·판정 필터(`applyFilter`) | — |
| `card.js` | 게임 속 툴팁 모양 아이템 카드(능력치 막대, 특성 줄, 판정 블록). 툴팁·장비검사가 같이 씀 | — |
| `tooltip.js` | 타일 위 카드 툴팁, 특성 설명 버튼 툴팁 | — |
| `loadout.js` | 장비 검사 화면(`#inspect`): 무기 왼쪽·방어구 오른쪽, 부위별 보유 장비 펼침 목록 | (store 경유) |
| `inspect.js` | 장비검사 상세 모달(`<dialog id="inspect">`): 판정·이유, 비교 패널, 옮기기 줄 | (store 경유) |
| `best.js` | "1위와 비교" 패널 | `/api/item?id=`(`loadBest`) |
| `compare.js` | "착용 장비와 비교" 패널 | — |
| `upgrade.js` | 업그레이드 블록(단계별 능력치, 원하는 걸작·원형) | — (best/item 응답 사용) |
| `actions.js` | 옮기기·장착: 우클릭 메뉴, 끌어다 놓기, 결과 알림과 되돌리기, 빌드 장착 실행 | `/api/action/move`, `/api/action/loadout` |
| `inventory.js` | 상단 바 오른쪽 "내 인벤토리" 창(본인 장비만) | `/api/refresh` |
| `recommend.js` | 빌드 화면 조립: 목록(`#recommend`)과 상세(`#build/<id>`), 내 설정(`#build/user`), 장착 계획 화면 | `/api/builds`, `/api/build`, `/api/armor`(store 경유) |
| `buildlist.js` | 빌드 목록의 필터·정렬·묶기·행(상태 `sessionStorage` `d2bl`, 즐겨찾기 `localStorage` `d2fav`) | — |
| `farm.js` | 무기 파밍 가이드(카드) | `/api/item?h=`(특성 전체 보기 때) |
| `howto.js` | 사용법(번호 단계 + 역할별 표) | — |
| `trust.js` | 신뢰도 요약 줄·상세(출처 종류 이름 `SOURCE_KIND`) | — |
| `advice.js` | 빌드·무기 조언 조각(개조 부품·유물·세트·기원 특성·롤 점수·비슷한 무기·DIM 대조) | `/api/dimcheck` |
| `usage.js` | 무기 사용 기록 조각 | — |
| `pool.js` | 특성 풀·목표 조합 조각(item·farm 공용) | — |
| `codex.js` | 도감 목록(`#codex`): 구획 탭·필터·정렬·카드 그리드(상태 `sessionStorage` `d2cx`) | `/api/codex` |
| `item.js` | 도감 상세(`#item/<해시>`): 획득처·보유 사본·종결 롤·같이 쓰면 좋은 무기·이 장비를 쓰는 빌드·특성 풀·기본 능력치 | `/api/item?h=`(`loadItem`) |
| `tidy.js` | 정리(`#tidy`): 주입 도우미, 중복 장비 | (store 경유) |
| `bg.js` | 배경 별밭 canvas(`#sky`), 움직임 줄이기 존중 | — |

화면 문구는 전부 JS·파이썬 코드 안에 한국어로 직접 적혀 있습니다(별도 번역 파일 없음).

---

## 8. CSS 구조 (static/css/app.css, 한 파일 약 1,700줄)

1. 머리 주석(디자인 의도), `@font-face`(Pretendard).
2. **`:root` 토큰** (20~117행 부근):
   - 바탕·글자: `--color-paper`, `--color-paper-2/3`, `--color-card`, `--color-ink`, `--color-ink-2`, `--color-muted`, `--color-rule`, `--color-accent`, `--color-focus`, `--color-error` 등(oklch).
   - 등급색 `--tier-exotic/legendary/rare/uncommon/common`, 걸작 `--mw`.
   - 속성색 `--el-kinetic/arc/solar/void/stasis/strand/prismatic`.
   - 판정색 `--v-god/great/ok/meh/trash/na`.
   - 글꼴 `--font-body`, 글자 크기 `--text-2xs`~`--text-3xl`, 간격 `--space-3xs`~`--space-xl`.
   - 움직임 `--ease-*`, `--dur-*`, `--stagger`, 모서리 `--r-*`(전부 0), z-index `--z-*`, 타일 크기 `--tile-eq/inv/vault`, 상단 바 높이 `--bar-h`.
3. 기본 요소 초기화, `.vh`(화면 밖 텍스트).
4. 화면별 구획(주석 `/* ---------- 이름 ---------- */`): backdrop, top bar, sign-in, party, item tile, 옮기기 메뉴·알림, tooltip, inspector, recommend, 빌드 카탈로그, 최고점·파밍 목록, 획득 경로, 정리, 장비 검사 화면, 1위와 비교, 빌드 조언, 업그레이드, 내 인벤토리, 빌드 상세 개편(신뢰도·파밍 가이드·사용법), 빌드 목록, 도감 목록, 도감 상세.
5. `/* ===== 색과 움직임 v3 ... */`(1443행 부근부터): 화면별 색 `body[data-view="party|inspect|recommend|tidy|codex"] { --view-c: … }`, 카드 속성 띠, 상세 머리, 로딩 반짝임.
6. `/* ===== 데스티니 문법 ... */`: 글로우 없음·흰 1px 테두리·각진 모서리 고정 규칙, 터치 화면 예외.

`tests/test_css_clash.py` 와 `tests/test_codex.py` 가 이 규칙들 일부(고정 높이 클래스와 겹침 금지, `@keyframes` 는 transform·opacity·filter·clip-path 만, `backdrop-filter` 금지, 글로우 금지, `prefers-reduced-motion`, `content-visibility`)를 정적으로 검사합니다.

---

## 9. builds/ 데이터 파일과 형식

모두 저장소에 포함되고 서버는 **읽기만** 합니다(파일이 바뀌면 mtime 을 보고 다시 읽음, 서버 재시작 불필요).

### builds/catalog.json — 빌드 카탈로그

최상위: `{"version": 1, "updated": "YYYY-MM-DD", "note": "...", "builds": [ ... ]}` (선택적으로 최상위 `item_requires`). 파일 모양은 `tools/catalog_lib.dump_catalog()` 기준: **들여쓰기 1칸, 한글 그대로(ensure_ascii=False), CRLF 줄바꿈, 파일 끝 줄바꿈 없음**. 도구로 저장하면 이 모양이 유지됩니다.

빌드 하나의 필드(README "카탈로그 파일" 표가 자세함):

| 필드 | 필수 | 내용 |
| --- | --- | --- |
| `id` | 예 | 고유 문자열(주소 `#build/<id>`, `[\w.-]{1,80}`) |
| `mode` | 예 | `pve` / `crucible` / `gambit` / `ironbanner` (`builds.MODES`) |
| `class` | 예 | `hunter` / `titan` / `warlock` |
| `element` | 예 | `arc` / `solar` / `void` / `stasis` / `strand` / `prismatic` (prismatic 이면 `requires` 에 `final_shape` 필수) |
| `name`, `summary`, `loop` | 예 | 한국어 문장. `{영어 이름}` 자리표시자는 한국어 이름으로 바뀌고 뒤의 조사도 맞춰짐 |
| `good` | 예 | 태그 목록(한국어) |
| `stats`, `stats_note` | 예 | 능력치 우선순위(`health` `melee` `grenade` `super` `class` `weapons`)와 근거. 비우면 `stats_note` 에 이유 |
| `exotics` | 예 | `[{"en": "경이 방어구 영어 이름"}]` |
| `exotic_weapons`, `weapons`, `traits` | 예 | 영어 이름 목록. 경이 무기는 `exotic_weapons` 에만, 같은 무기 중복 금지 |
| `super`, `class_ability`, `melee`, `grenade` | 대부분 | 하위 직업 능력(영어 이름). 그 하위 직업 소켓에 실제로 들어갈 수 있는 종류여야 함 |
| `aspects`, `fragments` | 예 | 상·조각(영어). 조각 수가 상이 주는 칸을 넘으면 `issues` 표시 필요 |
| `mods` | 거의 | `{"helmet": [...], "arms": [...], "chest": [...], "legs": [...], "class": [...]}` 방어구 개조 부품(영어) |
| `requires`, `part_requires` | 예 / 선택 | 필요한 확장팩(`final_shape`, `edge_of_fate`, `renegades`) |
| `sources` | 예 | `[{"title", "url"(https), "date"(YYYY-MM-DD), "author", "kind"}]`. `kind`: `mobalytics`, `builders.gg`, `video`, `DIM`, `guide`, `secondary`, `official`, `usage` (mobalytics 는 `favorites` 도) |
| `unverified` | 예 | 확인하지 못한 점(한국어 문장 목록) |
| `loop_kind` | 예 | `app` / `list` / `none` — `catalog_lib.loop_kind(b)` 와 같아야 함 |
| `loop_src` | 선택 | `"creator"` (제작자 메모를 옮긴 글) |
| `prov` | 선택 | 근거 표시. 허용 값: `mods`: source/app, `stats`: source/app/estimate, `mode`: source/app, `artifact`: source/app/mixed, `comp`: app, `weapons`: app, `exotics`: usage |
| `set` | 선택 | 방어구 세트 `{"세트 해시": 착용 개수}` |
| `artifact` | 선택 | `{"h": 유물 해시, "perks": [영어 특성 이름 7개]}` |
| `old` | 선택 | 가장 최근 출처 날짜가 `LAST_SEASON`(2025-07-15) 이전이면 `true`, 아니면 키 없음 |
| `partial`, `issues` | 선택 | `issues = [{"k": 종류, "msg": 한국어 한 줄(중괄호 금지), "moved"?}]`. 있으면 `partial: true` 이고 `unverified` 에 `"구성 확인 필요: " + msg` 가 있어야 함 |
| `verified` | 선택 | 카탈로그를 출처와 대조한 날짜 |
| `verify` | 선택 | `{"dim": {"date", "url"(https://dim.gg/…, sources 에 있어야 함), "ok": [...], "diff": [{"k","catalog","dim"}], "more"?}}` — `tools/dim_verify.py` 가 씀 |
| `weapon_traits` | 선택 | `{"무기 영어 이름": ["특성 영어 이름", …]}` |
| `moba_tags` | 선택 | mobalytics 태그 |

규칙을 지키는 곳: `tests/test_catalog.py`(28개)와 `tools/catalog_lib.py`. 매니페스트가 없으면 게임 데이터 대조 5개(`CatalogAgainstGameData`)는 건너뜁니다. 자세한 수정 절차는 docs/CUSTOMIZING.md.

### builds/lightgg.json

`{"source": "light.gg", "collected": "YYYY-MM-DD", "url": "https://www.light.gg/db/items/{h}/", "note": "...", "items": {"<아이템 해시>": {"copies": "117.5K+", "combos": [["3열 영어 이름", "4열 영어 이름", 비율%], ...]}}}`. 손으로(브라우저로) 모은 자료이며 이 저장소에 수집 도구는 없습니다.

### builds/usage.json (tools/collect_usage.py 가 씀)

`{"version": 1, "source": "Bungie API PostGameCarnageReport", "from", "to", "collected", "sampled", "reports", "skipped", "missing", "modes": {"pve"|"crucible"|"gambit": {"matches", "entries", "kills", "slotEntries": {칸 해시: 수}, "slotKills": {...}, "w": {"무기 해시": [참가 기록 수, 처치 수]}}}}`. 플레이어 이름·ID·보고서 번호는 저장하지 않음.

### builds/usage-builds.json (tools/collect_builds.py 가 씀)

`{"version": 1, "source", "from", "to", "collected", "reports", "modes": {모드: {"tried", "failed", "private", "changed", "odd", "counted", "delay", "combos": {"<직업 번호>|<속성>|<경이 해시 또는 *>": {"n": 사람 수, "w": {"무기 해시": [수, {"특성 해시": 수}]}}}}}}`. 5명 미만 조합은 싣지 않음(`usage.publishable`). 세부 키 의미는 `d2/usage.py` 확인 필요.

### data/ (gitignore, 실행 중 생김)

`users.json`, `sessions.json`, `cert.pem`, `key.pem`, `manifest/web-ko-<FORMAT>.json`, `manifest/version-<FORMAT>.json`, `manifest/watermark-to-season.json`, `wishlist/voltron.txt`, `wishlist/trait-to-enhanced-trait.json`, 도구의 이어하기 상태(`usage-state.json`, `usage-builds-state.json`). **비밀(토큰)이 들어 있으니 공유·커밋 금지.**

---

## 10. Tests overview

실행: `PYTHONIOENCODING=utf-8 python -m unittest discover -s tests` (저장소 폴더에서). 전부 네트워크 없이 돌고(번지 호출은 가짜 함수), 데이터 폴더는 임시 폴더(`D2_DATA`)를 씁니다. 2026-12-20 기준 337개, 그중 8개는 실제 슬림 매니페스트·위시리스트가 `data/` 에 있어야 돌고 없으면 건너뜁니다(한 번 `python server.py --prepare` 를 돌리면 생김 — 단 `config.json` 필요).

| 파일 | 보는 것 |
| --- | --- |
| `test_app.py` (58) | 호스팅 모드 보이는 범위, 초대 코드·쿠키, 토큰 보관, 옮기기·장착 호출 순서와 사전 차단, 요청 제한 |
| `test_sockets.py` (45) | 소켓 적용: plug 찾기, 개조 부품 배치·에너지, 상·조각 순서, 요청 본문, 거절 처리 |
| `test_howto.py` (34) | 사용법 구조화 |
| `test_catalog.py` (28) | 카탈로그 모드·출처·정합성, `catalog_fix`·`dim_verify` 도구, 모드별 롤·유물 |
| `test_advice.py` (27) | 유물 2.0, 세트 우선 방어구, 무기 개조 부품, 기원 특성, 롤 점수, 비슷한 무기, DIM 대조 |
| `test_farmcard.py` (27) | 무기 파밍 카드와 비슷한 무기의 열별 판정 |
| `test_integrate.py` (21) | 빌드 분석 통합(캐릭터 없음·빈 스냅샷·4개 모드) |
| `test_codex.py` (20) | 도감 목록·상세, `/api/codex`(로그인·gzip·304), 화면 정적 검사(탭·주소·CSP·높이) |
| `test_manifest11.py` (18) | 슬림 매니페스트 형식(상·조각 설명, 경이 고유 효과, 옛 형식 파일 정리) |
| `test_gamedata.py` (17) | 특성 풀, 확장팩 필요 판단, 획득처 물려받기, 시즌·기본 능력치, 1위 롤 비교 |
| `test_usage.py` (17) | 사용 기록 집계(모드 분류, 판본 합치기, 표본 기준, 개인 정보 미저장) |
| `test_upgrade.py` (13) | 업그레이드 예상치, 원하는 걸작, 원형 비교 |
| `test_css_clash.py` (11) | CSS·JS 정적 검사: 고정 높이 충돌, import 대상 존재, 인라인 style/innerHTML 금지, 낱말 통일, 움직임·디자인 규칙 |
| `test_lightgg.py` (3) | light.gg 파일 읽기 |

JS 는 테스트 러너가 없습니다. 문법 확인은 `node --check static/js/<파일>.js` 로 합니다(Node 22 이상이면 ES 모듈 문법을 자동 인식).
