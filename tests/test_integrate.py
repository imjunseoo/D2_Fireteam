"""네트워크 없이 도는 단위 시험: 빌드 분석 통합 (d2/builds.py 의 analyze — 무기 파밍 카드·사용법·신뢰도 연결).

실행:  python -m unittest discover -s destiny/web/tests -v
- 작은 가짜 매니페스트 + 임시 카탈로그로 응답 모양과 블록 사이의 일치(목표 조합·획득처)를 본다.
- 실제 슬림 매니페스트·위시리스트가 있으면 카탈로그 빌드를 가짜 스냅샷·빈 스냅샷·그 직업 캐릭터 없음 x 4개 모드로 끝까지 돌린다.
"""
import json, os, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)

from d2 import builds, farmcard, gamedata, manifest, wishlist   # noqa: E402
from d2.model import ARMOR_BUCKETS, ARMOR_STATS, B_ENERGY, B_KINETIC, B_SUBCLASS, WEAPON_BUCKETS   # noqa: E402

DM_SOLAR, DM_KINETIC = 1847026933, 3373582085
HUNTER, TITAN = "c-hunter", "c-titan"
ALL_VERSIONS = 0xFFFFF


def plug(n, pc, d=None, e=None, **kw):
    o = {"n": n, "pc": pc, "tt": 5, "it": 19, "i": f"/{n}.png"}
    if d:
        o["d"] = d
    if e:
        o["e"] = e
    o.update(kw)
    return o


ITEMS = {
    "10": plug("칼날 장전", "hunter.solar.supers", "칼은 폭발하며 대상을 소각합니다.", "Blade Barrage"),
    "11": plug("곡예사의 회피", "hunter.solar.class_abilities", "착지 시 아군에게 광채를 부여합니다.", "Acrobat's Dodge"),
    "12": plug("칼 묘기", "hunter.solar.melee", "적중한 대상을 소각시킵니다.", "Knife Trick"),
    "13": plug("치유 수류탄", "shared.solar.grenades", "아군을 치료하고 회복 효과를 부여합니다.", "Healing Grenade"),
    "14": plug("명사수", "hunter.solar.aspects", "표시한 전투원에게 세 발의 소각을 발사합니다.", "Crackshot"),
    "16": plug("창공의 불씨", "shared.solar.fragments", "회복 및 광채의 지속 시간이 증가합니다.", "Ember of Empyrean"),
    "20": {"n": "스피드로더 슬랙스", "e": "Speedloader Slacks", "it": 2, "tt": 6, "c": 1, "b": ARMOR_BUCKETS[3], "i": "/slacks.png",
           "xp": 21, "src": "출처: 경이 엔그램"},
    "21": plug("타이트 핏", "intrinsics", "회피 시 즉시 모든 무기를 재장전합니다."),
    # 경이 무기 (에너지)
    "30": {"n": "태양탄", "e": "Sunshot", "it": 3, "tt": 6, "st": 9, "t": "핸드 캐논", "b": B_ENERGY, "dm": DM_SOLAR, "a": 1,
           "i": "/sunshot.png", "src": "출처: 경이 엔그램", "ps": [[[31], 0], [[32], 0]]},
    "31": plug("태양연소", "intrinsics", "이 무기는 폭발성 탄약을 발사합니다."),
    "32": plug("태양 폭발", "frames", "처치한 대상이 폭발해 근처 표적을 소각합니다."),
    # 전설 무기 (물리): 프레임 + 3열 + 4열
    "40": {"n": "자올리의 파멸", "e": "Zaouli's Bane", "it": 3, "tt": 5, "st": 9, "t": "핸드 캐논", "b": B_KINETIC, "dm": DM_KINETIC,
           "a": 1, "i": "/zaouli.png", "src": "출처: \"왕의 몰락\" 레이드", "ps": [[[41], 0], [[42, 43], 1], [[44, 45], 1]]},
    "41": plug("적응형 프레임", "intrinsics", "균형 잡힌 손잡이."),
    "42": plug("폭발성 탄두", "frames", "충격 시 폭발하는 탄환을 발사합니다.", "Explosive Payload"),
    "43": plug("탄약 되감기", "frames", "정밀 사격이 탄창으로 돌아옵니다.", "Rewind Rounds"),
    "44": plug("백열", "frames", "대상을 처치하면 근처 대상을 소각합니다.", "Incandescent"),
    "45": plug("광폭", "frames", "처치하면 피해가 증가합니다.", "Rampage"),
    "50": plug("육탄전", "enhancements.v2_head", "근접 공격으로 처치하면 궁극기 에너지를 얻습니다.", "Hands-On"),
    # 하위 직업 아이템, 유물 특성
    "60": {"n": "황금 총잡이", "e": "Gunslinger", "it": 16, "tt": 0, "c": 1, "b": B_SUBCLASS, "dm": 3},
    "900": plug("태양 무기 특성", "artifact_perks", "[태양] 태양 무기 결정타가 소각을 일으킵니다.", "Solar Perk"),
    "901": plug("전기 무기 특성", "artifact_perks", "[전기] 전기 무기 결정타가 충격을 일으킵니다.", "Arc Perk"),
}
BM = {"version": "integrate-test", "items": ITEMS, "plugSets": {}, "sets": {}, "artifacts": [],
      "damage": {str(DM_SOLAR): {"n": "태양", "e": 3}, str(DM_KINETIC): {"n": "물리", "e": 1}},
      "buckets": {str(B_KINETIC): "물리 무기", str(B_ENERGY): "에너지 무기", str(WEAPON_BUCKETS[2]): "파워 무기"},
      "stats": {str(s): {"n": f"능력치{i}"} for i, s in enumerate(ARMOR_STATS)}}
