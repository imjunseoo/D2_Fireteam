"""Bungie API 클라이언트 (표준 라이브러리만). 비밀값(API 키·시크릿·토큰)은 절대 로그/응답에 넣지 않는다.

설정을 읽는 곳
- 로컬 모드: 저장소 폴더(없으면 상위 폴더)의 config.json (읽기만)
- 호스팅 모드(--hosted): 환경 변수 BUNGIE_API_KEY, BUNGIE_CLIENT_ID, BUNGIE_CLIENT_SECRET 만. 파일은 읽지 않는다.
"""
import gzip, json, os, threading, time, urllib.error, urllib.parse, urllib.request

BASE = "https://www.bungie.net"
WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # destiny/web
ROOT = os.path.dirname(WEB)                                        # destiny (로컬 모드에서만 쓴다)
DATA = os.environ.get("D2_DATA") or os.path.join(WEB, "data")
# 로컬 모드 설정: 저장소 폴더의 config.json 을 먼저, 없으면 상위 폴더의 config.json
CFG_PATH = next((p for p in (os.path.join(WEB, "config.json"), os.path.join(ROOT, "config.json")) if os.path.exists(p)),
                os.path.join(WEB, "config.json"))
UA = "d2-fireteam/0.2"
HOSTED = False

# 번지가 "요청이 너무 많다"고 답하는 오류 코드. 이때는 전체 호출을 잠시 멈춘다.
THROTTLE_CODES = {31, 32, 33, 35, 36, 37, 38, 51, 1672}

_cfg = None
_cfg_lock = threading.Lock()
_pause_until = 0.0


class BungieError(Exception):
    def __init__(self, status, message, http=0, code=0, throttle=0):
        super().__init__(f"{status}: {message}")
        self.status, self.message, self.http, self.code, self.throttle = status, message, http, code, throttle


def configure(hosted=False):
    """서버 시작 때 한 번 부른다."""
    global HOSTED, _cfg
    HOSTED = bool(hosted)
    _cfg = None


def cfg():
    global _cfg
    with _cfg_lock:
        if _cfg is None:
            if HOSTED:
                c = {"api_key": os.environ.get("BUNGIE_API_KEY"), "client_id": os.environ.get("BUNGIE_CLIENT_ID"),
                     "client_secret": os.environ.get("BUNGIE_CLIENT_SECRET")}
                if not all(c.values()):
                    raise BungieError("NoConfig", "환경 변수 BUNGIE_API_KEY, BUNGIE_CLIENT_ID, BUNGIE_CLIENT_SECRET 이 필요합니다")
            else:
                try:
                    with open(CFG_PATH, encoding="utf-8") as f:
                        c = json.load(f)
                except OSError:
                    raise BungieError("NoConfig", "config.json 이 없습니다 (config.example.json 을 복사해 저장소 폴더에 두세요)")
                if not all(c.get(k) for k in ("api_key", "client_id", "client_secret")):
                    raise BungieError("BadConfig", "config.json 에 api_key, client_id, client_secret 이 필요합니다")
            _cfg = c
        return _cfg


def paused():
    """번지 요청 제한 때문에 쉬어야 하는 남은 초 (없으면 0)."""
    return max(0.0, _pause_until - time.time())


def _throttle(seconds):
    global _pause_until
    _pause_until = max(_pause_until, time.time() + max(30, min(int(seconds or 0), 600)))


def _open(req, timeout):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return body
    except urllib.error.HTTPError as e:
        body = e.read()
        if e.headers.get("Content-Encoding") == "gzip":
            try:
                body = gzip.decompress(body)
            except OSError:
                pass
        try:
            j = json.loads(body)
        except ValueError:
            if e.code == 429:
                _throttle(60)
                raise BungieError("Throttled", "요청 제한", e.code)
            raise BungieError(f"HTTP{e.code}", "번지 서버 응답 오류", e.code)
        code = j.get("ErrorCode") or 0
        if code in THROTTLE_CODES or e.code == 429:
            _throttle(j.get("ThrottleSeconds"))
            raise BungieError("Throttled", "요청 제한", e.code, code, j.get("ThrottleSeconds") or 0)
        raise BungieError(j.get("ErrorStatus") or j.get("error") or f"HTTP{e.code}",
                          j.get("Message") or j.get("error_description") or "", e.code, code)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise BungieError("Network", type(e).__name__)


