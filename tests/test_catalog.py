"""네트워크 없이 도는 단위 시험: 빌드 카탈로그의 모드(PvE/시련의 장/갬빗)와 출처, 모드별 롤·유물 처리,
카탈로그 정합성(능력 칸 종류·조각 수·무기 분류·출처 표시)과 점검 도구(tools/catalog_fix.py, tools/dim_verify.py).

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import copy, json, os, re, sys, tempfile, unittest

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from d2 import advice, builds   # noqa: E402
import catalog_fix, catalog_lib, dim_verify   # noqa: E402

MONUMENT = "2026-06-09"      # 업적의 기념비 (현재 샌드박스)
LAST_SEASON = "2025-07-15"   # "지난 시즌" 마크 기준 (tools/catalog_lib.py 와 같은 값)


class CatalogModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(builds.PATH, encoding="utf-8") as f:
            cls.cat = json.load(f)["builds"]

    def test_every_build_has_a_mode(self):
        self.assertTrue(all(b.get("mode") in builds.MODES for b in self.cat))
        self.assertEqual(len({b["id"] for b in self.cat}), len(self.cat))
        for m in builds.MODES:
            self.assertTrue(any(b["mode"] == m for b in self.cat), m)

    def test_last_season_mark_matches_latest_source_date(self):
        for b in self.cat:                                   # 모든 모드: 가장 최근 출처가 기준 전이면 old(지난 시즌), 아니면 없음
            with self.subTest(b["id"]):
                self.assertTrue(b["sources"])
                d = max(s["date"] for s in b["sources"])
                self.assertEqual(bool(b.get("old")), d < LAST_SEASON, d)
                self.assertFalse(any(x in catalog_lib.OLD_NOTES for x in b.get("unverified") or []))

    def test_pvp_and_gambit_builds_are_sourced_and_current(self):
        for b in self.cat:
            if b["mode"] == "pve":
                continue
            with self.subTest(b["id"]):
                self.assertTrue(b["sources"])
                for s in b["sources"]:
                    self.assertTrue(s["url"].startswith("https://"))
                    self.assertTrue(s["author"])
                # 경이 무기는 exotic_weapons 에만 적으므로 무기는 두 목록을 함께 본다
                self.assertTrue(all(b.get(k) for k in ("class", "element", "aspects", "fragments", "mods"))
                                and (b.get("weapons") or b.get("exotic_weapons")) or b.get("partial"))
                if not b.get("stats"):
                    self.assertTrue(b.get("stats_note"))                 # 우선순위를 비웠으면 이유를 적는다


class CatalogIntegrity(unittest.TestCase):
    """카탈로그만 보고 아는 것 (매니페스트 없이)."""

    @classmethod
    def setUpClass(cls):
        with open(builds.PATH, encoding="utf-8") as f:
            cls.cat = json.load(f)["builds"]

    def test_weapon_lists_do_not_repeat(self):
        for b in self.cat:
            with self.subTest(b["id"]):
                names = [x.lower() for x in (b.get("exotic_weapons") or []) + (b.get("weapons") or [])]
                self.assertEqual(len(names), len(set(names)))                    # 같은 무기가 두 목록에 없다
                traits = [x.lower() for x in b.get("traits") or []]
                self.assertEqual(len(traits), len(set(traits)))

    def test_prismatic_needs_final_shape(self):
        for b in self.cat:
            if b["element"] == "prismatic":
                self.assertIn("final_shape", b.get("requires") or [], b["id"])

    def test_loop_kind_and_provenance_values(self):
        allowed = {"mods": {"source", "app"}, "stats": {"source", "app", "estimate"}, "mode": {"source", "app"},
                   "artifact": {"source", "app", "mixed"}, "comp": {"app"}, "weapons": {"app"}, "exotics": {"usage"}}
        for b in self.cat:
            with self.subTest(b["id"]):
                self.assertIn(b.get("loop_kind"), catalog_lib.LOOP_KINDS)
                self.assertEqual(b["loop_kind"], catalog_lib.loop_kind(b))
                self.assertIn(b.get("loop_src"), (None, "creator"))
                for k, v in (b.get("prov") or {}).items():
                    self.assertIn(v, allowed[k])
        kinds = {b["loop_kind"] for b in self.cat}
        self.assertEqual(kinds, set(catalog_lib.LOOP_KINDS))

    def test_issues_are_well_formed_and_visible(self):
        for b in self.cat:
            if "issues" not in b:
                continue
            with self.subTest(b["id"]):
                self.assertTrue(b["issues"])
                for x in b["issues"]:
                    self.assertLessEqual({"k", "msg"}, set(x))
                    self.assertLessEqual(set(x), {"k", "msg", "moved"})
                    if "moved" in x:                                             # 도구가 칸을 옮긴 항목: 지금 구성에 있는 이름이어야 한다
                        self.assertEqual(x["k"], "ability_kind")
                        have = {str(b.get(k) or "").lower() for k in catalog_lib.ABILITY_SLOTS} | \
                            {n.lower() for n in (b.get("aspects") or []) + (b.get("fragments") or [])}
                        self.assertTrue(x["moved"] and all(n.lower() in have for n in x["moved"]))
                    self.assertNotIn("출처를 옮길 때", x["msg"])                  # 원인을 단정하지 않는다
                    self.assertRegex(x["k"], r"^[a-z_]+$")
                    self.assertTrue(isinstance(x["msg"], str) and x["msg"].strip())
                    self.assertNotIn("{", x["msg"])                              # 화면에 그대로 나가는 한국어 한 줄
                    self.assertIn(catalog_lib.ISSUE_NOTE + x["msg"], b["unverified"])
                self.assertTrue(b.get("partial"))                                # 구성 확인이 필요하면 부분 검증 표시

    def test_dim_verification_shape(self):
        seen = 0
        for b in self.cat:
            v = (b.get("verify") or {}).get("dim")
            if not v:
                continue
            seen += 1
            with self.subTest(b["id"]):
                self.assertRegex(v["date"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertTrue(v["url"].startswith("https://dim.gg/"))
                self.assertIn(v["url"], [s["url"] for s in b["sources"]])
                for r in [v] + (v.get("more") or []):
                    self.assertIsInstance(r["ok"], list)
                    for d in r["diff"]:
                        self.assertEqual(set(d), {"k", "catalog", "dim"})
                        self.assertNotIn(d["k"], r["ok"])
        # DIM 공유 주소가 출처에 있는 빌드는 모두 대조 기록이 있어야 한다 (기록이 통째로 사라지면 여기서 걸린다)
        with_dim = [b["id"] for b in self.cat if any(str(s.get("url") or "").startswith("https://dim.gg/") for s in b.get("sources") or [])]
        missing = [i for i in with_dim if not ((next(b for b in self.cat if b["id"] == i).get("verify") or {}).get("dim"))]
        self.assertEqual(missing, [])
        self.assertGreater(seen, 30)


MANIFEST = catalog_lib.load_manifest()


@unittest.skipUnless(MANIFEST, "슬림 매니페스트(data/manifest/web-ko-*.json)가 없어 건너뜀")
class CatalogAgainstGameData(unittest.TestCase):
    """게임 데이터와 견주어 아는 것. 따라 할 수 없는 구성은 고쳐졌거나 issues 로 표시되어 있어야 한다."""

    @classmethod
    def setUpClass(cls):
        cls.raw = catalog_lib.read_catalog()
        cls.cat = cls.raw["builds"]
        cls.G = catalog_lib.Game(MANIFEST)

    def flagged(self, b, kind):
        return any(x["k"] == kind for x in b.get("issues") or [])

    def test_ability_slots_hold_the_right_kind(self):
        for b in self.cat:
            with self.subTest(b["id"]):
                self.assertTrue(self.G.sub_sockets(b["class"], b["element"]))    # 하위 직업 정의를 찾는다
                self.assertFalse(catalog_lib.wrong_abilities(b, self.G))
                if any(not b.get(k) for k in catalog_lib.ABILITY_SLOTS):
                    self.assertTrue(b.get("partial"))                            # 빈 능력 칸이 있으면 부분 검증

    def test_fragments_fit_or_are_flagged(self):
        over = 0
        for b in self.cat:
            with self.subTest(b["id"]):
                socks = self.G.sub_sockets(b["class"], b["element"])
                self.assertLessEqual(len(b.get("aspects") or []), socks["aspect"]["n"])
                for a in b.get("aspects") or []:
                    self.assertIsNotNone(self.G.aspect_cap(a, socks), a)         # 이 하위 직업의 상이다
                room = catalog_lib.fragment_room(b, self.G)
                over += room["over"]
                self.assertEqual(room["over"], self.flagged(b, "fragments_over"))
        self.assertLess(over, len(self.cat) // 5)

    def test_weapons_are_in_the_right_list(self):
        for b in self.cat:
            with self.subTest(b["id"]):
                for w in b.get("weapons") or []:
                    self.assertEqual(self.G.weapon_tier(w), "legendary", w)      # weapons 에 경이 없음
                for w in b.get("exotic_weapons") or []:
                    self.assertEqual(self.G.weapon_tier(w), "exotic", w)

    def test_text_does_not_name_missing_parts_unflagged(self):
        for b in self.cat:
            with self.subTest(b["id"]):
                self.assertEqual(bool(catalog_lib.text_refs(b, self.G, "loop")), self.flagged(b, "loop_ref"))
                self.assertEqual(bool(catalog_lib.text_refs(b, self.G, "summary")), self.flagged(b, "summary_ref"))

    def test_fix_tool_has_nothing_left_to_do(self):
        cat = copy.deepcopy(self.raw)
        changes = catalog_fix.run(cat, self.G)
        self.assertEqual(changes, [], "tools/catalog_fix.py 를 다시 돌려야 합니다")
        self.assertEqual(catalog_lib.dump_catalog(cat), catalog_lib.dump_catalog(self.raw))


def fake_game():
    """작은 가짜 매니페스트: 태양 헌터 하위 직업 하나, 무기 둘, 개조 부품, 유물 특성."""
    plug = lambda e, pc, **kw: dict({"n": "ko " + e, "e": e, "it": 19, "pc": pc}, **kw)
    items = {
        "1": {"n": "총잡이", "e": "Gunslinger", "it": 16, "c": 1, "dm": 3, "sl": 0},
        "10": plug("Blade Barrage", "hunter.solar.supers"), "11": plug("Acrobat's Dodge", "hunter.solar.class_abilities"),
        "12": plug("Knife Trick", "hunter.solar.melee"), "13": plug("Healing Grenade", "shared.solar.grenades"),
        "14": plug("Triple Jump", "hunter.solar.movement"),
        "20": plug("Crackshot", "hunter.solar.aspects", cap=2), "21": plug("On Your Mark", "hunter.solar.aspects", cap=3),
        "22": plug("Knock 'Em Down", "hunter.solar.aspects", cap=2),
        "30": plug("Ember of Ashes", "shared.solar.fragments"), "31": plug("Ember of Char", "shared.solar.fragments"),
        "32": plug("Ember of Solace", "shared.solar.fragments"), "33": plug("Ember of Beams", "shared.solar.fragments"),
        "34": plug("Ember of Torches", "shared.solar.fragments"), "35": plug("Ember of Empyrean", "shared.solar.fragments"),
        "40": {"n": "벡스 신화파괴자", "e": "Vex Mythoclast", "it": 3, "tt": 6}, "41": {"n": "전설 총", "e": "Mint Retrograde", "it": 3, "tt": 5},
        "42": {"n": "경이 다리", "e": "Speedloader Slacks", "it": 2, "tt": 6, "c": 1},
        "50": plug("Dynamo", "enhancements.v2_head"), "51": plug("Bomber", "enhancements.v2_class_item"),
        "52": plug("Super Mod", "enhancements.v2_general"),
        "60": plug("Unraveling Orbs", "artifact_perks"), "61": plug("Empty Artifact Mod", "artifact_perks"),
    }
    layout = [[0, ["hunter.solar.class_abilities"], 0], [1, ["hunter.solar.movement"], 0], [2, ["hunter.solar.supers"], 0],
              [3, ["hunter.solar.melee"], 0], [4, ["shared.solar.grenades"], 0]]
    layout += [[5 + i, ["hunter.solar.aspects", "hunter.shared.aspects"], 0] for i in range(2)]
    layout += [[7 + i, ["shared.solar.fragments", "shared.fragments"], 0] for i in range(6)]
    return catalog_lib.Game({"items": items, "sockLayouts": [layout], "plugSets": {}, "artifacts": []})


def fake_build(**kw):
    b = {"id": "t", "mode": "pve", "class": "hunter", "element": "solar", "requires": [], "loop": "", "summary": "",
         "exotics": [{"en": "Speedloader Slacks"}], "exotic_weapons": [], "weapons": ["Mint Retrograde"], "traits": [],
         "super": "Blade Barrage", "class_ability": "Acrobat's Dodge", "melee": "Knife Trick", "grenade": "Healing Grenade",
         "aspects": ["Crackshot", "On Your Mark"], "fragments": ["Ember of Ashes", "Ember of Char"],
         "mods": {"helmet": ["Dynamo"]}, "stats": [], "stats_note": "", "unverified": [],
         "sources": [{"url": "https://dim.gg/abc123/", "date": "2026-10-01", "author": "x", "kind": "DIM"}]}
    b.update(kw)
    return b


class FixTool(unittest.TestCase):
    def setUp(self):
        self.G = fake_game()

    def fix(self, b):
        changes = []
        catalog_fix.fix_build(b, self.G, changes)
        return {c["kind"] for c in changes}

    def test_clean_build_gets_only_labels(self):
        b = fake_build()
        self.assertEqual(self.fix(b), {"loop_kind"})
        self.assertEqual(b["loop_kind"], "none")
        self.assertNotIn("issues", b)
        self.assertNotIn("partial", b)
        self.assertEqual(self.fix(b), set())                                     # 다시 돌려도 그대로

    def test_exotic_weapon_moves_out_of_weapons(self):
        b = fake_build(exotic_weapons=["Vex Mythoclast"], weapons=["Vex Mythoclast", "Mint Retrograde", "mint retrograde"])
        self.fix(b)
        self.assertEqual((b["exotic_weapons"], b["weapons"]), (["Vex Mythoclast"], ["Mint Retrograde"]))
        b = fake_build(exotic_weapons=[], weapons=["Vex Mythoclast", "모르는 무기"])
        self.fix(b)
        self.assertEqual((b["exotic_weapons"], b["weapons"]), (["Vex Mythoclast"], ["모르는 무기"]))   # 못 찾은 이름은 건드리지 않는다

    def test_shifted_ability_slots_are_reclassified_not_guessed(self):
        # 수집 때 한 칸씩 밀린 모양: 궁극기=직업 능력, 직업 능력=이동, 근접=수류탄, 수류탄=상
        b = fake_build(super="Acrobat's Dodge", class_ability="Triple Jump", melee="Healing Grenade", grenade="Knock 'Em Down",
                       aspects=["Crackshot"])
        kinds = self.fix(b)
        self.assertLessEqual({"ability_kind", "issues", "partial"}, kinds)
        self.assertEqual([b[k] for k in catalog_lib.ABILITY_SLOTS], ["", "Acrobat's Dodge", "", "Healing Grenade"])
        self.assertEqual(b["aspects"], ["Crackshot", "Knock 'Em Down"])
        self.assertEqual([x["k"] for x in b["issues"]], ["ability_kind"])
        self.assertIn("궁극기·근접 공격 칸은 출처에서 다시 확인", b["issues"][0]["msg"])
        self.assertTrue(b["issues"][0]["msg"].startswith("능력 칸에 다른 종류가 적혀 있었습니다."))   # 원인을 단정하지 않는다
        self.assertEqual(b["issues"][0]["moved"], ["Acrobat's Dodge", "Healing Grenade", "Knock 'Em Down"])   # 앱이 칸을 옮긴 것
        self.assertTrue(b["partial"])
        self.assertEqual(self.fix(b), set())                                     # 표시는 남고, 더 바꾸지 않는다
        self.assertEqual([x["k"] for x in b["issues"]], ["ability_kind"])

    def test_too_many_fragments_are_flagged_never_trimmed(self):
        frags = ["Ember of Ashes", "Ember of Char", "Ember of Solace", "Ember of Beams", "Ember of Torches", "Ember of Empyrean"]
        b = fake_build(fragments=list(frags))                                    # 칸 합 5 < 6
        self.fix(b)
        self.assertEqual(b["fragments"], frags)
        self.assertEqual([x["k"] for x in b["issues"]], ["fragments_over"])
        self.assertIn("6개", b["issues"][0]["msg"])
        self.assertIn(catalog_lib.ISSUE_NOTE + b["issues"][0]["msg"], b["unverified"])
        b["fragments"] = frags[:5]                                               # 출처를 확인해 고치면 표시가 사라진다
        self.fix(b)
        self.assertNotIn("issues", b)
        self.assertFalse([u for u in b["unverified"] if u.startswith(catalog_lib.ISSUE_NOTE)])
        one = fake_build(aspects=["Crackshot"], fragments=frags[:5])             # 상 하나만: 빠진 상을 최대(3칸)로 쳐도 5칸
        self.assertFalse(catalog_lib.fragment_room(one, self.G)["over"])
        one["fragments"] = frags
        self.assertTrue(catalog_lib.fragment_room(one, self.G)["over"])

    def test_text_naming_missing_gear_and_old_sources(self):
        b = fake_build(loop="{Vex Mythoclast}로 쏘고 {Blade Barrage}를 씁니다.",
                       sources=[{"url": "https://example.com/a", "date": "2025-02-05", "author": "x", "kind": "guide"}])
        self.fix(b)
        self.assertEqual([x["k"] for x in b["issues"]], ["loop_ref"])
        self.assertIn("벡스 신화파괴자를 언급", b["issues"][0]["msg"])           # 화면 이름 + 받침에 맞는 조사
        self.assertEqual(b["loop_kind"], "app")
        self.assertTrue(b["old"])                                                 # 2025-02 출처 = 지난 시즌
        self.assertFalse(any(x in catalog_lib.OLD_NOTES for x in b["unverified"]))

    def test_provenance_needs_evidence_in_the_same_sentence(self):
        said = fake_build(stats=["class"], stats_note="mobalytics 빌드 페이지의 능력치 우선순위: 직업 > 무기.",
                          unverified=["상, 파편, 개조 부품은 제작자의 DIM 로드아웃 그대로입니다. 운용법은 앱이 정리했습니다."])
        self.assertEqual(catalog_fix.provenance(said), {"mods": "source", "stats": "source"})
        self.assertEqual(catalog_fix.provenance(fake_build()), {})               # 근거가 없으면 비워 둔다
        app = fake_build(stats=["super"], stats_note="추정. 출처에 능력치 순서가 없습니다.",
                         unverified=["개조 부품은 집계에 나온 것을 조합했습니다.", "이번 강철 깃발에 맞춰 앱이 골라 넣었습니다."])
        self.assertEqual(catalog_fix.provenance(app), {"mods": "app", "stats": "estimate", "mode": "app"})
        # 주 출처가 실사용 집계면 구성·무기는 앱이 조립한 것, 경이는 집계의 조합 (공략 지정이 아니다)
        agg = fake_build(sources=[{"url": "https://example.com/u", "date": "2026-10-01", "kind": "usage"},
                                  {"url": "https://example.com/s", "date": "2026-10-01", "kind": "secondary"}])
        p = catalog_fix.provenance(agg)
        self.assertEqual((p.get("comp"), p.get("weapons")), ("app", "app"))
        second = fake_build(sources=[{"url": "https://example.com/g", "date": "2026-10-01", "kind": "guide"},
                                     {"url": "https://example.com/u", "date": "2026-10-01", "kind": "usage"}])
        self.assertNotIn("comp", catalog_fix.provenance(second))                 # 보조 출처가 집계인 것은 해당 없음

    def test_old_ability_issue_is_migrated_and_name_deduped(self):
        b = fake_build(name="프리즘 {Acrobat's Dodge} {Acrobat's Dodge}", class_ability="Acrobat's Dodge",
                       issues=[{"k": "ability_kind", "msg": "출처를 옮길 때 능력 칸이 밀렸습니다. 궁극기 칸에 적혀 있던 "
                                + catalog_fix.josa(self.G.ko("Acrobat's Dodge"), "은", "는") + " 직업 능력이라 그 칸으로 옮겼습니다."}])
        self.fix(b)
        x = b["issues"][0]
        self.assertTrue(x["msg"].startswith("능력 칸에 다른 종류가 적혀 있었습니다. 궁극기 칸에"))
        self.assertEqual(x["moved"], ["Acrobat's Dodge"])
        self.assertEqual(b["name"], "프리즘 {Acrobat's Dodge}")
        self.assertIn(catalog_lib.ISSUE_NOTE + x["msg"], b["unverified"])
        self.assertEqual(self.fix(b), set())                                     # 다시 돌려도 그대로

    def test_loop_kinds(self):
        k = lambda text: catalog_lib.loop_kind({"loop": text})
        self.assertEqual(k("{A}를 궁극기로 쓰고, 상은 {B}·{C}입니다. {D}·{E}로 능력을 돌립니다. 경이 방어구 {F}의 효과를 중심으로 굴립니다. 무기는 {G}을 씁니다."), "list")
        self.assertEqual(k("작성자 설명이 없습니다. 운용법은 따로 적지 않았습니다."), "none")
        self.assertEqual(k(""), "none")
        self.assertEqual(k("{A}로 회피하면 {B}가 적을 표시합니다. 무기는 {G}을 씁니다."), "app")


class DimVerify(unittest.TestCase):
    def setUp(self):
        self.G = fake_game()
        self.data = {"loadout": {"classType": 1, "equipped": [
            {"id": "지우는 값", "hash": 1, "socketOverrides": {"0": 11, "1": 14, "2": 10, "3": 12, "4": 13, "5": 20, "6": 21, "7": 30, "8": 31}},
            {"id": "x", "hash": 41}, {"id": "x", "hash": 42}, {"id": "x", "hash": 999},
            {"id": "x", "hash": 777, "socketOverrides": {"0": 61, "1": 60}}],
            "parameters": {"mods": [50, 52, 51, 51, 12345]}}}

    def test_reads_names_by_hash(self):
        lo = dim_verify.read_loadout(self.G, self.data)
        self.assertEqual(lo["parts"]["super"], ["Blade Barrage"])
        self.assertEqual(lo["parts"]["aspect"], ["Crackshot", "On Your Mark"])
        self.assertEqual((lo["exotics"], lo["weapons"], lo["exotic_weapons"]), (["Speedloader Slacks"], ["Mint Retrograde"], []))
        self.assertEqual(dict(lo["mods"]), {"helmet": ["Dynamo"], "class": ["Bomber", "Bomber"]})   # 일반 개조 부품은 보지 않는다
        self.assertEqual(lo["artifact"], ["Unraveling Orbs"])                    # 빈 칸 plug 는 뺀다

    def test_compare_records_differences_only(self):
        lo = dim_verify.read_loadout(self.G, self.data)
        b = fake_build(weapons=["Mint Retrograde", "다른 대안"], mods={"helmet": ["Dynamo"], "class": ["Bomber"]})
        before = copy.deepcopy(b)
        ok, diff, na = dim_verify.compare(b, lo)
        self.assertEqual(b, before)                                              # 카탈로그 구성은 건드리지 않는다
        self.assertLessEqual({"super", "class_ability", "melee", "grenade", "aspects", "fragments", "exotics", "weapons", "mods.helmet"}, set(ok))
        self.assertEqual({d["k"]: (d["catalog"], d["dim"]) for d in diff},
                         {"mods.class": (["Bomber"], ["Bomber", "Bomber"]), "artifact": ([], ["Unraveling Orbs"])})
        self.assertEqual(set(na), {"exotic_weapons", "mods.arms", "mods.chest", "mods.legs"})

    def test_verify_build_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "abc123.json"), "w", encoding="utf-8") as f:
                json.dump(self.data, f)
            b = fake_build(mods={"helmet": ["Dynamo"], "class": ["Bomber", "Bomber"]}, artifact={"h": 777, "perks": ["Unraveling Orbs"]})
            v, traits = dim_verify.verify_build(b, self.G, "2026-12-18", cache=tmp, log=lambda *a: None)
        self.assertEqual((v["date"], v["url"], v["diff"], traits), ("2026-12-18", "https://dim.gg/abc123/", [], {}))
        self.assertIn("artifact", v["ok"])
        self.assertNotIn("지우는 값", json.dumps(v, ensure_ascii=False))          # 인스턴스 id 를 남기지 않는다
        other = dict(self.data, loadout=dict(self.data["loadout"], classType=2))
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "abc123.json"), "w", encoding="utf-8") as f:
                json.dump(other, f)
            v, _ = dim_verify.verify_build(b, self.G, "2026-12-18", cache=tmp, log=lambda *a: None)
        self.assertTrue(v["error"])
        self.assertEqual(catalog_lib.dim_share_ids({"sources": [{"url": "https://dim.gg/ayc3n6y"}, {"url": "https://www.youtube.com/watch?v=1"}]}),
                         [("ayc3n6y", "https://dim.gg/ayc3n6y")])


class ModeRules(unittest.TestCase):
    def test_mode_and_roll_mode(self):
        self.assertEqual(builds.build_mode({"good": ["PvP"]}), "crucible")        # 예전 카탈로그 (mode 없음)
        self.assertEqual(builds.build_mode({"good": ["애드 정리"]}), "pve")
        self.assertEqual(builds.build_mode({"mode": "gambit", "good": ["PvP"]}), "gambit")
        self.assertEqual(builds.roll_mode({"mode": "ironbanner"}), "PvP")
        self.assertEqual(builds.roll_mode({"mode": "gambit"}), "PvE")
        self.assertEqual([builds.roll_mode({"mode": m}) for m in builds.MODES], ["PvE", "PvP", "PvE", "PvP"])

    def test_artifact_pve_only_perks_rank_lower_in_crucible(self):
        items = {"1": {"n": "전투원 특성", "pc": "artifact_perks", "d": "전기 무기로 전투원을 처치하면 충격을 줍니다."},
                 "2": {"n": "수호자도 되는 특성", "pc": "artifact_perks", "d": "전기 무기로 대상을 처치하면 충격을 줍니다."}}
        M = {"items": items, "artifacts": [{"h": 9, "n": "유물", "d": "", "slots": [1], "perks": {"1": [1, 2]}}]}
        feats = {"els": {"전기"}, "wtypes": set(), "ammo": set(), "stats": [], "text": "충격"}
        pve = advice.artifact({}, M, feats)["list"][0]["picks"][0]
        a = advice.artifact({}, M, feats, None, "crucible")
        pvp = a["list"][0]["picks"][0]
        self.assertEqual(pve["n"], "전투원 특성")                # 같은 점수면 앞의 것
        self.assertEqual(pvp["n"], "수호자도 되는 특성")
        self.assertIn("경쟁전", a["note"])
        self.assertIn("침공", advice.artifact({}, M, feats, None, "gambit")["note"])

    def test_source_artifact_and_set_come_first(self):
        items = {str(i): {"n": f"특성{i}", "e": f"Perk {i}", "pc": "artifact_perks", "d": "전기 무기" if i > 2 else ""} for i in (1, 2, 3, 4)}
        M = {"items": items, "artifacts": [{"h": 8, "n": "출처 유물", "d": "", "slots": [1, 2], "perks": {"1": [1], "2": [2]}},
                                           {"h": 9, "n": "점수 높은 유물", "d": "", "slots": [1, 2], "perks": {"1": [3], "2": [4]}}],
             "sets": {"5": {"n": "출처 세트", "perks": [{"need": 2, "n": "가", "d": ""}]},
                      "6": {"n": "점수 세트", "perks": [{"need": 2, "n": "나", "d": "전기 무기"}]}}}
        feats = {"els": {"전기"}, "wtypes": set(), "ammo": set(), "stats": [], "text": ""}
        a = advice.artifact({"artSrc": {"h": 8, "perks": ["Perk 2", "Perk 1"]}}, M, feats)["list"]
        self.assertEqual([x["h"] for x in a], [8, 9])
        self.assertEqual([p["n"] for p in a[0]["picks"]], ["특성1", "특성2"])      # 단계에 맞는 칸으로
        self.assertEqual(a[0]["src"], 1)
        bad = advice.artifact({"artSrc": {"h": 8, "perks": ["없는 특성"]}}, M, feats)["list"]
        self.assertEqual(bad[0]["h"], 9)                                         # 못 찾으면 앱 규칙으로
        self.assertEqual([w["n"] for w in advice.set_wants({"setSrc": 5}, M, feats)], ["출처 세트", "점수 세트"])
        self.assertEqual([w["n"] for w in advice.set_wants({}, M, feats)], ["점수 세트"])

    def test_source_set_can_be_two_pairs(self):
        perks = [{"need": 2, "n": "둘", "d": ""}, {"need": 4, "n": "넷", "d": ""}]
        M = {"items": {}, "sets": {str(h): {"n": f"세트{h}", "perks": perks} for h in (5, 6, 7)}}
        feats = {"els": set(), "wtypes": set(), "ammo": set(), "stats": [], "text": ""}
        w = advice.set_wants({"setSrc": {"5": 2, "6": 2}}, M, feats)
        self.assertEqual([x["h"] for x in w], [5, 6])
        self.assertEqual(w[0]["value"], {2: advice.SET_MIN, 4: 0})               # 2개 효과만 출처 몫
        self.assertEqual([p["why"] for p in w[0]["perks"]], [["출처 구성"], []])


if __name__ == "__main__":
    unittest.main()
