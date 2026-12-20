"""네트워크 없이 도는 단위 시험: 무기 파밍 카드 (d2/farmcard.py) 와 비슷한 무기(advice.equivalents)의 열별 판정.

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import copy, json, os, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)

from d2 import advice, builds, farmcard, gamedata, manifest, wishlist   # noqa: E402
from d2.model import B_ENERGY, B_KINETIC, B_POWER   # noqa: E402

RIFLE, SNIPER, PISTOL = 6, 12, 17
DM_SOLAR, DM_VOID = 3, 4


def plug(n, pc, **kw):
    return dict({"n": n, "pc": pc, "tt": 2, "it": 19, "i": f"/{n}.png", "d": f"{n} 설명 " + "가" * 300}, **kw)


def wdef(n, st, b=B_ENERGY, dm=DM_SOLAR, tt=5, a=1, **kw):
    return dict({"n": n, "it": 3, "tt": tt, "st": st, "t": f"종류{st}", "b": b, "dm": dm, "a": a, "i": f"/{n}.jpg"}, **kw)


def pool(frame, c3, c4, extra=()):
    return [[[frame], 0], [[31, 32], 1], [[41, 42], 1], [list(c3), 1], [list(c4), 1]] + [list(x) for x in extra]


ITEMS = {
    "1": plug("정밀 프레임", "intrinsics"), "2": plug("적응형 프레임", "intrinsics"), "3": plug("경이 고유 효과", "intrinsics"),
    "11": plug("T11", "frames"), "12": plug("T12", "frames"), "13": plug("T13", "frames", e="Trait Thirteen"),
    "14": plug("경이 특성", "frames"),
    "21": plug("T21", "frames", e="Trait Twenty-One"), "22": plug("T22", "frames"), "23": plug("T23", "frames"),
    "31": plug("총열A", "barrels"), "32": plug("총열B", "barrels"), "41": plug("탄창A", "magazines"), "42": plug("탄창B", "magazines"),
    "51": plug("기원A", "origins"),
    # 출처 소총: 옛 판본(시즌 20, 획득처 문구 있음)과 최근 판본(시즌 28, 문구 없음·상인 분류 근거만). 특성 풀이 다르다
    "100": wdef("출처 소총", RIFLE, w="/old.png", src="출처: 옛 활동", ps=pool(1, [11, 12], [21, 22])),
    "101": wdef("출처 소총", RIFLE, w="/new.png", ps=pool(1, [11, 13], [21, 23], [[[51], 0]]),
                vc=[{"v": "최고급 작전 조율", "c": "무기", "px": 1}]),
    # 위시리스트가 옛 판본에만 있는 무기
    "130": wdef("옛 추천 소총", RIFLE, b=B_KINETIC, w="/old.png", src="출처: 옛 활동", ps=pool(2, [11], [21])),
    "131": wdef("옛 추천 소총", RIFLE, b=B_KINETIC, w="/new.png", ps=pool(2, [12], [22])),
    # 비슷한 무기 후보 (같은 종류·탄약)
    "110": wdef("닮은 소총", RIFLE, w="/new.png", src="출처: 새 활동.", ps=pool(1, [13], [23])),
    "111": wdef("다른 칸 소총", RIFLE, b=B_KINETIC, w="/new.png", src="출처: 새 활동.", ps=pool(1, [13], [23])),
    "112": wdef("한 열 소총", RIFLE, dm=DM_VOID, w="/new.png", ps=pool(2, [13, 23], [22])),
    "113": wdef("옛 문구 소총", RIFLE, dm=DM_VOID, w="/new.png", ps=pool(1, [12], [22])),
    "114": wdef("옛 문구 소총", RIFLE, dm=DM_VOID, w="/old.png", src='출처: "유리 금고" 레이드', ps=pool(1, [12], [22])),
    "115": wdef("상관없는 소총", RIFLE, dm=DM_VOID, ps=pool(2, [12], [22])),
    # 경이, 다른 공략의 무기
    "200": wdef("경이 저격총", SNIPER, b=B_KINETIC, tt=6, a=2, src='출처: "유리 금고" 레이드', ps=[[[3, 3], 1], [[14], 1]],
                rq=["forsaken", "a", "마지막 소원"]),
    "201": wdef("다른 경이", PISTOL, b=B_KINETIC, tt=6),
    "120": wdef("다른 공략 권총", PISTOL, b=B_KINETIC, w="/new.png", src="출처: 새 활동", ps=pool(2, [11], [21])),
    "121": wdef("통계 권총", PISTOL, b=B_KINETIC, w="/new.png", ps=pool(2, [11], [21])),
}
M = {"version": "t", "items": ITEMS, "plugSets": {}, "modSets": {}, "damage": {}, "vendors": [],
     "w2s": {"/new.png": 28, "/old.png": 20}, "seasons": {"28": ["새 시즌", "2025-12-02", ""], "20": ["옛 시즌", "2023-02-28", ""]},
     "buckets": {str(B_KINETIC): "물리 무기", str(B_ENERGY): "에너지 무기", str(B_POWER): "파워 무기"}}


def wl():
    w = wishlist.Wishlist(ITEMS)
    w.notes = ["a |tags:pve", "b |tags:pve,god", "c |tags:pve"]
    w.raw = {"100": [("12,22", 0), ("12,22", 1), ("12,22", 2)],
             "101": [("31,41,11,21", 0), ("11,21", 1), ("13,23", 2), ("12,22", 1)],
             "130": [("11,21", 0)], "110": [("13,23", 0)], "120": [("11,21", 0)]}
    return w


def top(h, en=None, **kw):
    d = ITEMS[str(h)]
    hs = sorted(int(k) for k, v in ITEMS.items() if v.get("it") == 3 and v["n"] == d["n"])
    return dict({"en": en or d["n"], "n": d["n"], "h": h, "hs": hs, "srcs": [], "exo": d["tt"] == 6}, **kw)


def build(weapons=(), exotic_weapons=(), traits=(), mode="pve", bid="t", name="시험 빌드", **kw):
    return dict({"id": bid, "name": name, "cls": 1, "element": "solar", "mode": mode, "good": [], "stats": [], "parts": [],
                 "exotics": [], "weapons": list(weapons), "exoticWeapons": list(exotic_weapons),
                 "traits": [{"n": t, "i": f"/{t}.png", "d": "설명"} for t in traits]}, **kw)


def cards(b, w="default", **kw):
    kw.setdefault("catalog", [b])
    kw.setdefault("usage_block", {})
    return farmcard.cards(b, M, wl() if w == "default" else w, **kw)


def slot(cs, bk):
    return next(c for c in cs if c["b"] == bk)


class Cards(unittest.TestCase):
    def test_three_slots_and_shape(self):
        cs = cards(build([top(100)]))
        self.assertEqual([(c["b"], c["slot"]) for c in cs], [(B_KINETIC, "물리"), (B_ENERGY, "에너지"), (B_POWER, "파워")])
        c = slot(cs, B_ENERGY)
        self.assertEqual((c["src"], c["alts"]["kind"]), ("guide", "legendary"))
        w = c["picks"][0]
        for k in ("h", "n", "en", "i", "t", "dm", "a", "exo", "ver", "frame", "roll", "fixed", "where", "tags"):
            self.assertIn(k, w)
        for k in ("combos", "guide_traits", "barrel", "magazine", "mw", "origin", "mod", "mode_note", "none_why"):
            self.assertIn(k, w["roll"])
        json.dumps(cs)                                                   # 그대로 응답에 실을 수 있어야 한다

    def test_version_is_consistent(self):
        """표시 판본 = 최근 시즌. 목표 조합·획득처·꼬리표가 모두 그 판본 기준이다."""
        w = slot(cards(build([top(100)])), B_ENERGY)["picks"][0]
        self.assertEqual(w["ver"], {"h": 101, "season": "새 시즌", "snum": 28, "old": False, "note": None})
        c3, c4 = set(ITEMS["101"]["ps"][3][0]), set(ITEMS["101"]["ps"][4][0])
        self.assertTrue(w["roll"]["combos"])
        for cb in w["roll"]["combos"]:
            self.assertIn(cb["perks"][0]["h"], c3)
            self.assertIn(cb["perks"][1]["h"], c4)
            self.assertEqual([p["col"] for p in cb["perks"]], [3, 4])
        names = [[p["n"] for p in cb["perks"]] for cb in w["roll"]["combos"]]
        self.assertNotIn(["T12", "T22"], names)                          # 옛 판본에만 있는 조합은 목표가 아니다
        # 옛 판본의 획득처 문구는 최신 것처럼 합치지 않고 판본을 적는다
        self.assertEqual(w["where"], [{"text": "옛 활동", "season": "옛 시즌", "snum": 20, "cur": False}])
        self.assertEqual(farmcard.where_line(w), "옛 활동 (시즌 20 판본의 획득처)")
        tags = {t["k"]: t["t"] for t in w["tags"]}
        self.assertEqual(tags["vendor"], "최고급 작전 조율 — 무기 목록에 있음(지금 판매 여부는 아님)")
        self.assertEqual(tags["season"], "출시: 시즌 28")
        self.assertNotIn("unknown", tags)
        self.assertEqual(w["frame"]["n"], "정밀 프레임")

    def test_wishlist_order_and_parts(self):
        w = slot(cards(build([top(100)])), B_ENERGY)["picks"][0]
        r = w["roll"]
        first, second = r["combos"]
        self.assertEqual(([p["n"] for p in first["perks"]], first["sup"], first["of"], first["by"], first["weak"]),
                         (["T11", "T21"], 2, 3, "wishlist", False))
        self.assertEqual((second["sup"], second["weak"], second["by"]), (1, True, "wishlist"))   # 추천 메모 1개 = 근거 약함
        self.assertEqual(farmcard.keys(w), ["T11", "T21"])               # 핵심 특성 = 1순위 조합 (같은 계산)
        self.assertEqual(farmcard.legacy_roll(w), {"names": ["T11", "T21"], "sup": 2, "of": 3, "god": True, "tags": ["PvE"]})
        self.assertEqual([(p["n"], p["sup"]) for p in r["barrel"]], [("총열A", 1)])       # 열마다 추천 메모가 있는 것만
        self.assertEqual([(p["n"], p["sup"]) for p in r["magazine"]], [("탄창A", 1)])
        self.assertEqual(r["origin"]["best"]["n"], "기원A")
        self.assertTrue(r["origin"]["only"])                             # 하나뿐인 기원 특성에는 앱 점수를 붙이지 않는다
        self.assertNotIn("score", r["origin"]["best"])
        self.assertLessEqual(len(first["perks"][0]["d"]), farmcard.DESC_MAX)

    def test_guide_trait_first(self):
        w = slot(cards(build([top(100)], traits=["T13", "없는 특성"])), B_ENERGY)["picks"][0]
        r = w["roll"]
        self.assertEqual(([p["n"] for p in r["combos"][0]["perks"]], r["combos"][0]["by"], r["combos"][0]["weak"]),
                         (["T13", "T23"], "guide_trait", True))           # 공략 특성을 담은 조합이 먼저 (메모 1개라 근거 약함 표시)
        self.assertEqual((r["combos"][1]["by"], r["combos"][1]["sup"]), ("wishlist", 2))
        self.assertEqual(r["keys"], ["T13", "T23"])
        self.assertEqual([(g["n"], g["in_pool"], g.get("col"), g["src"]) for g in r["guide_traits"]],
                         [("T13", True, 3, "build"), ("없는 특성", False, None, "build")])

    def test_weapon_traits_pair_without_wishlist(self):
        """카탈로그 weapon_traits 가 3열·4열을 둘 다 적었는데 위시리스트에 그 조합이 없으면 공략 조합을 메모 0개로 맨 앞에."""
        b = build([top(100, en="Source Rifle")], weapon_traits={"Source Rifle": ["Trait Thirteen", "Trait Twenty-One"]})
        r = slot(cards(b), B_ENERGY)["picks"][0]["roll"]
        self.assertEqual(([p["n"] for p in r["combos"][0]["perks"]], r["combos"][0]["sup"], r["combos"][0]["by"], r["combos"][0]["weak"]),
                         (["T13", "T21"], 0, "guide_trait", True))
        self.assertEqual({g["src"] for g in r["guide_traits"]}, {"weapon"})
        self.assertEqual({cb["by"] for cb in r["combos"][1:]}, {"guide_trait"})     # 나머지도 공략 특성을 하나씩 담고 있다
        self.assertLessEqual(len(r["combos"]), farmcard.COMBO_MAX)
        self.assertEqual((r["combos"][0]["rank"], r["combos"][0]["gsrc"]), (0, "weapon"))   # 순위 없는 출처 조합
        # 빌드 전체에 적힌 특성(어느 무기용인지 기록 없음)으로는 조합을 만들지 않는다 — 만들 수 있는 짝이 하나뿐이어도.
        # 위시리스트 조합 중 그 특성을 담은 것을 앞에 둘 뿐이고(gsrc build), 추천 메모 0개짜리 목표는 생기지 않는다
        one = slot(cards(build([top(100)], traits=["T13", "T21"])), B_ENERGY)["picks"][0]["roll"]
        self.assertTrue(one["combos"] and all(cb["sup"] > 0 and cb["rank"] >= 1 for cb in one["combos"]))
        self.assertEqual((one["combos"][0]["by"], one["combos"][0]["gsrc"]), ("guide_trait", "build"))
        self.assertNotIn(["T13", "T21"], [[p["n"] for p in cb["perks"]] for cb in one["combos"]])
        self.assertEqual({g["src"] for g in one["guide_traits"]}, {"build"})
        self.assertNotIn("_t", one)                                       # 보유 판정용 목표는 응답에 싣지 않는다
        many = slot(cards(build([top(100)], traits=["T13", "T11", "T21", "T23"])), B_ENERGY)["picks"][0]["roll"]
        self.assertTrue(all(cb["sup"] > 0 for cb in many["combos"]))
        self.assertEqual(many["combos"][0]["by"], "guide_trait")

    def test_old_version_when_wishlist_only_there(self):
        w = slot(cards(build([top(130)])), B_KINETIC)["picks"][0]
        self.assertEqual((w["ver"]["h"], w["ver"]["old"]), (130, True))
        self.assertIn("시즌 20", w["ver"]["note"])
        self.assertEqual(w["ver"]["newer"], {"h": 131, "season": "새 시즌", "snum": 28})   # 더 최근 판본이 있다는 사실은 알린다
        self.assertEqual([p["h"] for p in w["roll"]["combos"][0]["perks"]], [11, 21])
        self.assertTrue(w["where"][0]["cur"])                             # 획득처도 같은 판본 것

    def test_no_wishlist(self):
        w = slot(cards(build([top(100)], traits=["T13"]), w=None), B_ENERGY)["picks"][0]
        self.assertEqual((w["roll"]["combos"], w["roll"]["none_why"]), ([], "위시리스트를 불러오지 못했습니다"))
        self.assertEqual(w["roll"]["keys"], ["T13"])                      # 추천 조합이 없으면 공략 특성 중 이 무기에 나오는 것
        w = slot(cards(build([top(110)])), B_ENERGY)["picks"][0]
        self.assertFalse(w["roll"]["mode_note"])
        b = build([top(110)], mode="crucible")
        self.assertEqual(slot(cards(b), B_ENERGY)["picks"][0]["roll"]["mode_note"], "PvP 추천 조합 없음 — PvE 조합")

    def test_similar_group(self):
        g = slot(cards(build([top(100)], traits=["T13"])), B_ENERGY)["alts"]["groups"][0]
        self.assertEqual((g["by"], g["label"]), ("similar", "비슷한 무기 (앱이 고름)"))
        names = [a["n"] for a in g["items"]]
        self.assertEqual(names[0], "닮은 소총")                            # 같은 칸이 먼저
        self.assertLess(names.index("닮은 소총"), names.index("다른 칸 소총"))
        self.assertNotIn("상관없는 소총", names)
        by = {a["n"]: a for a in g["items"]}
        self.assertEqual(by["닮은 소총"]["match"], "속성·프레임 동일 · 3열 T13 ○ / 4열 T23 ○")
        self.assertEqual(by["닮은 소총"]["roll1"], ["T13", "T23"])
        self.assertFalse(by["다른 칸 소총"]["slot"])
        self.assertIn("3열 T13 ○ / 4열 T23 ✕", by["한 열 소총"]["match"])   # 같은 열에만 있으면 함께 못 끼운다
        self.assertEqual([t["k"] for t in by["한 열 소총"]["tags"]], ["unknown"])
        old = by["옛 문구 소총"]                                           # 옛 판본 문구는 판본 표기와 함께
        self.assertEqual((old["where"][0]["text"], old["where"][0]["cur"]), ('"유리 금고" 레이드', False))
        self.assertIn("레이드 전리품 (시즌 20 판본 기준)", [t["t"] for t in old["tags"]])
        for a in g["items"]:
            self.assertNotEqual(ITEMS[str(a["h"])]["tt"], 6)

    def test_exotic_slot_alternatives(self):
        b = build([top(100)], [top(200)])
        o1 = build([top(120), top(201)], bid="o1", name="다른 공략")           # weapons 에 잘못 든 경이는 대안이 되지 않는다
        o2 = build([top(121)], bid="o2", name="다른 속성 공략", element="void")
        ub = {"name": "PvE", "from": "2026-12-14", "to": "2026-12-15", "exotics": ["경이 투구"],
              "combo": {"n": 8, "low": False, "slots": {str(B_KINETIC): [
                  {"h": 200, "name": "경이 저격총", "n": 6, "p": 75, "perks": []},
                  {"h": 121, "name": "통계 권총", "n": 3, "p": 38, "perks": [{"n": "T11", "p": 67}]}]}},
              "subclass": {"n": 500, "low": False, "slots": {}}}
        c = slot(cards(b, catalog=[b, o1, o2], usage_block={"mode": None, "build": ub}), B_KINETIC)
        w = c["picks"][0]
        self.assertTrue(w["exo"])
        self.assertIsNone(w["roll"])
        self.assertEqual([f["n"] for f in w["fixed"]], ["경이 고유 효과", "경이 특성"])
        self.assertEqual({t["k"]: t["t"] for t in w["tags"]}, {"raid": "레이드 전리품", "dlc": "확장팩 포세이큰 팩 필요"})
        self.assertEqual((c["alts"]["kind"], c["alts"]["note"]), ("exotic", farmcard.NOTE_EXOTIC))
        other, use = c["alts"]["groups"]
        self.assertEqual((other["by"], [(a["n"], a["from"], a["nb"]) for a in other["items"]]),
                         ("other_builds", [("다른 공략 권총", "다른 공략", 1)]))
        self.assertEqual((use["by"], use["scope"], [(a["n"], a["share"], a["k"], a["of"], a["period"]) for a in use["items"]]),
                         ("usage", "combo", [("통계 권총", "8명 중 3명", 3, 8, "2026-12-14~2026-12-15")]))   # 분모 10 미만: 비율 대신
        self.assertIn("경이 투구", use["note"])
        for g in c["alts"]["groups"]:
            for a in g["items"]:
                self.assertNotEqual(ITEMS[str(a["h"])]["tt"], 6)           # 경이 대안에 경이 없음

    def test_usage_falls_back_to_subclass(self):
        ub = {"name": "PvE", "from": "2026-12-14", "to": "2026-12-15", "exotics": [], "combo": None,
              "subclass": {"n": 40, "low": False, "slots": {str(B_KINETIC): [{"h": 121, "name": "통계 권총", "n": 10, "perks": []}]}}}
        g = slot(cards(build([top(100)]), usage_block=ub), B_KINETIC)["alts"]["groups"][0]
        self.assertEqual((g["scope"], g["items"][0]["share"]), ("subclass", "25% (40명 중 10명)"))

    def test_empty_slot(self):
        cs = cards(build([top(100)]))
        c = slot(cs, B_POWER)
        self.assertEqual((c["src"], c["picks"], c["alts"]["kind"], c["alts"]["note"], c["alts"]["groups"]),
                         ("none", [], "empty", farmcard.NOTE_EMPTY, []))     # 후보가 없으면 그룹을 비운다
        self.assertEqual(slot(cards(build()), B_ENERGY)["alts"]["kind"], "empty")

    def test_missing_and_unknown_items(self):
        b = build([{"en": "Nope", "n": "Nope", "miss": 1}, top(100, hs=[999])])
        self.assertEqual([len(c["picks"]) for c in cards(b)], [0, 0, 0])
        self.assertIsNone(farmcard.weapon(b, None, M))

    def test_attach_owned_copies(self):
        cs = cards(build([top(100)]))
        before = copy.deepcopy(cs)
        row = lambda i, h, g, sk, **kw: dict({"id": i, "h": h, "loc": "vault", "b": B_ENERGY, "eq": 0, "pw": 400,
                                              "v": {"g": g}, "sk": sk}, **kw)
        snap = {"items": {"a": row("a", 100, "ok", [[1, 12, []], [1, 22, []]]),
                          "b": row("b", 101, "great", [[1, 13, [11]], [1, 21, []]]),
                          "c": row("c", 110, "na", [])}}
        out = farmcard.attach_owned(cs, snap, "c1", M, None)
        self.assertEqual(cs, before)                                       # 메모한 카드를 고치지 않는다
        own = slot(out, B_ENERGY)["picks"][0]["own"]
        self.assertEqual(own, {"n": 2, "best": "great", "est": False, "has_target": True, "target": "shown", "ids": ["b", "a"]})
        alt = next(a for a in slot(out, B_ENERGY)["alts"]["groups"][0]["items"] if a["n"] == "닮은 소총")
        self.assertEqual(alt["own"], {"n": 1, "ids": ["c"]})
        none = farmcard.attach_owned(cs, {"items": {}}, None, M)
        self.assertEqual(slot(none, B_ENERGY)["picks"][0]["own"],
                         {"n": 0, "best": None, "est": False, "has_target": False, "target": None, "ids": []})

    def test_find_helpers(self):
        cs = cards(build([top(100)], [top(200)]))
        self.assertEqual(farmcard.find(cs, "출처 소총")["h"], 101)
        self.assertIsNone(farmcard.find(cs, "없는 무기"))
        self.assertEqual(farmcard.keys(farmcard.find(cs, "경이 저격총")), [])
        self.assertIsNone(farmcard.legacy_roll(farmcard.find(cs, "경이 저격총")))
        self.assertEqual(farmcard.where_line(farmcard.find(cs, "경이 저격총")), '"유리 금고" 레이드')
        self.assertIsNone(farmcard.where_line(None))


class ReviewFixes(unittest.TestCase):
    """검토에서 나온 결함의 회귀 시험."""

    @staticmethod
    def row(i, h, sk, g="ok"):
        return {"id": i, "h": h, "loc": "vault", "b": ITEMS[str(h)]["b"], "eq": 0, "pw": 400, "v": {"g": g}, "sk": sk}

    def test_has_target_is_judged_per_column(self):
        """목표 3열+4열 특성이 사본의 같은 열에만 있으면 함께 끼울 수 없다 -> 목표 조합을 가진 것이 아니다."""
        tg = {}
        cs = cards(build([top(100)]), targets=tg)
        self.assertEqual(tg[101][0], (("T11", "T21"), "shown"))
        same_col = {"items": {"a": self.row("a", 101, [[1, 12, []], [1, 21, [11]]])}}      # T11 이 4열 선택지로만 있다
        own = slot(farmcard.attach_owned(cs, same_col, None, M, None, tg), B_ENERGY)["picks"][0]["own"]
        self.assertEqual((own["n"], own["has_target"], own["target"]), (1, False, None))
        ok = {"items": {"a": self.row("a", 101, [[1, 12, [11]], [1, 22, [21]]])}}          # 끼워 둔 것이 아니어도 고를 수 있으면 가진 것
        own = slot(farmcard.attach_owned(cs, ok, None, M, None, tg), B_ENERGY)["picks"][0]["own"]
        self.assertEqual((own["has_target"], own["target"]), (True, "shown"))
        self.assertEqual(farmcard.copy_cols(ok["items"]["a"], ITEMS), [{"T12", "T11"}, {"T22", "T21"}])

    def test_tied_combo_cut_from_screen_still_counts(self):
        """동률 조합을 COMBO_MAX 로 자른 것은 화면 사정이다: 잘린 동률 조합을 가진 사본은 '목표 조합 없음'이 아니다."""
        w = wl()
        w.raw = dict(w.raw, **{"101": [("11,21", 0), ("13,23", 2)]})       # 추천 메모 1개씩, 같은 지지 수준
        w.loaded_at = "tied"                                               # 다른 시험의 메모(위시리스트 객체 id 재사용)와 섞이지 않게
        tg = {}
        with mock.patch.object(farmcard, "COMBO_MAX", 1):
            cs = cards(build([top(100)]), w=w, targets=tg)
        r = slot(cs, B_ENERGY)["picks"][0]["roll"]
        self.assertEqual((len(r["combos"]), r["tied_more"]), (1, 1))
        self.assertEqual(sorted(k for _, k in tg[101]), ["shown", "tied"])
        cut = next(p for p, k in tg[101] if k == "tied")
        h3 = next(h for h in ("11", "13") if ITEMS[h]["n"] == cut[0])
        h4 = next(h for h in ("21", "23") if ITEMS[h]["n"] == cut[1])
        snap = {"items": {"a": self.row("a", 101, [[1, int(h3), []], [1, int(h4), []]])}}
        own = slot(farmcard.attach_owned(cs, snap, None, M, None, tg), B_ENERGY)["picks"][0]["own"]
        self.assertEqual((own["has_target"], own["target"]), (True, "tied"))
        shown_only = slot(farmcard.attach_owned(cs, snap, None, M, None), B_ENERGY)["picks"][0]["own"]
        self.assertEqual(shown_only["has_target"], False)                 # 목표 전체를 안 주면 화면에 실린 조합만 본다

    def test_dlc_tag_from_another_version_names_that_version(self):
        """표시 판본에 입장 조건 근거가 없고 옛 판본에만 있으면, 그 판본을 적는다 (표시 판본의 조건처럼 단정하지 않는다)."""
        items = dict(ITEMS)
        items["140"] = wdef("열쇠 소총", RIFLE, w="/old.png", src="출처: 옛 던전", ps=pool(1, [11], [21]),
                            rq=["witch_queen" + gamedata.DUNGEON, "a", "옛 던전"])
        items["141"] = wdef("열쇠 소총", RIFLE, w="/new.png", src="출처: 새 활동", ps=pool(1, [11], [21]))
        M2 = dict(M, version="t-dlc", items=items)
        x = {"en": "Key Rifle", "n": "열쇠 소총", "h": 140, "hs": [140, 141], "srcs": [], "exo": False}
        b = build([x])
        w = slot(farmcard.cards(b, M2, None, catalog=[b], usage_block={}), B_ENERGY)["picks"][0]
        self.assertEqual(w["ver"]["h"], 141)
        dlc = next(t for t in w["tags"] if t["k"] == "dlc")
        self.assertTrue(dlc["t"].endswith("던전 열쇠 필요 (시즌 20 판본 기준)"), dlc["t"])
        self.assertIn("표시 판본과 다른 판본", dlc["why"])
        items["141"] = dict(items["141"], rq=["witch_queen" + gamedata.DUNGEON, "a", "새 던전"])      # 표시 판본 자체의 근거면 그대로
        M3 = dict(M, version="t-dlc2", items=items)
        w = slot(farmcard.cards(b, M3, None, catalog=[b], usage_block={}), B_ENERGY)["picks"][0]
        dlc = next(t for t in w["tags"] if t["k"] == "dlc")
        self.assertTrue(dlc["t"].endswith("던전 열쇠 필요"), dlc["t"])
        self.assertIn("새 던전", dlc["why"])

    def test_source_pair_without_wishlist_is_not_called_other_mode(self):
        """위시리스트에 조합이 전혀 없는 무기: '다른 용도 조합'이라고 하지 않고 위시리스트에 없다고 알린다."""
        b = build([top(121)], mode="crucible", weapon_traits={"통계 권총": [{"n": "T11"}, {"n": "T21"}]})
        r = slot(cards(b), B_KINETIC)["picks"][0]["roll"]
        self.assertEqual([(cb["sup"], cb["rank"], cb["by"]) for cb in r["combos"]], [(0, 0, "guide_trait")])
        self.assertIsNone(r["mode_note"])
        self.assertTrue(r["wl_none"])
        self.assertNotIn("wl_none", slot(cards(build([top(100)])), B_ENERGY)["picks"][0]["roll"])

    def test_exotic_plus_legendary_slot_keeps_similar_group(self):
        """경이와 전설이 같은 칸에 지정되면 전설 쪽 '비슷한 무기'도 싣는다."""
        c = slot(cards(build([top(120)], [top(200)])), B_KINETIC)
        self.assertEqual(([w["n"] for w in c["picks"]], c["alts"]["kind"]), (["경이 저격총", "다른 공략 권총"], "exotic"))
        sim = next(g for g in c["alts"]["groups"] if g["by"] == "similar")
        self.assertEqual((sim["for"], [a["n"] for a in sim["items"]]), ("다른 공략 권총", ["통계 권총"]))

    def test_similar_group_skips_weapons_the_build_already_names(self):
        g = slot(cards(build([top(100), top(110)], traits=["T13"])), B_ENERGY)["alts"]["groups"][0]
        self.assertEqual(g["for"], "출처 소총")
        self.assertNotIn("닮은 소총", [a["n"] for a in g["items"]])        # 같은 칸에 이미 지정된 공략 무기는 대체 후보가 아니다
        info, full = {}, {}
        advice.equivalents(ITEMS["101"], M, ["T13", "T23"], limit=1, info=info, exclude={"닮은 소총"})
        advice.equivalents(ITEMS["101"], M, ["T13", "T23"], limit=1, info=full)
        self.assertEqual(info["total"], full["total"] - 1)                # 잘린 수(more)도 뺀 뒤에 센다

    def test_exotic_columns_with_choices_are_not_fixed(self):
        """경이 무기의 특성 열에 선택지가 여럿이면(무작위·택1) 앞의 둘을 '고정 특성'으로 내지 않는다."""
        items = dict(ITEMS)
        items["210"] = wdef("무작위 경이", PISTOL, b=B_KINETIC, tt=6, ps=[[[3], 0], [[11, 12, 13], 1], [[21, 22], 0]])
        M2 = dict(M, version="t-exo", items=items)
        x = {"en": "Random Exotic", "n": "무작위 경이", "h": 210, "hs": [210], "srcs": [], "exo": True}
        b = build([], [x])
        w = slot(farmcard.cards(b, M2, None, catalog=[b], usage_block={}), B_KINETIC)["picks"][0]
        self.assertEqual([f["n"] for f in w["fixed"]], ["경이 고유 효과"])
        self.assertEqual([(c["n"], c["random"], [p["n"] for p in c["perks"]]) for c in w["choices"]],
                         [(3, True, []), (2, False, ["T21", "T22"])])      # 셋 이상은 수만(화면이 '특성 전체 보기'로 안내), 둘은 택1
        self.assertNotIn("choices", slot(cards(build([], [top(200)])), B_KINETIC)["picks"][0])

    def test_wishlist_prep_cache_does_not_grow(self):
        """대체 후보까지 훑으며 준비한 위시리스트 항목은 카드 계산이 끝나면 캐시에 남기지 않는다 (메모리)."""
        w = wl()
        w.loaded_at = "prep"
        w.prepared("100")                                                  # 카드 계산 전에 있던 것(인벤토리 판정)은 그대로 둔다
        cs = cards(build([top(100)], traits=["T13"]), w=w)
        self.assertTrue(slot(cs, B_ENERGY)["picks"][0]["roll"]["combos"])
        self.assertEqual(set(w._prep), {"100"})
        with mock.patch.object(wishlist, "PREP_MAX", 2):                   # 캐시 자체에도 상한이 있다
            for h in ("100", "101", "110", "120"):
                w.prepared(h)
            self.assertEqual(list(w._prep), ["110", "120"])

    def test_season_table_change_invalidates_memo(self):
        """시즌 표만 갱신돼도(매니페스트 버전 그대로) 표시 판본을 기억해 둔 메모가 옛 값으로 남지 않는다."""
        w = wl()
        w.loaded_at = "w2s"
        M2 = dict(M, version="t-w2s", w2s={"/old.png": 20})               # 새 워터마크를 아직 모르는 시즌 표
        b = build([top(100)])
        first = slot(farmcard.cards(b, M2, w, catalog=[b], usage_block={}), B_ENERGY)["picks"][0]["ver"]
        self.assertEqual((first["h"], first["snum"]), (100, 20))
        k1 = (gamedata.w2s_key(M2), advice._equiv_index(M2) is advice._equiv_index(M2))
        M2["w2s"] = {"/old.png": 20, "/new.png": 28}                       # manifest.load 가 시즌 표만 새로 읽은 상황
        self.assertNotEqual(gamedata.w2s_key(M2), k1[0])
        second = slot(farmcard.cards(b, M2, w, catalog=[b], usage_block={}), B_ENERGY)["picks"][0]["ver"]
        self.assertEqual((second["h"], second["snum"]), (101, 28))


class Equivalents(unittest.TestCase):
    def test_limit_more_and_source(self):
        info = {}
        eq = advice.equivalents(ITEMS["101"], M, ["T13", "T23"], limit=2, info=info)
        self.assertEqual(len(eq), 2)
        self.assertEqual((info["total"], info["more"]), (5, 3))                # 조건을 통과한 후보 5개 중 2개만 싣고 나머지는 수로
        self.assertTrue(eq[0]["slot"])
        full = {e["n"]: e for e in advice.equivalents(ITEMS["101"], M, ["T13", "T23"])}
        self.assertEqual((full["닮은 소총"]["src"], full["닮은 소총"]["srcKind"]), ("새 활동", "cur"))
        self.assertEqual((full["옛 문구 소총"]["src"], full["옛 문구 소총"]["srcKind"]),
                         ('"유리 금고" 레이드 (시즌 20 판본의 획득처)', "old"))
        self.assertEqual((full["한 열 소총"]["src"], full["한 열 소총"]["srcKind"]), ("획득처 정보 없음", None))
        self.assertEqual(full["옛 문구 소총"]["hs"], [113, 114])
        self.assertEqual(advice.versions_of(ITEMS["113"], 113, M), [113, 114])
        self.assertEqual(advice.versions_of(ITEMS["200"], 200, M), [200])

    def test_vendor_basis_when_no_text(self):
        src, kind = advice._equiv_src(ITEMS["101"], [("101", ITEMS["101"])], M)
        self.assertEqual((src, kind), ("최고급 작전 조율 — 무기 목록에 있음(지금 판매 여부는 아님)", "vendor"))


class CatalogSmoke(unittest.TestCase):
    """카탈로그 전체(275개)를 스냅샷 없이 돌려 오류가 없는지."""

    def check(self, MM, w):
        bl = builds.resolved(MM)["builds"]
        self.assertGreater(len(bl), 200)
        seen = 0
        for b in bl:
            cs = farmcard.cards(b, MM, w, catalog=bl)
            self.assertEqual(len(cs), 3, b["id"])
            json.dumps(cs)
            for c in cs:
                for g in c["alts"]["groups"]:
                    for a in g["items"]:
                        self.assertNotEqual(MM["items"][str(a["h"])]["tt"], 6, b["id"])
                for x in c["picks"]:
                    seen += 1
                    if not x["roll"]:
                        continue
                    cols = {col["k"]: set(col["hs"]) for col in farmcard._columns(MM["items"][str(x["ver"]["h"])], MM)}
                    for cb in x["roll"]["combos"]:
                        self.assertIn(cb["perks"][0]["h"], cols["perk3"], b["id"])
                        self.assertIn(cb["perks"][1]["h"], cols["perk4"], b["id"])
        return seen

    def test_empty_manifest(self):
        MM = {"version": "empty-farmcard", "items": {}, "plugSets": {}, "damage": {}, "buckets": {}}
        self.assertEqual(self.check(MM, None), 0)                           # 이름을 하나도 못 찾아도 죽지 않는다

    def test_real_manifest(self):
        slim = os.path.join(WEB, "data", "manifest", os.path.basename(manifest.SLIM))
        txt = os.path.join(WEB, "data", "wishlist", "voltron.txt")
        if not (os.path.exists(slim) and os.path.exists(txt)):
            self.skipTest("슬림 매니페스트·위시리스트 파일이 없어 건너뜀")
        with open(slim, encoding="utf-8") as f:
            MM = json.load(f)
        MM["version"] = "real-farmcard"
        try:
            with open(os.path.join(WEB, "data", "manifest", "watermark-to-season.json"), encoding="utf-8") as f:
                MM["w2s"] = {k: v for k, v in json.load(f).items() if isinstance(v, int)}
        except (OSError, ValueError):
            pass
        w = wishlist.Wishlist(MM["items"])
        w.ensure_files = lambda log=print: None                             # 내려받지 않는다
        with mock.patch.object(wishlist, "TXT", txt), \
                mock.patch.object(wishlist, "T2E_PATH", os.path.join(WEB, "data", "wishlist", "trait-to-enhanced-trait.json")):
            w.load(log=lambda *a: None)
        self.assertGreater(self.check(MM, w), 500)


if __name__ == "__main__":
    unittest.main()
