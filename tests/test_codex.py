"""네트워크 없이 도는 단위 시험: 도감 (d2/codex.py — 목록·상세 값, /api/codex), 빌드 목록의 경이 무기(xw), 도감 상세의 빌드 행.

실행:  python -m unittest discover -s destiny/web/tests -v
작은 가짜 매니페스트 + 임시 카탈로그 + 임시 light.gg 파일로 본다. 실제 파일이 있으면 목록·상세를 전수로 한 번씩 돈다.
"""
import email.message, gzip, io, json, os, pathlib, re, sys, tempfile, types, unittest
from unittest import mock

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)

from d2 import builds, codex, farmcard, lightgg, manifest, wishlist   # noqa: E402
from d2.model import B_ENERGY, B_KINETIC, B_POWER   # noqa: E402

B_HELMET, B_ARMS = 3448274439, 3551918588
RIFLE, SNIPER, PISTOL, TRACE, AUTO = 6, 12, 17, 25, 6
DM_SOLAR, DM_VOID = 1847026933, 3454344768
LONG = "가" * 300


def plug(n, pc, e=None, **kw):
    o = dict({"n": n, "pc": pc, "tt": 2, "it": 19, "i": f"/{n}.png", "d": f"{n} 설명 " + LONG}, **kw)
    if e:
        o["e"] = e
    return o


def wdef(n, e, st, t, b=B_ENERGY, dm=DM_SOLAR, tt=5, a=1, **kw):
    return dict({"n": n, "e": e, "it": 3, "tt": tt, "st": st, "t": t, "b": b, "dm": dm, "a": a, "i": f"/{e}.jpg"}, **kw)


def adef(n, e, c, tt=5, b=B_HELMET, **kw):
    return dict({"n": n, "e": e, "it": 2, "tt": tt, "c": c, "b": b, "t": "헬멧", "i": f"/{e}.jpg", "sg": 77}, **kw)


def pool(frame, c3, c4):
    return [[[frame], 0], [[31, 32], 1], [[41, 42], 1], [list(c3), 1], [list(c4), 1]]


