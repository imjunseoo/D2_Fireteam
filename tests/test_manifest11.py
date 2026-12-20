"""슬림 매니페스트 형식 11: 상·조각 설명(d·dv), 경이 방어구 고유 효과(xp), 무기의 상인 분류 근거(vc), 예전 형식 파일 정리."""
import json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from d2 import bungie, manifest  # noqa: E402

ICON, WM_NEW, WM_OLD = "/icons/gun.png", "/wm/new.png", "/wm/old.png"


def perk(name, desc):
    return {"displayProperties": {"name": name, "description": desc}}


class StatLines(unittest.TestCase):
    def test_stat_lines_leave_the_description(self):
        self.assertEqual(manifest._split_stat_lines("효과입니다.\n\n+10 근접 공격 ▲\n-20 직업 ▼"),
                         ("효과입니다.", ["+10 근접 공격 ▲", "-20 직업 ▼"]))

    def test_numbers_inside_a_sentence_stay(self):
        text = "피해가 +10% 증가합니다.\n10초 동안 지속됩니다."
        self.assertEqual(manifest._split_stat_lines(text), (text, []))
        self.assertEqual(manifest._split_stat_lines(""), ("", []))
        self.assertEqual(manifest._split_stat_lines(None), ("", []))


class SubclassPlugText(unittest.TestCase):
    def test_hidden_perk_text_is_a_notice_not_the_effect(self):
        # 시공 상: 효과 특성(이름이 plug 와 다를 수도 있다) + 숨김 안내문 + 빈 특성
        d, dv = manifest._sub_desc("", [(perk("다른 이름", "추적기를 생성합니다."), 0),
                                        (perk("퀘스트로 잠금 해제", "통제의 상\n엑소 스트레인저로부터 구입하세요."), 1),
                                        (perk("", ""), 0), (None, 0)])
        self.assertEqual((d, dv), ("추적기를 생성합니다.", []))

    def test_stat_lines_are_kept_even_when_hidden(self):
        d, dv = manifest._sub_desc("", [(perk("존속의 메아리", "효과."), 0), (perk("-10 직업 ▼", "-10 직업 ▼"), 1),
                                        (perk("-10 무기 ▼", "-10 무기 ▼"), 1), (perk("-10 직업 ▼", "-10 직업 ▼"), 1)])
        self.assertEqual((d, dv), ("효과.", ["-10 직업 ▼", "-10 무기 ▼"]))

    def test_two_visible_effects_are_joined_and_own_text_wins(self):
        d, _ = manifest._sub_desc("", [(perk("무모한 채찍", "방벽 효과."), 0), (perk("무모한 채찍", "추진기 효과."), 0)])
        self.assertEqual(d, "방벽 효과.\n\n추진기 효과.")
        d, dv = manifest._sub_desc("아이템 설명.\n+10 생명력 ▲", [(perk("x", "특성 설명."), 0)])
        self.assertEqual((d, dv), ("아이템 설명.", ["+10 생명력 ▲"]))

    def test_slim_item_marks_aspect_and_fragment_perks(self):
        base = {"displayProperties": {"name": "속삭임"}, "itemType": 19,
                "perks": [{"perkHash": 1, "perkVisibility": 0}, {"perkHash": 2, "perkVisibility": 2}, {"perkVisibility": 0}]}
        for pc in ("hunter.solar.aspects", "titan.stasis.totems", "shared.void.fragments", "shared.stasis.trinkets"):
            o = manifest._slim_item(dict(base, plug={"plugCategoryIdentifier": pc}), None, {})
            self.assertEqual(o["_pk"], [[1, 0], [2, 1]], pc)
        o = manifest._slim_item(dict(base, plug={"plugCategoryIdentifier": "hunter.solar.supers"}), None, {})
        self.assertNotIn("_pk", o)

    def test_armor_mod_keeps_its_perk_hashes(self):
        # 충전 계열 방어구 개조 부품: 아이템 설명은 공통 문구라 실제 효과(샌드박스 특성)를 따로 가져와야 한다
        d = {"displayProperties": {"name": "수류탄 촉진", "description": "힘의 보주를 수집하면, 일시적으로 방어구 충전을 1개 획득합니다."},
             "itemType": 19, "plug": {"plugCategoryIdentifier": "enhancements.v2_arms"}, "perks": [{"perkHash": 7}]}
        o = manifest._slim_item(d, None, {})
        self.assertEqual(o["_pkm"], [7])

    def test_fill_writes_d_and_dv_and_drops_the_temporary_key(self):
        items = {"1": {"n": "감금의 속삭임", "pc": "shared.stasis.trinkets", "_pk": [[10, 0], [11, 0], [12, 1]]},
                 "2": {"n": "빈 조각 소켓", "pc": "shared.fragments", "d": "조각은 능력을 변경합니다."},
                 "3": {"n": "설명 없는 상", "pc": "hunter.arc.aspects", "_pk": [[99, 0]]},
                 "4": {"n": "유물 특성", "pc": "artifact_perks", "_pk": [10]}}
        perks = {"10": perk("감금의 속삭임", "감속 효과가 더 오래 지속됩니다."), "11": perk("+10 근접 공격 ▲", "+10 근접 공격 ▲"),
                 "12": perk("퀘스트로 잠금 해제", "이 시공 조각을 구입하세요.")}
        manifest._fill_sub_descs(items, perks)
        self.assertEqual(items["1"], {"n": "감금의 속삭임", "pc": "shared.stasis.trinkets",
                                      "d": "감속 효과가 더 오래 지속됩니다.", "dv": ["+10 근접 공격 ▲"]})
        self.assertEqual(items["2"]["d"], "조각은 능력을 변경합니다.")
        self.assertNotIn("dv", items["2"])
        self.assertEqual(items["3"], {"n": "설명 없는 상", "pc": "hunter.arc.aspects"})   # 원본에 없으면 지어내지 않는다
        self.assertEqual(items["4"]["_pk"], [10])                                      # 다른 분류는 건드리지 않는다