def raw_get(url, timeout=180):
    """번지 정적 콘텐츠(매니페스트 등) 또는 외부 공개 파일."""
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": UA})
    return _open(req, timeout)


def download(url, path, timeout=600):
    """큰 파일을 메모리에 올리지 않고 디스크로 받는다 (gzip 은 풀어서 저장)."""
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            src = gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r
            with open(path, "wb") as f:
                while True:
                    chunk = src.read(1 << 18)
                    if not chunk:
                        break
                    f.write(chunk)
    except urllib.error.HTTPError as e:
        raise BungieError(f"HTTP{e.code}", "내려받기 실패", e.code)
    except (urllib.error.URLError, TimeoutError, OSError, EOFError) as e:
        raise BungieError("Network", type(e).__name__)


def iter_json_object(path, chunk=1 << 20):
    """{"키": 값, ...} 모양의 큰 JSON 파일을 한 항목씩 읽는다 (전체를 메모리에 올리지 않는다)."""
    dec = json.JSONDecoder()
    ws = " \t\r\n"
    with open(path, encoding="utf-8") as f:
        buf, pos, eof = f.read(chunk), 0, False

        def fill():
            nonlocal buf, pos, eof
            more = f.read(chunk)
            if not more:
                eof = True
            buf, pos = buf[pos:] + more, 0

        pos = buf.index("{") + 1
        while True:
            while True:
                while pos < len(buf) and buf[pos] in ws + ",":
                    pos += 1
                if pos < len(buf):
                    break
                if eof:
                    return
                fill()
            if buf[pos] == "}":
                return
            while True:
                try:
                    key, j = dec.raw_decode(buf, pos)
                    while buf[j] in ws:
                        j += 1
                    if buf[j] != ":":
                        raise ValueError("':' 없음")
                    j += 1
                    while buf[j] in ws:
                        j += 1
                    val, end = dec.raw_decode(buf, j)
                    if end >= len(buf) and not eof:
                        raise IndexError          # 값이 버퍼 끝에서 잘렸을 수 있다
                    break
                except (ValueError, IndexError):
                    if eof:
                        raise BungieError("BadJson", "매니페스트 파일이 깨졌습니다")
                    fill()
            pos = end
            yield key, val


def platform(path, access_token=None, body=None, timeout=45):
    if paused():
        raise BungieError("Throttled", "요청 제한")
    c = cfg()
    h = {"X-API-Key": c["api_key"], "Accept-Encoding": "gzip", "User-Agent": UA}
    if access_token:
        h["Authorization"] = "Bearer " + access_token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    j = json.loads(_open(urllib.request.Request(BASE + "/Platform" + path, data=data, headers=h), timeout))
    code = j.get("ErrorCode") or 0
    if code in THROTTLE_CODES:
        _throttle(j.get("ThrottleSeconds"))
        raise BungieError("Throttled", "요청 제한", 200, code, j.get("ThrottleSeconds") or 0)
    if code != 1:
        raise BungieError(j.get("ErrorStatus"), j.get("Message"), 200, code)
    return j["Response"]


def token_request(form):
    c = cfg()
    form = dict(form, client_id=c["client_id"], client_secret=c["client_secret"])
    req = urllib.request.Request(
        BASE + "/platform/app/oauth/token/", data=urllib.parse.urlencode(form).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded", "X-API-Key": c["api_key"],
                 "User-Agent": UA})
    t = json.loads(_open(req, 45))
    if "access_token" not in t:
        raise BungieError("TokenError", "토큰 발급 실패")
    now = time.time()
    return {"access_token": t["access_token"], "refresh_token": t.get("refresh_token"),
            "access_expires_at": now + t.get("expires_in", 3600) - 60,
            "refresh_expires_at": now + t.get("refresh_expires_in", 0) - 60,
            "bnet_id": str(t.get("membership_id") or "")}


def authorize_url(state):
    # 돌아올 주소는 번지 앱 등록 정보에 적힌 Redirect URL 하나로 정해진다 (요청에 넣지 않는다).
    return BASE + "/ko/OAuth/Authorize?" + urllib.parse.urlencode(
        {"client_id": cfg()["client_id"], "response_type": "code", "state": state})