ITEMS = {
    "1": plug("정밀 프레임", "intrinsics"), "3": plug("경이 고유", "intrinsics"),
    "11": plug("T11", "frames", "Trait Eleven"), "12": plug("T12", "frames", "Trait Twelve"), "13": plug("T13", "frames", "Trait Thirteen"),
    "14": plug("경이 특성", "frames"),
    "21": plug("T21", "frames", "Trait Twenty-One"), "22": plug("T22", "frames"), "23": plug("T23", "frames"),
    "31": plug("총열A", "barrels"), "32": plug("총열B", "barrels"), "41": plug("탄창A", "magazines"), "42": plug("탄창B", "magazines"),
    # 전설 소총: 옛 판본(시즌 20, 문구 있음, light.gg 통계 있음) + 최근 판본(시즌 28, 문구 없음·상인 분류 근거)
    "100": wdef("출처 소총", "Source Rifle", RIFLE, "파동 소총", w="/old.png", src="출처: 옛 활동", ps=pool(1, [11, 12], [21, 22]),
                fl="옛 소총의 글"),
    "101": wdef("출처 소총", "Source Rifle", RIFLE, "파동 소총", w="/new.png", ps=pool(1, [11, 13], [21, 23]),
                vc=[{"v": "최고급 작전 조율", "c": "무기", "px": 1}]),
    "102": wdef("권총 X", "Pistol X", PISTOL, "보조 무기", b=B_KINETIC, w="/new.png", src="출처: 새 활동", ps=pool(1, [11], [21])),
    "103": wdef("기관단총 Y", "SMG Y", 24, "기관단총", b=B_POWER, w="/new.png", ps=pool(1, [11], [21])),
    # 같은 종류·속성이지만 빌드가 없는 소총 / 그 종류를 쓰는 빌드와 짝 무기
    "104": wdef("외톨이 소총", "Lone Rifle", RIFLE, "파동 소총", dm=DM_VOID, w="/new.png", ps=pool(1, [11], [21])),
    "105": wdef("닮은 소총", "Alike Rifle", RIFLE, "파동 소총", dm=DM_VOID, w="/new.png", ps=pool(1, [11], [21])),
    "106": wdef("짝 무기", "Partner Gun", PISTOL, "보조 무기", b=B_KINETIC, w="/new.png", ps=pool(1, [11], [21])),
    # 경이 무기, 이름만 같은 경이·전설
    "300": wdef("경이 저격총", "Exotic Sniper", SNIPER, "저격총", b=B_KINETIC, tt=6, a=2, w="/old.png", src='출처: "유리 금고" 레이드',
                ps=[[[3], 0], [[14], 0]]),
    "310": wdef("길잡이별", "Guiding Star", AUTO, "자동 소총", w="/new.png", ps=pool(1, [11], [21])),     # 실제 데이터: 한국어 이름만 같다
    "311": wdef("길잡이별", "Lodestar", TRACE, "추적 소총", tt=6, w="/new.png", ps=[[[3], 0]]),
    # 경이 방어구: 문구가 있는 판본 + 문구 없는 판본(같은 이름) / 고유 효과
    "400": adef("경이 투구", "Exotic Helm", 1, tt=6, xp=401, w="/old.png", src="경이 방어구 집중", fl="경이 투구의 글"),
    "403": adef("경이 투구", "Exotic Helm", 1, tt=6, xp=401, w="/new.png", hf=1),
    "401": plug("빛의 전위", "intrinsics", tt=6, d="회피하면 은폐 효과를 얻습니다."),
    # 전설 방어구: 같은 이름, 직업이 다르면 다른 장비. 세트
    "500": adef("세트 장갑", "Set Grips", 1, b=B_ARMS, set=9000, w="/new.png", src="출처: 케플러 탐험", t="건틀릿"),
    "501": adef("세트 장갑", "Set Grips", 0, b=B_ARMS, set=9000, w="/new.png", t="건틀릿"),
    # 도감 대상이 아닌 것
    "600": wdef("희귀 소총", "Rare Rifle", RIFLE, "파동 소총", tt=4),
    "601": wdef("", "Nameless", RIFLE, "파동 소총"),
}
M0 = {"version": "codex-t", "items": ITEMS, "plugSets": {}, "modSets": {}, "vendors": [], "artifacts": [],
      "damage": {str(DM_SOLAR): {"n": "태양", "e": 3}, str(DM_VOID): {"n": "공허", "e": 4}},
      "w2s": {"/new.png": 28, "/old.png": 20}, "seasons": {"28": ["새 시즌", "2025-12-02", ""], "20": ["옛 시즌", "2023-02-28", ""]},
      "buckets": {str(B_KINETIC): "물리 무기", str(B_ENERGY): "에너지 무기", str(B_POWER): "파워 무기"},
      "sets": {"9000": {"n": "시험 세트", "perks": [{"need": 2, "n": "둘", "d": "2세트 효과 설명", "i": "/s2.png"},
                                                {"need": 4, "n": "넷", "d": "4세트 효과 설명", "i": "/s4.png"}]}},
      "statGroups": {"77": [[1, 0, 45], [2, 0, 45]]}, "stats": {"1": {"n": "생명력"}, "2": {"n": "근접 공격"}}}


def raw_build(bid, cls="hunter", element="solar", mode="pve", exotics=(), exotic_weapons=(), weapons=(), **kw):
    return dict({"id": bid, "class": cls, "element": element, "mode": mode, "name": bid, "summary": f"{bid} 요약", "good": ["애드 정리", "솔로"],
                 "requires": [], "stats": [], "exotics": [{"en": x} for x in exotics], "exotic_weapons": list(exotic_weapons),
                 "weapons": list(weapons), "sources": [{"title": "t", "url": "https://example.com", "date": "2026-10-01", "kind": "guide"}]}, **kw)