class ExoticArmorPerk(unittest.TestCase):
    WL = {1: ["intrinsics"], 2: ["enhancements.v2_general"], 3: ["armor_skins_empty", "intrinsics_skin"]}
    ARMOR = {"displayProperties": {"name": "천공의 쏙독새"}, "itemType": 2, "inventory": {"tierType": 6},
             "sockets": {"socketEntries": [{"socketTypeHash": 2, "singleInitialItemHash": 50},
                                           {"socketTypeHash": 1, "singleInitialItemHash": 60},
                                           {"socketTypeHash": 1, "singleInitialItemHash": 61},
                                           {"socketTypeHash": 1}, {"socketTypeHash": 3, "singleInitialItemHash": 70}]}}

    def test_candidates_are_the_initial_plugs_of_intrinsic_sockets(self):
        self.assertEqual(manifest._slim_item(self.ARMOR, None, {}, self.WL)["_xi"], [60, 61])
        legendary = dict(self.ARMOR, inventory={"tierType": 5})
        self.assertNotIn("_xi", manifest._slim_item(legendary, None, {}, self.WL))
        self.assertNotIn("_xi", manifest._slim_item(self.ARMOR, None, {}))             # 소켓 종류 표가 없어도 죽지 않는다
        weapon = dict(self.ARMOR, itemType=3)
        self.assertNotIn("_xi", manifest._slim_item(weapon, None, {}, self.WL))

    def test_exactly_one_named_intrinsic_plug_becomes_xp(self):
        plugs = {"60": {"n": "매의 눈 해킹", "pc": "intrinsics", "d": "정밀 결정타..."}, "61": {"n": "", "pc": "intrinsics"},
                 "62": {"n": "무리의 정신", "pc": "intrinsics"}, "70": {"n": "기본 장식", "pc": "armor_skins_empty"}}
        items = dict(plugs, a={"n": "천공의 쏙독새", "it": 2, "tt": 6, "_xi": [60, 61, 61, 70]},
                     b={"n": "유아론", "it": 2, "tt": 6, "_xi": [60, 62]},              # 정신 두 개: 어느 것인지 정할 수 없다
                     c={"n": "영겁 저장고", "it": 2, "tt": 6, "_xi": [61]},             # 이름 없는 능력치 plug 뿐
                     e={"n": "없는 plug", "it": 2, "tt": 6, "_xi": [12345]})
        self.assertEqual(manifest._set_exotic_perks(items), 1)
        self.assertEqual(items["a"]["xp"], 60)
        for k in "bce":
            self.assertNotIn("xp", items[k])
        self.assertFalse([k for k, o in items.items() if "_xi" in o])
        self.assertEqual(items[str(items["a"]["xp"])]["d"], "정밀 결정타...")           # 이름·설명은 plug 아이템에서 읽는다