ARTIFACT = {"h": 8, "n": "시험 유물", "i": "/a.png", "d": "", "slots": [1, 1, 2], "perks": {"1": [900, 901]}}

RAW = {"id": "hunter-solar-test", "mode": "pve", "class": "hunter", "element": "solar", "requires": [], "name": "시험 빌드",
       "summary": "요약", "good": ["PvE"], "stats": ["weapons"], "stats_note": "",
       "loop": "{Acrobat's Dodge}로 회피하면 {Crackshot}이 표시한 적에게 사격합니다. {Blade Barrage}로 마무리합니다.",
       "loop_kind": "app", "exotics": [{"en": "Speedloader Slacks"}], "exotic_weapons": ["Sunshot"],
       "super": "Blade Barrage", "class_ability": "Acrobat's Dodge", "melee": "Knife Trick", "grenade": "Healing Grenade",
       "aspects": ["Crackshot"], "fragments": ["Ember of Empyrean"], "weapons": ["Zaouli's Bane"],
       "traits": ["Explosive Payload", "Incandescent"], "mods": {"helmet": ["Hands-On"]},
       "sources": [{"title": "시험 출처", "url": "https://example.com/b", "date": "2026-10-01", "author": "작성자", "kind": "DIM"}],
       "verified": "2026-12-18", "unverified": [],
       "prov": {"mods": "source", "stats": "app"},
       "issues": [{"k": "loop_ref", "msg": "사용법이 빌드 구성에 없는 항목을 언급합니다."}],
       "verify": {"dim": {"date": "2026-12-18", "url": "https://dim.gg/x/", "ok": ["super", "aspects", "mods.helmet"], "na": ["artifact"],
                          "diff": [{"k": "fragments", "catalog": ["Ember of Empyrean"], "dim": ["Hands-On"]}],
                          "more": [{"url": "https://dim.gg/y/", "ok": ["super"], "diff": [{"k": "weapons", "catalog": [], "dim": []}]}]}}}


# 출처(DIM 로드아웃)가 그 무기의 3열·4열 특성을 적은 빌드. RAW 의 traits 는 빌드 전체 목록이라 어느 무기의 짝인지 기록이 없다
WT = dict(RAW, weapon_traits={"Zaouli's Bane": ["Explosive Payload", "Incandescent"]})


def weapon_row(i, h, g="ok", perks=(), loc="vault"):
    d = ITEMS[str(h)]
    return {"id": i, "h": h, "loc": loc, "b": d["b"], "eq": 0, "s": 0, "pw": 400, "dm": d["dm"], "v": {"g": g, "r": [g]},
            "sk": [[1, p, []] for p in perks]}


def snapshot(rows=(), chars=None, **kw):
    chars = chars or {HUNTER: {"cls": 1, "light": 400}}
    return dict({"items": {r["id"]: r for r in rows}, "chars": chars, "order": list(chars), "ver": ALL_VERSIONS}, **kw)


