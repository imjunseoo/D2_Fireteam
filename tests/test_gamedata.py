"""네트워크 없이 도는 단위 시험: 무기 특성 풀 뽑기, 확장팩 필요 여부(잠금) 판단, 획득처 물려받기, 시즌·기본 능력치.

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import os, sys, tempfile, unittest

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from d2 import builds, gamedata as g   # noqa: E402

PERKS, INTRINSIC, MODS = g.C_WEAPON_PERKS, g.C_INTRINSIC, 2685412949


def plug(n, pc, tt=2, t=""):
    return {"n": n, "pc": pc, "tt": tt, "it": 19, "t": t, "i": f"/{n}.png", "d": n + " 설명"}


# 슬림 매니페스트의 plug 정의 (해시 -> 정의)
PLUGS = {
    "1": plug("정밀 프레임", "intrinsics", 5, "고유 속성"),
    "10": plug("소구경", "barrels", 2, "총열"), "11": plug("소구경", "barrels", 3, "강화된 총열"),
    "12": plug("풀 보어", "barrels", 2, "총열"),
    "20": plug("도탄 탄약", "magazines", 2, "탄창"), "21": plug("철갑탄", "magazines", 3, "강화된 탄창"),
    "22": plug("철갑탄", "magazines", 2, "탄창"),
    "30": plug("치유 탄창", "frames"), "31": plug("치유 탄창", "frames", 3), "32": plug("슬라이드 사격", "frames"),
    "40": plug("백열", "frames"), "41": plug("백열", "frames", 3), "42": plug("살상 탄창", "frames"),
    "43": plug("퇴역한 특성", "frames"),
    "50": plug("불굴의 오기", "origins"), "51": plug("다른 기원", "origins"),
    "90": plug("처치 수 표시계", "v400.plugs.weapons.masterworks.trackers"),
    "91": plug("", "crafting.recipes.empty_socket"),
}


def raw_weapon():
    """번지 매니페스트 원본 모양의 무기 정의 (소켓만)."""
    entries = [
        {"reusablePlugSetHash": 100, "singleInitialItemHash": 1},                       # 0 고유 특성 (고정)
        {"randomizedPlugSetHash": 200, "singleInitialItemHash": 10},                    # 1 총열 (무작위)
        {"randomizedPlugSetHash": 300},                                                 # 2 탄창
        {"randomizedPlugSetHash": 400},                                                 # 3 특성 3열
        {"randomizedPlugSetHash": 500},                                                 # 4 특성 4열
        {"singleInitialItemHash": 50, "reusablePlugItems": [{"plugItemHash": 51}]},     # 5 기원 특성 (plug set 없이 직접 적힘)
        {"reusablePlugSetHash": 900},                                                   # 6 개조 부품 (특성 소켓이 아님)
        {"reusablePlugSetHash": 950},                                                   # 7 처치 수 추적기
    ]
    return {"sockets": {"socketEntries": entries, "socketCategories": [
        {"socketCategoryHash": INTRINSIC, "socketIndexes": [0]},
        {"socketCategoryHash": PERKS, "socketIndexes": [1, 2, 3, 4, 5, 7]},
        {"socketCategoryHash": MODS, "socketIndexes": [6]}]}}


def raw_set(*hashes, gone=()):
    return {"reusablePlugItems": [{"plugItemHash": h, "currentlyCanRoll": h not in gone} for h in hashes]}


RAW_SETS = {"100": raw_set(1), "200": raw_set(10, 12, 11), "300": raw_set(20, 21, 22),
            "400": raw_set(30, 32, 31), "500": raw_set(41, 40, 42, 43, gone=(43,)), "950": raw_set(90, 91)}


class FakeWishlist:
    """perk_pool 이 쓰는 것만: canon, top_rolls, prepared."""
    def canon(self, h):
        return {31: 30, 41: 40}.get(h, h)

    def top_rolls(self, item_hash, mode=None, limit=3):
        return [{"pair": [30, 40]}, {"pair": [32, 40]}][:limit]

    def prepared(self, item_hash):
        roll = lambda perks, note, trash=False: {"perks": frozenset(perks), "note": note, "trash": trash}
        return {"rolls": [roll([30, 40, 10], 0), roll([30, 40, 22], 1), roll([32, 40], 2), roll([42, 12], 3, trash=True)]}


def manifest():
    """슬림 매니페스트 조각: 무기 하나 + plug set (manifest._add_perk_pools 가 하는 일과 같다)."""
    items = dict(PLUGS)
    sets = {h: g.slim_plug_set(d, items) for h, d in RAW_SETS.items()}
    ps = []
    for ref, rnd in g.perk_sockets(raw_weapon()):
        if isinstance(ref, list):
            ps.append([g.collapse_plugs([(x, True) for x in ref], items)[0], rnd])
        elif any(sets.get(str(ref)) or []):
            ps.append([ref, rnd])
    items["7000"] = {"n": "시험 권총", "it": 3, "tt": 5, "ps": ps, "sg": 77, "bs": [140, None, 41], "w": "/wm-a.png"}
    return {"items": items, "plugSets": sets,
            "statGroups": {"77": [[1, 1, 100], [2, 0, 100], [3, 0, 100]]},
            "stats": {"1": {"n": "분당 발사 수"}, "2": {"n": "충격"}, "3": {"n": "사거리"}},
            "seasons": {"23": ["소원의 시즌", "2023-11-28", "2024-06-04"]}, "w2s": {"/wm-a.png": 23, "/wm-x.png": 99},
            "vendors": ["쥴", "밴시-44"], "expansions": {"lightfall": "빛의 추락", "final_shape": "최후의 형체"}}


class PerkPool(unittest.TestCase):
    def test_sockets_come_from_perk_and_intrinsic_categories_only(self):
        ps = g.perk_sockets(raw_weapon())
        self.assertEqual(ps, [[100, 0], [200, 1], [300, 1], [400, 1], [500, 1], [[50, 51], 0], [950, 0]])   # 개조 부품 소켓(900)은 없다

    def test_enhanced_variants_collapse_into_the_base_perk(self):
        self.assertEqual(g.slim_plug_set(RAW_SETS["200"], PLUGS), [[10, 12]])           # 강화된 소구경(11)은 소구경(10)으로
        self.assertEqual(g.slim_plug_set(RAW_SETS["300"], PLUGS), [[20, 22]])           # 강화판(21)이 먼저 나와도 기본판(22)을 남긴다
        self.assertEqual(g.slim_plug_set(RAW_SETS["400"], PLUGS), [[30, 32]])

    def test_retired_perks_are_kept_apart(self):
        self.assertEqual(g.slim_plug_set(RAW_SETS["500"], PLUGS), [[40, 42], [43]])

    def test_trackers_and_empty_sockets_are_dropped(self):
        self.assertEqual(g.slim_plug_set(RAW_SETS["950"], PLUGS), [[]])
        self.assertNotIn(950, [ref for ref, _ in manifest()["items"]["7000"]["ps"]])    # 추적기뿐인 소켓은 무기에서도 빠진다

    def test_columns_are_labelled_in_socket_order(self):
        cols = g.perk_pool(7000, manifest())
        self.assertEqual([c["k"] for c in cols], ["intrinsic", "barrel", "magazine", "perk3", "perk4", "origin"])
        self.assertEqual([c["label"] for c in cols], ["고유 특성", "총열", "탄창", "특성 (3열)", "특성 (4열)", "기원 특성"])
        self.assertEqual([c["random"] for c in cols], [False, True, True, True, True, False])
        self.assertEqual([[p["n"] for p in c["perks"]] for c in cols],
                         [["정밀 프레임"], ["소구경", "풀 보어"], ["도탄 탄약", "철갑탄"], ["치유 탄창", "슬라이드 사격"],
                          ["백열", "살상 탄창", "퇴역한 특성"], ["불굴의 오기", "다른 기원"]])
        gone = [p["n"] for c in cols for p in c["perks"] if p.get("gone")]
        self.assertEqual(gone, ["퇴역한 특성"])

    def test_top_wishlist_rolls_are_marked(self):
        cols = {c["k"]: {p["n"]: p for p in c["perks"]} for c in g.perk_pool(7000, manifest(), FakeWishlist())}
        self.assertEqual(cols["perk3"]["치유 탄창"]["top"], 1)
        self.assertEqual(cols["perk3"]["슬라이드 사격"]["top"], 2)
        self.assertEqual(cols["perk4"]["백열"]["top"], 1)               # 두 조합에 다 있으면 앞선 순위
        self.assertNotIn("top", cols["perk4"]["살상 탄창"])
        self.assertEqual(cols["perk4"]["백열"]["sup"], 3)               # 추천 롤에 넣은 큐레이터 수
        self.assertEqual(cols["barrel"]["소구경"]["sup"], 1)
        self.assertNotIn("sup", cols["perk4"]["살상 탄창"])             # 비추천 롤에만 나온 특성은 세지 않는다
        self.assertNotIn("sup", cols["barrel"]["풀 보어"])
        self.assertEqual(g.curators(7000, FakeWishlist()), 3)

    def test_item_without_socket_data_has_no_pool(self):
        M = manifest()
        M["items"]["8000"] = {"n": "옛 형식 무기", "it": 3}
        self.assertEqual(g.perk_pool(8000, M), [])
        self.assertEqual(g.perk_pool(1234567, M), [])

    def test_versions_with_the_same_pool_are_merged(self):
        M = manifest()
        M["items"]["7001"] = dict(M["items"]["7000"], hf=1)             # 홀로포일: 특성 구성이 같다
        M["items"]["7002"] = dict(M["items"]["7000"], ps=[[100, 0]], w="/wm-b.png")
        vers = [(h, M["items"][str(h)]) for h in (7000, 7001, 7002)]
        x = g.item_extras("7001", M["items"]["7001"], vers, M, None, owned=[7000, 7000, 7002])
        self.assertEqual([(p["h"], p["owned"], p["flags"]) for p in x["pools"]], [(7001, 2, ["홀로포일"]), (7002, 1, [])])
        self.assertEqual(x["season"]["name"], "소원의 시즌")
        self.assertEqual(x["pools"][1]["season"], None)                 # 워터마크 표에 없는 판본은 시즌을 말하지 않는다


class Requirement(unittest.TestCase):
    def test_bungie_requirement_strings(self):
        self.assertEqual(g.requirement_key("Requires Destiny 2: Lightfall"), "lightfall")
        self.assertEqual(g.requirement_key("Requires Destiny 2: The Final Shape"), "final_shape")
        self.assertEqual(g.requirement_key("Requires Bungie 30th Anniversary Pack"), "anniversary")
        self.assertEqual(g.requirement_key("Requires Destiny 2: Lightfall Dungeon Key"), "lightfall:dungeon")
        for text in ("Requires Destiny 2: Season 26", "Requires Destiny 2: Curse of Osiris", "Requires Rank 7",
                     "Requires completion of Destiny 2: Lightfall campaign", "Already Acquired", "", None,
                     "Requires Destiny 2: The Final Shape or Episode: Echoes"):
            self.assertIsNone(g.requirement_key(text), text)
        self.assertEqual(g.ko_expansion_name("데스티니 가디언즈: 빛의 추락 필요"), "빛의 추락")

    def test_activity_requirement_needs_one_expansion_across_variants(self):
        acts = [("악몽의 뿌리: 표준", ["Requires Destiny 2: Lightfall", "Requires Destiny 2: The Witch Queen"]),
                ("악몽의 뿌리: 마스터", ["Requires Destiny 2: Lightfall"]),
                ("구원의 정원", ["Requires Destiny 2: Shadowkeep"]), ("구원의 정원", []),          # 요구 문구가 없는 변형은 보지 않는다
                ("오시리스의 시험", ["Requires Destiny 2: Lightfall"]), ("오시리스의 시험", ["Requires Destiny 2: Renegades"]),
                ("유리 금고: 표준", []), ("심해의 유령: 표준", ["Requires Destiny 2: Lightfall Dungeon Key"])]
        self.assertEqual(g.activity_requirements(acts),
                         {"악몽의 뿌리": "lightfall", "구원의 정원": "shadowkeep", "심해의 유령": "lightfall:dungeon"})

    def test_source_text_rules(self):
        act = {"악몽의 뿌리": "lightfall", "마지막 소원": "forsaken", "베스퍼의 주인": "final_shape:dungeon", "이중성": "witch_queen:dungeon"}
        names = {"lightfall": "빛의 추락", "renegades": "저항자", "edge_of_fate": "운명의 경계"}
        r = lambda s: g.source_requirement(s, act, names)
        self.assertEqual(r('출처: "악몽의 뿌리" 레이드'), ("lightfall", "a", "악몽의 뿌리"))
        self.assertEqual(r("출처: 마지막 소원 레이드."), ("forsaken", "a", "마지막 소원"))
        self.assertEqual(r("출처: 베스퍼의 주인"), ("final_shape:dungeon", "a", "베스퍼의 주인"))
        self.assertEqual(r('출처: 던전 "이중성"'), ("witch_queen:dungeon", "a", "이중성"))
        self.assertEqual(r("출처: 저항자"), ("renegades", "s", "저항자"))
        self.assertEqual(r("출처: 빛의 추락 캠페인"), ("lightfall", "s", "빛의 추락 캠페인"))
        self.assertEqual(r("출처: 운명의 경계 캠페인")[0], "edge_of_fate")
        self.assertEqual(r("출처: 창백한 심장 탐험")[0], "final_shape")
        self.assertEqual(r("출처: 와일드카드 경이 퀘스트")[0], "final_shape")
        self.assertEqual(r("출처: 케플러 탐험")[0], "edge_of_fate")
        # 확실하지 않은 것은 추측하지 않는다
        for s in ("출처: 운명의 경계 활동", '출처: "유리 금고" 레이드', "출처: 네오무나 탐험", "출처: 쥴", "출처: 황혼전",
                  '출처: 시련의 장에서 "대영웅" 영광 등급', "출처: 에피소드: 이단 활동", "무작위 특성: 이 아이템은 수집품에서 재습득할 수 없습니다.", "", None):
            self.assertIsNone(r(s), s)

    def decide(self, items, dlc=None, vendor=None, srcs=None):
        srcs = srcs or {}
        return g.decide_requirements(items, dlc or {}, vendor or {}, lambda s: srcs.get(s))

    def test_vendor_condition_wins_over_source_text(self):
        items = {"1": {"it": 2, "src": "A"}, "2": {"it": 3, "src": "A"}, "3": {"it": 3, "src": "B"}, "4": {"it": 19, "src": "A"}}
        self.decide(items, vendor={"1": ("lightfall", "쥴")}, srcs={"A": ("final_shape", "s", "A")})
        self.assertEqual(items["1"]["rq"], ["lightfall", "v", "쥴"])
        self.assertEqual(items["2"]["rq"], ["final_shape", "s", "A"])
        self.assertNotIn("rq", items["3"])                              # 근거가 없으면 적지 않는다
        self.assertNotIn("rq", items["4"])                              # 장비(무기·방어구)만

    def test_dlc_mark_is_named_only_by_agreeing_evidence(self):
        raid = ("edge_of_fate", "a", "영겁의 사막")
        items = {str(i): {"it": 3} for i in range(1, 8)}
        items["1"]["src"] = items["2"]["src"] = "R"
        items["5"]["src"] = "X"
        items["6"]["src"] = "Y"
        dlc = {"1": "v900.dlc", "2": "v900.dlc", "3": "v900.dlc",       # 3: 자기 근거는 없지만 같은 표시의 장비들이 한 확장팩을 가리킨다
               "4": "v990.dlc",                                         # 아무 근거도 없는 표시
               "5": "v800.dlc", "6": "v800.dlc", "7": "v800.dlc"}       # 근거가 두 확장팩으로 엇갈리는 표시
        traits = self.decide(items, dlc, srcs={"R": raid, "X": ("lightfall", "s", "X"), "Y": ("final_shape", "s", "Y")})
        self.assertEqual(traits, {"v900.dlc": "edge_of_fate"})
        self.assertEqual(items["3"]["rq"], ["edge_of_fate", "d", "v900.dlc"])
        self.assertNotIn("rq", items["4"])
        self.assertNotIn("rq", items["7"])
        self.assertEqual(g.dlc_trait({"traitIds": ["item.weapon.sword", "releases.v950.dlc"]}), "releases.v950.dlc")
        self.assertIsNone(g.dlc_trait({"traitIds": ["releases.v900.core", "releases.v800.annual"]}))

    def test_lock_states(self):
        M = manifest()
        ver = 1 | 1024                                                  # 기본 게임 + 최후의 형체
        need = g.expansion([{"rq": ["lightfall", "a", "악몽의 뿌리"]}], ver, M)
        self.assertEqual((need["state"], need["name"], need["text"]), ("need", "빛의 추락", "확장팩 빛의 추락 필요 — 미보유"))
        self.assertIn("악몽의 뿌리", need["why"])
        have = g.expansion([{"rq": ["final_shape", "s", "창백한 심장 탐험"]}], ver, M)
        self.assertEqual(have["state"], "have")
        key = g.expansion([{"rq": ["lightfall:dungeon", "a", "심해의 유령"]}], ver | 512, M)
        self.assertEqual((key["state"], key["name"]), ("key", "빛의 추락 던전 열쇠"))  # 열쇠 보유는 API 로 알 수 없다
        for defs in ([], [{}], [{"src": "출처: 쥴"}], [{"rq": ["season_26", "a", "x"]}]):
            self.assertEqual(g.expansion(defs, ver, M), {"state": "unknown", "text": "확장팩 필요 여부 확인 불가"})
        # 판본마다 엇갈리면 모른다고 한다. 근거가 있는 판본들이 같으면 그 확장팩
        self.assertEqual(g.expansion([{"rq": ["lightfall", "v", "쥴"]}, {"rq": ["final_shape", "v", "쥴"]}], 0, M)["state"], "unknown")
        self.assertEqual(g.expansion([{"rq": ["lightfall", "v", "쥴"]}, {}], 0, M)["state"], "need")
        # 카탈로그의 item_requires 가 먼저다
        cat = g.expansion([{"rq": ["lightfall", "v", "쥴"]}], 512, M, "final_shape")
        self.assertEqual((cat["state"], cat["key"], cat["why"]), ("need", "final_shape", "빌드 카탈로그"))

    def test_builds_know_every_expansion_bit(self):
        for key, bit in g.VERSION_BIT.items():
            self.assertEqual(builds.EXPANSION[key][0], bit)
            self.assertIsNone(builds._lacks(key, bit))
            self.assertTrue(builds._lacks(key, 0))
        self.assertIsNone(builds._lacks("lightfall:dungeon", 0))        # 던전 열쇠는 잠금으로 표시하지 않는다
        self.assertIsNone(builds._lacks(None, 0))


class Sources(unittest.TestCase):
    def test_inherit_only_within_the_same_release(self):
        items = {"1": {"it": 3, "n": "달의 포효", "c": 3, "w": "/a.png", "src": "출처: 빛 속으로"},
                 "2": {"it": 3, "n": "달의 포효", "c": 3, "w": "/a.png"},                              # 홀로포일: 같은 판본 -> 가져온다
                 "3": {"it": 3, "n": "달의 포효", "c": 3, "w": "/b.png", "src": "무작위 특성: 이 아이템은 수집품에서 재습득할 수 없습니다."},
                 "4": {"it": 3, "n": "혼합", "c": 3, "w": "/a.png", "src": "출처: 가"},
                 "5": {"it": 3, "n": "혼합", "c": 3, "w": "/a.png", "src": "출처: 나"},
                 "6": {"it": 3, "n": "혼합", "c": 3, "w": "/a.png"}}
        self.assertEqual(g.inherit_sources(items), 1)
        self.assertEqual((items["2"]["src"], items["2"]["sx"]), ("출처: 빛 속으로", 1))
        self.assertTrue(items["3"]["src"].startswith("무작위 특성"))    # 다른 판본의 획득처는 가져오지 않는다
        self.assertNotIn("src", items["6"])                             # 같은 판본 안에서 문구가 엇갈리면 가져오지 않는다

    def test_season_vendors_stats(self):
        M = manifest()
        d = dict(M["items"]["7000"], vn=[1, 0, 9])
        self.assertEqual(g.season(d, M), {"num": 23, "name": "소원의 시즌", "start": "2023-11-28", "end": "2024-06-04"})
        self.assertIsNone(g.season({"w": "/wm-x.png"}, M))              # 시즌 정의에 없는 번호
        self.assertIsNone(g.season({}, M))
        self.assertEqual(g.vendors([d, {"vn": [0]}], M), ["밴시-44", "쥴"])
        self.assertEqual(g.base_stats(d, M), [{"h": 1, "n": "분당 발사 수", "v": 140, "bar": 0}, {"h": 3, "n": "사거리", "v": 41, "bar": 1}])
        self.assertEqual(g.flags({"cr": 1, "ad": 1}), ["제작 가능 (패턴)", "숙련자"])
        self.assertEqual(g.seasons_table([{"seasonNumber": 23, "displayProperties": {"name": "소원의 시즌"}, "startDate": "2023-11-28T17:00:00Z"},
                                          {"seasonNumber": 1, "displayProperties": {"name": ""}}]),
                         {"23": ["소원의 시즌", "2023-11-28", ""]})


if __name__ == "__main__":
    unittest.main()
