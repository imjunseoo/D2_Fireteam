"""플레이어 상태 보관 + 번지 폴링 + 변경분(diff)만 SSE 로 밀어 주기.

보이는 범위 (scoped=True, 호스팅 모드): 로그인한 사용자는 자기 자신과 "지금 같은 분대"에 있는 사람만 본다.
분대원 중 이 서버에 로그인한 사람은 전체 인벤토리, 로그인하지 않은 사람은 공개 정보(장착 장비)만.
서버에 로그인한 전체 사용자 목록은 어디에도 내보내지 않는다.
로컬 모드(scoped=False)는 이 PC 한 대에서만 쓰므로 로그인한 사용자를 모두 보여 준다.
"""
import json, os, queue, threading, time
from . import bungie, manifest, model, wishlist

ERR_TEXT = {"Reauth": "다시 로그인 필요", "LocalAuth": "이 PC 로그인 만료, sync.py auth 필요",
            "SystemDisabled": "번지 API 점검 중", "Network": "번지 서버 연결 실패, 다시 시도",
            "DestinyPrivacyRestriction": "비공개 프로필", "Throttled": "번지 요청 제한, 잠시 후 자동으로 다시 시도",
            "Reauth": "다시 로그인 필요"}
MAX_STREAMS = 3          # 한 사용자가 동시에 열 수 있는 실시간 연결 수
PENDING_S = 45           # 옮긴 직후 번지 응답이 예전 상태를 돌려줄 수 있는 동안 우리 쪽 결과를 유지하는 시간


class Player:
    def __init__(self, mid, mtype, kind, name=""):
        self.mid, self.mtype, self.kind, self.name = mid, mtype, kind, name
        self.snap = None
        self.defs = {}
        self.version = 0
        self.new = {}          # 이번 서버 실행 중 새로 생긴 아이템 id -> 시각
        self.error = None
        self.fetched = 0
        self.changed = 0
        self.fails = 0
        self.busy = False
        self.pending = {}      # 방금 옮긴 아이템 id -> ({loc, eq, pm}, 만료 시각)