class Catalog(unittest.TestCase):
    """임시 카탈로그 + 가짜 매니페스트로 analyze 를 끝까지 돈다 (위시리스트 없음)."""
    serial = 0

    def use(self, *raws, **m_kw):
        Catalog.serial += 1                                   # 캐시 키(매니페스트 버전)를 시험마다 다르게
        path = os.path.join(tempfile.mkdtemp(prefix="d2cat-"), "catalog.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"updated": "2026-12-18", "builds": list(raws)}, f, ensure_ascii=False)
        p = mock.patch.object(builds, "PATH", path)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: builds._raw.update(mtime=0, data=None))
        builds._raw.update(mtime=0, data=None)
        return dict(BM, version=f"integrate-{Catalog.serial}", **m_kw)

    def test_new_catalog_fields_go_to_trust(self):
        m = self.use(RAW)
        out = builds.analyze(RAW["id"], snapshot(), m, None, None)
        t = out["trust"]
        self.assertEqual([i["k"] for i in t["issues"]], ["loop_ref"])
        self.assertEqual(t["prov"], {"mods": "source", "stats": "app"})
        self.assertEqual((t["loop_kind"], out["howto"]["kind"]), ("app", "app"))
        self.assertEqual((t["verified"], t["old"], t["partial"]), ("2026-12-18", False, False))
        self.assertEqual(t["sources"][0]["author"], "작성자")
        # 출처가 정한 것과 앱이 고른 것을 나눠 적는다 (점수 하나로 합치지 않는다)
        for k in ("경이 방어구", "하위 직업 구성", "무기", "무기 특성", "방어구 개조 부품"):
            self.assertIn(k, t["by_guide"])
        self.assertIn("능력치 우선순위(앱이 정함)", t["by_app"])
        self.assertIn("사용법 글(앱이 정리)", t["by_app"])
        self.assertNotIn("유물(자동 추천)", t["by_app"])                 # 이 매니페스트에는 유물이 없다
        self.assertEqual(t["by_unknown"], [])
        # DIM 대조 요약: 항목 이름·아이템 이름을 한국어로
        dim = t["dim"]
        self.assertEqual(dim["ok"], ["궁극기", "상", "개조 부품(헬멧)"])
        self.assertEqual(dim["na"], ["유물"])
        self.assertEqual(dim["diff"], [{"k": "fragments", "label": "조각", "catalog": ["창공의 불씨"], "dim": ["육탄전"]}])
        self.assertEqual(dim["more"], [{"url": "https://dim.gg/y/", "ok": 1, "diff": ["무기"]}])
        for k in ("verify", "issues", "prov", "weapon_traits"):         # trust 한 곳에만 싣는다
            self.assertNotIn(k, out)
        self.assertEqual(builds.listing(snapshot(), m, HUNTER)["builds"][0]["warn"], 1)
        self.assertNotIn("exoticOneOf", out)                             # 경이 무기가 하나면 택1 표시가 없다
        json.dumps(out)

    def test_unknown_provenance_is_not_called_source(self):
        m = self.use(dict(RAW, prov={}, issues=[], verify=None))
        t = builds.analyze(RAW["id"], snapshot(), m, None, None)["trust"]
        self.assertEqual(t["by_unknown"], ["방어구 개조 부품", "능력치 우선순위"])     # 기록이 없으면 출처 지정이라고 하지 않는다
        self.assertNotIn("방어구 개조 부품", t["by_guide"])
        self.assertIsNone(t["dim"])

    def test_ability_slot_rejects_other_kinds(self):
        # 근접 공격 칸에 상 이름이 적혀 있으면 속성 이름만으로 받아들이지 않고 못 찾은 것으로 둔다
        m = self.use(dict(RAW, melee="Crackshot"))
        b = builds.resolved(m)["builds"][0]
        melee = next(p for p in b["parts"] if p["kind"] == "melee")
        self.assertEqual((melee.get("miss"), melee["n"]), (1, "Crackshot"))
        self.assertEqual(next(p for p in b["parts"] if p["kind"] == "grenade")["n"], "치유 수류탄")   # 직업 표기가 없는 분류
        self.assertEqual(next(p for p in b["parts"] if p["kind"] == "aspect")["n"], "명사수")

    def test_no_character_still_gets_cards_howto_trust(self):
        m = self.use(RAW)
        out = builds.analyze(RAW["id"], snapshot(chars={TITAN: {"cls": 0, "light": 400}}), m, None, None)
        self.assertIsNone(out["cid"])
        self.assertEqual(out["locks"], ["이 직업 캐릭터가 없음"])
        self.assertEqual([c["slot"] for c in out["cards"]], ["물리", "에너지", "파워"])
        self.assertEqual([c["src"] for c in out["cards"]], ["guide", "guide", "none"])
        self.assertNotIn("own", out["cards"][0]["picks"][0])            # 보유 정보는 캐릭터가 있을 때만
        self.assertEqual(out["howto"]["kind"], "app")
        self.assertIn("by_guide", out["trust"])
        for k in ("slots", "farm", "plan", "equip"):
            self.assertNotIn(k, out)
        self.assertNotIn("hs", out["weapons"][0])
        json.dumps(out)

    def test_slots_farm_missing_agree_with_cards(self):
        m = self.use(WT)
        out = builds.analyze(RAW["id"], snapshot(), m, None, None)
        card = farmcard.find(out["cards"], "자올리의 파멸")
        first = card["roll"]["combos"][0]
        names = [p["n"] for p in first["perks"]]
        self.assertEqual(names, ["폭발성 탄두", "백열"])                 # 공략이 적은 두 특성 (3열 + 4열)
        self.assertEqual((first["by"], first["sup"]), ("guide_trait", 0))
        t = next(t for s in out["slots"] for t in s["top"] if t["n"] == "자올리의 파멸")
        farm = next(f for f in out["farm"] if f["n"] == "자올리의 파멸")
        self.assertEqual(t["keys"], names)                               # 핵심 특성 = 카드의 1순위 목표 조합
        self.assertEqual(farm["roll"]["names"], names)                   # 파밍 목록의 목표 롤도 같은 조합
        self.assertEqual((farm["roll"]["by"], farm["roll"]["weak"]), ("guide_trait", True))
        where = '"왕의 몰락" 레이드'
        self.assertEqual(farmcard.where_line(card), where)
        self.assertEqual(t["where"], where)
        self.assertEqual(farm["where"], where)
        miss = {x["n"]: x["get"] for x in out["missing"]}
        self.assertEqual(miss["자올리의 파멸"], where)                   # '출처: ' 머리말 없이 파밍 목록과 같은 문구
        self.assertEqual(miss["스피드로더 슬랙스"], "경이 엔그램")
        self.assertEqual(next(x for x in out["weapons"] if x["n"] == "자올리의 파멸")["where"], where)
        self.assertEqual(out["cards"][0]["picks"][0]["own"],
                         {"n": 0, "best": None, "est": False, "has_target": False, "target": None, "ids": []})

    def test_owned_copy_with_target_is_not_farmed(self):
        m = self.use(WT)
        have = snapshot([weapon_row("w1", 40, "ok", perks=(42, 44))])
        out = builds.analyze(RAW["id"], have, m, None, None)
        own = farmcard.find(out["cards"], "자올리의 파멸")["own"]
        self.assertEqual((own["n"], own["best"], own["has_target"], own["ids"]), (1, "ok", True, ["w1"]))
        self.assertEqual([f["n"] for f in out["farm"] if f["kind"] == "무기"], [])     # 목표 조합을 이미 가졌다
        lacks = snapshot([weapon_row("w2", 40, "ok", perks=(43, 45))])
        out = builds.analyze(RAW["id"], lacks, m, None, None)
        self.assertEqual(farmcard.find(out["cards"], "자올리의 파멸")["own"]["has_target"], False)
        farm = next(f for f in out["farm"] if f["n"] == "자올리의 파멸")
        self.assertEqual(farm["roll"]["names"], ["폭발성 탄두", "백열"])
        self.assertNotIn("have", farm["roll"])

    # ---- 검토에서 나온 결함의 회귀 시험
    EXTRA = {
        # 같은 무기의 숙련자 판본, 그리고 이름만 같은 다른 무기(경이 핸드 캐논 '태양탄'과 전설 자동 소총 '태양탄')
        "46": {"n": "자올리의 파멸(숙련자)", "it": 3, "tt": 5, "st": 9, "t": "핸드 캐논", "b": B_KINETIC, "dm": DM_KINETIC, "a": 1,
               "ad": 1, "i": "/zaouli-a.png", "ps": [[[41], 0], [[42, 43], 1], [[44, 45], 1]]},
        "47": {"n": "태양탄", "it": 3, "tt": 5, "st": 6, "t": "자동 소총", "b": B_ENERGY, "dm": DM_SOLAR, "a": 1, "i": "/fake.png",
               "ps": [[[41], 0], [[42], 1], [[44], 1]]},
    }

    def agree(self, out):
        """같은 응답 안에서 보유 판단이 하나인가: 카드 own == slots.top.owned == weapons.owned, missing·farm 과 모순 없음."""
        missing = {x["n"] for x in out["missing"] if x["kind"] == "무기"}
        farm = {f["n"]: f for f in out["farm"]}
        named = {x["n"]: x for x in out["weapons"] + out["exoticWeapons"]}
        for s in out["slots"]:
            for t in s["top"]:
                w = farmcard.find(out["cards"], t["n"])
                self.assertEqual(sorted(w["own"]["ids"]), sorted(t["owned"]), t["n"])
                self.assertEqual(sorted(named[t["n"]]["owned"]), sorted(t["owned"]), t["n"])
                self.assertEqual(t["n"] in missing, w["own"]["n"] == 0, t["n"])
                if w["own"]["has_target"]:
                    self.assertNotIn(t["n"], farm, t["n"])               # 목표 조합을 가졌으면 파밍 목록에 없다
                elif not t["exo"] and (farm.get(t["n"]) or {}).get("roll"):
                    self.assertNotIn("have", farm[t["n"]]["roll"], t["n"])

    def test_other_version_copy_counts_everywhere(self):
        """카탈로그는 '자올리의 파멸'을 적고 사용자는 숙련자 판본만 가졌다: 카드·slots·farm·missing 이 모두 '보유'로 본다."""
        m = self.use(WT, items=dict(ITEMS, **self.EXTRA))
        snap = snapshot([weapon_row("w1", 40, "god", perks=(42, 44))])
        snap["items"]["w1"]["h"] = 46                                      # 숙련자 판본 사본
        out = builds.analyze(RAW["id"], snap, m, None, None)
        own = farmcard.find(out["cards"], "자올리의 파멸")["own"]
        self.assertEqual((own["n"], own["best"], own["has_target"], own["ids"]), (1, "god", True, ["w1"]))
        slot = next(s for s in out["slots"] if s["b"] == B_KINETIC)
        self.assertEqual((slot["top"][0]["owned"], slot["pick"], slot["src"]), (["w1"], "w1", "top"))   # 대체가 아니라 공략 지정 무기로 장착
        self.assertNotIn("자올리의 파멸", [x["n"] for x in out["missing"]])
        self.assertNotIn("자올리의 파멸", [f["n"] for f in out["farm"]])
        self.assertIn("w1", out["equip"])
        self.agree(out)

    def test_same_name_other_weapon_is_not_counted_as_owned(self):
        """이름만 같은 전설 무기를 경이 무기 보유로 세지 않는다 (경이 '길잡이별' / 전설 '길잡이별')."""
        m = self.use(WT, items=dict(ITEMS, **self.EXTRA))
        snap = snapshot([weapon_row("w9", 30, "na")])
        snap["items"]["w9"].update(h=47, b=B_ENERGY)                       # 전설 자동 소총 '태양탄'
        out = builds.analyze(RAW["id"], snap, m, None, None)
        self.assertEqual(farmcard.find(out["cards"], "태양탄")["own"]["n"], 0)
        top = next(t for s in out["slots"] for t in s["top"] if t["n"] == "태양탄")
        self.assertEqual(top["owned"], [])
        self.assertIn("태양탄", [x["n"] for x in out["missing"]])
        self.assertEqual(next(x for x in out["exoticWeapons"] if x["n"] == "태양탄")["owned"], [])
        self.agree(out)

    def test_build_wide_traits_do_not_become_a_farm_target(self):
        """빌드 전체 traits(어느 무기용인지 기록 없음)를 앱이 짝지어 추천 메모 0개짜리 목표 롤을 만들지 않는다."""
        m = self.use(RAW)                                                  # weapon_traits 없음, 위시리스트 없음
        out = builds.analyze(RAW["id"], snapshot([weapon_row("w2", 40, "ok", perks=(43, 45))]), m, None, None)
        card = farmcard.find(out["cards"], "자올리의 파멸")
        self.assertEqual(card["roll"]["combos"], [])
        self.assertEqual({g["src"] for g in card["roll"]["guide_traits"]}, {"build"})
        self.assertIsNone(card["own"]["has_target"])                       # 목표를 모르면 '없음'이라고도 하지 않는다
        self.assertEqual([f for f in out["farm"] if f["n"] == "자올리의 파멸"], [])   # 판정 ok 사본: 더 좋은 롤을 알 근거가 없다
        self.agree(out)

    def test_usage_built_build_is_not_called_guide(self):
        """주 출처가 실사용 집계인 빌드(prov.comp/weapons/exotics)는 '공략 지정'에 싣지 않는다."""
        m = self.use(dict(RAW, prov={"comp": "app", "weapons": "app", "exotics": "usage"}))
        t = builds.analyze(RAW["id"], snapshot(), m, None, None)["trust"]
        for k in ("경이 방어구", "하위 직업 구성", "무기", "무기 특성"):
            self.assertNotIn(k, t["by_guide"])
        self.assertIn("하위 직업 구성(실사용 집계로 앱이 조립)", t["by_app"])
        self.assertIn("무기(실사용 집계에서 앱이 고름)", t["by_app"])
        self.assertIn("경이 방어구(실사용 집계의 조합)", t["by_data"])
        t = builds.analyze(RAW["id"], snapshot(), self.use(RAW), None, None)["trust"]
        self.assertLessEqual({"경이 방어구", "하위 직업 구성", "무기", "무기 특성"}, set(t["by_guide"]))

    def test_moved_ability_and_creator_memo_are_marked(self):
        issue = {"k": "ability_kind", "msg": "능력 칸에 다른 종류가 적혀 있었습니다.", "moved": ["Crackshot"]}
        m = self.use(dict(RAW, issues=[issue], loop_src="creator"))
        t = builds.analyze(RAW["id"], snapshot(), m, None, None)["trust"]
        self.assertEqual(t["issues"], [issue])                            # moved 가 화면까지 간다
        self.assertIn("하위 직업 구성(일부는 앱이 칸을 옮김)", t["by_guide"])
        self.assertNotIn("하위 직업 구성", t["by_guide"])
        self.assertIn("사용법(제작자 메모를 앱이 요약)", t["by_app"])        # 제작자 메모도 앱이 간추린 글이다
        self.assertFalse([x for x in t["by_guide"] if x.startswith("사용법")])
        self.assertEqual(t["loop_src"], "creator")

    def test_dim_loadout_artifact_not_copied_is_not_called_missing(self):
        """카탈로그에 유물이 없지만 출처 DIM 로드아웃에는 있다(대조 기록): '출처에 유물 없음'으로 단정하지 않게 알린다."""
        v = {"dim": {"date": "2026-12-18", "url": "https://dim.gg/x/", "ok": [], "diff": [{"k": "artifact", "catalog": [], "dim": ["Solar Perk"]}]}}
        m = self.use(dict(RAW, verify=v), artifacts=[ARTIFACT])
        t = builds.analyze(RAW["id"], snapshot(), m, None, None)["trust"]
        self.assertTrue(t["art_dim"])
        self.assertIn("유물(자동 추천 · 출처 DIM 로드아웃의 유물은 옮기지 않음)", t["by_app"])
        t = builds.analyze(RAW["id"], snapshot(), self.use(RAW, artifacts=[ARTIFACT]), None, None)["trust"]
        self.assertFalse(t["art_dim"])

    def test_static_memo_follows_season_table(self):
        m = self.use(RAW, w2s={"/a.png": 1})
        b = builds.resolved(m)["builds"][0]
        row = builds.static(b, m)
        self.assertIs(builds.static(b, m), row)
        m["w2s"] = {"/a.png": 1, "/b.png": 2}                              # 시즌 표만 갱신 (매니페스트 버전은 그대로)
        self.assertIsNot(builds.static(b, m), row)

    def test_auto_artifact_is_flagged_and_skips_negative_perks(self):
        m = self.use(RAW, artifacts=[ARTIFACT])
        out = builds.analyze(RAW["id"], snapshot(), m, None, None)
        self.assertTrue(out["artAuto"])
        self.assertTrue(out["artifact"]["auto"])
        picks = out["artifact"]["list"][0]["picks"]
        self.assertEqual([p.get("n") for p in picks if p.get("h")], ["태양 무기 특성"])    # 다른 속성 전용(음수)은 칸이 남아도 비운다
        self.assertEqual(sum(1 for p in picks if p.get("none")), 2)
        self.assertIn("유물(자동 추천)", out["trust"]["by_app"])
        self.assertFalse(out["trust"]["art_src"])
        sub = {"id": "s1", "h": 60, "loc": HUNTER, "b": B_SUBCLASS, "eq": 1, "s": 0, "sk": []}
        want = builds.socket_wants(RAW["id"], snapshot([sub]), m, HUNTER)      # 빌드 장착이 쓰는 목표도 같은 계산
        self.assertEqual([p[3] for p in want["art"]["picks"]], ["태양 무기 특성"])

    def test_source_artifact_is_not_auto(self):
        m = self.use(dict(RAW, artifact={"h": 8, "perks": ["Arc Perk"]}), artifacts=[ARTIFACT])
        out = builds.analyze(RAW["id"], snapshot(), m, None, None)
        self.assertFalse(out["artAuto"])
        self.assertFalse(out["artifact"]["auto"])
        self.assertEqual(out["artifact"]["list"][0]["picks"][0]["n"], "전기 무기 특성")   # 출처가 고른 것은 앱 점수와 무관하게 둔다
        self.assertIn("유물", out["trust"]["by_guide"])
        self.assertTrue(out["trust"]["art_src"])

    def test_static_results_are_remembered_and_not_mutated(self):
        m = self.use(RAW)
        b = builds.resolved(m)["builds"][0]
        first = builds.cards_of(b, m, None)
        self.assertIs(builds.cards_of(b, m, None), first)                # 같은 빌드·매니페스트·위시리스트면 다시 만들지 않는다
        self.assertIs(builds.howto_of(b, m), builds.howto_of(b, m))
        before = json.dumps(first, ensure_ascii=False)
        out = builds.analyze(RAW["id"], snapshot([weapon_row("w1", 40)]), m, None, None)
        self.assertIsNot(out["cards"], first)
        self.assertEqual(json.dumps(first, ensure_ascii=False), before)  # 보유 정보는 복사본에만 붙는다
        with mock.patch.object(farmcard, "cards", return_value=["새 카드"]) as made:
            wl2 = object()
            self.assertEqual(builds.cards_of(b, m, wl2), ["새 카드"])    # 위시리스트가 바뀌면 다시 만든다
            builds.cards_of(b, m, wl2)
            self.assertEqual(made.call_count, 1)
        m2 = dict(m, version="integrate-other")
        self.assertIsNot(builds.howto_of(builds.resolved(m2)["builds"][0], m2), builds.howto_of(b, m))

    def test_static_store_is_bounded(self):
        raws = [dict(RAW, id=f"hunter-solar-test-{i}") for i in range(6)]
        m = self.use(*raws)
        with mock.patch.object(builds, "STATIC_MAX", 3):
            for b in builds.resolved(m)["builds"]:
                builds.howto_of(b, m)
            self.assertEqual(list(builds._static["rows"]), ["hunter-solar-test-3", "hunter-solar-test-4", "hunter-solar-test-5"])

    def test_item_detail_passes_build_mode(self):
        m = self.use(RAW)
        seen = []

        class WL:
            loaded_at = 1
            canon = staticmethod(lambda h: h)

            def top_rolls(self, h, mode=None, limit=3):
                seen.append(mode)
                return []

            def prepared(self, h):
                return {"rolls": []}

        with mock.patch("d2.upgrade.want", return_value=None):
            d = builds.item_detail("40", snapshot(), m, WL(), HUNTER, "PvP")
        self.assertEqual(d["mode"], "PvP")
        self.assertTrue(seen and set(seen) == {"PvP"})                   # 특성 풀 추천 표시와 판본별 목표 롤 모두 빌드 용도로