BUILDS = [
    raw_build("b1", exotics=["Exotic Helm"], exotic_weapons=["Exotic Sniper"], weapons=["Source Rifle", "Pistol X"]),
    raw_build("b2", mode="crucible", exotics=["Exotic Helm"], weapons=["Source Rifle", "SMG Y"], old=True,
              sources=[{"title": "m", "url": "https://mobalytics.gg/x", "date": "2026-11-01", "kind": "mobalytics", "favorites": 321}]),
    raw_build("b3", cls="titan", element="void", weapons=["Alike Rifle", "Partner Gun"]),
    raw_build("b4", exotic_weapons=["Lodestar"]),
]
LG = {"source": "light.gg", "collected": "2026-12-19", "url": "https://www.light.gg/db/items/{h}/",
      "items": {"100": {"copies": "12.5K+", "combos": [["Trait Eleven", "Trait Twenty-One", 10.0]]}}}


def wl():
    w = wishlist.Wishlist(ITEMS)
    w.notes = ["a |tags:pve", "b |tags:pve,god", "c |tags:pvp"]
    w.raw = {"101": [("11,21", 0), ("11,21", 1), ("13,23", 1), ("13,21", 2)], "100": [("12,22", 0)]}
    return w


class Base(unittest.TestCase):
    serial = 0

    def setUp(self):
        Base.serial += 1
        tmp = tempfile.mkdtemp(prefix="d2codex-")
        cat = os.path.join(tmp, "catalog.json")
        with open(cat, "w", encoding="utf-8") as f:
            json.dump({"updated": "2026-12-19", "builds": BUILDS}, f, ensure_ascii=False)
        lg = os.path.join(tmp, "lightgg.json")
        with open(lg, "w", encoding="utf-8") as f:
            json.dump(LG, f)
        for p in (mock.patch.object(builds, "PATH", cat), mock.patch.object(lightgg, "PATH", lg)):
            p.start()
            self.addCleanup(p.stop)
        builds._raw.update(mtime=0, data=None)
        lightgg._cache.update(m=None, d={})
        self.addCleanup(lambda: (builds._raw.update(mtime=0, data=None), lightgg._cache.update(m=None, d={})))
        self.M = dict(M0, version=f"codex-{Base.serial}")


class Listing(Base):
    def rows(self):
        return codex.listing(self.M)

    def test_groups_and_sections(self):
        data = self.rows()
        names = [(r["n"], r["tt"], r.get("c")) for r in data["rows"]]
        self.assertNotIn(("희귀 소총", 4, None), names)                     # 희귀 등급·이름 없는 것은 대상이 아니다
        self.assertFalse(any(not r["n"] for r in data["rows"]))
        self.assertEqual(names.count(("출처 소총", 5, None)), 1)             # 같은 이름의 판본은 하나로
        self.assertIn(("길잡이별", 5, None), names)                          # 이름만 같은 경이·전설은 따로
        self.assertIn(("길잡이별", 6, None), names)
        self.assertIn(("세트 장갑", 5, 1), names)                             # 방어구는 직업까지 같아야 한 장비
        self.assertIn(("세트 장갑", 5, 0), names)
        secs = {s["k"]: s["count"] for s in data["sections"]}
        self.assertEqual(secs, {"xw": 2, "xa": 1, "lw": 7, "la": 2})
        self.assertEqual([s["n"] for s in data["sections"]], ["경이 무기", "경이 방어구", "전설 무기", "전설 방어구"])
        json.dumps(data)

    def test_representative_and_fields(self):
        data = self.rows()
        r = next(x for x in data["rows"] if x["n"] == "출처 소총")
        self.assertEqual(r["h"], 100)                                        # light.gg 통계가 있는 판본이 대표 (최근 판본보다 먼저)
        self.assertEqual((r["s"], data["wms"][r["w"]]), (28, "/new.png"))     # 시즌·워터마크는 가장 최근 판본
        self.assertEqual((r["nv"], r["lg"], r["cp"]), (2, "12.5K+", 12500))
        self.assertEqual(r["nb"], 2)                                         # 이 무기를 쓰는 빌드 b1, b2
        self.assertEqual((r["e"], r["t"], r["dm"], r["a"], r["b"]), ("Source Rifle", "파동 소총", DM_SOLAR, 1, B_ENERGY))
        helm = next(x for x in data["rows"] if x["n"] == "경이 투구")
        self.assertEqual((helm["h"], helm["nv"], helm["nb"], helm["c"]), (403, 2, 2, 1))   # 통계가 없으면 최근 시즌 판본 (문구가 없어도)
        grips = next(x for x in data["rows"] if x["n"] == "세트 장갑" and x["c"] == 1)
        self.assertEqual((grips["set"], data["sets"]["9000"]), (9000, "시험 세트"))
        self.assertNotIn("nb", grips)                                        # 값이 없는 칸은 싣지 않는다
        self.assertEqual(data["seasons"], {"28": "새 시즌", "20": "옛 시즌"} if any(x.get("s") == 20 for x in data["rows"]) else {"28": "새 시즌"})
        self.assertEqual(data["lightgg"], {"date": "2026-12-19", "n": 1})
        self.assertEqual(data["catalog"], "2026-12-19")
        polaris_x = next(x for x in data["rows"] if x["n"] == "길잡이별" and x["tt"] == 6)
        polaris_l = next(x for x in data["rows"] if x["n"] == "길잡이별" and x["tt"] == 5)
        self.assertEqual((polaris_x.get("nb"), polaris_l.get("nb")), (1, None))   # 빌드의 경이 길잡이별은 전설 길잡이별의 빌드가 아니다

    def test_bytes_memo_and_etag(self):
        b1, g1, e1 = codex.listing_bytes(self.M)
        b2, g2, e2 = codex.listing_bytes(self.M)
        self.assertIs(b1, b2)                                                # 키가 그대로면 다시 만들지 않는다
        self.assertEqual(json.loads(gzip.decompress(g1)), json.loads(b1))
        self.assertRegex(e1, r'^"cx-[0-9a-f]{16}"$')
        with mock.patch.object(lightgg, "mtime", return_value=12345.0):    # light.gg 파일이 바뀌면 다시 만든다
            b3, _, _ = codex.listing_bytes(self.M)
        self.assertIsNot(b1, b3)

    def test_copies_num(self):
        self.assertEqual([codex.copies_num(x) for x in ("117.5K+", "1.2M+", "980", "", None, "?", "3,400")],
                         [117500, 1200000, 980, 0, 0, 0, 3400])


