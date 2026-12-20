"""데스티니 가디언즈 분대 현황 웹앱 (표준 라이브러리만으로 동작)

로컬 모드:   python destiny/web/server.py            ->  https://localhost:7777/   (127.0.0.1 전용)
호스팅 모드: python destiny/web/server.py --hosted   ->  0.0.0.0:$PORT 평문 HTTP (TLS 는 앞단 프록시가 처리)
준비만:      python destiny/web/server.py --prepare  ->  매니페스트·위시리스트를 미리 받아 두고 끝낸다

옵션: --port N  --poll 20  --no-local-owner  --data <폴더>

- API 키·시크릿·토큰은 서버 안에만 있고 브라우저로 나가지 않는다.
- 호스팅 모드의 설정은 환경 변수로만 받는다 (README 의 "Render 에 올리기" 참고).
"""
import argparse, collections, gzip, hashlib, http.cookies, json, os, queue, shutil, ssl, subprocess, sys, threading, time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WEB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, WEB)
if "--data" in sys.argv[:-1]:                 # d2 모듈이 경로를 잡기 전에 정해야 한다
    os.environ["D2_DATA"] = os.path.abspath(sys.argv[sys.argv.index("--data") + 1])
from d2 import actions, auth as auth_mod, best, builds, bungie, codex, dimcheck, hub as hub_mod, judge, lightgg, manifest, model, sockets, wishlist  # noqa: E402

STATIC = os.path.join(WEB, "static")
CERT = os.path.join(bungie.DATA, "cert.pem")
KEY = os.path.join(bungie.DATA, "key.pem")
LOOPBACK = ("127.0.0.1", "::1", "localhost")
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml",
                ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json"}
