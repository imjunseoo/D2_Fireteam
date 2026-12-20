"""네트워크 없이 도는 단위 시험: 업그레이드 예상 능력치, 원하는 걸작 능력치, 방어구 원형 비교.

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import os, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from d2 import builds, manifest, model, upgrade, wishlist   # noqa: E402
from d2.model import ARMOR_BUCKETS, ARMOR_STATS     # noqa: E402

RANGE, STAB, RELOAD, IMPACT, CHARGE = (upgrade.MW_STATS[k] for k in ("range", "stability", "reload", "damage", "charge_time"))
PC = "v400.plugs.weapons.masterworks.stat."
NAMES = ["생명력", "근접 공격", "수류탄", "궁극기", "직업", "무기"]
ITEMS = {
    "1": {"n": "소총", "t": "자동 소총", "it": 3, "tt": 5, "st": 6, "sg": 7, "bs": [40, 50, 0]},
    "2": {"n": "검", "t": "검", "it": 3, "tt": 5, "st": 18, "sg": 8, "bs": [60], "mi": {str(IMPACT): 50}},
    "3": {"n": "경이총", "t": "자동 소총", "it": 3, "tt": 6, "st": 6, "sg": 7, "bs": [40, 50, 60]},
    "4": {"n": "융합", "t": "융합 소총", "it": 3, "tt": 5, "st": 11, "sg": 9, "bs": [900], "mi": {str(CHARGE): 25}},
    "11": {"n": "4단계: 사거리", "pc": PC + "range", "iv": [[RANGE, 4]]}, "12": {"n": "걸작: 안정성", "pc": PC + "stability", "iv": [[STAB, 10]]},
    "13": {"n": "1단계: 충격", "pc": PC + "damage", "iv": [[IMPACT, 1]]}, "14": {"n": "1단계: 충전 시간", "pc": PC + "charge_time", "iv": [[CHARGE, 1]]},
    "21": {"n": "전문가", "pc": "armor_archetypes", "d": "설명\n\n주 능력치: 직업\n보조 능력치: 무기"},
    "22": {"n": "척탄병", "pc": "armor_archetypes", "d": "설명\n\n주 능력치: 수류탄\n보조 능력치: 궁극기"},
    "31": {"n": "방어구 업그레이드", "pc": "v460.plugs.armor.masterworks.stat.resistance_2", "iv": [[upgrade.ENERGY, 7]]},
    "32": {"n": "방어구 업그레이드", "pc": "v460.plugs.armor.masterworks.stat.resistance_2", "iv": [[upgrade.ENERGY, 10]] + [[s, 2] for s in ARMOR_STATS]},
    "41": {"n": "균형 조정", "pc": "core.gear_systems.armor_tiering.plugs.tuning.mods"},
    "42": {"n": "+직업 / -무기", "pc": "core.gear_systems.armor_tiering.plugs.tuning.mods", "iv": [[ARMOR_STATS[4], 5], [ARMOR_STATS[5], -5]]},
    "43": {"n": "+직업 / -생명력", "pc": "core.gear_systems.armor_tiering.plugs.tuning.mods", "iv": [[ARMOR_STATS[4], 5], [ARMOR_STATS[0], -5]]},
    "50": {"n": "투구", "it": 2, "tt": 5, "c": 1},
}
M = {"items": ITEMS, "stats": {str(h): {"n": n} for h, n in [(RANGE, "사거리"), (STAB, "안정성"), (RELOAD, "재장전 속도"), (IMPACT, "충격"), (CHARGE, "충전 시간")] + list(zip(ARMOR_STATS, NAMES))},
     "statGroups": {"7": [[RANGE, 0, 100], [STAB, 0, 100], [RELOAD, 0, 100]], "8": [[IMPACT, 0, 100]], "9": [[CHARGE, 1, 100]]},
     "mwCurve": {"8": {str(IMPACT): [[0, 40], [100, 80]]}, "9": {str(CHARGE): [[0, 1000], [100, 500]]}}}


def wl(notes=()):
    """notes: [(무기 해시, 메모)]"""
    w = wishlist.Wishlist.__new__(wishlist.Wishlist)
    w.items, w.loaded_at, w.notes, w.raw = ITEMS, 1, [n for _, n in notes], {}
    for i, (h, _) in enumerate(notes):
        w.raw.setdefault(str(h), []).append(("1,2", i))
    return w


def gun(h=1, plug=11, st=None, **kw):
    return dict({"id": "g", "h": h, "sk": [[1, plug, []]], "st": {str(k): v for k, v in (st or {RANGE: 44}).items()}, "s": 0}, **kw)


class Notes(unittest.TestCase):
    def test_masterwork_words(self):
        k = wishlist.masterwork_keys
        self.assertEqual(k("Recommended MW: Handling or Reload Speed, with a Backup Mag mod"), ["handling", "reload"])
        self.assertEqual(k("MW - Range/Handling|tags:pve"), ["range", "handling"])
        self.assertEqual(k("Masterwork: Blast Radius."), ["blast_radius"])
        self.assertEqual(k("MW: any will work"), [])
        self.assertEqual(k("Push out the range with barrel and Masterwork"), [])       # 문장 속 언급은 추천으로 세지 않는다
        self.assertEqual(k(None), [])


class Weapon(unittest.TestCase):
    def up(self, it, w=None):
        return upgrade.weapon(it, ITEMS[str(it["h"])], M, w or wl())

    def test_steps_and_max(self):
        c = self.up(gun())["cur"]
        self.assertEqual((c["n"], c["lv"], c["now"], c["top"]), ("사거리", 4, 44, 50))
        self.assertEqual(c["steps"], [[n, 40 + n] for n in range(5, 11)])
        self.assertEqual(self.up(gun(st={RANGE: 97}))["cur"]["top"], 100)                 # 100 을 넘지 않는다

    def test_finished(self):
        c = self.up(gun(plug=12, st={STAB: 60}))["cur"]
        self.assertEqual((c["lv"], c["steps"], c["top"]), (10, [], 60))

    def test_candidates_are_stats_the_weapon_has(self):
        self.assertEqual(self.up(gun())["cand"], ["안정성", "사거리"])                    # 재장전이 0 인 무기, 충격은 검만
        self.assertEqual(upgrade.candidates(ITEMS["2"], M), ["damage"])

    def test_curved_stats(self):
        c = self.up(gun(2, 13, {IMPACT: 60}))["cur"]                                       # 내부 51 -> 60.4 -> 60
        self.assertEqual((c["now"], c["top"]), (60, 64))
        self.assertEqual(self.up(gun(4, 14, {CHARGE: 870}))["cur"]["top"], 825)
        self.assertIsNone(self.up(gun(4, 14, {CHARGE: 700}))["cur"]["top"])                # 지금 값과 안 맞으면 단정하지 않는다

    def test_ideal_prefers_curators_per_mode(self):
        w = wl([(1, "MW: Stability|tags:pve"), (1, "MW: Range|tags:pvp"), (1, "MW: Reload Speed|tags:pve")])
        pve, pvp = self.up(gun(), w)["ideal"]
        self.assertEqual((pve["src"], [x["n"] for x in pve["list"]], pve["hit"]), ("큐레이터 추천", ["안정성"], False))   # 나올 수 없는 재장전은 뺀다
        self.assertEqual((pvp["list"][0]["n"], pvp["hit"], pvp["rank"]), ("사거리", True, 1))

    def test_trend_is_labelled_as_app_rule(self):
        ITEMS["5"] = dict(ITEMS["1"])
        self.addCleanup(ITEMS.pop, "5")
        many = [(5, f"MW: Range|tags:pve {i}") for i in range(9)]
        self.assertEqual(self.up(gun(), wl(many))["ideal"], [])                            # 10개 미만이면 경향으로 쓰지 않는다
        x = self.up(gun(), wl(many + [(5, "MW: Stability / Range|tags:pve")]))["ideal"][0]
        self.assertEqual((x["src"], x["n"], x["list"][0]["n"], [r["want"] for r in x["list"]]), ("앱 규칙", 10, "사거리", [True, False]))

    def test_no_upgrade_path(self):
        self.assertIn("경이", self.up(gun(3))["none"])
        self.assertIn("확인하지 못", self.up(gun(s=8))["change"])
        self.assertIn("state", self.up(gun(plug=99)))


def armor(ab, arch=21, plug=None, **kw):
    it = {"id": "a", "h": 50, "b": ARMOR_BUCKETS[0], "ab": ab, "sk": [[1, plug, []]] if plug else []}
    return dict(it, **({"arch": arch} if arch else {}), **kw)


class Armor(unittest.TestCase):
    def up(self, it, w=(0, 0, 0, 0, 3, 2)):
        profs = [{"id": "user", "name": "내 설정", "w": list(w), "ex": ()}, {"id": "b", "name": "빌드", "w": [0, 0, 3, 2, 0, 0], "ex": set()}]
        with mock.patch.object(builds, "char_for", return_value="c"), mock.patch.object(builds, "profiles", return_value=profs):
            return upgrade.armor(it, {"chars": {"c": {"cls": 1}}}, ITEMS["50"], M, "c", list(w))

    def test_new_armor_raises_three_lowest(self):
        u = self.up(armor([4, 4, 4, 14, 30, 23]))             # 보유한 4단계 실물과 같은 모양
        self.assertEqual((u["lv"], u["top"], u["sum"]), (4, [5, 5, 5, 14, 30, 23], [79, 82]))
        self.assertEqual(u["low"], ["생명력", "근접 공격", "수류탄"])
        self.assertEqual(self.up(armor([0, 0, 0, 14, 30, 23]))["sum"], [67, 82])
        self.assertTrue(self.up(armor([5, 5, 5, 14, 30, 23]))["done"])

    def test_old_armor_gets_two_each_at_masterwork(self):
        u = self.up(armor([13, 12, 10, 11, 2, 19], None, 31))
        self.assertEqual((u["sys"], u["lv"], u["top"]), ("old", 7, [15, 14, 12, 13, 4, 21]))
        self.assertTrue(self.up(armor([13, 12, 10, 11, 2, 19], None, 32))["done"])
        self.assertIn("none", self.up(armor([1, 1, 1, 1, 1, 1], None)))

    def test_wanted_archetype(self):
        u = self.up(armor([5, 5, 5, 20, 30, 25]))
        self.assertEqual((u["fits"][0]["arch"], u["fits"][0]["hit"], u["fits"][0]["pct"]), ("전문가", True, 100))
        self.assertEqual((u["fits"][1]["arch"], u["fits"][1]["hit"]), ("척탄병", False))

    def test_tuning(self):
        plug = lambda *hs: [{"plugItemHash": h} for h in hs]
        self.assertEqual(model.tuned_stat(plug(41, 42, 43), ITEMS), 4)
        self.assertIsNone(model.tuned_stat(plug(41), ITEMS))
        self.assertTrue(model.is_balanced(ITEMS["41"]))
        self.assertFalse(model.is_balanced(ITEMS["42"]))


class Save(unittest.TestCase):
    def test_locked_target_does_not_crash(self):
        path = os.path.join(tempfile.mkdtemp(), "x.json")
        real = os.replace
        with mock.patch.object(manifest.time, "sleep"):
            with mock.patch.object(manifest.os, "replace", side_effect=[PermissionError, None]) as rep:
                self.assertTrue(manifest._save(path, {"a": 1}))
            self.assertIn(str(os.getpid()), rep.call_args[0][0])              # 프로세스마다 다른 임시 파일
            with mock.patch.object(manifest.os, "replace", side_effect=PermissionError):
                self.assertFalse(manifest._save(path, {"a": 1}))
        self.assertIs(os.replace, real)
        self.assertFalse(os.path.exists(f"{path}.{os.getpid()}.tmp"))


if __name__ == "__main__":
    unittest.main()
