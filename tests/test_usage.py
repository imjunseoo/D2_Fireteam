"""네트워크 없이 도는 단위 시험: 무기 사용 기록 집계(모드 분류, 보고서 더하기, 판본 합치기, 표본 기준, 빌드 조합, 개인 정보 미저장).

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import json, os, re, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)
sys.path.insert(0, os.path.join(WEB, "tools"))

import collect_usage                              # noqa: E402
from d2 import bungie, usage                       # noqa: E402
from d2.model import ARMOR_BUCKETS, B_ENERGY, B_KINETIC, B_SUBCLASS   # noqa: E402


def mode(t, cat, parents=(), friendly=""):
    return {"modeType": t, "activityModeCategory": cat, "parentHashes": list(parents), "friendlyName": friendly}


# 실제 정의와 같은 모양 (해시는 예시)
DEFS = {"107": mode(7, 1), "106": mode(6, 1, [107]), "105": mode(5, 2), "110": mode(10, 2, [105]), "132": mode(32, 2, [105], "private-matches"),
        "152": mode(52, 2, [105], "private-matches-control"), "194": mode(94, 2, [105], "sparrow-racing"),
        "164": mode(64, 3), "163": mode(63, 3, [164]), "140": mode(40, 0), "100": mode(0, 0)}
TABLE = usage.mode_table(DEFS)


def weapon(h, k):
    return {"referenceId": h, "values": {"uniqueWeaponKills": {"basic": {"value": float(k)}}, "uniqueWeaponPrecisionKills": {"basic": {"value": 1.0}}}}


def report(modes, *entries, m=None):
    return {"period": "2026-12-15T00:00:00Z", "activityDetails": {"instanceId": "777000111", "mode": m or modes[-1], "modes": modes},
            "entries": [{"characterId": "2305000000000000001", "player": {"destinyUserInfo": {"displayName": "비밀이름", "membershipId": "4611000000000000001"}},
                         "extended": {"weapons": [weapon(*w) for w in ws]} if ws is not None else None} for ws in entries]}


ITEMS = {"1": {"n": "섬광", "t": "파동 소총", "b": B_KINETIC, "dm": 3, "it": 3, "tt": 5}, "2": {"n": "섬광(숙련자)", "t": "파동 소총", "b": B_KINETIC, "dm": 3, "it": 3, "tt": 5},
         "3": {"n": "섬광", "t": "파동 소총", "b": B_KINETIC, "dm": 4, "it": 3, "tt": 5}, "4": {"n": "경이총", "t": "핸드 캐논", "b": B_ENERGY, "dm": 2, "it": 3, "tt": 6},
         "10": {"n": "프리즘 헌터", "it": 16, "c": 1, "dm": 1}, "20": {"n": "경이투구", "it": 2, "tt": 6, "c": 1, "b": ARMOR_BUCKETS[0]},
         "30": {"n": "광란", "it": 19, "pc": "frames"}, "31": {"n": "광란", "it": 19, "pc": "frames"}, "32": {"n": "총열", "it": 19, "pc": "barrels"}}
M = {"version": "t", "items": ITEMS}
bucket = lambda h: (ITEMS.get(str(h)) or {}).get("b")


class Modes(unittest.TestCase):
    def test_table_from_definitions(self):
        self.assertEqual([TABLE[x] for x in (7, 6, 5, 10, 64, 63)], ["pve", "pve", "crucible", "crucible", "gambit", "gambit"])
        self.assertTrue(all(TABLE[x] is None for x in (0, 40, 32, 52, 94)))

    def test_group_uses_all_modes(self):
        g = lambda modes, m=None: usage.group_of({"modes": modes, "mode": m or (modes or [0])[-1]}, TABLE)
        self.assertEqual([g([7, 6]), g([5, 10]), g([64, 63])], ["pve", "crucible", "gambit"])
        self.assertIsNone(g([5, 32, 10], 10))      # 개인 경기
        self.assertIsNone(g([5, 94]))              # 참새 경주
        self.assertIsNone(g([40]))                 # 소셜
        self.assertIsNone(g([]))                   # 모드 없음
        self.assertIsNone(g([5, 999]))             # 모르는 모드는 짐작하지 않는다
        self.assertIsNone(g([7, 5]))               # 섞임


class BuildModeGroups(unittest.TestCase):
    def test_every_build_mode_maps_to_a_usage_group(self):
        # 강철 깃발처럼 통계 표본이 따로 없는 모드도 빌드 화면이 죽지 않아야 한다
        from d2 import builds
        for m in builds.MODES:
            self.assertIn(usage._group({"mode": m}), usage.GROUP_NAME, m)
        self.assertEqual(usage._group({}), "pve")


class Counts(unittest.TestCase):
    def test_add_report(self):
        c = usage.empty_counts()
        usage.add_report(c, report([5, 10], [(1, 3), (4, 2)], [(1, 1)], [], None, [(99, 5)]), TABLE, bucket)
        self.assertIsNone(usage.add_report(c, report([40], [(1, 3)]), TABLE, bucket))
        x = c["crucible"]
        self.assertEqual((x["matches"], x["entries"], x["kills"]), (1, 3, 11))
        self.assertEqual(x["w"], {"1": [2, 4], "4": [1, 2], "99": [1, 5]})
        self.assertEqual(x["slotKills"], {str(B_KINETIC): 4, str(B_ENERGY): 2})
        self.assertEqual(x["slotEntries"], {str(B_KINETIC): 2, str(B_ENERGY): 1})

    def test_no_personal_data_in_aggregate(self):
        c = usage.empty_counts()
        usage.add_report(c, report([5, 10], [(1, 3)]), TABLE, bucket)
        text = json.dumps(c, ensure_ascii=False)
        for bad in ("비밀이름", "4611000000000000001", "2305000000000000001", "777000111"):
            self.assertNotIn(bad, text)

    def test_shipped_files_have_no_ids(self):
        for path in (usage.PATH, usage.BUILD_PATH):
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                self.assertIsNone(re.search(r"\d{15,}", text), path)        # 계정·캐릭터 ID 는 19자리
                self.assertIsNone(re.search(r"membership|displayName|characterId|api_key", text), path)

    def test_resume_order_is_stable(self):
        import random
        a = collect_usage._prefix(random.Random(5), 1000, 50)
        self.assertEqual(a, collect_usage._prefix(random.Random(5), 1000, 200)[:50])
        self.assertEqual(len(set(a)), 50)

    def test_fetch_backs_off_on_throttle(self):
        calls = []

        def opened(req, timeout):
            calls.append(1)
            if len(calls) == 1:
                raise bungie.BungieError("Throttled", "", 429)
            return json.dumps({"ErrorCode": 1, "Response": {"ok": 1}}).encode()

        with mock.patch.object(bungie, "_open", opened), mock.patch.object(bungie, "paused", side_effect=[0, 2, 2, 0]), \
                mock.patch.object(collect_usage.time, "sleep") as sleep:
            self.assertEqual(collect_usage.fetch(1, collect_usage.Pace(1000), "k"), {"ok": 1})
        self.assertIn(2.1, [round(c.args[0], 1) for c in sleep.call_args_list])


class Read(unittest.TestCase):
    def use(self, matches, entries, w):
        c = usage.empty_counts()
        c["crucible"].update(matches=matches, entries=entries, kills=1000, slotKills={str(B_KINETIC): 1000}, w=w)
        d = {"from": "2026-12-13", "to": "2026-12-15", "collected": "2026-12-15", "modes": c}
        p = mock.patch.object(usage, "raw", return_value=d)
        p.start()
        self.addCleanup(p.stop)
        usage._index.update(key=None, data=None)
        self.addCleanup(usage._index.update, key=None, data=None)

    def test_variants_merge_but_other_element_stays_apart(self):
        self.use(200, 1000, {"1": [60, 300], "2": [40, 100], "3": [20, 50]})
        for h in ("1", "2"):
            self.assertEqual(usage.of(ITEMS[h], M, "crucible"), {"n": 100, "low": False, "p": 10.0, "k": 40.0})
        self.assertEqual(usage.of(ITEMS["3"], M, "crucible")["p"], 2.0)
        top = usage.top(M, "crucible")["top"][str(B_KINETIC)]
        self.assertEqual([(t["name"], t["h"], t["n"]) for t in top], [("섬광", 1, 100), ("섬광", 3, 20)])

    def test_low_sample(self):
        self.use(99, 1000, {"1": [60, 300]})                                  # 경기 수 부족
        self.assertTrue(usage.meta("crucible")["low"])
        self.assertEqual(usage.top(M, "crucible")["top"], {})
        self.assertIsNone(usage.of(ITEMS["1"], M, "crucible")["p"])

    def test_rare_weapon_has_no_share(self):
        self.use(200, 1000, {"1": [9, 300]})
        self.assertEqual(usage.of(ITEMS["1"], M, "crucible"), {"n": 9, "low": True, "p": None, "k": None})

    def test_no_file(self):
        with mock.patch.object(usage, "raw", return_value=None), mock.patch.object(usage, "build_raw", return_value=None):
            self.assertIsNone(usage.of(ITEMS["1"], M, "pve"))
            self.assertIsNone(usage.top(M, "pve"))
            self.assertIsNone(usage.weapon(ITEMS["1"], M))
            self.assertIsNone(usage.for_build({"mode": "pve", "cls": 1, "element": "prismatic"}, M))


def character(weapons=((1, 30), (4, 32)), exo=20):
    eq = [{"itemHash": 10, "bucketHash": B_SUBCLASS, "itemInstanceId": "s"}]
    eq += [{"itemHash": exo, "bucketHash": ARMOR_BUCKETS[0], "itemInstanceId": "a"}] if exo else []
    eq += [{"itemHash": h, "bucketHash": ITEMS[str(h)]["b"], "itemInstanceId": f"w{h}"} for h, _ in weapons]
    return {"equipment": {"data": {"items": eq}},
            "itemComponents": {"sockets": {"data": {f"w{h}": {"sockets": [{"plugHash": p}, {"plugHash": 32}, {}]} for h, p in weapons}}}}


class Builds(unittest.TestCase):
    def test_read_loadout(self):
        self.assertEqual(usage.read_loadout(character(), M), {"cls": 1, "el": "prismatic", "exo": 20, "w": {1: [30], 4: []}})
        self.assertEqual(usage.read_loadout({"equipment": {}}, M), "private")
        self.assertEqual(usage.read_loadout({"equipment": {"data": {"items": [{"itemHash": 1, "bucketHash": B_KINETIC}]}}}, M), "odd")

    def fill(self, n, recorded=(1,)):
        c = usage.empty_builds()
        for i in range(n):
            usage.add_loadout(c["crucible"], usage.read_loadout(character(((1, 30 + i % 2), (4, 32))), M), recorded, M)
        return c

    def test_only_characters_still_using_a_recorded_weapon(self):
        c = self.fill(3, recorded=(777,))["crucible"]
        self.assertEqual((c["changed"], c["counted"], c["combos"]), (3, 0, {}))

    def test_small_combos_are_not_published(self):
        self.assertEqual(usage.publishable(self.fill(4))["crucible"]["combos"], {})
        self.assertEqual(set(usage.publishable(self.fill(5))["crucible"]["combos"]), {"1|prismatic|*", "1|prismatic|20"})

    def test_for_build(self):
        b = {"mode": "crucible", "cls": 1, "element": "prismatic", "exotics": [{"n": "경이투구"}]}
        data = lambda n: {"from": "a", "to": "b", "modes": usage.publishable(self.fill(n))}
        with mock.patch.object(usage, "build_raw", return_value=data(40)):
            u = usage.for_build(b, M)
            w = u["combo"]["slots"][str(B_KINETIC)][0]
            self.assertEqual((u["combo"]["n"], w["name"], w["p"]), (40, "섬광", 100))
            self.assertEqual([(p["n"], p["p"]) for p in w["perks"]], [("광란", 100)])       # 강화판은 같은 이름으로 합친다
            other = usage.for_build(dict(b, exotics=[{"n": "다른 투구"}]), M)
            self.assertTrue(other["combo"]["low"])
            self.assertFalse(other["subclass"]["low"])
            self.assertTrue(usage.for_build(dict(b, mode="pve"), M)["subclass"]["low"])
        with mock.patch.object(usage, "build_raw", return_value=data(29)):
            self.assertEqual(usage.for_build(b, M)["combo"], {"n": 29, "low": True, "slots": {}})

    def test_view_marks_owned_and_guide(self):
        top = {"low": False, "top": {str(B_KINETIC): [{"h": 1, "name": "섬광"}], str(B_ENERGY): [{"h": 4, "name": "경이총"}]}}
        snap = [{"id": "a", "h": 2, "pw": 100}, {"id": "b", "h": 1, "pw": 200}, {"id": "c", "h": 3, "pw": 300}]
        with mock.patch.object(usage, "top", return_value=top), mock.patch.object(usage, "for_build", return_value=None):
            out, listed = usage.for_view({"mode": "pve"}, [ITEMS["4"]], snap, M)
        a, b = out["mode"]["top"][str(B_KINETIC)][0], out["mode"]["top"][str(B_ENERGY)][0]
        self.assertEqual((a["owned"], a["guide"]), (["b", "a"], False))      # 숙련자 판본도 보유로, 속성이 다른 재출시는 아님
        self.assertEqual((b["owned"], b["guide"]), ([], True))
        self.assertEqual(listed, {usage.group_key(ITEMS["1"]), usage.group_key(ITEMS["4"])})


if __name__ == "__main__":
    unittest.main()