class RealCatalog(unittest.TestCase):
    """실제 슬림 매니페스트·위시리스트·카탈로그로 analyze 전체를 돈다 (파일이 없으면 건너뜀)."""

    @classmethod
    def setUpClass(cls):
        slim = os.path.join(WEB, "data", "manifest", os.path.basename(manifest.SLIM))
        txt = os.path.join(WEB, "data", "wishlist", "voltron.txt")
        if not (os.path.exists(slim) and os.path.exists(txt)):
            raise unittest.SkipTest("슬림 매니페스트·위시리스트 파일이 없어 건너뜀")
        with open(slim, encoding="utf-8") as f:
            cls.M = json.load(f)
        cls.M["version"] = "real-integrate"
        try:
            with open(os.path.join(WEB, "data", "manifest", "watermark-to-season.json"), encoding="utf-8") as f:
                cls.M["w2s"] = {k: v for k, v in json.load(f).items() if isinstance(v, int)}
        except (OSError, ValueError):
            pass
        cls.wl = wishlist.Wishlist(cls.M["items"])
        cls.wl.ensure_files = lambda log=print: None                     # 내려받지 않는다
        with mock.patch.object(wishlist, "TXT", txt), \
                mock.patch.object(wishlist, "T2E_PATH", os.path.join(WEB, "data", "wishlist", "trait-to-enhanced-trait.json")):
            cls.wl.load(log=lambda *a: None)
        cls.builds = builds.resolved(cls.M)["builds"]
        cls.fake = cls.fake_snapshot()

    @classmethod
    def fake_snapshot(cls):
        """카탈로그가 이름으로 추천한 무기·경이 방어구의 절반쯤과 부위별 전설 방어구를 가진 세 직업 계정 (개인 정보 없음)."""
        items, rows, n = cls.M["items"], {}, [0]

        def add(h, **kw):
            n[0] += 1
            d = items[str(h)]
            rows[f"i{n[0]}"] = dict({"id": f"i{n[0]}", "h": int(h), "loc": "vault", "b": d.get("b"), "eq": 0, "s": 0, "pw": 500 + n[0] % 40,
                                     "sk": []}, **kw)

        grades = ("god", "great", "ok", "meh", "na", "trash")
        for i, b in enumerate(cls.builds):
            for j, x in enumerate(b["weapons"] + b["exoticWeapons"]):
                d = items.get(str(x.get("h")))
                if d and (i + j) % 2 == 0:
                    perks = [hs[0][0] if isinstance(hs[0], list) else hs[0] for hs, _ in d.get("ps") or [] if isinstance(hs, list) and hs]
                    add(x["h"], dm=d.get("dm"), v={"g": grades[(i + j) % 6], "r": ["시험"]}, sk=[[1, p, []] for p in perks])
            for x in b["exotics"]:
                if x.get("h") and i % 3 == 0:
                    add(x["h"], ab=[10 + (i * 7 + k * 3) % 20 for k in range(6)])
        chars = {}
        for cls_num, cid in ((0, "c-titan"), (1, "c-hunter"), (2, "c-warlock")):
            chars[cid] = {"cls": cls_num, "light": 520}
            per = {b: 0 for b in ARMOR_BUCKETS}
            for h, d in items.items():
                if d.get("it") == 2 and d.get("tt") == 5 and d.get("c") == cls_num and d.get("b") in per and per[d["b"]] < 3:
                    per[d["b"]] += 1
                    add(h, ab=[5 + (int(h) + k * 5) % 25 for k in range(6)])
                elif d.get("it") == 16 and d.get("c") == cls_num and d.get("b") == B_SUBCLASS:
                    add(h, loc=cid)
        return {"items": rows, "chars": chars, "order": list(chars), "ver": ALL_VERSIONS, "loOk": 1}

    def scenarios(self, b):
        other = (b["cls"] + 1) % 3
        return (("fake", self.fake),
                ("empty", {"items": {}, "chars": {f"c{c}": {"cls": c, "light": 0} for c in range(3)}, "order": ["c0", "c1", "c2"],
                           "ver": ALL_VERSIONS, "public": True}),
                ("nochar", {"items": {}, "chars": {"cx": {"cls": other, "light": 0}}, "order": ["cx"], "ver": ALL_VERSIONS}))

    def test_analyze_smoke(self):
        M, wl = self.M, self.wl
        self.assertGreater(len(self.builds), 200)
        picked = [b for i, b in enumerate(self.builds) if i % 5 == 0]
        self.assertEqual({b["mode"] for b in picked}, set(builds.MODES))          # 4개 모드 모두
        kinds = set()
        for b in picked:
            for name, snap in self.scenarios(b):
                out = builds.analyze(b["id"], snap, M, wl, None)
                tag = f"{b['id']} / {name}"
                json.dumps(out)
                self.assertEqual([c["b"] for c in out["cards"]], WEAPON_BUCKETS, tag)
                self.assertIn(out["howto"]["kind"], ("app", "list", "none"), tag)
                self.assertEqual(out["trust"]["loop_kind"], out["howto"]["kind"], tag)
                kinds.add(out["howto"]["kind"])
                if name == "nochar":
                    self.assertIsNone(out["cid"], tag)
                    self.assertNotIn("slots", out, tag)
                    continue
                self.assertEqual(len(out["slots"]), 3, tag)
                self.assertEqual(out["artAuto"], not out["trust"]["art_src"], tag)
                for s in out["slots"]:
                    for t in s["top"]:
                        w = farmcard.find(out["cards"], t["n"])
                        self.assertIsNotNone(w, tag)
                        self.assertIn("own", w, tag)
                        self.assertEqual(sorted(w["own"]["ids"]), sorted(t["owned"]), tag)   # 카드와 슬롯의 보유 판단이 같다
                        if not t["owned"] and not t.get("lock"):
                            self.assertIn(t["n"], [x["n"] for x in out["missing"]], tag)
                        if w["own"].get("has_target"):
                            self.assertNotIn("farm", t, tag)             # 목표 조합을 가졌으면 파밍 목표가 아니다
                        if not t["exo"]:
                            self.assertEqual(t["keys"], farmcard.keys(w), tag)          # 슬롯의 핵심 특성 = 카드의 1순위 조합
                            self.assertLessEqual(len(t["equiv"]), builds.EQUIV_SLOT_MAX + 2, tag)
                        if t.get("farm"):
                            self.assertEqual(t["farm"]["where"], t["where"], tag)
                            roll = t["farm"].get("roll")
                            if roll:
                                self.assertEqual(roll["names"], [p["n"] for p in w["roll"]["combos"][0]["perks"]], tag)
                farm_where = {f["n"]: f["where"] for f in out["farm"]}
                for x in out["missing"]:
                    if x["kind"] == "무기":
                        self.assertEqual(farmcard.find(out["cards"], x["n"])["own"]["n"], 0, tag)   # 없는 것이면 카드도 미보유
                    if x["n"] in farm_where:
                        self.assertEqual(x["get"], farm_where[x["n"]], tag)           # 같은 장비의 획득처가 블록마다 다르지 않다
                        self.assertFalse(x["get"].startswith("출처:"), tag)
                art = (out["artifact"] or {}).get("list") or []
                if art and out["artAuto"]:
                    self.assertTrue(all(p["score"] >= 0 for p in art[0]["picks"] if p.get("h")), tag)
        self.assertEqual(kinds, {"app", "list", "none"})

    def test_set_plan_never_trades_stats_for_auto_sets(self):
        M, wl = self.M, self.wl
        for b in [b for i, b in enumerate(self.builds) if i % 9 == 0]:
            out = builds.analyze(b["id"], self.fake, M, wl, None)
            sp = out["plan"].get("setPlan")
            if sp and not any(w.get("src") for w in out["setWants"]):
                self.assertEqual((sp["loss"], sp["wloss"]), (0, 0), b["id"])         # 자동 세트만 있으면 능력치 손해가 없다


class PerkPoolMode(unittest.TestCase):
    def test_mode_reaches_wishlist(self):
        seen = []

        class WL:
            canon = staticmethod(lambda h: h)

            def top_rolls(self, h, mode=None, limit=3):
                seen.append((mode, limit))
                return [{"pair": [42, 44]}]

            def prepared(self, h):
                return {"rolls": []}

        cols = gamedata.perk_pool(40, BM, WL(), mode="PvP")
        self.assertEqual(seen, [("PvP", 4)])
        self.assertEqual([p.get("top") for c in cols for p in c["perks"] if p["n"] in ("폭발성 탄두", "백열")], [1, 1])
        seen.clear()
        gamedata.perk_pool(40, BM, WL())
        self.assertEqual(seen, [(None, 4)])                              # 기본은 용도 구분 없음 (획득 경로 화면)


if __name__ == "__main__":
    unittest.main()
