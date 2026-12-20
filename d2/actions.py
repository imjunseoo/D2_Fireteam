"""장비 옮기기·장착 (번지 TransferItem / EquipItem / PullFromPostmaster) + 빌드 장착의 소켓 적용 (InsertSocketPlugFree).

로그인한 사용자 자신의 아이템에만 쓴다: 세션의 계정으로 받은 스냅샷에 있는 아이템만 대상이고,
호출에는 그 사용자의 토큰만 쓴다. (번지도 남의 아이템 이동은 허용하지 않는다.)
"""
import time
from . import bungie, sockets
from .model import B_SUBCLASS, ARMOR_BUCKETS

VAULT = "vault"
BUCKET_ROOM = 9          # 캐릭터 소지품: 부위마다 장착 1 + 소지 9
SOCKET_GAP = 0.25        # 소켓 끼우기 사이 간격(초). 한 번에 20건 넘게 보낼 수 있어 옮기기보다 넉넉히 둔다
INSERT = "/Destiny2/Actions/Items/InsertSocketPlugFree/"
# 이 오류가 나면 나머지도 같은 이유로 실패하므로 더 보내지 않는다
FATAL = ("Throttled", "Reauth", "LocalAuth", "Network", "WebAuthRequired", "AccessTokenHasExpired", "SystemDisabled",
         "InsufficientPrivileges", "AccessNotPermittedByApplicationScope",
         "DestinyCannotPerformActionAtThisLocation", "DestinyCharacterNotInTower")
# 소켓 끼우기 거절 사유 (번지는 해금 안 됨·에너지 부족·조건 불일치를 대개 같은 코드로 돌려준다)
SOCKET_ERR = {
    "DestinySocketActionNotAllowed": "지금은 이 소켓을 바꿀 수 없습니다 (해금되지 않았거나 에너지 부족, 활동 중 제한일 수 있음).",
    "DestinySocketPlugNotAllowed": "이 소켓에 끼울 수 없습니다 (해금되지 않았거나 조건이 맞지 않음).",
    "DestinySocketNotFound": "소켓을 찾을 수 없습니다. 소켓 구성이 다른 아이템입니다.",
    "DestinyItemNotFound": "아이템을 찾을 수 없습니다. 캐릭터가 가지고 있어야 소켓을 바꿀 수 있습니다.",
}

ERR = {
    "DestinyItemNotFound": "아이템을 찾을 수 없습니다. 이미 옮겼거나 분해했을 수 있습니다.",
    "DestinyNoRoomInDestination": "옮길 곳이 가득 찼습니다.",
    "DestinyItemUniqueEquipRestricted": "경이 장비는 무기 1개, 방어구 1개만 장착할 수 있습니다.",
    "DestinyCannotPerformActionAtThisLocation": "지금 위치에서는 장착을 바꿀 수 없습니다. 활동 중에는 궤도, 탑 같은 곳에서만 됩니다.",
    "DestinyCharacterNotInTower": "지금 위치에서는 할 수 없습니다. 궤도나 탑에서 다시 시도하세요.",
    "DestinyItemActionForbidden": "이 아이템에는 할 수 없는 동작입니다.",
    "DestinyItemNotTransferrable": "옮길 수 없는 아이템입니다.",
    "DestinyUniquenessViolation": "같은 아이템을 이미 가지고 있어 옮길 수 없습니다.",
    "DestinyCharacterNotFound": "캐릭터를 찾을 수 없습니다.",
    "DestinyItemNotEquippable": "이 캐릭터가 장착할 수 없는 장비입니다.",
    "DestinyNotEnoughRoomForMultipleRewards": "옮길 곳이 가득 찼습니다.",
    "DestinyThrottledByGameServer": "게임 서버가 바쁩니다. 잠시 후 다시 시도하세요.",
    "DestinyServiceFailure": "번지 서버 오류입니다. 잠시 후 다시 시도하세요.",
    "DestinyUnhandledException": "번지 서버 오류입니다. 잠시 후 다시 시도하세요.",
    "SystemDisabled": "번지 API 점검 중입니다.",
    "Throttled": "번지 요청 제한에 걸렸습니다. 잠시 후 다시 시도하세요.",
    "Network": "번지 서버 연결 실패, 다시 시도",
    "Reauth": "다시 로그인이 필요합니다.",
    "LocalAuth": "이 PC 로그인이 만료되었습니다. sync.py auth 가 필요합니다.",
    "WebAuthRequired": "다시 로그인이 필요합니다.",
    "AccessTokenHasExpired": "다시 로그인이 필요합니다.",
    "InsufficientPrivileges": "번지 앱에 아이템 이동·장착 권한이 없습니다. 권한을 허용해 다시 로그인하세요.",
    "AccessNotPermittedByApplicationScope": "번지 앱에 아이템 이동·장착 권한이 없습니다. 권한을 허용해 다시 로그인하세요.",
}