class VendorCategories(unittest.TestCase):
    def test_proxy_needs_name_and_icon_and_picks_the_version_by_watermark(self):
        by_ni = {("총", ICON): ["1", "2"], ("활", ICON): ["3"]}
        by_niw = {("총", ICON, WM_NEW): ["1"], ("총", ICON, WM_OLD): ["2"], ("활", ICON, WM_NEW): ["3"]}
        t = lambda *p: manifest._proxy_targets(p, by_niw, by_ni)
        self.assertEqual(t("총", ICON, WM_NEW), ["1"])
        self.assertEqual(t("총", ICON, "/wm/else.png"), [])        # 워터마크가 어느 판본과도 다르면 잇지 않는다
        self.assertEqual(t("총", ICON, None), [])                  # 판본이 여럿인데 워터마크가 없으면 잇지 않는다
        self.assertEqual(t("활", ICON, None), ["3"])
        self.assertEqual(t("총", "/icons/other.png", WM_NEW), [])  # 이름만 같은 것은 잇지 않는다
        self.assertEqual(t("", ICON, WM_NEW), [])

    def test_category_name(self):
        cats = [{"displayProperties": {"name": "선봉대 무기고 무기({var:2029395611}/{var:238978396})"}},
                {"displayProperties": {"name": "상인 전용 장비(최고급 작전)"}}, {}]
        self.assertEqual(manifest._cat_name(cats, 0), "선봉대 무기고 무기")
        self.assertEqual(manifest._cat_name(cats, 1), "상인 전용 장비(최고급 작전)")
        self.assertEqual([manifest._cat_name(cats, i) for i in (2, 3, -1, None)], ["", "", "", ""])

    def test_requirements_pass_writes_vc(self):
        gun = lambda n, w: {"n": n, "i": ICON, "it": 3, "tt": 5, "w": w}
        out = {"items": {"1": gun("총", WM_NEW), "2": gun("총", WM_OLD), "3": gun("활", WM_NEW), "4": gun("검", WM_NEW),
                         "9": {"n": "투구", "i": "/icons/helm.png", "it": 2, "tt": 5}}}
        proxies = {"101": ("총", ICON, WM_NEW), "102": ("검", "/icons/other.png", WM_NEW)}
        cat = lambda n: {"displayProperties": {"name": n}}
        entry = lambda h, c: {"itemHash": h, "displayCategoryIndex": c}
        vendors = [
            ("v1", {"enabled": True, "visible": True, "displayProperties": {"name": "최고급 작전 조율"},
                    "displayCategories": [cat("무기")], "itemList": [entry(101, 0), entry(102, 0), entry(777, 0)]}),
            ("v2", {"enabled": True, "visible": True, "displayProperties": {"name": "밴시-44"},
                    "displayCategories": [cat("무기"), cat("보상({var:1})")],
                    "itemList": [entry(3, 0), entry(3, 0), entry(1, 1), entry(9, 0), entry(2, -1)]}),
            ("v3", {"enabled": True, "visible": True, "displayProperties": {"name": "최고급 작전 조율"},
                    "displayCategories": [cat("무기")], "itemList": [entry(1, 0)]}),
            ("v4", {"enabled": False, "visible": False, "displayProperties": {"name": "전설 엔그램"},
                    "displayCategories": [cat("무기")], "itemList": [entry(4, 0)]}),
            ("v5", {"enabled": True, "visible": True, "displayProperties": {"name": " "}, "itemList": [entry(4, 0)]}),
        ]
        with mock.patch.object(manifest, "_stream_table", lambda url, name, log: iter(vendors)):
            manifest._add_requirements(out, {}, {"DestinyVendorDefinition": "/ko"}, None, lambda *a: None, proxies)
        items = out["items"]
        # 같은 (상인, 분류)에 직접·대리가 둘 다 있으면 직접(px 0)으로 적는다
        self.assertEqual(items["1"]["vc"], [{"v": "최고급 작전 조율", "c": "무기", "px": 0}, {"v": "밴시-44", "c": "보상", "px": 0}])
        self.assertEqual(items["2"]["vc"], [{"v": "밴시-44", "c": "", "px": 0}])      # 대리는 워터마크가 다른 판본에 붙지 않는다
        self.assertEqual(items["3"]["vc"], [{"v": "밴시-44", "c": "무기", "px": 0}])
        self.assertNotIn("vc", items["4"])                                           # 꺼진 상인·이름 없는 상인·아이콘이 다른 대리
        self.assertNotIn("vc", items["9"])                                           # 방어구에는 붙이지 않는다
        self.assertEqual([out["vendors"][i] for i in items["9"]["vn"]], ["밴시-44"])  # 예전 필드는 그대로

    def test_requirements_pass_without_proxies_keeps_direct_entries(self):
        out = {"items": {"1": {"n": "총", "i": ICON, "it": 3, "tt": 5, "w": WM_NEW}}}
        vendors = [("v", {"enabled": True, "visible": True, "displayProperties": {"name": "밴시-44"},
                          "itemList": [{"itemHash": 1}, {"itemHash": 101}]})]
        with mock.patch.object(manifest, "_stream_table", lambda url, name, log: iter(vendors)):
            manifest._add_requirements(out, {}, {"DestinyVendorDefinition": "/ko"}, None, lambda *a: None)
        self.assertEqual(out["items"]["1"]["vc"], [{"v": "밴시-44", "c": "", "px": 0}])