class Detail(Base):
    def test_exotic_armor(self):
        d = codex.detail(403, self.M, wl())
        self.assertEqual(d["nv"], 2)
        self.assertEqual(d["fl"], "경이 투구의 글")                            # 이 판본에 글이 없으면 같은 장비의 다른 판본 글
        self.assertEqual(d["xp"]["n"], "빛의 전위")
        self.assertEqual(d["xp"]["d"], "회피하면 은폐 효과를 얻습니다.")
        self.assertEqual(d["astats"], ["생명력", "근접 공격"])
        w = d["acq"]["where"]
        self.assertEqual([(x["text"], x["cur"]) for x in w], [("경이 방어구 집중", False)])   # 다른 판본의 문구는 판본을 적어 따로
        self.assertNotIn("unknown", [t["k"] for t in d["acq"]["tags"]])     # 다른 판본 문구라도 있으면 '확인 불가'가 아니다
        self.assertNotIn("end", d)
        json.dumps(d)

    def test_unknown_only_without_any_evidence(self):
        d = codex.detail(104, self.M, wl())
        self.assertEqual(d["acq"]["where"], [])
        self.assertIn("unknown", [t["k"] for t in d["acq"]["tags"]])

    def test_legend_armor_set(self):
        d = codex.detail(501, self.M, wl())
        self.assertEqual(d["set"]["n"], "시험 세트")
        self.assertEqual([(p["need"], p["n"]) for p in d["set"]["perks"]], [(2, "둘"), (4, "넷")])
        self.assertEqual(d["acq"]["where"], [])                              # 직업이 다른 같은 이름 장갑의 문구는 가져오지 않는다

    def test_exotic_weapon_fixed_full_text(self):
        d = codex.detail(300, self.M, wl())
        self.assertEqual([p["n"] for p in d["fixed"]], ["경이 고유", "경이 특성"])
        self.assertGreater(len(d["fixed"][0]["d"]), farmcard.DESC_MAX)       # 도감은 게임 속 설명을 자르지 않는다
        self.assertEqual([t["k"] for t in d["acq"]["tags"]][:1], ["raid"])
        self.assertNotIn("end", d)
        self.assertNotIn("mates", d)

    def test_endgame_matches_farm_card(self):
        w = wl()
        d = codex.detail(100, self.M, w)
        self.assertEqual(set(d["end"]), {"PvE", "PvP"})
        e = d["end"]["PvE"]
        self.assertEqual(e["h"], 101)                                        # 파밍 카드와 같은 표시 판본 (최근 시즌)
        b = builds.resolved(self.M)["builds"][0]
        b = dict(b, traits=[], weapon_traits={})
        card = farmcard.weapon(b, next(x for x in b["weapons"] if x["n"] == "출처 소총"), self.M, w)
        pair = lambda r: [[p["n"] for p in c["perks"]] + [c["rank"], c["weak"]] for c in r["combos"]]
        self.assertEqual(pair(e["roll"]), pair(card["roll"]))                # 목표 조합·순위·근거 약함 표시가 카드와 같다
        self.assertEqual(e["roll"]["combos"][0]["perks"][0]["n"], "T11")
        self.assertNotIn("_t", e["roll"])
        does = e["does"]
        self.assertEqual([(p["n"], p["col"]) for p in does], [("T11", 3), ("T21", 4)])
        self.assertGreater(len(does[0]["d"]), farmcard.DESC_MAX)             # '이 조합이 하는 일'은 설명 전체
        self.assertIsNotNone(e["roll"]["pop"])                               # light.gg 블록 (다른 판본 자료)
        only = codex.detail(100, self.M, w, "PvP")
        self.assertEqual(set(only["end"]), {"PvP"})                          # 빌드 용도가 정해지면 그 용도만
        self.assertIn("mates", d)
        json.dumps(d)

    def test_mates_from_builds_prefer_other_slot(self):
        mt = codex.detail(101, self.M, wl())["mates"]
        self.assertEqual((mt["by"], mt["n"]), ("builds", 2))
        names = [(r["n"], r["k"], r["same"]) for r in mt["rows"]]
        self.assertEqual(names[0][1], 1)
        self.assertEqual({n for n, _, _ in names}, {"경이 저격총", "권총 X", "기관단총 Y"})
        self.assertTrue(all(not s for _, _, s in names))                     # 다른 칸 무기 (같은 칸은 뒤로)
        self.assertNotIn("출처 소총", {n for n, _, _ in names})

    def test_mates_fallback_same_kind(self):
        mt = codex.detail(104, self.M, wl())["mates"]
        self.assertEqual((mt["by"], mt["n"]), ("type", 1))                   # 이 무기를 쓰는 빌드가 없으면 같은 종류·속성 무기의 빌드
        self.assertEqual([r["n"] for r in mt["rows"]], ["짝 무기"])           # 같은 종류 무기(닮은 소총)는 짝으로 세지 않는다

    def test_mates_none(self):
        self.assertNotIn("mates", codex.detail(310, self.M, wl()))           # 같은 종류·속성 무기를 쓰는 빌드도 없으면 칸을 숨긴다

    def test_not_codex_and_memo(self):
        self.assertIsNone(codex.detail(600, self.M, wl()))
        self.assertIsNone(codex.detail(11, self.M, wl()))
        w = wl()
        self.assertIs(codex.detail(500, self.M, w), codex.detail(500, self.M, w))
        with mock.patch.object(codex, "DETAIL_MAX", 2):
            for h in (100, 101, 102, 103):
                codex.detail(h, self.M, w)
            self.assertEqual(len(codex._detail["rows"]), 2)


