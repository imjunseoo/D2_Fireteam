"""light.gg 인기 조합 파일 읽기 (d2/lightgg.py)."""
import json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from d2 import lightgg   # noqa: E402

DATA = {"source": "light.gg", "collected": "2026-12-19", "url": "https://www.light.gg/db/items/{h}/",
        "items": {"200": {"copies": "345.5K+", "combos": [["Rewind Rounds", "Bait and Switch", 15.83],
                                                          ["Rewind Rounds", "Frenzy", 7.1],
                                                          ["Unknown Perk", "Bait and Switch", 2.0]]}}}
EN = {"Rewind Rounds": (3, 1), "Bait and Switch": (4, 2), "Frenzy": (4, 3)}
NAMES = {1: "탄약 되감기", 2: "미끼와 스위치", 3: "광폭"}


def plug(ph, col=None):
    return {"h": ph, "n": NAMES[ph], "i": None, "d": None, "col": col}


class LightGG(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(DATA, self.tmp)
        self.tmp.close()
        self.p = mock.patch.object(lightgg, "PATH", self.tmp.name)
        self.p.start()
        lightgg._cache.update(m=None, d={})

    def tearDown(self):
        self.p.stop()
        os.unlink(self.tmp.name)
        lightgg._cache.update(m=None, d={})

    def test_block_maps_names_and_marks_target(self):
        b = lightgg.for_weapon([100, 200], EN, plug, [("탄약 되감기", "광폭")])
        self.assertEqual(b["copies"], "345.5K+")
        self.assertTrue(b["other_ver"])                       # 첫 후보(100)에 자료가 없어 다른 판본 기준
        self.assertEqual(b["url"], "https://www.light.gg/db/items/200/")
        self.assertEqual([p["n"] for p in b["combos"][0]["perks"]], ["탄약 되감기", "미끼와 스위치"])
        self.assertFalse(b["combos"][0]["target"])
        self.assertTrue(b["combos"][1]["target"])
        self.assertFalse(b["combos"][2]["in_pool"])            # 풀에 없는 특성은 영어 이름 그대로, 지어내지 않는다
        self.assertEqual(lightgg.pct_of(b, ["광폭", "탄약 되감기"]), 7.1)
        self.assertIsNone(lightgg.pct_of(b, ["탄약 되감기", "없는 특성"]))

    def test_no_data(self):
        self.assertIsNone(lightgg.for_weapon([999], EN, plug))
        with mock.patch.object(lightgg, "PATH", self.tmp.name + ".missing"):
            lightgg._cache.update(m=None, d={})
            self.assertIsNone(lightgg.for_weapon([200], EN, plug))


    def test_find_groups_names_and_puts_stats_first(self):
        M = {"version": "t", "seasons": {}, "items": {
            "100": {"it": 3, "tt": 5, "n": "민트 레트로그레이드", "e": "Mint Retrograde"},
            "200": {"it": 3, "tt": 5, "n": "민트 레트로그레이드", "e": "Mint Retrograde"},
            "300": {"it": 3, "tt": 5, "n": "민트 아이스", "e": "Mint Ice"},
            "400": {"it": 2, "tt": 5, "n": "민트 망토", "e": "Mint Cloak"}}}
        with mock.patch("d2.gamedata.season", return_value=None):
            lightgg._find.update(key=None, rows=[])
            rows = lightgg.find("민트", M)
        self.assertEqual([r["n"] for r in rows], ["민트 레트로그레이드", "민트 아이스"])   # 방어구 제외, 같은 이름은 하나
        self.assertEqual(rows[0]["h"], 200)                                                # 통계가 있는 판본이 대표
        self.assertTrue(rows[0]["pop"])
        self.assertFalse(rows[1]["pop"])
        self.assertEqual(lightgg.find("mint ice", M)[0]["h"], 300)                         # 영어 이름도
        self.assertEqual(lightgg.find("", M), [])

if __name__ == "__main__":
    unittest.main()
