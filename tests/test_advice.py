"""네트워크 없이 도는 단위 시험: 빌드 조언 (유물 특성, 세트 효과 우선 방어구 고르기, 무기 개조 부품, 기원 특성 순위,
롤 점수, 동등 무기, DIM 로드아웃 대조, 매니페스트 만들기 보조 함수).

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import json, os, sys, tempfile, unittest, urllib.parse

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from d2 import advice, builds, dimcheck, gamedata, judge   # noqa: E402
from d2.model import ARMOR_BUCKETS, B_ENERGY, B_KINETIC, C_WEAPON_MODS, C_WEAPON_PERKS   # noqa: E402

HC, SMG, SNIPER, LFR = 9, 24, 12, 22
DM_ARC, DM_SOLAR = 2303181850, 1847026933


def plug(n, pc, tt=5, t="", d=""):
    return {"n": n, "pc": pc, "tt": tt, "it": 19, "t": t, "i": f"/{n}.png", "d": d}


def wdef(n, st, dm=DM_ARC, a=1, tt=5, ps=None, wm=None, w=None, t=None, src=None, **kw):
    o = {"n": n, "it": 3, "tt": tt, "st": st, "t": t or {HC: "핸드 캐논", SMG: "기관단총", SNIPER: "저격총", LFR: "선형 융합 소총"}[st],
         "b": B_ENERGY, "dm": dm, "a": a}
    if ps:
        o["ps"] = ps
    if wm:
        o["wm"] = wm
    if w:
        o["w"] = w
    if src:
        o["src"] = src
    o.update(kw)
    return o


ITEMS = {
    # 무기 개조 부품 (보스용 사양은 지금 plug set 에 없는 것으로 둔다)
    "1": plug("조준 조정기", "v400.weapon.mod_guns", t="무기 개조 부품"),
    "2": plug("상쇄 개머리판", "v400.weapon.mod_guns", t="무기 개조 부품"),
    "3": plug("예비 탄창", "v400.weapon.mod_magazine", t="무기 개조 부품"),
    "4": plug("예비 탄창", "v400.weapon.mod_magazine", t="강화된 무기 개조 부품"),
    "5": plug("자유형 손잡이", "v400.weapon.mod_guns", t="무기 개조 부품"),
    "6": plug("보스용 사양", "", t="무기 개조 부품"),
    # 기원 특성
    "50": plug("수색대", "origins", d="아군이 근처에 없을 때 이 무기를 사용하여 조준 시 조준 속도와 이동 속도가 빨라집니다."),
    "51": plug("바이스트 쐐기", "origins", d="이 무기로 적에게 피해를 주면 적은 확률로 탄창을 재장전하고 조준하는 동안 이동 속도가 증가합니다."),
    "52": plug("여명 깜짝 선물", "origins", d="대상을 처치하면 여명 선물을 획득합니다."),
    "53": plug("기습", "origins", d="전투가 시작된 순간에 사거리, 조작성, 전투원에 주는 피해가 향상됩니다."),
    # 프레임, 특성
    "60": plug("정밀 프레임", "intrinsics", t="고유 속성"), "61": plug("적응형 프레임", "intrinsics", t="고유 속성"),
    "70": plug("물리 진동", "frames", tt=2), "71": plug("물리 진동", "frames", tt=3), "72": plug("백열", "frames", tt=2),
    "73": plug("살상 탄창", "frames", tt=2),
    "80": plug("소구경", "barrels", tt=3),
    # 걸작
    "90": plug("7단계: 조작성", "v400.plugs.weapons.masterworks.stat.handling", t=""),
    "91": plug("걸작: 조작성", "v400.plugs.weapons.masterworks.stat.handling", t=""),
    # 무기
    "100": wdef("총격 화상", SMG, wm=1, ps=[[[60], 0], [[70, 72], 1], [[73], 1], [[50, 51], 0]]),
    "101": wdef("거센 바람", LFR, a=2, wm=1, ps=[[[61], 0], [[70], 1], [[52, 51], 0]]),
    "102": wdef("경이 융합", LFR, a=2, tt=6),
    "103": wdef("검 아닌 무기", HC, wm=1),
    # 동등 무기 후보 (기관단총, 일반 탄약)
    "200": wdef("새 기관단총", SMG, ps=[[[60], 0], [[70, 72], 1], [[73], 1]], w="/new.png", src="출처: 새 활동"),
    "201": wdef("옛 기관단총", SMG, ps=[[[60], 0], [[70, 72], 1], [[73], 1]], w="/old.png", src="출처: 옛 활동"),
    "202": wdef("다른 속성 기관단총", SMG, dm=DM_SOLAR, ps=[[[61], 0], [[73], 1]]),
    "203": wdef("특수 탄약 기관단총", SMG, a=2, ps=[[[60], 0], [[70], 1]]),
    "204": wdef("새 기관단총(숙련자)", SMG, ps=[[[60], 0], [[70], 1]], w="/new.png", ad=1),
    "205": wdef("핸드 캐논", HC, ps=[[[60], 0], [[70], 1]]),
    "206": wdef("총격 화상(숙련자)", SMG, ps=[[[60], 0], [[70], 1]]),
}
M = {"version": "t", "items": ITEMS, "plugSets": {}, "modSets": {"1": [1, 2, 3, 4, 5]},
     "w2s": {"/new.png": 28, "/old.png": 20}, "seasons": {"28": ["새 시즌", "2025-12-02", ""], "20": ["옛 시즌", "2023-02-28", ""]},
     "damage": {}, "buckets": {str(b): f"부위{i}" for i, b in enumerate(ARMOR_BUCKETS)}}


class WeaponMod(unittest.TestCase):
    def test_exotic_has_no_mod_slot(self):
        self.assertIn("경이 무기는", advice.weapon_mod(ITEMS["102"], M)["none"])

    def test_rule_uses_only_mods_in_the_weapons_plug_set(self):
        smg = advice.weapon_mod(ITEMS["100"], M)
        self.assertEqual((smg["n"], smg["alt"]["n"]), ("상쇄 개머리판", "조준 조정기"))
        lfr = advice.weapon_mod(ITEMS["101"], M)
        self.assertEqual(lfr["n"], "예비 탄창")
        self.assertTrue(lfr["enh"])                         # 같은 이름의 강화판이 목록에 있다
        # plug set 에 규칙의 개조 부품이 없으면 추천하지 않는다 (예: 보스용 사양만 있는 목록)
        m2 = dict(M, modSets={"1": [6]})
        self.assertIn("none", advice.weapon_mod(ITEMS["100"], m2))
        self.assertIn("none", advice.weapon_mod(dict(ITEMS["100"], wm=None), M))

    def test_retired_spec_mods_never_recommended(self):
        for d in ITEMS.values():
            if d.get("it") == 3:
                r = advice.weapon_mod(d, M) or {}
                self.assertNotIn(r.get("n"), ("보스용 사양", "리더용 사양", "부하용 사양"))


class Origin(unittest.TestCase):
    def test_ranking_from_descriptions(self):
        gunburn = advice.origin_advice(ITEMS["100"], M)
        self.assertEqual(gunburn["best"]["n"], "바이스트 쐐기")          # 수색대는 혼자일 때만 -> 아래
        self.assertIn("수색대", gunburn["why"])
        mistral = advice.origin_advice(ITEMS["101"], M)
        self.assertEqual(mistral["best"]["n"], "바이스트 쐐기")
        self.assertEqual(mistral["others"][0]["n"], "여명 깜짝 선물")
        self.assertEqual(mistral["others"][0]["score"], 0)                # 행사 선물은 0점
        self.assertGreater(advice.origin_score(ITEMS["53"]["d"])[0], advice.origin_score(ITEMS["51"]["d"])[0])  # 피해 증가가 확률 재장전보다

    def test_build_ability_synergy_bonus(self):
        f = {"stats": ["grenade", "super"]}
        d = "결정타 기록 시 수류탄 에너지가 부여됩니다."
        self.assertEqual(advice.origin_score(d, f)[0], advice.origin_score(d)[0] + 5)


class RollQuality(unittest.TestCase):
    def row(self, g="god", gt=5, origin=53, mw=91, enh=True, est=0):
        v = {"g": g, "r": [g]}
        if est:
            v["est"] = 1
        sk = [[C_WEAPON_PERKS, 80 if enh else 60, []], [C_WEAPON_PERKS, 71 if enh else 70, []],
              [C_WEAPON_PERKS, origin, [50, 51]], [C_WEAPON_MODS, mw, []]]
        return {"v": v, "gt": gt, "sk": sk}

    def test_full_marks(self):
        score, parts = advice.roll_quality(self.row(), ITEMS["100"], M)
        self.assertEqual([p[0] for p in parts], ["롤 판정", "장비 티어", "강화 특성", "걸작", "기원 특성"])
        self.assertEqual(score, 60 + 16 + (4 + 2) + 5 + 7)
        self.assertEqual(sum(p[2] for p in parts), 100)

    def test_breakdown(self):
        score, parts = advice.roll_quality(self.row("great", 2, origin=50, mw=90, enh=False, est=1), ITEMS["100"], M)
        d = {p[0]: p for p in parts}
        self.assertEqual(d["롤 판정"][1], 45)                  # 준갓롤 50, 추정 -5
        self.assertEqual(d["장비 티어"][1], 4)
        self.assertEqual(d["강화 특성"][1], 0)
        self.assertEqual(d["걸작"][1], 4)                      # 7단계 -> 3.5 -> 4
        self.assertEqual(d["기원 특성"][1], 4)                 # 수색대 28점 -> 28/55 x 7 = 3.6 -> 4
        self.assertIn("바이스트 쐐기(47점)로 바꾸면 +2", d["기원 특성"][3])   # 47점 -> 6

    def test_masterwork_level(self):
        self.assertEqual([advice.masterwork_level(x) for x in ("걸작: 사거리", "3단계: 안정성", "기타", None)], [10, 3, 0, 0])

    def test_exotic_roll_part(self):
        self.assertEqual(advice.roll_quality({"v": {"g": "na"}, "sk": []}, ITEMS["102"], M)[1][0][3], "경이 무기 — 특성 고정")


FEATS = {"els": {"전기"}, "wtypes": {"기관단총"}, "ammo": {1}, "stats": ["grenade", "super"], "text": "충격 약화 소각"}


class Synergy(unittest.TestCase):
    def test_scores(self):
        self.assertGreater(advice.synergy("장착한 기관단총이 분열 탄약을 발사합니다.", FEATS)[0], 0)
        self.assertLess(advice.synergy("장착한 핸드 캐논이 보호막 관통 탄약을 발사합니다.", FEATS)[0], 0)
        self.assertLess(advice.synergy("[태양] 태양 무기 결정타가 소각을 일으킵니다.", FEATS)[0], 0)   # 다른 속성 전용
        s, why = advice.synergy("[전기] 충격을 받은 대상을 처치하면 수류탄 에너지를 얻습니다.", FEATS)
        self.assertGreaterEqual(s, 3 + 2 + 2)
        self.assertTrue(any("전기 속성 일치" in w for w in why))
        self.assertEqual(advice._weapon_hits("검은 무기고 무기"), [])        # '검은 무기고' 는 검이 아니다
        self.assertEqual(advice._weapon_hits("석궁과 활의 시위를"), ["전투 활"])
        self.assertEqual(advice._weapon_hits("선형 융합 소총"), ["선형 융합 소총"])

    def test_artifact_picks(self):
        art = dict(ITEMS, **{
            "900": plug("과부하 기관단총", "artifact_perks", d="장착한 기관단총이 분열 탄약을 발사합니다."),
            "901": plug("대보호막 핸드 캐논", "artifact_perks", d="장착한 핸드 캐논이 보호막 관통 탄약을 발사합니다."),
            "902": plug("선봉대 할인", "artifact_perks", d="탄약 탐지 개조 부품 비용이 절감됩니다."),
            "903": plug("힘의 보주 특성", "artifact_perks", d="힘의 보주를 생성합니다."),
            "904": plug("전기 충격 3단계", "artifact_perks", d="[전기] 충격을 받은 대상을 처치하면 수류탄 에너지를 얻습니다."),
            "905": plug("태양 3단계", "artifact_perks", d="[태양] 태양 무기 결정타가 소각을 일으킵니다."),
            "910": plug("다른 유물 특성", "artifact_perks", d="장착한 핸드 캐논이 더 빨리 재장전됩니다."),
            "999": plug("빈 유물 개조 부품", "artifact_perks")})
        m = dict(M, items=art, artifacts=[
            {"h": 1, "n": "전기 유물", "i": "/a.png", "d": "최고 조합:\n원소: [전기] [처치]\n무기: [기관단총] [검]",
             "slots": [1, 1, 2, 2, 2, 3, 3], "perks": {"1": [900, 901], "2": [902, 903], "3": [904, 905]}},
            {"h": 2, "n": "핸드 캐논 유물", "i": "/b.png", "d": "최고 조합:\n원소: [태양]\n무기: [핸드 캐논]",
             "slots": [1, 1, 2, 2, 2, 3, 3], "perks": {"1": [910, 901]}}])
        a = advice.artifact({}, m, FEATS, cur={"h": 2, "p": [910, 999, 0, 0, 0, 0, 0, 999]})
        rec = a["list"][0]
        self.assertEqual(rec["n"], "전기 유물")
        self.assertEqual(rec["best"], {"els": ["전기", "물리"], "w": ["기관단총", "검"]})
        self.assertIn("번지 '최고 조합'과 일치: 전기 · 기관단총", rec["why"])
        by = {p["slot"]: p for p in rec["picks"]}
        self.assertEqual(by[6]["n"], "전기 충격 3단계")               # 3단계 특성은 6·7칸에만
        self.assertEqual(by[6]["pick"], 1)
        self.assertEqual(by[1]["n"], "과부하 기관단총")                # 1단계 특성은 앞칸부터
        self.assertTrue(all(p.get("tier", 0) <= p["max"] for p in rec["picks"]))
        # 특성 6개 중 연계 점수가 음수인 둘(다른 무기 전용, 다른 속성 전용)은 칸이 남아도 넣지 않는다 -> 4개 + 빈칸 3개, 중복 없음
        self.assertEqual(len({p.get("h") for p in rec["picks"] if p.get("h")}), 4)
        self.assertEqual(sum(1 for p in rec["picks"] if p.get("none")), 3)
        self.assertNotIn("대보호막 핸드 캐논", [p.get("n") for p in rec["picks"]])
        self.assertNotIn("태양 3단계", [p.get("n") for p in rec["picks"]])
        self.assertTrue(all(p["score"] >= 0 for p in rec["picks"] if p.get("h")))
        self.assertEqual(rec["pool"], 6)                              # 후보 수는 그대로 센다
        self.assertEqual(a["cur"]["n"], "핸드 캐논 유물")
        self.assertEqual([p and p["n"] for p in a["cur"]["perks"]], ["다른 유물 특성", None, None, None, None, None, None])
        self.assertEqual(a["cur"]["rank"], 2)
        self.assertEqual(a["diff"], ["유물 바꾸기: 핸드 캐논 유물 → 전기 유물"])
        self.assertIsNone(advice.artifact({}, dict(M, artifacts=[]), FEATS))

    def test_fill_slots_respects_tiers(self):
        P = lambda h, t, s: {"h": h, "tier": t, "score": s}
        slots = [1, 1, 2, 2, 2, 3, 3]
        # 3단계가 3개여도 2칸만, 2단계 특성은 앞 2칸에 못 들어간다
        out = advice.fill_slots([P(1, 3, 9), P(2, 3, 8), P(3, 3, 7), P(4, 2, 6), P(5, 2, 5), P(6, 2, 4), P(7, 2, 3),
                                 P(8, 1, 1), P(9, 1, 0), P(1, 3, 9)], slots)
        self.assertEqual([x and x["h"] for x in out], [8, 9, 4, 5, 6, 1, 2])
        # 1단계 특성이 점수가 높으면 넓은 칸이 아니라 1단계 칸부터 채운다 (뒤칸을 높은 단계에 남겨 둔다)
        out = advice.fill_slots([P(1, 1, 9), P(2, 1, 8), P(3, 1, 7), P(4, 3, 1)], slots)
        self.assertEqual([x and x["h"] for x in out], [1, 2, 3, None, None, 4, None])

    def test_same_artifact_diff(self):
        rec = {"h": 1, "n": "A", "picks": [{"h": 10, "n": "가"}, {"h": 11, "n": "나"}, {"none": 1}]}
        cur = {"h": 1, "n": "A", "perks": [{"h": 10, "n": "가"}, {"h": 12, "n": "다"}, None]}
        self.assertEqual(advice.artifact_diff(rec, cur), ["넣기: 나", "빼기: 다"])
        self.assertEqual(advice.artifact_diff(rec, dict(cur, perks=[{"h": 10, "n": "가"}, {"h": 11, "n": "나"}, None])),
                         ["빈칸 1개"])


def armor(i, b, ab, s=None, tt=5):
    return ({"id": i, "h": 0, "b": b, "ab": ab, "loc": "vault", "pw": 400}, {"tt": tt, "set": s, "n": i})


# 출처 세트(src 1: 공략 작성자가 입은 세트)와 자동 세트(src 0: 앱이 효과 설명의 낱말로 고른 것)
WANT = [{"h": 7, "n": "원하는 세트", "value": {2: 4, 4: 3}, "src": 1,
         "perks": [{"need": 2, "n": "둘", "score": 4}, {"need": 4, "n": "넷", "score": 3}]}]
AUTO = [dict(WANT[0], src=0)]


class SetPriority(unittest.TestCase):
    def by_slot(self, set_slots, set_stat=10, other_stat=20):
        out = {}
        for i, b in enumerate(ARMOR_BUCKETS):
            out[b] = [armor(f"o{i}", b, [other_stat, 0, 0, 0, 0, 0])]
            if i in set_slots:
                out[b].append(armor(f"s{i}", b, [set_stat, 0, 0, 0, 0, 0], s=7))
        return out

    def test_set_beats_stats(self):
        by = self.by_slot({0, 1, 2, 3})
        exo = armor("exo", ARMOR_BUCKETS[4], [5, 0, 0, 0, 0, 0], tt=6)
        p = judge.set_pick(by, {ARMOR_BUCKETS[4]: exo}, [1, 0, 0, 0, 0, 0], WANT)
        self.assertEqual(sorted(r[0]["id"] for r in p.values()), ["exo", "s0", "s1", "s2", "s3"])   # 4세트 (스탯 손해 감수)
        stat_only = judge.set_pick(by, {ARMOR_BUCKETS[4]: exo}, [1, 0, 0, 0, 0, 0], [])
        rep = judge.set_report(p, stat_only, [1, 0, 0, 0, 0, 0], WANT, {"buckets": M["buckets"]}, by)
        self.assertEqual(rep["got"][0]["count"], 4)
        self.assertEqual(rep["loss"], 40)
        self.assertEqual(rep["text"], "세트 4개 달성 (원하는 세트) (스탯 -40)")

    def test_two_piece_then_best_stats(self):
        by = self.by_slot({0, 3})
        p = judge.set_pick(by, {}, [1, 0, 0, 0, 0, 0], WANT)
        ids = sorted(r[0]["id"] for r in p.values())
        self.assertEqual(ids, ["o1", "o2", "o4", "s0", "s3"])               # 2세트 + 나머지는 능력치 1위

    def test_fallback_when_set_unavailable(self):
        by = self.by_slot({2})
        p = judge.set_pick(by, {}, [1, 0, 0, 0, 0, 0], WANT)
        self.assertTrue(all(r[0]["id"].startswith("o") for r in p.values()))   # 1개로는 효과가 없으니 능력치만
        rep = judge.set_report(p, p, [1, 0, 0, 0, 0, 0], WANT, {"buckets": M["buckets"]}, by)
        self.assertTrue(rep["text"].startswith("세트 미달성: 원하는 세트 보유 부위 1개"))
        self.assertIn("부족", rep["text"])

    def test_set_value(self):
        self.assertEqual([advice.set_value({7: c}, WANT) for c in (1, 2, 3, 4)], [0, 4, 4, 7])

    def test_auto_set_never_costs_stats(self):
        # 자동 세트는 능력치를 포기하면서까지 맞추지 않는다 (출처 세트만 능력치보다 먼저)
        by = self.by_slot({0, 1, 2, 3})
        p = judge.set_pick(by, {}, [1, 0, 0, 0, 0, 0], AUTO)
        self.assertTrue(all(r[0]["id"].startswith("o") for r in p.values()))
        self.assertEqual({k: v[0]["id"] for k, v in p.items()},
                         {k: v[0]["id"] for k, v in judge.set_pick(by, {}, [1, 0, 0, 0, 0, 0], []).items()})
        rep = judge.set_report(p, p, [1, 0, 0, 0, 0, 0], AUTO, {"buckets": M["buckets"]}, by)
        self.assertEqual((rep["got"], rep["loss"]), ([], 0))
        self.assertNotIn("text", rep)                                 # 자동 세트는 못 채웠다고 권하지 않는다

    def test_auto_set_breaks_stat_ties(self):
        by = self.by_slot({0, 1, 2, 3}, set_stat=20, other_stat=20)   # 능력치가 완전히 같을 때만 자동 세트 쪽으로
        p = judge.set_pick(by, {}, [1, 0, 0, 0, 0, 0], AUTO)
        self.assertEqual(sorted(r[0]["id"] for r in p.values()), ["o4", "s0", "s1", "s2", "s3"])
        rep = judge.set_report(p, p, [1, 0, 0, 0, 0, 0], AUTO, {"buckets": M["buckets"]}, by)
        self.assertEqual((rep["got"][0]["count"], rep["got"][0]["src"], rep["loss"]), (4, 0, 0))

    def test_source_set_before_auto_set(self):
        # 출처 세트 2개(능력치 손해)와 자동 세트가 함께 있으면 출처 세트만 능력치를 이긴다
        by = self.by_slot({0, 3})
        for i in (1, 2):
            by[ARMOR_BUCKETS[i]].append(armor(f"a{i}", ARMOR_BUCKETS[i], [10, 0, 0, 0, 0, 0], s=9))
        auto = {"h": 9, "n": "앱이 고른 세트", "value": {2: 9}, "src": 0, "perks": [{"need": 2, "n": "둘", "score": 9}]}
        p = judge.set_pick(by, {}, [1, 0, 0, 0, 0, 0], WANT + [auto])
        self.assertEqual(sorted(r[0]["id"] for r in p.values()), ["o1", "o2", "o4", "s0", "s3"])


class Equivalents(unittest.TestCase):
    def test_rank_and_filters(self):
        eq = advice.equivalents(ITEMS["100"], M, ["물리 진동", "백열"], {"옛 기관단총"})
        names = [e["n"] for e in eq]
        self.assertNotIn("특수 탄약 기관단총", names)                # 탄약이 다르면 제외
        self.assertNotIn("핸드 캐논", names)                         # 종류가 다르면 제외
        self.assertNotIn("총격 화상(숙련자)", names)                 # 원래 무기의 숙련자 판본은 동등 무기가 아니다
        self.assertEqual(sum(1 for n in names if n.startswith("새 기관단총")), 1)   # 숙련자 판본은 하나로
        self.assertEqual(names[:2], ["옛 기관단총", "새 기관단총"])    # 같은 점수면 보유 먼저, 그다음 최근 시즌
        top = eq[1]
        # 두 핵심 특성이 같은 열(3열)에만 있어 함께 끼울 수 없다 -> 하나만 일치로 센다 (열별 판정)
        self.assertEqual(top["match"], "속성·프레임 동일 · 3열 물리 진동 ○ / 3열 백열 ✕")
        self.assertEqual([c["ok"] for c in top["cols"]], [True, False])
        self.assertEqual(top["src"], "새 활동")
        self.assertTrue(all(e["slot"] for e in eq))
        self.assertEqual(top["season"], "새 시즌")
        self.assertTrue(eq[0]["owned"])
        self.assertNotIn("다른 속성 기관단총", names)                 # 속성·프레임·핵심 특성이 하나도 같지 않으면 제외

    def test_exotic_has_no_equivalents(self):
        self.assertEqual(advice.equivalents(ITEMS["102"], M), [])

    def test_owned_equivalent_becomes_substitute(self):
        m = dict(M, damage={}, buckets={str(B_ENERGY): "에너지 무기", str(B_KINETIC): "물리 무기"})
        b = {"id": "t", "element": "arc", "good": [], "traits": [{"n": "물리 진동"}, {"n": "백열"}],
             "weapons": [{"n": "총격 화상", "h": 100, "hs": [100], "srcs": []}], "exoticWeapons": []}
        rows = {"x": {"id": "x", "h": 201, "loc": "vault", "b": B_ENERGY, "eq": 0, "s": 0, "pw": 400, "dm": DM_ARC,
                      "v": {"g": "ok", "r": ["쓸만함"]}, "sk": []},
                "y": {"id": "y", "h": 205, "loc": "vault", "b": B_ENERGY, "eq": 0, "s": 0, "pw": 400, "dm": DM_ARC,
                      "v": {"g": "god", "r": ["갓롤"]}, "sk": []}}
        snap = {"items": rows, "chars": {"c": {"cls": 2, "light": 400}}, "order": ["c"], "ver": 0}
        s = next(x for x in builds.weapon_slots(b, snap, m, "c") if x["b"] == B_ENERGY)
        self.assertEqual((s["pick"], s["src"]), ("x", "sub"))
        self.assertTrue(s["subs"][0]["equiv"])
        self.assertIn("비슷한 무기", s["subs"][0]["why"][0])
        self.assertNotIn("동등 무기", s["subs"][0]["why"][0])              # 낱말 통일: '비슷한 무기' 
        self.assertIn("ix", s["adv"])                                 # 고른 무기의 개조 부품·기원 특성 추천


def dim_url(lo):
    return "https://app.destinyitemmanager.com/loadouts?loadout=" + urllib.parse.quote(json.dumps(lo))


class DimCheck(unittest.TestCase):
    M2 = {"items": {"1": {"n": "경이 투구", "it": 2, "tt": 6}, "2": {"n": "총격 화상", "it": 3, "tt": 5},
                    "3": {"n": "폭풍", "it": 16}, "10": {"n": "상 하나", "it": 19}, "11": {"n": "조각 하나", "it": 19},
                    "20": {"n": "개조 A", "it": 19}, "21": {"n": "개조 B", "it": 19}}}
    BUILD = {"cls": 2, "exotics": [{"n": "경이 투구"}, {"n": "다른 경이"}], "parts": [{"n": "상 하나"}, {"n": "조각 둘"}],
             "mods": [{"list": ["개조 A"]}], "exoticWeapons": [], "weapons": [{"n": "총격 화상"}]}

    def test_parse_url_and_compare(self):
        lo = {"name": "작성자 로드아웃", "classType": 2,
              "equipped": [{"hash": 1, "id": "0"}, {"hash": 2}, {"hash": 3, "socketOverrides": {"0": 10, "5": 11}}],
              "parameters": {"mods": [20, 21]}}
        r = dimcheck.compare(self.BUILD, dimcheck.parse(dim_url(lo)), self.M2)
        rows = {x["k"]: x for x in r["rows"]}
        self.assertTrue(rows["경이 방어구"]["ok"])
        self.assertEqual(rows["하위 직업 구성"]["miss"], ["조각 둘"])
        self.assertTrue(rows["개조 부품"]["ok"] and rows["무기"]["ok"])
        self.assertEqual((r["hit"], r["of"]), (3, 4))
        self.assertIn("개조 B", r["extra"]["mods"])
        self.assertTrue(r["cls_ok"])
        self.assertEqual(dimcheck.parse(json.dumps(lo))["name"], "작성자 로드아웃")   # JSON 을 그대로 붙여도 된다

    def test_rejects(self):
        for bad in ("", "https://dim.gg/abcdefg/My-Build", "https://example.com/x?loadout={}",
                    "https://app.destinyitemmanager.com/loadouts?loadout=nope", "x" * 20000):
            with self.assertRaises(dimcheck.DimError):
                dimcheck.parse(bad)


class Builder(unittest.TestCase):
    def test_mod_socket_and_set(self):
        d = {"sockets": {"socketEntries": [{"socketTypeHash": 1, "reusablePlugSetHash": 11},
                                           {"socketTypeHash": 2, "reusablePlugSetHash": 22}],
                         "socketCategories": [{"socketCategoryHash": C_WEAPON_MODS, "socketIndexes": [0, 1]}]}}
        wl = {1: ["v400.plugs.weapons.masterworks"], 2: ["v400.weapon.mod_guns", "v400.weapon.mod_empty"]}
        self.assertEqual(gamedata.mod_socket_set(d, wl), 22)
        self.assertIsNone(gamedata.mod_socket_set(d, {1: wl[1]}))      # 경이처럼 개조 부품 소켓이 없으면 None
        items = {"1": {"n": "조준 조정기", "pc": "v400.weapon.mod_guns"}, "2": {"n": "빈 소켓", "pc": "v400.weapon.mod_empty"},
                 "3": {"n": "옛 개조", "pc": "v400.weapon.mod_guns"}}
        pset = {"reusablePlugItems": [{"plugItemHash": 2}, {"plugItemHash": 1}, {"plugItemHash": 3, "currentlyCanRoll": False}]}
        self.assertEqual(gamedata.slim_mod_set(pset, items), [1])

    def test_artifacts(self):
        wl = {1: ["artifact_perks"], 2: ["artifact_perks"], 3: ["artifact_perks"], 4: ["artifact_perks", "artifact_reset"]}
        sock = lambda st, ps: {"socketTypeHash": st, "reusablePlugSetHash": ps, "singleInitialItemHash": 99}
        d = {"inventory": {"bucketTypeHash": gamedata.B_ARTIFACT},
             "displayProperties": {"name": "여왕의 풀 향로", "icon": "/q.jpg", "description": "최고 조합:\n원소: [태양]"},
             "sockets": {"socketEntries": [sock(1, 10), sock(1, 10), sock(2, 20), sock(2, 20), sock(2, 20),
                                           sock(3, 30), sock(3, 30), sock(4, 40)]}}
        raw = gamedata.artifact_sockets(d, wl)
        self.assertEqual(len(raw["socks"]), 7)                         # 초기화 소켓은 뺀다
        self.assertIsNone(gamedata.artifact_sockets(dict(d, inventory={"bucketTypeHash": 1}), wl))
        items = {str(h): {"n": f"특성{h}", "pc": "artifact_perks"} for h in (1, 2, 3, 4, 5, 6)}
        items["99"] = {"n": "빈 유물 개조 부품", "pc": "artifact_perks"}
        items["7"] = {"n": "다른 분류", "pc": "x"}
        pset = {"reusablePlugItems": [{"plugItemHash": 99}, {"plugItemHash": 1}, {"plugItemHash": 2},
                                      {"plugItemHash": 8, "currentlyCanRoll": False}]}
        self.assertEqual(gamedata.plug_list(pset), [99, 1, 2])
        sets = {"10": [99, 1, 2], "20": [99, 3, 4, 1, 2], "30": [99, 5, 6, 7, 3, 4, 1, 2]}
        a = gamedata.slim_artifacts({"5": raw}, sets, items)[0]
        self.assertEqual((a["h"], a["n"], a["i"]), (5, "여왕의 풀 향로", "/q.jpg"))
        self.assertEqual(a["slots"], [1, 1, 2, 2, 2, 3, 3])
        self.assertEqual(a["perks"], {"1": [1, 2], "2": [3, 4], "3": [5, 6]})   # 빈 칸·다른 분류 plug 는 뺀다


if __name__ == "__main__":
    unittest.main()