class BuildsIntegration(Base):
    def snap(self, items=()):
        chars = {"c-hunter": {"cls": 1, "light": 400}}
        return {"items": {str(i): {"id": str(i), "h": h, "loc": "vault", "b": ITEMS[str(h)]["b"], "pw": 400, "v": {"g": "ok", "r": ["ok"]}}
                          for i, h in enumerate(items)},
                "chars": chars, "order": list(chars), "ver": 0xFFFFF}

    def test_listing_exotic_weapons(self):
        rows = {b["id"]: b for b in builds.listing(self.snap([300]), self.M, "c-hunter")["builds"]}
        self.assertEqual(rows["b1"]["xw"], [{"n": "경이 저격총", "i": "/Exotic Sniper.jpg", "owned": True}])
        self.assertEqual(rows["b2"]["xw"], [])
        self.assertEqual(rows["b4"]["xw"][0]["owned"], False)

    def test_item_detail_uses_rows_and_tiers(self):
        d = builds.item_detail("101", self.snap(), self.M, wl(), "c-hunter")
        u = {x["id"]: x for x in d["uses"]}
        self.assertEqual(set(u), {"b1", "b2"})
        self.assertEqual((u["b2"]["mode"], u["b2"]["old"], u["b2"]["moba"], u["b2"]["summary"]), ("crucible", True, 321, "b2 요약"))
        self.assertEqual(u["b1"]["good"], ["애드 정리", "솔로"])
        self.assertIsNone(u["b1"]["moba"])
        legend = builds.item_detail("310", self.snap([311]), self.M, wl(), "c-hunter")
        self.assertEqual(legend["uses"], [])                                 # 경이 길잡이별을 쓰는 빌드는 전설 길잡이별의 빌드가 아니다
        self.assertEqual(legend["owned"], [])                                # 경이 사본은 전설 사본이 아니다
        exo = builds.item_detail("311", self.snap([311]), self.M, wl(), "c-hunter")
        self.assertEqual([x["id"] for x in exo["uses"]], ["b4"])
        self.assertEqual(exo["owned"], ["0"])