class Format11Files(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        fmt = manifest.FORMAT
        self.slim, self.ver = os.path.join(self.dir, f"web-ko-{fmt}.json"), os.path.join(self.dir, f"version-{fmt}.json")
        self.patches = [mock.patch.object(manifest, "DIR", self.dir), mock.patch.object(manifest, "SLIM", self.slim),
                        mock.patch.object(manifest, "VER", self.ver), mock.patch.object(manifest, "_cache", None)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def touch(self, *names):
        for n in names:
            with open(os.path.join(self.dir, n), "w", encoding="utf-8") as f:
                f.write("{}")

    def test_format_is_12_and_in_the_file_name(self):
        self.assertEqual(manifest.FORMAT, 12)
        self.assertTrue(manifest.SLIM.endswith("web-ko-12.json"))

    def test_cleanup_removes_only_older_formats(self):
        fmt = manifest.FORMAT
        keep = [f"web-ko-{fmt}.json", f"version-{fmt}.json", f"web-ko-{fmt + 1}.json", f"version-{fmt + 1}.json",
                "watermark-to-season.json", "web-ko-10.json.123.tmp", "notes.json"]
        self.touch("web-ko.json", "version.json", "web-ko-4.json", "version-4.json", f"web-ko-{fmt - 1}.json", f"version-{fmt - 1}.json", *keep)
        logs = []
        manifest._cleanup_old(logs.append)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(keep))
        self.assertIn("6개", logs[0])
        manifest._cleanup_old(logs.append)                      # 지울 것이 없으면 조용하다
        self.assertEqual(len(logs), 1)

    def test_load_reads_a_stored_format_11_file_when_the_version_check_fails(self):
        slim = {"items": {"1": {"n": "명사수", "pc": "hunter.solar.aspects", "d": "효과", "dv": ["+10 직업 ▲"]},
                          "2": {"n": "투구", "it": 2, "tt": 6, "xp": 1},
                          "3": {"n": "총", "it": 3, "vc": [{"v": "밴시-44", "c": "무기", "px": 0}]}}}
        with open(self.slim, "w", encoding="utf-8") as f:
            json.dump(slim, f, ensure_ascii=False)
        with open(self.ver, "w", encoding="utf-8") as f:
            json.dump({"version": "v-test", "format": manifest.FORMAT}, f)
        self.touch("web-ko-10.json", "version-10.json")
        with mock.patch.object(bungie, "platform", side_effect=bungie.BungieError("Network", "x")), \
                mock.patch.object(manifest.gamedata, "ensure_w2s"), mock.patch.object(manifest.gamedata, "load_w2s", return_value={}), \
                mock.patch.object(manifest, "_build", side_effect=AssertionError("다시 만들면 안 된다")):
            M = manifest.load(log=lambda *a: None)
        self.assertEqual(M["items"], slim["items"])
        self.assertEqual(M["version"], "v-test")
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(os.path.basename(p) for p in (self.slim, self.ver)))

    def test_load_rebuilds_when_only_an_older_format_is_stored(self):
        self.touch("web-ko-10.json")
        with open(os.path.join(self.dir, "version-10.json"), "w", encoding="utf-8") as f:
            json.dump({"version": "v-test", "format": 10}, f)
        built = {"items": {"1": {"n": "총", "it": 3}}}
        index = {"version": "v-test", "jsonWorldComponentContentPaths": {"ko": {}, "en": {}}}
        with mock.patch.object(bungie, "platform", return_value=index), mock.patch.object(manifest.gamedata, "ensure_w2s"), \
                mock.patch.object(manifest.gamedata, "load_w2s", return_value={}), \
                mock.patch.object(manifest, "_build", return_value=built) as build:
            M = manifest.load(log=lambda *a: None)
        self.assertEqual(build.call_count, 1)
        self.assertEqual(M["items"], built["items"])
        with open(self.ver, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"version": "v-test", "format": manifest.FORMAT})
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(os.path.basename(p) for p in (self.slim, self.ver)))


if __name__ == "__main__":
    unittest.main()