class ActionError(Exception):
    def __init__(self, message, status="Bad", steps=None):
        super().__init__(message)
        self.message, self.status, self.steps = message, status, steps or []


def _text(e):
    return ERR.get(e.status) or f"번지가 요청을 거절했습니다 ({e.status})."


def _socket_text(e):
    return SOCKET_ERR.get(e.status) or ERR.get(e.status) or \
        f"끼울 수 없습니다 (해금되지 않았거나 에너지 부족, 조건 불일치일 수 있음: {e.status})."


class Mover:
    """한 번의 요청 동안 쓰는 작업자. snap 은 그 사용자의 최신 스냅샷(읽기 전용 참고)."""

    def __init__(self, hub, mid, M):
        p = hub.players.get(mid)
        if not p or not p.snap or p.kind != "user":
            raise ActionError("인벤토리 불러오는 중")
        self.hub, self.mid, self.p, self.M = hub, mid, p, M
        self.mtype = p.mtype
        self.snap = p.snap
        self.token = hub.auth.access_token(mid)
        self.steps = []
        self.stopped = False       # 요청 제한·로그인 만료·활동 중 제한처럼 더 보내도 소용없는 오류가 났다
        # 작업 중 위치 추적 (스냅샷을 직접 고치지 않는다)
        self.loc = {i: it["loc"] for i, it in self.snap["items"].items()}
        self.eq = {i: bool(it.get("eq")) for i, it in self.snap["items"].items()}
        self.pm = {i: bool(it.get("pm")) for i, it in self.snap["items"].items()}

    # ----- 도우미 -----
    def item(self, iid):
        it = self.snap["items"].get(str(iid))
        if not it:
            raise ActionError("아이템을 찾을 수 없습니다. 이미 옮겼거나 분해했을 수 있습니다.", steps=self.steps)
        return it

    def name(self, it):
        return it.get("name") or (self.M["items"].get(str(it["h"])) or {}).get("n") or "아이템"

    def cls_name(self, cid):
        ch = self.snap["chars"].get(cid) or {}
        return self.M["classes"].get(str(ch.get("cls")), "캐릭터")

    def where(self, loc):
        return "보관함" if loc == VAULT else self.cls_name(loc)

    def _room(self, cid, bucket):
        n = sum(1 for i, it in self.snap["items"].items()
                if it["b"] == bucket and self.loc[i] == cid and not self.eq[i] and not self.pm[i])
        return BUCKET_ROOM - n

    def _call(self, path, body, text):
        try:
            r = bungie.platform(path, self.token, body)
        except bungie.BungieError as e:
            self.steps.append({"text": text, "ok": False, "error": _text(e)})
            raise ActionError(f"{text} 실패: {_text(e)}", e.status, self.steps)
        self.steps.append({"text": text, "ok": True})
        time.sleep(0.12)           # 번지 액션 엔드포인트에 연달아 몰아 보내지 않는다
        return r

    def _transfer(self, it, cid, to_vault):
        self._call("/Destiny2/Actions/Items/TransferItem/",
                   {"itemReferenceHash": it["h"], "stackSize": 1, "transferToVault": bool(to_vault),
                    "itemId": it["id"], "characterId": cid, "membershipType": self.mtype},
                   f"{self.name(it)}: {self.where(cid)} → 보관함" if to_vault else f"{self.name(it)}: 보관함 → {self.where(cid)}")
        self.loc[it["id"]] = VAULT if to_vault else cid
        self.hub.expect(self.mid, it["id"], loc=self.loc[it["id"]], eq=0, pm=0)

    # ----- 동작 -----
    def move(self, iid, to):
        """to: 'vault' 또는 캐릭터 id. 캐릭터끼리는 보관함을 거친다."""
        it = self.item(iid)
        i = it["id"]
        if to != VAULT and to not in self.snap["chars"]:
            raise ActionError("캐릭터를 찾을 수 없습니다.", steps=self.steps)
        if it["b"] == B_SUBCLASS:
            raise ActionError("하위 직업은 옮길 수 없습니다.", steps=self.steps)
        if self.pm[i]:
            cid = self.loc[i]
            if self._room(cid, it["b"]) <= 0:
                raise ActionError(f"{self.where(cid)} 소지품 칸이 가득 찼습니다.", steps=self.steps)
            self._call("/Destiny2/Actions/Items/PullFromPostmaster/",
                       {"itemReferenceHash": it["h"], "stackSize": 1, "itemId": i, "characterId": cid,
                        "membershipType": self.mtype}, f"{self.name(it)}: 우편함 → {self.where(cid)}")
            self.pm[i] = False
            self.hub.expect(self.mid, i, loc=cid, eq=0, pm=0)
        if self.loc[i] == to:
            return
        if self.eq[i]:
            raise ActionError("장착 중인 장비는 옮길 수 없습니다. 다른 장비를 먼저 장착하세요.", steps=self.steps)
        if to != VAULT:          # 다른 직업 방어구도 소지는 가능하다 (장착만 불가)
            if self._room(to, it["b"]) <= 0:
                raise ActionError(f"{self.where(to)} 소지품 칸이 가득 찼습니다.", steps=self.steps)
        if self.loc[i] != VAULT:
            self._transfer(it, self.loc[i], True)
        if to != VAULT:
            self._transfer(it, to, False)

    def equip(self, iid, cid):
        it = self.item(iid)
        i = it["id"]
        d = self.M["items"].get(str(it["h"])) or {}
        if cid not in self.snap["chars"]:
            raise ActionError("캐릭터를 찾을 수 없습니다.", steps=self.steps)
        if d.get("it") == 2 and d.get("c") not in (3, None) and d["c"] != self.snap["chars"][cid]["cls"]:
            raise ActionError(f"{self.cls_name(cid)}이(가) 장착할 수 없는 방어구입니다.", steps=self.steps)
        if self.loc[i] == cid and self.eq[i]:
            return
        if self.loc[i] != cid or self.pm[i]:
            self.move(i, cid)
        self._call("/Destiny2/Actions/Items/EquipItem/",
                   {"itemId": i, "characterId": cid, "membershipType": self.mtype},
                   f"{self.name(it)}: {self.where(cid)} 장착")
        for j, other in self.snap["items"].items():
            if other["b"] == it["b"] and self.loc[j] == cid and self.eq[j]:
                self.eq[j] = False
                self.hub.expect(self.mid, j, loc=cid, eq=0, pm=0)
        self.eq[i] = True
        self.hub.expect(self.mid, i, loc=cid, eq=1, pm=0)

    def loadout(self, cid, ids):
        """여러 장비를 cid 에 장착한다. 경이가 아닌 것부터 장착해 '경이 1개' 제한에 걸리지 않게 한다."""
        rows = [self.item(i) for i in ids]
        tier = lambda it: (self.M["items"].get(str(it["h"])) or {}).get("tt", 0)
        rows.sort(key=lambda it: (it["b"] == B_SUBCLASS, tier(it) == 6))
        failed = []
        for it in rows:
            try:
                self.equip(it["id"], cid)
            except ActionError as e:
                failed.append(e.message)
                if e.status in FATAL:
                    self.stopped = True
                    break          # 더 해 봐야 같은 이유로 실패한다
        return failed

    # ----- 소켓 (개조 부품·하위 직업 구성) -----
    def _plug(self, it, cid, op):
        """plug 하나를 끼운다. 후보(같은 이름의 다른 판본)가 있으면 차례로 시도한다.

        돌려주는 값: (성공 여부, 번지 응답의 sockets 목록 또는 None). 실패는 steps 에 남기고 계속 진행한다.
        """
        name = self.name(it)
        text = f"{name}: {op['n']} 뺌" if op.get("clear") else f"{name}: {op['label']} {op['n']} 끼움"
        err = None
        for h in op["hs"][:3]:
            try:
                r = bungie.platform(INSERT, self.token, {
                    "plug": {"socketIndex": op["i"], "socketArrayType": 0, "plugItemHash": h},
                    "itemId": it["id"], "characterId": cid, "membershipType": self.mtype})
            except bungie.BungieError as e:
                if e.status == "DestinySocketAlreadyHasPlug":
                    self.steps.append({"text": text + " (이미 끼워져 있음)", "ok": True})
                    return True, None
                err = e
                if e.status in FATAL:
                    self.stopped = True
                    break
                time.sleep(SOCKET_GAP)
                continue
            self.steps.append({"text": text, "ok": True})
            time.sleep(SOCKET_GAP)
            live = ((((r or {}).get("item") or {}).get("sockets") or {}).get("data") or {}).get("sockets")
            return True, live
        self.steps.append({"text": text, "ok": False, "error": _socket_text(err)})
        return False, None

    def _run_ops(self, it, cid, ops, st, lay, failed):
        """ops 를 차례로 끼우고 st(소켓 상태)를 고친다.

        돌려주는 값: (하나라도 끼웠는지, 마지막 성공 응답에 번지의 실제 소켓 상태가 들어 있었는지)
        """
        did = fresh = False
        for op in ops:
            if self.stopped:
                break
            ok, live = self._plug(it, cid, op)
            if not ok:
                s = self.steps[-1]
                failed.append(f"{s['text']} 실패: {s['error']}")
                continue
            did, fresh = True, bool(live)
            if live:
                st.clear()
                st.update(sockets.live_state(lay, live))
            elif op["i"] in st:
                st[op["i"]][0] = op["hs"][0]
        return did, fresh

    def _live_sockets(self, it, lay):
        """아이템의 지금 소켓 상태를 번지에서 다시 읽는다 (읽기 전용). 실패하면 None."""
        try:
            r = bungie.platform(f"/Destiny2/{self.mtype}/Profile/{self.mid}/Item/{it['id']}/?components=305", self.token)
        except bungie.BungieError:
            return None
        live = (((r or {}).get("sockets") or {}).get("data") or {}).get("sockets")
        return sockets.live_state(lay, live) if live else None

    def apply_sockets(self, cid, ids, want):
        """빌드의 개조 부품과 하위 직업 구성을 끼운다 (장착을 마친 뒤에 부른다).

        want: builds.socket_wants() 의 결과. 캐릭터가 가지고 있는 아이템만 바꾼다. 이미 끼워진 것은 건너뛴다.
        plug 하나가 거절되어도 나머지는 계속한다. 돌려주는 값: 실패·생략 문장 목록.
        """
        failed = []
        for i in ids:
            if self.stopped:
                break
            it = self.snap["items"].get(str(i))
            if not it:
                continue
            armor = it["b"] in ARMOR_BUCKETS and (want.get("mods") or {}).get(it["b"])
            sub = it["b"] == B_SUBCLASS and want.get("parts") and it["id"] == want.get("sub")
            if not armor and not sub:
                continue
            name = self.name(it)
            if self.loc[it["id"]] != cid or self.pm[it["id"]]:
                failed.append(f"{name}: 캐릭터에 없어 소켓을 바꾸지 않았습니다.")
                continue
            d = self.M["items"].get(str(it["h"])) or {}
            lay = sockets.layout(self.M, d)
            st = sockets.state_of(it)
            if armor and sockets.guarded(self.snap, it, want):
                self.steps.append({"text": f"{name}: {sockets.guarded(self.snap, it, want)}", "ok": True, "skip": 1})
                continue
            if armor:
                p = sockets.armor_plan(self.M, it, armor)
                self._run_ops(it, cid, p["ops"], st, lay, failed)
                failed += [f"{name}: {n}" for n in p["notes"]]
                continue
            if not st or not lay:
                failed.append(f"{name}: 하위 직업 소켓 정보를 읽지 못해 건너뜀")
                continue
            # 능력·상을 먼저 끼운다. 조각 칸 수는 상에 달려 있어, 상을 바꿨으면 실제 상태를 보고 조각을 정한다
            a = sockets.subclass_ops(self.M, d, st, want["parts"], sockets.FIRST_KINDS)
            aspects = [op for op in a["ops"] if op["label"] == sockets.PART_LABEL["aspect"]]
            changed, fresh = self._run_ops(it, cid, a["ops"], st, lay, failed)
            failed += [f"{name}: {n}" for n in a["notes"]]
            if self.stopped:
                break
            slots = None
            if aspects and changed and not fresh:      # 응답에 새 상태가 없었다 -> 다시 읽고, 그것도 안 되면 상의 정의로 셈한다
                again = self._live_sockets(it, lay)
                if again:
                    st = again
                else:
                    slots = sockets.capacity(self.M, st) or None
            b = sockets.subclass_ops(self.M, d, st, want["parts"], ("fragment",), slots)
            self._run_ops(it, cid, b["ops"], st, lay, failed)
            failed += [f"{name}: {n}" for n in b["notes"]]
        return failed


    def apply_artifact(self, cid, want):
        """추천 1위 유물을 장착하고 특성을 끼운다. 돌려주는 값: 실패·생략 문장 목록."""
        art = want.get("art")
        if not art or self.stopped:
            return []
        p = sockets.artifact_plan(self.snap, self.M, cid, art)
        name, failed = f"유물 {art['n']}", []
        if p["note"]:
            failed.append(f"{name}: {p['note']}")
        if p["equip"] and p["id"]:
            try:
                self._call("/Destiny2/Actions/Items/EquipItem/",
                           {"itemId": p["id"], "characterId": cid, "membershipType": self.mtype}, f"{name}: 장착")
            except ActionError as e:
                self.stopped = e.status in FATAL
                return failed + [e.message]         # 장착하지 못한 유물의 특성은 바꾸지 않는다
        self._run_ops({"id": p["id"], "h": art["h"], "name": name}, cid, p["ops"], {}, [], failed)
        return failed


def plan_loadout(snap, M, cid, ids):
    """빌드 장착을 실행하기 전에 보여 줄 계획 (한국어 한 줄씩). 실제 호출은 하지 않는다."""
    out = []
    ch = snap["chars"].get(cid)
    if not ch:
        return out
    cls = M["classes"].get(str(ch["cls"]), "캐릭터")
    for i in ids:
        it = snap["items"].get(str(i))
        if not it:
            continue
        n = (M["items"].get(str(it["h"])) or {}).get("n") or "아이템"
        if it["loc"] == cid and it.get("eq"):
            out.append({"id": it["id"], "text": f"{n}: 이미 장착 중", "noop": 1})
            continue
        steps = []
        if it.get("pm"):
            steps.append("우편함에서 꺼냄")
        if it["loc"] == VAULT:
            steps.append(f"보관함 → {cls}")
        elif it["loc"] != cid:
            other = M["classes"].get(str((snap["chars"].get(it["loc"]) or {}).get("cls")), "다른 캐릭터")
            steps.append(f"{other} → 보관함 → {cls}")
        steps.append("장착")
        out.append({"id": it["id"], "text": f"{n}: " + ", ".join(steps)})
    return out