class Http(Base):
    """/api/codex: 로그인이 필요하고(기존 /api/* 와 같은 경로), 만들어 둔 gzip 과 ETag 를 쓴다."""

    def call(self, user, extra=None):
        import server
        h = server.Handler.__new__(server.Handler)
        h.path, h.command, h.request_version, h.requestline = "/api/codex", "GET", "HTTP/1.1", "GET /api/codex HTTP/1.1"
        h.client_address, h.close_connection = ("127.0.0.1", 5), False
        h.server = types.SimpleNamespace(allowed_hosts={"localhost:7777"})
        msg = email.message.Message()
        msg["Host"] = "localhost:7777"
        msg["Accept-Encoding"] = "gzip"
        for k, v in (extra or {}).items():
            msg[k] = v
        h.headers, h.wfile = msg, io.BytesIO()
        auth = types.SimpleNamespace(session_user=lambda sid: user, invite_cookie_ok=lambda c: True)
        hub = types.SimpleNamespace(ready=True, boot_error=None, M=self.M, touch=lambda mid: None)
        with mock.patch.object(server, "AUTH", auth), mock.patch.object(server, "HUB", hub), mock.patch.object(server, "HOSTED", False):
            h.do_GET()
        raw = h.wfile.getvalue()
        head, _, body = raw.partition(b"\r\n\r\n")
        lines = head.decode().split("\r\n")
        hdr = {k.lower(): v for k, v in (x.split(": ", 1) for x in lines[1:])}
        return int(lines[0].split()[1]), hdr, body

    def test_login_required(self):
        code, _, body = self.call(None)
        self.assertEqual(code, 401)
        self.assertIn("로그인", json.loads(body)["error"])

    def test_gzip_etag_304(self):
        code, hdr, body = self.call("mid-1")
        self.assertEqual((code, hdr.get("content-encoding")), (200, "gzip"))
        data = json.loads(gzip.decompress(body))
        self.assertEqual(len(data["rows"]), 12)
        self.assertEqual(hdr["cache-control"], "no-cache")
        code2, hdr2, body2 = self.call("mid-1", {"If-None-Match": hdr["etag"]})
        self.assertEqual((code2, body2), (304, b""))


