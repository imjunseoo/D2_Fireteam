"""사용자·세션·토큰 저장 (서버 쪽에만 보관, 브라우저로 절대 보내지 않는다).

저장: data/users.json  (사용자별 번지 토큰)
      data/sessions.json (세션 id 의 SHA-256 -> 사용자)
토큰 암호화: TOKEN_KEY 환경 변수와 cryptography 패키지가 있으면 Fernet 으로 암호화해 저장한다.
  - 호스팅 모드인데 cryptography 가 없으면 토큰을 디스크에 쓰지 않고 메모리에만 둔다.
  - 로컬 모드에서 둘 중 하나라도 없으면 예전처럼 data/ 아래 파일에 그대로 둔다 (이 PC 전용).
로컬 모드에서 이 PC 주인의 기존 로그인(destiny/tokens.json)은 sync.py 의 함수로만 다룬다 (직접 수정하지 않음).
호스팅 모드에서는 destiny/config.json, tokens.json, sync.py 를 전혀 건드리지 않는다.
"""
import base64, hashlib, hmac, json, os, secrets, sys, threading, time, urllib.parse
from . import bungie

USERS = os.path.join(bungie.DATA, "users.json")
SESSIONS = os.path.join(bungie.DATA, "sessions.json")
LOCAL_TOK = os.path.join(bungie.ROOT, "tokens.json")
SESSION_TTL = 30 * 86400
STATE_TTL = 600


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def _fernet(key):
    """TOKEN_KEY -> Fernet. cryptography 가 없거나 키가 없으면 None."""
    if not key:
        return None
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        return None
    try:
        return Fernet(key.encode())
    except ValueError:        # Fernet 형식이 아닌 문자열이면 SHA-256 으로 32바이트 키를 만든다
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