class Hub:
    def __init__(self, auth, poll_s=20, log=print, scoped=False):
        self.auth, self.log, self.scoped = auth, log, scoped
        self.poll_s = max(20 if scoped else 10, poll_s)
        self.lock = threading.RLock()
        self.players = {}
        self.clients = {}           # client id -> (queue, 보는 사람 mid)
        self.seen = {}              # mid -> 마지막으로 요청한 시각
        self._cid = 0
        self.M = None
        self.wl = None
        self.ready = False
        self.boot_error = None
        self.last_seen = 0
        self.mtype_cache = {}
        self._force = threading.Event()
        self._manifest_checked = 0

    # ---------- 시작 ----------
    def boot(self):
        try:
            self.M = manifest.load(log=self.log)
            wl = wishlist.Wishlist(self.M["items"])
            wl.load(log=self.log)
            self.wl = wl
            self._manifest_checked = time.time()
            self.ready = True
        except bungie.BungieError as e:
            self.boot_error = ERR_TEXT.get(e.status, "번지 서버 연결 실패, 다시 시도")
            self.log(f"[boot] 실패: {e.status}")
        threading.Thread(target=self.run, daemon=True, name="poller").start()

    # ---------- SSE 구독 ----------
    def subscribe(self, mid):
        with self.lock:
            mine = sorted(c for c, (_, m) in self.clients.items() if m == mid)
            for old in mine[:max(0, len(mine) - MAX_STREAMS + 1)]:
                self.clients.pop(old, None)          # 가장 오래된 연결부터 끊는다
            self._cid += 1
            q = queue.Queue(maxsize=200)
            self.clients[self._cid] = (q, mid)
            self.touch(mid)
            return self._cid, q

    def unsubscribe(self, cid):
        with self.lock:
            self.clients.pop(cid, None)
            self.last_seen = time.time()

    @staticmethod
    def _msg(event, data):
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n".encode()

    def _put(self, cid, msg):
        try:
            self.clients[cid][0].put_nowait(msg)
        except queue.Full:      # 너무 느린 클라이언트는 끊는다 (다시 접속하면 전체 동기화)
            self.clients.pop(cid, None)

    def publish(self, event, data, about=None):
        """about: 이 이벤트가 다루는 플레이어. 그 플레이어를 볼 수 있는 사람에게만 보낸다."""
        msg = self._msg(event, data)
        with self.lock:
            for cid, (_, viewer) in list(self.clients.items()):
                if about is None or self.can_see(viewer, about):
                    self._put(cid, msg)

    def publish_roster(self):
        with self.lock:
            cache = {}
            for cid, (_, viewer) in list(self.clients.items()):
                if viewer not in cache:
                    cache[viewer] = self._msg("roster", self.roster(viewer))
                self._put(cid, cache[viewer])

    def touch(self, mid=None):
        self.last_seen = time.time()
        if mid:
            self.seen[mid] = self.last_seen

    def force(self, mid=None):
        self.touch(mid)
        self._force.set()

    # ---------- 보이는 범위 ----------
    def _party(self, mid):
        p = self.players.get(mid)
        if p and p.kind == "user" and p.snap and p.snap.get("online"):
            return {m["mid"]: m["name"] for m in p.snap["party"] if m["mid"] != mid}
        return {}

    def visible(self, viewer):
        with self.lock:
            if not self.scoped:
                return set(self.players)
            return ({viewer} | set(self._party(viewer))) & set(self.players)

    def can_see(self, viewer, mid):
        if not self.scoped:
            return True
        return viewer == mid or mid in self._party(viewer)

    # ---------- 조회 ----------
    def roster(self, viewer):
        with self.lock:
            party = set(self._party(viewer))
            out = []
            for mid in self.visible(viewer):
                p = self.players[mid]
                s = p.snap or {}
                out.append({"mid": p.mid, "name": s.get("name") or p.name, "code": s.get("code"),
                            "kind": p.kind, "version": p.version, "online": bool(s.get("online")),
                            "inParty": p.mid in party, "error": p.error, "loaded": p.snap is not None,
                            "fetched": p.fetched})
            out.sort(key=lambda r: (r["mid"] != viewer, r["kind"] != "user", not r["online"], r["name"] or ""))
            return out

    def player_payload(self, mid, viewer):
        with self.lock:
            p = self.players.get(mid)
            if not p or not p.snap or not self.can_see(viewer, mid):
                return None
            return {"version": p.version, "snap": p.snap, "defs": p.defs, "new": p.new, "fetched": p.fetched}

    def snap_for(self, mid, viewer):
        """(player, snapshot) — 볼 수 없으면 (None, None)."""
        with self.lock:
            p = self.players.get(mid)
            if not p or not p.snap or not self.can_see(viewer, mid):
                return None, None
            return p, p.snap

    # ---------- 방금 옮긴 장비 반영 ----------
    def expect(self, mid, iid, **kw):
        """번지에 옮기기·장착을 성공시킨 직후 우리 스냅샷을 먼저 고치고, 같은 내용을 화면으로 보낸다."""
        with self.lock:
            p = self.players.get(mid)
            if not p or not p.snap or iid not in p.snap["items"]:
                return
            p.pending[iid] = (kw, time.time() + PENDING_S)
            row = self._override(p.snap["items"][iid], kw)
            if row == p.snap["items"][iid]:
                return
            items = dict(p.snap["items"])
            items[iid] = row
            p.snap = dict(p.snap, items=items)      # 다른 스레드가 읽고 있을 수 있어 새 dict 로 바꾼다
            p.version += 1
            p.changed = time.time()
            self.publish("patch", {"mid": mid, "from": p.version - 1, "to": p.version, "items": {iid: row},
                                   "defs": {}, "new": {}}, about=mid)

    @staticmethod
    def _override(row, kw):
        row = dict(row, loc=kw["loc"], eq=1 if kw.get("eq") else 0)
        if kw.get("pm"):
            row["pm"] = 1
        else:
            row.pop("pm", None)
        return row

    # ---------- 폴링 ----------
    def _sync_players(self):
        """폴링할 플레이어 목록을 맞춘다. 바뀌었으면 True."""
        with self.lock:
            now = time.time()
            users = {u["mid"]: u for u in self.auth.public_users()}
            if self.scoped:
                # 지금 화면을 보고 있는 사람과 그 분대원만 불러온다
                active = {m for _, m in self.clients.values()} | {m for m, t in self.seen.items() if now - t < 90}
                self.seen = {m: t for m, t in self.seen.items() if now - t < 900}
                want_users = {m for m in active if m in users}
            else:
                want_users = set(users)
            changed = False
            for mid in want_users:
                p = self.players.get(mid)
                if not p or p.kind != "user":
                    self.players[mid] = Player(mid, users[mid]["mtype"], "user", users[mid]["name"])
                    changed = True
                else:
                    p.mtype = users[mid]["mtype"]
            party = {}
            for mid in want_users:
                party.update(self._party(mid))
            for mid, name in party.items():
                if mid in want_users:
                    continue
                if mid in users and self.scoped:
                    # 분대원이 이 서버 사용자이지만 지금 접속해 있지 않음: 그 사람 토큰으로 전체 인벤토리를 불러온다
                    if mid not in self.players or self.players[mid].kind != "user":
                        self.players[mid] = Player(mid, users[mid]["mtype"], "user", users[mid]["name"])
                        changed = True
                elif mid not in self.players or (self.players[mid].kind == "user" and mid not in users):
                    self.players[mid] = Player(mid, None, "guest", name)
                    changed = True
            keep = want_users | set(party)
            for mid in [m for m, p in self.players.items()
                        if m not in keep or (p.kind == "user" and m not in users)]:
                del self.players[mid]
                changed = True
            return changed

    def _guest_mtype(self, mid):
        if mid in self.mtype_cache:
            return self.mtype_cache[mid]
        r = bungie.platform(f"/Destiny2/-1/Profile/{mid}/LinkedProfiles/?getAllMemberships=true")
        mt = next((x["membershipType"] for x in r.get("profiles") or [] if str(x["membershipId"]) == mid), None)
        if mt is None and r.get("profiles"):
            mt = r["profiles"][0]["membershipType"]
        self.mtype_cache[mid] = mt
        return mt

    def _fetch(self, p):
        try:
            if p.kind == "user":
                tok = self.auth.access_token(p.mid)
                comps = model.COMPONENTS_FULL
            else:
                tok = None
                comps = model.COMPONENTS_PUBLIC
                if p.mtype is None:
                    p.mtype = self._guest_mtype(p.mid)
                    if p.mtype is None:
                        raise bungie.BungieError("NoProfile", "프로필을 찾을 수 없음")
            prof = bungie.platform(f"/Destiny2/{p.mtype}/Profile/{p.mid}/?components={comps}", tok)
            p.fetched = time.time()
            snap, defs = model.build(prof, self.M, self.wl, public=(p.kind != "user"))
            with self.lock:
                if self.players.get(p.mid) is p:     # 그 사이 목록에서 빠졌으면 버린다
                    self._apply(p, snap, defs)
        except bungie.BungieError as e:
            p.fails += 1
            err = ERR_TEXT.get(e.status, "번지 서버 연결 실패, 다시 시도")
            if p.error != err:
                p.error = err
                self.log(f"[poll] {p.mid[-4:]}: {e.status}")
                self.publish_roster()
        except Exception as e:      # 한 플레이어의 오류가 폴링 전체를 멈추지 않게
            p.fails += 1
            p.error = "데이터 처리 오류"
            self.log(f"[poll] 처리 오류: {type(e).__name__}: {e}")
        finally:
            p.fetched = time.time()
            p.busy = False

    def _apply(self, p, snap, defs):
        with self.lock:
            old = p.snap
            had_error = p.error is not None
            p.error, p.fails = None, 0
            now = time.time()
            # 방금 옮긴 장비: 번지가 아직 예전 위치를 돌려주면 우리 쪽 결과를 유지한다
            for iid, (kw, until) in list(p.pending.items()):
                row = snap["items"].get(iid)
                if row is None or now > until or (row["loc"] == kw["loc"] and bool(row.get("eq")) == bool(kw.get("eq"))
                                                  and bool(row.get("pm")) == bool(kw.get("pm"))):
                    del p.pending[iid]
                else:
                    snap["items"][iid] = self._override(row, kw)
            if old is None:
                p.snap, p.defs, p.version, p.changed = snap, defs, p.version + 1, now
                self.publish_roster()
                return
            patch = {}
            items = {}
            for iid, row in snap["items"].items():
                if old["items"].get(iid) != row:
                    items[iid] = row
                    if iid not in old["items"]:
                        p.new[iid] = int(now)
            for iid in old["items"]:
                if iid not in snap["items"]:
                    items[iid] = None
                    p.new.pop(iid, None)
            if items:
                patch["items"] = items
                need = set()
                for row in items.values():
                    if row:
                        need.add(str(row["h"]))
                        for _, ph, opts in row.get("sk") or []:
                            need.add(str(ph))
                            need.update(str(o) for o in opts)
                patch["defs"] = {h: defs[h] for h in need if h in defs}
                patch["new"] = {i: p.new[i] for i in items if i in p.new}
            if old["chars"] != snap["chars"] or old["order"] != snap["order"]:
                patch["chars"], patch["order"] = snap["chars"], snap["order"]
            meta_keys = ("name", "code", "online", "party", "lastPlayed", "public", "ver")
            if any(old.get(k) != snap.get(k) for k in meta_keys):
                patch["meta"] = {k: snap.get(k) for k in meta_keys}
            p.snap = snap
            p.defs.update(defs)
            if patch:
                patch.update(mid=p.mid, **{"from": p.version, "to": p.version + 1})
                p.version += 1
                p.changed = now
                self.publish("patch", patch, about=p.mid)
                if "meta" in patch or had_error:
                    self.publish_roster()
            else:
                self.publish("tick", {"mid": p.mid, "at": int(now)}, about=p.mid)
                if had_error:
                    self.publish_roster()

    def _wishlist_stale(self):
        """위시리스트 파일을 받은 지 MAX_AGE 가 넘었는지. 메모리에 올린 시각이 아니라 파일 시각을 본다
        (며칠 된 파일로 켜진 서버도 제때 다시 받게). 다시 읽은 지 3시간이 안 됐으면 내려받기 실패로 보고 기다린다."""
        def age(path):
            try:
                return time.time() - os.path.getmtime(path)
            except OSError:
                return float("inf")
        return max(age(wishlist.TXT), age(wishlist.T2E_PATH)) > wishlist.MAX_AGE and time.time() - self.wl.loaded_at > 3 * 3600

    def _check_manifest(self):
        if time.time() - self._manifest_checked < 3 * 3600:
            return
        self._manifest_checked = time.time()
        try:
            old = self.M.get("version")
            M = manifest.load(force=True, log=self.log)
            if M.get("version") != old:
                wl = wishlist.Wishlist(M["items"])
                wl.load(log=self.log)
                with self.lock:
                    self.M, self.wl = M, wl
                    for p in self.players.values():
                        p.snap = None
                self.publish("reload", {})
            elif self._wishlist_stale():
                self.wl.load(log=self.log)
        except bungie.BungieError:
            pass

    def run(self):
        while True:
            try:
                if not self.ready:
                    time.sleep(20)
                    self.boot_error = None
                    try:
                        self.M = manifest.load(log=self.log)
                        wl = wishlist.Wishlist(self.M["items"])
                        wl.load(log=self.log)
                        self.wl, self.ready = wl, True
                        self.publish("reload", {})
                    except bungie.BungieError as e:
                        self.boot_error = ERR_TEXT.get(e.status, "번지 서버 연결 실패, 다시 시도")
                    continue
                forced = self._force.is_set()
                self._force.clear()
                active = bool(self.clients) or time.time() - self.last_seen < 60
                if not active:
                    self._force.wait(1.0)
                    continue
                if self._sync_players():
                    self.publish_roster()
                self._check_manifest()
                now = time.time()
                if bungie.paused():                 # 번지 요청 제한: 풀릴 때까지 새 요청을 보내지 않는다
                    self._force.wait(1.0)
                    continue
                for p in list(self.players.values()):
                    base = self.poll_s if p.kind == "user" else max(30, self.poll_s)
                    wait = min(base * (2 ** min(p.fails, 3)), 180)
                    if p.busy or (not forced and now - p.fetched < wait and p.snap is not None) or \
                            (not forced and p.fails and now - p.fetched < wait):
                        continue
                    p.busy = True
                    threading.Thread(target=self._fetch, args=(p,), daemon=True).start()
                self._force.wait(1.0)
            except Exception as e:
                self.log(f"[poll] 루프 오류: {type(e).__name__}: {e}")
                time.sleep(2)