class Static(unittest.TestCase):
    """화면 정적 검사: 탭 이름·주소, CSP(인라인 style·innerHTML 금지), 높이 고정 규칙과 겹치지 않는 클래스."""
    STATIC = pathlib.Path(WEB) / "static"

    def js(self, n):
        return (self.STATIC / "js" / n).read_text(encoding="utf-8")

    def test_tab_and_routes(self):
        main = self.js("main.js")
        self.assertRegex(main, r'setView\("codex"\) \}, "도감", h\("kbd", null, "F"\)')
        self.assertNotIn("획득 경로", main)
        self.assertIn('codex: "v-item", item: "v-item"', main)
        self.assertIn('if (v === "codex" && isHash) v = "item";', main)     # #codex/<해시> 도 상세로
        self.assertIn('setView("codex"); }', main)                           # F 키
        item, codex_js = self.js("item.js"), self.js("codex.js")
        self.assertIn('"/#build/" + encodeURIComponent(u.id)', item)
        self.assertIn('href: "/#item/" + r.h', codex_js)                     # 카드는 실제 링크 (새 탭 가능)
        self.assertIn('href: "/#item/" + x.h', item)                         # 같이 쓰면 좋은 무기도 링크
        self.assertIn("sessionStorage", codex_js)
        self.assertNotIn("findBox", item)                                    # 무기 이름 검색은 도감 목록으로 흡수
        self.assertIn('"weapon", "경이 무기별 묶음"', self.js("buildlist.js"))

    def test_csp_and_heights(self):
        css = (self.STATIC / "css" / "app.css").read_text(encoding="utf-8")
        fixed = {m[1] for m in re.finditer(r"(?m)^\.([\w-]+)\s*\{([^}]*)\}", css) if re.search(r"(?<![\w-])height:\s*\d+px", m[2])}
        for name in ("codex.js", "item.js"):
            src = self.js(name)
            self.assertNotIn("innerHTML", src, name)
            self.assertNotRegex(src, r'style: "', name)
            used = {c for s in re.findall(r'h\("(?:section|article|header|details|table|div|ul|ol|li|dl|p|a|aside|nav)", \{ class: "([^"]+)"', src)
                    for c in s.split()}
            self.assertEqual(used & fixed - {"gicon", "btn"}, set(), name)      # 아이콘 칸·버튼은 높이가 정해진 것이 맞다
        self.assertRegex(css, r"@media \(max-width: 760px\) \{[^@]*\.cx-card \{ grid-template-columns: 44px")


class RealFiles(unittest.TestCase):
    """실제 슬림 매니페스트·카탈로그·위시리스트가 있으면: 목록 전체와 구획마다 상세 몇 개를 끝까지 돈다 (없으면 건너뜀)."""

    def test_real(self):
        slim = os.path.join(WEB, "data", "manifest", os.path.basename(manifest.SLIM))
        txt = os.path.join(WEB, "data", "wishlist", "voltron.txt")
        if not (os.path.exists(slim) and os.path.exists(txt)):
            self.skipTest("슬림 매니페스트·위시리스트 파일이 없어 건너뜀")
        with open(slim, encoding="utf-8") as f:
            M = json.load(f)
        M["version"] = "real-codex"
        try:
            with open(os.path.join(WEB, "data", "manifest", "watermark-to-season.json"), encoding="utf-8") as f:
                M["w2s"] = {k: v for k, v in json.load(f).items() if isinstance(v, int)}
        except (OSError, ValueError):
            pass
        w = wishlist.Wishlist(M["items"])
        # 네트워크 없이: 내려받기(ensure_files)를 끄고 저장된 파일만 읽는다 (test_integrate 의 RealCatalog 와 같은 방식)
        with mock.patch.object(wishlist, "TXT", txt), \
                mock.patch.object(wishlist, "T2E_PATH", os.path.join(WEB, "data", "wishlist", "trait-to-enhanced-trait.json")), \
                mock.patch.object(wishlist.Wishlist, "ensure_files", lambda self, log=print: None):
            w.load(log=lambda *a: None)
        data = codex.listing(M)
        self.assertGreater(len(data["rows"]), 1000)
        by = {}
        for r in data["rows"]:
            by.setdefault((r["it"], r["tt"]), []).append(r)
        for key, rows in by.items():
            for r in rows[:: max(1, len(rows) // 12)]:
                d = codex.detail(r["h"], M, w)
                json.dumps(d)
                self.assertIn("acq", d)


if __name__ == "__main__":
    unittest.main()