class Auth:
    def __init__(self, local_owner=True, hosted=False):
        self.lock = threading.RLock()
        self.hosted = hosted
        self.users = _load(USERS, {})          # mid -> user
        self.sessions = _load(SESSIONS, {})    # sha256(sid) -> {mid, at}
        self.states = {}                       # state -> created
        self.local_enabled = local_owner and not hosted
        self._sync_lock = threading.Lock()
        self._refresh_locks = {}
        self._mem = {}                         # 디스크에 쓰지 않는 토큰 (호스팅 + 암호화 불가일 때)
        key = os.environ.get("TOKEN_KEY") or ""
        self.fernet = _fernet(key)
        self.encrypted = self.fernet is not None
        self._invite = (os.environ.get("INVITE_CODE") or "") if hosted else ""
        self._sign = hashlib.sha256(("d2-invite:" + key).encode()).digest()

    # ---------- 초대 링크 (호스팅 모드) ----------
    def invite_value(self):
        """초대 쿠키에 넣는 값. INVITE_CODE 가 바뀌면 값도 바뀌어 예전 쿠키가 모두 무효가 된다."""
        return hmac.new(self._sign, ("invite:" + self._invite).encode(), hashlib.sha256).hexdigest()

    def invite_code_ok(self, code):
        return bool(self._invite) and hmac.compare_digest(str(code or "").encode(), self._invite.encode())

    def invite_cookie_ok(self, value):
        return bool(self._invite) and hmac.compare_digest(str(value or "").encode(), self.invite_value().encode())

    # ---------- 토큰 보관 ----------
    def _tokens(self, u):
        if u.get("tokens"):
            return u["tokens"]
        if u.get("tok") and self.fernet:
            try:
                return json.loads(self.fernet.decrypt(u["tok"].encode()))
            except Exception:      # 키가 바뀌었거나 파일이 손상됨 -> 다시 로그인하게 한다
                return None
        return self._mem.get(u["mid"])

    def _set_tokens(self, u, tok):
        u.pop("tokens", None)
        u.pop("tok", None)
        self._mem.pop(u["mid"], None)
        if tok is None:
            return
        if self.fernet:
            u["tok"] = self.fernet.encrypt(json.dumps(tok).encode()).decode()
        elif self.hosted:
            self._mem[u["mid"]] = tok
        else:
            u["tokens"] = tok

    # ---------- 이 PC 의 기존 로그인 ----------
    def local_owner(self):
        """tokens.json 에서 비밀이 아닌 계정 정보만 읽는다."""
        if not self.local_enabled:
            return None
        t = _load(LOCAL_TOK, None)
        if not t or not t.get("destiny_membership_id"):
            return None
        return {"mid": str(t["destiny_membership_id"]), "mtype": t.get("membership_type"),
                "name": t.get("display_name") or "수호자"}

    def _local_access_token(self):
        if not self.local_enabled:
            raise bungie.BungieError("Reauth", "다시 로그인 필요")
        with self._sync_lock:
            if bungie.ROOT not in sys.path:
                sys.path.insert(0, bungie.ROOT)
            try:
                import sync  # destiny/sync.py: 토큰 갱신·저장을 그쪽 코드에 맡긴다
                return sync.access_token(sync.cfg())["access_token"]
            except SystemExit as e:
                raise bungie.BungieError("LocalAuth", str(e))
            except (KeyError, OSError, ValueError):
                raise bungie.BungieError("LocalAuth", "tokens.json 을 읽을 수 없음")

    # ---------- 사용자 ----------
    def add_local_user(self):
        lo = self.local_owner()
        if not lo:
            return None
        with self.lock:
            u = self.users.get(lo["mid"]) or {"mid": lo["mid"], "added": time.time()}
            u.update(mtype=lo["mtype"], name=lo["name"], local=True)
            self.users[lo["mid"]] = u
            _save(USERS, self.users)
        return lo["mid"]

    def complete_login(self, code):
        """OAuth code -> 토큰 -> 데스티니 계정 확인 -> 사용자 저장. mid 를 돌려준다."""
        tok = bungie.token_request({"grant_type": "authorization_code", "code": code})
        m = bungie.platform("/User/GetMembershipsForCurrentUser/", tok["access_token"])
        dms = m.get("destinyMemberships") or []
        if not dms:
            raise bungie.BungieError("NoDestiny", "데스티니 가디언즈 계정이 없습니다")
        primary = m.get("primaryMembershipId")
        pick = next((d for d in dms if d["membershipId"] == primary), None) or \
            next((d for d in dms if d.get("applicableMembershipTypes")), dms[0])
        mid = str(pick["membershipId"])
        with self.lock:
            u = self.users.get(mid) or {"mid": mid, "added": time.time()}
            u.update(mtype=pick["membershipType"],
                     name=pick.get("bungieGlobalDisplayName") or pick.get("displayName") or "수호자")
            self._set_tokens(u, tok)
            self.users[mid] = u
            _save(USERS, self.users)
        return mid

    def forget(self, mid):
        with self.lock:
            u = self.users.get(mid)
            if not u:
                return
            self._set_tokens(u, None)
            if not u.get("local") or self.hosted:
                del self.users[mid]         # (로컬 모드의 이 PC 주인은 목록에 남고 sync.py 토큰으로 계속 동작)
            self.sessions = {k: v for k, v in self.sessions.items()
                             if v["mid"] != mid or (u.get("local") and not self.hosted)}
            _save(USERS, self.users)
            _save(SESSIONS, self.sessions)

    def access_token(self, mid):
        with self.lock:
            u = self.users.get(mid)
            if not u:
                raise bungie.BungieError("NoUser", "로그인 정보 없음")
            tok = self._tokens(u)
            lk = self._refresh_locks.setdefault(mid, threading.Lock())
        local = bool(u.get("local")) and self.local_enabled
        if not tok:
            if local:
                return self._local_access_token()
            raise bungie.BungieError("Reauth", "다시 로그인 필요")
        with lk:
            with self.lock:
                cur = self.users.get(mid)
                tok = (cur and self._tokens(cur)) or tok
            if time.time() < tok["access_expires_at"]:
                return tok["access_token"]
            if time.time() >= tok.get("refresh_expires_at", 0) or not tok.get("refresh_token"):
                if local:
                    return self._local_access_token()
                raise bungie.BungieError("Reauth", "다시 로그인 필요")
            try:
                new = bungie.token_request({"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
            except bungie.BungieError as e:
                if e.http in (400, 401) and local:
                    return self._local_access_token()
                if e.http in (400, 401):
                    raise bungie.BungieError("Reauth", "다시 로그인 필요")
                raise
            with self.lock:
                if mid in self.users:
                    self._set_tokens(self.users[mid], new)
                    _save(USERS, self.users)
            return new["access_token"]

    def public_users(self):
        with self.lock:
            return [{"mid": u["mid"], "mtype": u.get("mtype"), "name": u.get("name")} for u in self.users.values()]

    # ---------- 세션 ----------
    @staticmethod
    def _h(sid):
        return hashlib.sha256(sid.encode()).hexdigest()

    def new_session(self, mid):
        sid = secrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            self.sessions = {k: v for k, v in self.sessions.items() if now - v["at"] < SESSION_TTL}
            self.sessions[self._h(sid)] = {"mid": mid, "at": now}
            _save(SESSIONS, self.sessions)
        return sid

    def session_user(self, sid):
        if not sid:
            return None
        with self.lock:
            s = self.sessions.get(self._h(sid))
            if not s or time.time() - s["at"] > SESSION_TTL or s["mid"] not in self.users:
                return None
            return s["mid"]

    def end_session(self, sid):
        if not sid:
            return
        with self.lock:
            if self.sessions.pop(self._h(sid), None):
                _save(SESSIONS, self.sessions)

    # ---------- OAuth state ----------
    def new_state(self):
        st = secrets.token_urlsafe(24)
        with self.lock:
            now = time.time()
            self.states = {k: v for k, v in self.states.items() if now - v < STATE_TTL}
            self.states[st] = now
        return st

    def use_state(self, st):
        with self.lock:
            t = self.states.pop(st, None)
        return bool(t and time.time() - t < STATE_TTL)


def parse_callback(url_or_query):
    """붙여 넣은 콜백 주소(또는 쿼리)에서 code, state 를 꺼낸다."""
    s = url_or_query.strip()
    q = urllib.parse.urlparse(s).query if "?" in s else s
    d = urllib.parse.parse_qs(q)
    return (d.get("code") or [None])[0], (d.get("state") or [None])[0]