CSP = ("default-src 'self'; img-src 'self' https://www.bungie.net data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
COOKIE_FLAGS = "Path=/; HttpOnly; Secure; SameSite=Lax"
INVITE_TTL = 90 * 86400
# 요청 제한: (횟수, 초)
LIMITS = {"api": (240, 60), "act": (40, 60), "auth": (20, 60), "inv": (10, 60), "inv-all": (60, 60)}

AUTH = None
HUB = None
ARGS = None
HOSTED = False
PUBLIC = None            # 호스팅 모드의 공개 주소 (urlparse 결과)
_print_lock = threading.Lock()


def log(msg):
    with _print_lock:
        try:
            print(time.strftime("%H:%M:%S"), msg, flush=True)
        except UnicodeEncodeError:
            print(time.strftime("%H:%M:%S"), msg.encode("ascii", "replace").decode(), flush=True)


class RateLimit:
    """키별 미닫이 창 요청 제한 (메모리)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.hits = {}
        self.swept = 0

    def ok(self, kind, key, count=True):
        limit, window = LIMITS[kind]
        now = time.time()
        with self.lock:
            if now - self.swept > 120:
                self.swept = now
                self.hits = {k: q for k, q in self.hits.items() if q and now - q[-1] < 600}
            q = self.hits.setdefault((kind, key), collections.deque())
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            if count:
                q.append(now)
            return True

    def add(self, kind, key):
        with self.lock:
            self.hits.setdefault((kind, key), collections.deque()).append(time.time())


RL = RateLimit()
_action_locks = collections.defaultdict(threading.Lock)


def ensure_cert():
    """로컬 HTTPS 용 자체 서명 인증서 (번지 앱의 리디렉션 주소가 https://localhost:7777/callback 이라 필요)."""
    if os.path.exists(CERT) and os.path.exists(KEY):
        return
    os.makedirs(bungie.DATA, exist_ok=True)
    exe = shutil.which("openssl")
    if not exe:
        sys.exit("openssl 을 찾을 수 없습니다. Git for Windows 의 openssl 을 PATH 에 넣거나 data/cert.pem, data/key.pem 을 직접 만들어 주세요.")
    cmd = [exe, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825", "-keyout", KEY, "-out", CERT,
           "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"]
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    r = subprocess.run(cmd, capture_output=True, env=env)
    if r.returncode != 0 or not os.path.exists(CERT):
        sys.exit("인증서 생성 실패: " + r.stderr.decode(errors="replace")[-300:])
    log("[tls] 자체 서명 인증서를 만들었습니다 (data/cert.pem)")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 120                     # 말 없는 연결이 스레드를 붙잡지 않게
    server_version = "d2web"
    sys_version = ""

    # ---------- 공통 ----------
    def log_message(self, fmt, *args):      # 쿼리 문자열(code=, invite= 등)이 로그에 남지 않게 기본 로그를 끈다
        pass

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (ssl.SSLError, ConnectionError, TimeoutError, OSError):
            self.close_connection = True

    def _cookie(self, name):
        try:
            c = http.cookies.SimpleCookie(self.headers.get("Cookie") or "")
            return c[name].value if name in c else None
        except http.cookies.CookieError:
            return None

    def _ip(self):
        """요청 제한용 주소. 프록시 헤더는 호스팅 모드에서만 믿는다."""
        if HOSTED:
            xff = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            if xff:
                return xff[:64]
        return self.client_address[0]

    def _invited(self):
        return not HOSTED or AUTH.invite_cookie_ok(self._cookie("d2inv"))

    def _user(self):
        if not self._invited():
            return None
        return AUTH.session_user(self._cookie("d2sid"))

    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", headers=None, cache="no-store", gz=None):
        """gz: body 를 미리 gzip 으로 눌러 둔 것 (큰 응답을 요청마다 다시 누르지 않게). 받는 쪽이 gzip 을 받으면 그것을 보낸다."""
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        elif isinstance(body, str):
            body = body.encode()
        h = {"Content-Type": ctype, "Cache-Control": cache, "X-Content-Type-Options": "nosniff",
             "Referrer-Policy": "no-referrer", "Content-Security-Policy": CSP}
        if HOSTED:
            h["Strict-Transport-Security"] = "max-age=31536000"
        # 로컬 모드에는 HSTS 를 넣지 않는다: 포트가 아니라 호스트(localhost) 전체에 걸려 다른 로컬 서버를 막을 수 있다.
        if len(body) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or "") and \
                not ctype.startswith(("font/", "image/png")):
            body = gz if gz is not None else gzip.compress(body, 5)
            h["Content-Encoding"] = "gzip"
            h["Vary"] = "Accept-Encoding"
        h.update(headers or {})
        self.send_response(code)
        for k, v in h.items():
            if isinstance(v, list):
                for x in v:
                    self.send_header(k, x)
            else:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _redirect(self, to, cookies=None):
        self._send(302, b"", headers={"Location": to, **({"Set-Cookie": cookies} if cookies else {})})

    def _err(self, code, msg, extra=None):
        self._send(code, dict(extra or {}, error=msg))

    def _limited(self, kind, key):
        if RL.ok(kind, key):
            return False
        self._send(429, {"error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}, headers={"Retry-After": "30"})
        return True

    def _host_ok(self):
        hosts = {(self.headers.get("Host") or "").lower()}
        if HOSTED:      # 프록시가 원래 호스트를 X-Forwarded-Host 로 넘기는 경우
            hosts.add((self.headers.get("X-Forwarded-Host") or "").split(",")[0].strip().lower())
        return bool(hosts & self.server.allowed_hosts)

    def _same_origin_post(self):
        """CSRF 방지: 같은 출처 + 사용자 지정 헤더."""
        origin = self.headers.get("Origin")
        if origin:
            o = urllib.parse.urlparse(origin)
            if o.netloc.lower() not in self.server.allowed_hosts or (HOSTED and o.scheme != PUBLIC.scheme):
                return False
        return self.headers.get("X-D2") == "1"

    def _is_local(self):
        """이 PC 에서 직접 연 요청인지. 터널·프록시를 거친 요청은 로컬 주소에서 오더라도 로컬로 보지 않는다."""
        if HOSTED or self.client_address[0] not in LOOPBACK:
            return False
        if (self.headers.get("Host") or "").lower() not in self.server.allowed_hosts:
            return False
        return not any(self.headers.get(k) for k in ("X-Forwarded-For", "Forwarded", "X-Real-IP", "CF-Connecting-IP",
                                                     "X-Forwarded-Host", "Via"))

    def _session_cookie(self, sid):
        return f"d2sid={sid}; {COOKIE_FLAGS}; Max-Age={auth_mod.SESSION_TTL}"

    def _body_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 16384:
                return None
            j = json.loads(self.rfile.read(n) or b"{}")
            return j if isinstance(j, dict) else None
        except (ValueError, OSError):
            return None

    # ---------- 라우팅 ----------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        path, q = u.path, urllib.parse.parse_qs(u.query)
        if path == "/healthz":
            return self._send(200, b"ok", "text/plain")
        if not self._host_ok():
            return self._send(421, b"bad host", "text/plain")
        if HOSTED and (self.headers.get("X-Forwarded-Proto") or "https").split(",")[0].strip() == "http":
            return self._send(301, b"", headers={"Location": PUBLIC.geturl().rstrip("/") + path})
        try:
            if path in ("/", "/index.html"):
                if HOSTED and "invite" in q:
                    return self._invite(q["invite"][0])
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path == "/favicon.ico":
                return self._send(204)
            if path in ("/auth/login", "/callback"):
                if self._limited("auth", self._ip()):
                    return
                if not self._invited():
                    return self._redirect("/?err=invite")
                return self._login() if path == "/auth/login" else self._callback(q)
            if path == "/api/me":
                return self._me()
            if path.startswith("/api/"):
                mid = self._user()
                if not mid:
                    return self._err(401, "로그인이 필요합니다")
                if path != "/api/events" and self._limited("api", mid):
                    return
                HUB.touch(mid)
                if path == "/api/defs":
                    return self._defs()
                if path == "/api/roster":
                    return self._send(200, {"roster": HUB.roster(mid), "me": mid})
                if path.startswith("/api/player/"):
                    p = HUB.player_payload(path.rsplit("/", 1)[1], mid)
                    return self._send(200, p) if p else self._err(404, "인벤토리 불러오는 중")
                if path == "/api/armor":
                    return self._armor(mid, q)
                if path == "/api/builds":
                    return self._builds(mid, q)
                if path == "/api/build":
                    return self._build(mid, q)
                if path == "/api/item":
                    return self._item(mid, q)
                if path == "/api/codex":          # 도감 목록 (계정과 무관: 매니페스트·카탈로그·light.gg 파일)
                    return self._codex()
                if path == "/api/find":           # 무기 이름 검색 (계정과 무관한 매니페스트 자료)
                    return self._send(200, {"rows": lightgg.find((q.get("q") or [""])[0][:40], HUB.M)})
                if path == "/api/events":
                    return self._events(mid)
            self._err(404, "없는 주소")
        except (BrokenPipeError, ConnectionError, ssl.SSLError):
            self.close_connection = True
        except bungie.BungieError as e:
            log(f"[http] {path}: {e.status}")
            self._err(502, "번지 서버 연결 실패, 다시 시도")

    def do_POST(self):
        if not self._host_ok():
            return self._send(421, b"bad host", "text/plain")
        if not self._same_origin_post():
            return self._err(403, "허용되지 않은 요청")
        path = urllib.parse.urlparse(self.path).path
        body = self._body_json()
        if body is None:
            return self._err(400, "잘못된 요청")
        gone = f"d2sid=; {COOKIE_FLAGS}; Max-Age=0"
        try:
            if path.startswith("/auth/") and self._limited("auth", self._ip()):
                return
            if path == "/auth/local":
                if not AUTH.local_owner() or not self._is_local():
                    return self._err(403, "이 PC 에서만 쓸 수 있습니다")
                mid = AUTH.add_local_user()
                HUB.force(mid)
                return self._send(200, {"ok": True}, headers={"Set-Cookie": self._session_cookie(AUTH.new_session(mid))})
            if path == "/auth/paste" and not HOSTED:
                code, state = auth_mod.parse_callback(str(body.get("url") or ""))
                return self._finish_login(code, state, as_json=True)
            if path == "/auth/logout":
                mid = self._user()
                if mid and HOSTED:
                    AUTH.forget(mid)            # 호스팅 모드: 로그아웃하면 그 사용자의 토큰과 세션을 모두 지운다
                    HUB.force()
                AUTH.end_session(self._cookie("d2sid"))
                return self._send(200, {"ok": True}, headers={"Set-Cookie": gone})
            mid = self._user()
            if not mid:
                return self._err(401, "로그인이 필요합니다")
            if path == "/auth/forget":
                AUTH.forget(mid)
                AUTH.end_session(self._cookie("d2sid"))
                HUB.force()
                return self._send(200, {"ok": True}, headers={"Set-Cookie": gone})
            if self._limited("api", mid):
                return
            HUB.touch(mid)
            if path == "/api/refresh":
                now, last = time.time(), self.server.__dict__.setdefault("last_force", {})
                wait = 5 - (now - last.get(mid, 0))     # 사용자마다 5초에 한 번
                if wait <= 0:
                    last[mid] = now
                    HUB.force(mid)
                return self._send(200, {"ok": True, "wait": max(0, round(wait, 1))})
            if path in ("/api/action/move", "/api/action/loadout"):
                return self._action(mid, path, body)
            if path == "/api/dimcheck":         # DIM 로드아웃 주소를 풀어 빌드와 비교 (네트워크 없이, 계정과 무관)
                b = next((x for x in builds.resolved(HUB.M)["builds"] if x["id"] == str(body.get("build") or "")[:80]), None)
                if not b:
                    return self._err(404, "없는 빌드")
                try:
                    lo = dimcheck.parse(str(body.get("text") or ""))
                except dimcheck.DimError as e:
                    return self._err(400, str(e))
                return self._send(200, dimcheck.compare(b, lo, HUB.M))
            self._err(404, "없는 주소")
        except bungie.BungieError as e:
            log(f"[http] {path}: {e.status}")
            self._err(502, actions.ERR.get(e.status, "번지 서버 연결 실패, 다시 시도"))

    # ---------- 정적 파일 ----------
    def _static(self, rel):
        full = os.path.normpath(os.path.join(STATIC, rel))
        ext = os.path.splitext(full)[1].lower()
        if not full.startswith(STATIC + os.sep) or ext not in STATIC_TYPES or not os.path.isfile(full):
            return self._err(404, "없는 파일")
        st = os.stat(full)
        etag = f'"{int(st.st_mtime)}-{st.st_size}"'
        if self.headers.get("If-None-Match") == etag:
            return self._send(304, b"", STATIC_TYPES[ext], {"ETag": etag}, cache="no-cache")
        with open(full, "rb") as f:
            data = f.read()
        cache = "public, max-age=31536000, immutable" if ext == ".woff2" else "no-cache"
        self._send(200, data, STATIC_TYPES[ext], {"ETag": etag}, cache=cache)

    # ---------- 초대 링크·로그인 ----------
    def _invite(self, code):
        ip = self._ip()
        if not RL.ok("inv", ip, count=False) or not RL.ok("inv-all", "*", count=False):
            return self._send(429, "요청이 너무 많습니다. 잠시 후 다시 시도하세요.", "text/plain; charset=utf-8",
                              headers={"Retry-After": "60"})
        if not AUTH.invite_code_ok(code):
            RL.add("inv", ip)
            RL.add("inv-all", "*")
            return self._redirect("/?err=invite")
        self._redirect("/", f"d2inv={AUTH.invite_value()}; {COOKIE_FLAGS}; Max-Age={INVITE_TTL}")

    def _login(self):
        state = AUTH.new_state()
        self._redirect(bungie.authorize_url(state), f"d2st={state}; {COOKIE_FLAGS}; Max-Age={auth_mod.STATE_TTL}")

    def _callback(self, q):
        if q.get("error"):
            return self._redirect("/?err=denied")
        self._finish_login((q.get("code") or [None])[0], (q.get("state") or [None])[0])

    def _finish_login(self, code, state, as_json=False):
        def fail(tag, http=400):
            return self._err(http, tag) if as_json else self._redirect("/?err=" + tag)
        if not code or not state or state != self._cookie("d2st") or not AUTH.use_state(state):
            return fail("state")
        try:
            mid = AUTH.complete_login(code)
        except bungie.BungieError as e:
            log(f"[login] 실패: {e.status}")
            return fail("nodestiny" if e.status == "NoDestiny" else "bungie", 502)
        HUB.force(mid)
        cookies = [self._session_cookie(AUTH.new_session(mid)), f"d2st=; {COOKIE_FLAGS}; Max-Age=0"]
        log("[login] 로그인 완료")
        if as_json:
            return self._send(200, {"ok": True}, headers={"Set-Cookie": cookies})
        self._redirect("/", cookies)

    def _me(self):
        invited = self._invited()
        mid = self._user()
        lo = AUTH.local_owner() if self._is_local() else None
        user = None
        if mid:
            user = next((u for u in AUTH.public_users() if u["mid"] == mid), None)
            user = {"mid": mid, "name": user["name"]} if user else None
        me = {"user": user, "hosted": HOSTED, "invited": invited, "local": {"name": lo["name"]} if lo else None}
        if invited:
            me.update(ready=HUB.ready, bootError=HUB.boot_error, poll=HUB.poll_s)
        self._send(200, me)

    # ---------- 데이터 ----------
    def _defs(self):
        if not HUB.ready:
            return self._err(503, HUB.boot_error or "인벤토리 불러오는 중")
        M = HUB.M
        etag = '"' + hashlib.sha1(str(M.get("version")).encode()).hexdigest()[:16] + '"'
        if self.headers.get("If-None-Match") == etag:
            return self._send(304, b"", headers={"ETag": etag}, cache="no-cache")
        body = {k: M[k] for k in ("stats", "statGroups", "classes", "damage", "buckets", "socketCats", "sets")}
        body.update(armorStats=model.ARMOR_STATS, statKeys=judge.STAT_KEYS, weaponBuckets=model.WEAPON_BUCKETS,
                    armorBuckets=model.ARMOR_BUCKETS, subclassBucket=model.B_SUBCLASS,
                    wishlist={"title": HUB.wl.title, "rolls": HUB.wl.count, "at": int(HUB.wl.loaded_at)},
                    version=M.get("version"))
        self._send(200, body, headers={"ETag": etag}, cache="no-cache")

    def _codex(self):
        """도감 목록. 매니페스트·카탈로그·light.gg 파일이 그대로면 만들어 둔 bytes(원본·gzip)를 그대로 보낸다 (ETag 로 304)."""
        if not HUB.ready:
            return self._err(503, HUB.boot_error or "인벤토리 불러오는 중")
        body, gz, etag = codex.listing_bytes(HUB.M)
        if self.headers.get("If-None-Match") == etag:
            return self._send(304, b"", headers={"ETag": etag}, cache="no-cache")
        self._send(200, body, headers={"ETag": etag}, cache="no-cache", gz=gz)

    def _target(self, viewer, q):
        """쿼리의 mid, cid 가 볼 수 있는 플레이어의 캐릭터인지 확인."""
        mid = (q.get("mid") or [""])[0]
        cid = (q.get("cid") or [""])[0]
        p, snap = HUB.snap_for(mid, viewer)
        if not snap or snap.get("public") or cid not in snap["chars"]:
            return None, None, None
        return p, snap, cid

    def _armor(self, viewer, q):
        p, snap, cid = self._target(viewer, q)
        if not snap:
            return self._err(404, "캐릭터 없음")
        w = judge.parse_weights((q.get("w") or [""])[0])
        auto = w is None
        if auto:
            w = judge.auto_weights(snap, cid)
        M = HUB.M
        profs = builds.profiles(snap, M, cid, w)
        verdicts = judge.judge_armor(snap, M, cid, profs)
        self._send(200, {"mid": p.mid, "cid": cid, "version": p.version, "weights": w, "auto": auto,
                         "verdicts": verdicts, "rec": judge.recommend(snap, M, cid, w),
                         "profiles": [{"id": x["id"], "name": x["name"]} for x in profs],
                         "infuse": judge.infusion(snap, M, cid, verdicts,
                                                  builds.weapon_names(M, snap["chars"][cid]["cls"]))})

    def _builds(self, viewer, q):
        p, snap, cid = self._target(viewer, q)
        if not snap:
            return self._err(404, "캐릭터 없음")
        self._send(200, dict(builds.listing(snap, HUB.M, cid), mid=p.mid, cid=cid, version=p.version))

    def _build(self, viewer, q):
        p, snap, cid = self._target(viewer, q)
        if not snap:
            return self._err(404, "캐릭터 없음")
        guard = (q.get("lo") or ["1"])[0] != "0"       # 게임 내 로드아웃에 저장된 방어구는 건드리지 않는다 (기본)
        b = builds.analyze((q.get("id") or [""])[0], snap, HUB.M, HUB.wl, cid, guard)
        if not b:
            return self._err(404, "없는 빌드")
        b.update(mid=p.mid, version=p.version)
        if b.get("equip") and p.mid == viewer:
            b["steps"] = actions.plan_loadout(snap, HUB.M, b["cid"], b["equip"])
            # 소켓(개조 부품·하위 직업 구성) 변경 계획. 화면에서 체크를 끄면 보내지 않는다
            want = builds.socket_wants(b["id"], snap, HUB.M, b["cid"], guard)
            b["steps"] += sockets.plan_steps(snap, HUB.M, b["cid"], b["equip"], want)
            # 출처에 유물 구성이 없는 빌드(artAuto)의 유물 단계는 auto 표시: 화면이 기본으로 꺼 둔다 (앱이 고른 유물을 묻지 않고 끼우지 않는다)
            b["steps"] += [dict(s, auto=1) if b.get("artAuto") else s for s in sockets.artifact_steps(snap, HUB.M, b["cid"], want)]
        self._send(200, b)

    def _item(self, viewer, q):
        p, snap, cid = self._target(viewer, q)
        if not snap:
            return self._err(404, "캐릭터 없음")
        iid = (q.get("id") or [""])[0]
        if iid:                 # 보유한 장비 하나(인스턴스)를 1위 롤·1위 방어구와 비교. 이 플레이어의 스냅샷에서만 찾는다
            it = snap["items"].get(iid)
            d = best.detail(it, snap, HUB.M, HUB.wl, cid, judge.parse_weights((q.get("w") or [""])[0])) if it else None
            if not d:
                return self._err(404, "없는 장비")
            d.update(mid=p.mid, version=p.version)
            return self._send(200, d)
        h = (q.get("h") or [""])[0]
        # mode: 빌드 화면에서 열었을 때 그 빌드의 모드. 특성 풀의 추천 표시를 빌드 용도(PvE/PvP)에 맞춘다
        mode = {"pve": "PvE", "gambit": "PvE", "crucible": "PvP", "ironbanner": "PvP"}.get((q.get("mode") or [""])[0])
        d = builds.item_detail(h, snap, HUB.M, HUB.wl, cid, mode) if h.isdigit() and len(h) <= 12 else None
        if not d:
            return self._err(404, "없는 장비")
        # 도감 값(획득처 판본별 줄, 플레이버 글, 세트·고유 효과, 종결 롤, 같이 쓰면 좋은 무기): 계정과 무관해 codex 가 메모해 둔 것
        d.update(mid=p.mid, cid=cid, version=p.version, codex=codex.detail(int(h), HUB.M, HUB.wl, mode))
        self._send(200, d)

    # ---------- 옮기기·장착 (자기 아이템만) ----------
    def _action(self, mid, path, body):
        if self._limited("act", mid):
            return
        lock = _action_locks[mid]
        if not lock.acquire(timeout=20):
            return self._err(409, "앞선 작업이 아직 진행 중입니다.")
        mv = None
        try:
            mv = actions.Mover(HUB, mid, HUB.M)
            if path.endswith("/move"):
                iid, to = str(body.get("id") or ""), str(body.get("to") or "")
                it = mv.item(iid)
                old_loc, was_pm = it["loc"], bool(it.get("pm"))
                undo = None
                if body.get("equip"):
                    prev = next((x for x in mv.snap["items"].values()
                                 if x["b"] == it["b"] and x["loc"] == to and x.get("eq") and x["id"] != iid), None)
                    mv.equip(iid, to)
                    if prev and mv.steps:
                        undo = {"id": prev["id"], "to": to, "equip": True}
                else:
                    mv.move(iid, to)
                    if mv.steps and not was_pm:
                        undo = {"id": iid, "to": old_loc}
                text = mv.steps[-1]["text"] if mv.steps else "이미 그 자리에 있습니다."
                return self._send(200, {"ok": True, "steps": mv.steps, "text": text, "undo": undo})
            cid = str(body.get("cid") or "")
            ids = [str(x) for x in (body.get("items") or [])][:12]
            if cid not in mv.snap["chars"] or not ids:
                return self._err(400, "잘못된 요청")
            failed = mv.loadout(cid, ids)
            if (body.get("sockets") or body.get("artifact")) and body.get("build"):
                # 장착을 마친 뒤 개조 부품·하위 직업 구성을 끼운다. 목표는 서버가 빌드 id 로 다시 만든다 (요청의 해시를 믿지 않는다)
                want = builds.socket_wants(str(body["build"])[:80], mv.snap, HUB.M, cid, body.get("guard") is not False)
                if want and body.get("sockets") and not mv.stopped:
                    failed += mv.apply_sockets(cid, ids, want)
                if want and body.get("artifact") and not mv.stopped:
                    failed += mv.apply_artifact(cid, want)
            done = sum(1 for s in mv.steps if s["ok"] and not s.get("skip"))
            self._send(200, {"ok": not failed, "steps": mv.steps, "failed": failed,
                             "text": f"빌드 장착: {done}단계 완료" + (f", {len(failed)}건 실패" if failed else "")})
        except actions.ActionError as e:
            self._err(409, e.message, {"steps": e.steps})
        finally:
            lock.release()
            HUB.force(mid)

    def _events(self, mid):
        cid, q = HUB.subscribe(mid)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            self.wfile.write(b"retry: 3000\n\n" + HUB._msg("roster", HUB.roster(mid)))
            self.wfile.flush()
            while cid in HUB.clients:
                try:
                    msg = q.get(timeout=15)
                except queue.Empty:
                    msg = b": hb\n\n"
                self.wfile.write(msg)
                self.wfile.flush()
                HUB.touch(mid)
        except (BrokenPipeError, ConnectionError, ssl.SSLError, OSError):
            pass
        finally:
            HUB.unsubscribe(cid)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 64

    def handle_error(self, request, client_address):   # TLS 핸드셰이크 실패(인증서 경고 등)로 콘솔이 지저분해지지 않게
        pass


def hosted_env():
    """호스팅 모드에 필요한 환경 변수 확인. 값은 출력하지 않는다."""
    global PUBLIC
    missing = [k for k in ("BUNGIE_API_KEY", "BUNGIE_CLIENT_ID", "BUNGIE_CLIENT_SECRET", "INVITE_CODE", "TOKEN_KEY",
                           "PUBLIC_URL") if not os.environ.get(k)]
    if missing:
        sys.exit("호스팅 모드에 필요한 환경 변수가 없습니다: " + ", ".join(missing))
    if len(os.environ["INVITE_CODE"]) < 16 or len(os.environ["TOKEN_KEY"]) < 24:
        sys.exit("INVITE_CODE 는 16자 이상, TOKEN_KEY 는 24자 이상이어야 합니다.")
    PUBLIC = urllib.parse.urlparse(os.environ["PUBLIC_URL"].strip().rstrip("/"))
    if PUBLIC.scheme != "https" or not PUBLIC.netloc or PUBLIC.path not in ("", "/"):
        sys.exit("PUBLIC_URL 은 https://호스트 형식이어야 합니다 (경로 없이).")


def main():
    global AUTH, HUB, ARGS, HOSTED
    ap = argparse.ArgumentParser(description="데스티니 분대 현황 웹앱")
    ap.add_argument("--hosted", action="store_true", help="호스팅 모드 (환경 변수 설정, 프록시 뒤 평문 HTTP)")
    ap.add_argument("--prepare", action="store_true", help="매니페스트·위시리스트만 미리 받고 끝낸다")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--poll", type=int, default=20, help="번지 폴링 주기(초). 로컬 최소 10, 호스팅 최소 20")
    ap.add_argument("--no-local-owner", action="store_true", help="이 PC 의 기존 로그인(sync.py) 쓰기 끄기")
    ap.add_argument("--data", default="", help="데이터 폴더 (기본 destiny/web/data)")
    ap.add_argument("--host", default="", help=argparse.SUPPRESS)
    ARGS = ap.parse_args()
    HOSTED = ARGS.hosted
    bungie.configure(hosted=HOSTED)
    if HOSTED:
        hosted_env()
    elif ARGS.host not in ("", "127.0.0.1", "localhost"):
        sys.exit("로컬 모드는 127.0.0.1 전용입니다. 외부 공개는 --hosted 와 README 의 'Render 에 올리기'를 따르세요.")
    try:
        bungie.cfg()
    except bungie.BungieError as e:
        sys.exit(e.message)
    os.makedirs(bungie.DATA, exist_ok=True)
    if ARGS.prepare:
        M = manifest.load(log=log)
        wishlist.Wishlist(M["items"]).ensure_files(log)
        log("[prepare] 완료")
        return
    port = ARGS.port or (int(os.environ.get("PORT") or 10000) if HOSTED else 7777)
    host = ARGS.host or ("0.0.0.0" if HOSTED else "127.0.0.1")
    if not HOSTED:
        ensure_cert()
    AUTH = auth_mod.Auth(local_owner=not ARGS.no_local_owner, hosted=HOSTED)
    HUB = hub_mod.Hub(AUTH, ARGS.poll, log, scoped=HOSTED)
    try:
        srv = Server((host, port), Handler)
    except OSError:
        sys.exit(f"포트 {port} 을(를) 열 수 없습니다. 이미 실행 중인지 확인해 주세요.")
    if HOSTED:
        srv.allowed_hosts = {PUBLIC.netloc.lower()}
        if not AUTH.encrypted:
            log("[auth] cryptography 패키지가 없어 토큰을 디스크에 쓰지 않고 메모리에만 둡니다 (재시작하면 다시 로그인).")
        log(f"[web] 호스팅 모드: {host}:{port} (공개 주소 {PUBLIC.netloc}, 초대 링크로만 입장)")
    else:
        srv.allowed_hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(CERT, KEY)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
        log(f"[web] https://localhost:{port}/  (127.0.0.1 전용, 끝내려면 Ctrl+C)")
    threading.Thread(target=HUB.boot, daemon=True, name="boot").start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("[web] 종료")


if __name__ == "__main__":
    main()
