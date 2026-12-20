"""빌드 장착의 소켓 적용 (개조 부품·하위 직업 구성) 단위 시험. 번지 API 는 부르지 않는다 (가짜 응답).

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import os, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from d2 import actions, builds, bungie, hub as hub_mod, judge, manifest, model, sockets   # noqa: E402

CID, OTHER = "c-warlock", "c-hunter"
B_HELMET, B_SUBCLASS, B_KINETIC = model.B_HELMET, model.B_SUBCLASS, model.B_KINETIC
GEN, HEAD = "enhancements.v2_general", "enhancements.v2_head"
EMPTY_GEN, EMPTY_HEAD, EMPTY_ASPECT, EMPTY_FRAG = 100, 101, 500, 600
ARMOR_LAYOUT = [[0, [GEN, "enhancements.rivens_curse"], EMPTY_GEN], [1, [HEAD], EMPTY_HEAD], [2, [HEAD], EMPTY_HEAD],
                [3, [HEAD], EMPTY_HEAD]]
SUB_LAYOUT = [[0, ["warlock.solar.class_abilities"], 0], [1, ["warlock.solar.movement"], 0], [2, ["warlock.solar.supers"], 0],
              [3, ["warlock.solar.melee"], 0], [4, ["shared.solar.grenades"], 0],
              [5, ["warlock.solar.aspects"], EMPTY_ASPECT], [6, ["warlock.solar.aspects"], EMPTY_ASPECT]] + \
             [[i, ["shared.solar.fragments"], EMPTY_FRAG] for i in (7, 8, 9, 10, 11)]


def plug(n, pc, **kw):
    return dict({"n": n, "it": 19, "tt": 2, "pc": pc}, **kw)


M = {"version": "t", "classes": {"1": "헌터", "2": "워록"}, "sockLayouts": [ARMOR_LAYOUT, SUB_LAYOUT],
     "items": {
         "1": {"n": "시험 투구", "it": 2, "tt": 5, "c": 2, "b": B_HELMET, "sl": 0},
         "2": {"n": "새벽칼날", "it": 16, "tt": 0, "b": B_SUBCLASS, "sl": 1, "dm": 3},
         "3": {"n": "시험 소총", "it": 3, "tt": 5, "b": B_KINETIC},
         "100": plug("개조 부품 소켓 비어 있음", GEN), "101": plug("개조 부품 소켓 비어 있음", HEAD),
         # 투구 개조 부품: 기본판(비용 3)과 시즌 유물 할인판(비용 1)이 같은 이름·분류로 둘 있다
         "110": plug("태양 흡수", HEAD, ec=3), "111": plug("태양 흡수", HEAD, ec=1),
         "112": plug("다이너모", HEAD, ec=3), "113": plug("잿더미", HEAD, ec=3), "114": plug("육탄전", HEAD, ec=3),
         "115": plug("다이너모", "enhancements.v2_arms", ec=3),          # 다른 부위용: 투구 소켓 후보가 아니다
         "120": plug("수류탄 개조 부품", GEN, ec=3), "121": plug("직업 개조 부품", GEN, ec=3),
         "200": plug("치유의 균열", "warlock.solar.class_abilities"), "201": plug("강화의 균열", "warlock.solar.class_abilities"),
         "210": plug("광휘의 샘", "warlock.solar.supers"), "211": plug("여명", "warlock.solar.supers"),
         "220": plug("소각 스냅", "warlock.solar.melee"), "230": plug("치유 수류탄", "shared.solar.grenades"),
         "231": plug("치유 수류탄", "shared.void.grenades"),             # 다른 속성 것: 후보가 아니다
         "500": plug("빈 상 소켓", "warlock.solar.aspects"), "600": plug("빈 조각 소켓", "shared.solar.fragments"),
         "510": plug("태양의 손길", "warlock.solar.aspects", cap=2), "511": plug("이카루스 대시", "warlock.solar.aspects", cap=3),
         "512": plug("지옥불", "warlock.solar.aspects", cap=1),
         "610": plug("횃불의 불씨", "shared.solar.fragments"), "611": plug("그슬림의 불씨", "shared.solar.fragments"),
         "612": plug("숯의 불씨", "shared.solar.fragments"), "613": plug("창공의 불씨", "shared.solar.fragments"),
         "614": plug("자비의 불씨", "shared.solar.fragments"),
     }}


def helmet(ms, en=10, loc=CID, eq=1, i="helm"):
    return {"id": i, "h": 1, "loc": loc, "b": B_HELMET, "eq": eq, "s": 0, "en": en,
            "ms": [[k, h, 1] for k, h in enumerate(ms)]}


def subclass(plugs, enabled=None, loc=CID):
    """plugs: 소켓 번호 -> plug 해시 (없는 번호는 빈 소켓). enabled: 켜진 조각 소켓 번호들"""
    enabled = (7, 8) if enabled is None else enabled
    ms = []
    for i, _, init in SUB_LAYOUT:
        ms.append([i, plugs.get(i, init), 1 if i < 7 or i in enabled else 0])
    return {"id": "sub", "h": 2, "loc": loc, "b": B_SUBCLASS, "eq": 1, "s": 0, "ms": ms}


def part(kind, n, h=None, **kw):
    return dict({"kind": kind, "n": n, "h": h}, **kw)


def ops_of(p):
    return [(o["i"], o["hs"][0], bool(o.get("clear"))) for o in p["ops"]]


class Resolve(unittest.TestCase):
    def test_plug_is_found_by_name_and_socket_category(self):
        self.assertEqual(sockets.candidates(M, "다이너모", [HEAD]), [112])          # 건틀릿용 115 는 아니다
        self.assertEqual(sockets.candidates(M, "다이너모", [GEN, "enhancements.rivens_curse"]), [])
        self.assertEqual(sockets.candidates(M, "치유 수류탄", ["shared.solar.grenades"]), [230])
        self.assertEqual(sockets.candidates(M, "없는 이름", [HEAD]), [])

    def test_standard_version_before_artifact_discount(self):
        self.assertEqual(sockets.candidates(M, "태양 흡수", [HEAD]), [110, 111])
        self.assertEqual(sockets.candidates(M, "태양 흡수", [HEAD], prefer=111), [111, 110])


class ArmorPlan(unittest.TestCase):
    def test_slot_mods_go_to_slot_sockets_and_general_to_general(self):
        p = sockets.armor_plan(M, helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]), ["다이너모", "수류탄 개조 부품", "잿더미"])
        self.assertEqual(sorted(ops_of(p)), [(0, 120, False), (1, 112, False), (2, 113, False)])
        self.assertEqual(p["notes"], [])
        self.assertEqual(p["ops"][0]["label"], "개조 부품")

    def test_already_socketed_is_skipped_even_as_the_discount_version(self):
        p = sockets.armor_plan(M, helmet([EMPTY_GEN, 113, 111, EMPTY_HEAD]), ["태양 흡수", "잿더미", "다이너모"])
        self.assertEqual(ops_of(p), [(3, 112, False)])
        self.assertEqual(sorted(p["kept"]), ["잿더미", "태양 흡수"])

    def test_same_mod_twice_needs_two_sockets(self):
        p = sockets.armor_plan(M, helmet([EMPTY_GEN, 112, EMPTY_HEAD, EMPTY_HEAD]), ["다이너모", "다이너모"])
        self.assertEqual(ops_of(p), [(2, 112, False)])

    def test_empty_sockets_are_used_before_replacing_other_mods(self):
        p = sockets.armor_plan(M, helmet([EMPTY_GEN, 114, EMPTY_HEAD, EMPTY_HEAD]), ["다이너모"])
        self.assertEqual(ops_of(p), [(2, 112, False)])

    def test_unknown_and_overflow_are_reported_not_inserted(self):
        p = sockets.armor_plan(M, helmet([EMPTY_GEN] + [EMPTY_HEAD] * 3), ["없는 부품", "다이너모", "잿더미", "육탄전", "태양 흡수"])
        self.assertEqual(len(p["ops"]), 3)
        self.assertTrue(any("없는 부품" in n and "찾지 못함" in n for n in p["notes"]))
        self.assertTrue(any("태양 흡수" in n and "빈 소켓 없음" in n for n in p["notes"]))

    def test_energy_removes_unplanned_mods_first_then_drops_from_the_end(self):
        # 에너지 7: 계획에 없는 직업 개조 부품(3)을 빼면 다이너모 3 + 잿더미 3 = 6 으로 들어간다
        p = sockets.armor_plan(M, helmet([121, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD], en=7), ["다이너모", "잿더미"])
        self.assertEqual(ops_of(p)[0], (0, EMPTY_GEN, True))
        self.assertEqual(sorted(ops_of(p)[1:]), [(1, 112, False), (2, 113, False)])
        # 에너지 5: 뺄 것이 없으면 목록 뒤쪽부터 생략
        p = sockets.armor_plan(M, helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD], en=5), ["다이너모", "잿더미"])
        self.assertEqual(ops_of(p), [(1, 112, False)])
        self.assertTrue(any("잿더미" in n and "에너지 부족" in n for n in p["notes"]))

    def test_cheaper_replacements_run_first_so_energy_is_never_exceeded(self):
        # 지금: 육탄전 3 + 태양 흡수(할인판) 1, 에너지 6. 목표: 다이너모 3, 잿더미 3 -> 비용이 덜 늘어나는 교체부터
        it = helmet([EMPTY_GEN, 114, 111, EMPTY_HEAD], en=6)
        p = sockets.armor_plan(M, it, ["다이너모", "잿더미"])
        cost = lambda h: M["items"][str(h)].get("ec", 0)
        used = sum(cost(h) for _, h, _ in it["ms"])
        cur = {i: h for i, h, _ in it["ms"]}
        for o in p["ops"]:
            used += cost(o["hs"][0]) - cost(cur[o["i"]])
            cur[o["i"]] = o["hs"][0]
            self.assertLessEqual(used, 6)

    def test_item_without_socket_data_is_skipped(self):
        p = sockets.armor_plan(M, {"id": "x", "h": 1, "loc": CID, "b": B_HELMET, "eq": 1}, ["다이너모"])
        self.assertEqual(p["ops"], [])
        self.assertTrue(p["notes"])


PARTS = [part("super", "광휘의 샘", 210), part("class_ability", "치유의 균열", 200), part("melee", "소각 스냅", 220),
         part("grenade", "치유 수류탄", 231),          # 카탈로그가 고른 해시가 다른 속성 것이어도 소켓 분류로 다시 찾는다
         part("aspect", "태양의 손길", 510), part("aspect", "이카루스 대시", 511),
         part("fragment", "횃불의 불씨", 610), part("fragment", "그슬림의 불씨", 611), part("fragment", "숯의 불씨", 612),
         part("fragment", "창공의 불씨", 613), part("fragment", "자비의 불씨", 614)]


class SubclassPlan(unittest.TestCase):
    def test_abilities_and_aspects_go_to_their_own_sockets(self):
        p = sockets.subclass_plan(M, subclass({0: 201, 2: 211, 3: 220, 4: 230}), PARTS)
        got = {(o["label"], o["i"], o["hs"][0]) for o in p["ops"]}
        self.assertLessEqual({("궁극기", 2, 210), ("직업 능력", 0, 200), ("상", 5, 510), ("상", 6, 511)}, got)
        self.assertNotIn("근접 공격", {o["label"] for o in p["ops"]})          # 이미 끼워져 있다
        self.assertNotIn("수류탄", {o["label"] for o in p["ops"]})
        self.assertFalse(any(o["i"] == 1 for o in p["ops"]))                  # 이동 능력 소켓은 건드리지 않는다

    def test_equipped_aspect_stays_where_it_is(self):
        p = sockets.subclass_plan(M, subclass({5: 512, 6: 510}), PARTS)
        self.assertEqual([(o["i"], o["hs"][0]) for o in p["ops"] if o["label"] == "상"], [(5, 511)])

    def test_fragment_slots_follow_the_aspects_being_inserted(self):
        # 태양의 손길(2) + 이카루스 대시(3) = 조각 5칸: 지금은 2칸만 켜져 있어도 5개를 계획한다
        p = sockets.subclass_plan(M, subclass({}), PARTS)
        self.assertEqual([(o["i"], o["hs"][0]) for o in p["ops"] if o["label"] == "조각"],
                         [(7, 610), (8, 611), (9, 612), (10, 613), (11, 614)])
        # 상 하나가 잠겨 있으면(확장팩) 2칸: 나머지 조각은 칸 부족으로 생략
        parts = [dict(x, lock="확장팩 시험 필요") if x["n"] == "이카루스 대시" else x for x in PARTS]
        p = sockets.subclass_plan(M, subclass({}), parts)
        self.assertEqual([o["i"] for o in p["ops"] if o["label"] == "조각"], [7, 8])
        self.assertEqual(sum(1 for n in p["notes"] if "조각 칸 부족" in n), 3)
        self.assertTrue(any("이카루스 대시" in n and "확장팩" in n for n in p["notes"]))

    def test_without_aspect_changes_only_enabled_fragment_sockets_are_used(self):
        it = subclass({5: 510, 6: 511, 7: 611}, enabled=(7, 8, 9))
        p = sockets.subclass_plan(M, it, PARTS)
        frag = [(o["i"], o["hs"][0]) for o in p["ops"] if o["label"] == "조각"]
        self.assertEqual(frag, [(8, 610), (9, 612)])                           # 그슬림의 불씨는 7번에 그대로
        self.assertEqual(sum(1 for n in p["notes"] if "조각 칸 부족" in n), 2)

    def test_plan_steps_text_and_no_calls(self):
        snap = {"items": {"helm": helmet([EMPTY_GEN, 112, EMPTY_HEAD, EMPTY_HEAD]), "sub": subclass({5: 510, 6: 511}),
                          "gun": {"id": "gun", "h": 3, "loc": "vault", "b": B_KINETIC, "eq": 0}},
                "chars": {CID: {"cls": 2}}}
        want = {"mods": {B_HELMET: ["다이너모", "잿더미"]}, "parts": PARTS[4:8], "sub": "sub"}
        with mock.patch.object(bungie, "platform", side_effect=AssertionError("호출하면 안 된다")):
            steps = sockets.plan_steps(snap, M, CID, ["helm", "gun", "sub"], want)
        self.assertEqual([s["text"] for s in steps],
                         ["시험 투구: 개조 부품 잿더미 끼움 · 이미 있음: 다이너모", "새벽칼날: 조각 횃불의 불씨, 그슬림의 불씨 끼움"])
        self.assertTrue(all(s["sock"] == 1 for s in steps))
        done = dict(snap, items=dict(snap["items"], helm=helmet([EMPTY_GEN, 112, 113, EMPTY_HEAD]),
                                     sub=subclass({5: 510, 6: 511, 7: 610, 8: 611})))
        steps = sockets.plan_steps(done, M, CID, ["helm", "gun", "sub"], want)
        self.assertTrue(steps and all(s.get("noop") for s in steps))
        self.assertEqual(sockets.plan_steps(snap, M, CID, ["helm"], None), [])


class FakeAuth:
    def access_token(self, mid):
        return "token-for-" + mid


class FakeHub:
    def __init__(self, items):
        self.auth = FakeAuth()
        p = hub_mod.Player("A", 3, "user", "A")
        p.snap = {"items": items, "chars": {CID: {"cls": 2}, OTHER: {"cls": 1}}, "order": [CID, OTHER]}
        self.players = {"A": p}

    def expect(self, mid, iid, **kw):
        pass


def live(plugs, enabled):
    """번지 응답의 sockets 목록 (소켓 번호 순)"""
    out = []
    for i in range(12):
        init = next((e[2] for e in SUB_LAYOUT if e[0] == i), 0)
        out.append({"plugHash": plugs.get(i, init), "isEnabled": i < 7 or i in enabled, "isVisible": True})
    return out


class Applying(unittest.TestCase):
    """Mover.apply_sockets: 번지에 보내는 요청과 실패 처리 (가짜 응답)."""

    def setUp(self):
        self.posts, self.gets = [], []
        self.fail = {}             # plug 해시 -> 오류 상태
        self.respond = None        # 끼우기 성공 응답을 만드는 함수 (body -> dict)
        self.item_get = None       # GetItem 응답
        self._real, self._sleep = bungie.platform, actions.time.sleep

        def fake(path, token=None, body=None):
            self.assertEqual(token, "token-for-A")
            if body is None:
                self.gets.append(path)
                if self.item_get is None:
                    raise bungie.BungieError("Network", "x")
                return self.item_get
            self.assertEqual(path, "/Destiny2/Actions/Items/InsertSocketPlugFree/")
            self.posts.append(body)
            h = body["plug"]["plugItemHash"]
            if h in self.fail:
                raise bungie.BungieError(self.fail[h], self.fail[h])
            return self.respond(body) if self.respond else {}
        bungie.platform = fake
        actions.time.sleep = lambda s: None

    def tearDown(self):
        bungie.platform, actions.time.sleep = self._real, self._sleep

    def mover(self, *items):
        return actions.Mover(FakeHub({x["id"]: x for x in items}), "A", M)

    def sent(self):
        return [(b["itemId"], b["plug"]["socketIndex"], b["plug"]["plugItemHash"]) for b in self.posts]

    def test_request_body_matches_bungie_insert_socket_plug_free(self):
        mv = self.mover(helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]))
        failed = mv.apply_sockets(CID, ["helm"], {"mods": {B_HELMET: ["다이너모"]}})
        self.assertEqual(failed, [])
        self.assertEqual(self.posts, [{"plug": {"socketIndex": 1, "socketArrayType": 0, "plugItemHash": 112},
                                       "itemId": "helm", "characterId": CID, "membershipType": 3}])
        self.assertEqual(mv.steps, [{"text": "시험 투구: 개조 부품 다이너모 끼움", "ok": True}])

    def test_nothing_is_sent_for_plugs_already_socketed(self):
        mv = self.mover(helmet([EMPTY_GEN, 112, 113, EMPTY_HEAD]), subclass({5: 510, 6: 511, 7: 610}))
        want = {"mods": {B_HELMET: ["잿더미", "다이너모"]}, "parts": [PARTS[4], PARTS[5], PARTS[6]], "sub": "sub"}
        self.assertEqual(mv.apply_sockets(CID, ["helm", "sub"], want), [])
        self.assertEqual(self.posts, [])
        self.assertEqual(self.gets, [])

    def test_one_refused_plug_does_not_stop_the_others(self):
        self.fail = {112: "DestinySocketActionNotAllowed"}
        mv = self.mover(helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]))
        failed = mv.apply_sockets(CID, ["helm"], {"mods": {B_HELMET: ["다이너모", "잿더미"]}})
        self.assertEqual(self.sent(), [("helm", 1, 112), ("helm", 2, 113)])
        self.assertEqual([s["ok"] for s in mv.steps], [False, True])
        self.assertEqual(len(failed), 1)
        self.assertIn("시험 투구: 개조 부품 다이너모 끼움 실패", failed[0])
        self.assertIn(actions.SOCKET_ERR["DestinySocketActionNotAllowed"], failed[0])

    def test_unknown_refusal_still_gets_a_korean_reason(self):
        self.fail = {113: "DestinySomethingNew"}
        mv = self.mover(helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]))
        failed = mv.apply_sockets(CID, ["helm"], {"mods": {B_HELMET: ["잿더미"]}})
        self.assertIn("해금되지 않았거나", failed[0])
        self.assertIn("DestinySomethingNew", failed[0])

    def test_other_version_of_the_same_mod_is_tried_when_the_first_is_refused(self):
        self.fail = {110: "DestinySocketActionNotAllowed"}
        mv = self.mover(helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]))
        self.assertEqual(mv.apply_sockets(CID, ["helm"], {"mods": {B_HELMET: ["태양 흡수"]}}), [])
        self.assertEqual(self.sent(), [("helm", 1, 110), ("helm", 1, 111)])
        self.assertEqual([s["ok"] for s in mv.steps], [True])

    def test_already_has_plug_answer_counts_as_done(self):
        self.fail = {112: "DestinySocketAlreadyHasPlug"}
        mv = self.mover(helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]))
        self.assertEqual(mv.apply_sockets(CID, ["helm"], {"mods": {B_HELMET: ["다이너모"]}}), [])
        self.assertTrue(mv.steps[0]["ok"])

    def test_throttle_or_activity_restriction_stops_everything(self):
        for status in ("Throttled", "DestinyCannotPerformActionAtThisLocation"):
            self.posts.clear()
            self.fail = {112: status}
            mv = self.mover(helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]), subclass({}))
            want = {"mods": {B_HELMET: ["다이너모", "잿더미"]}, "parts": PARTS, "sub": "sub"}
            failed = mv.apply_sockets(CID, ["helm", "sub"], want)
            self.assertEqual(len(self.posts), 1, status)
            self.assertTrue(mv.stopped)
            self.assertIn(actions.ERR[status], failed[0])

    def test_only_items_held_by_that_character_and_named_by_the_build(self):
        mv = self.mover(helmet([EMPTY_GEN] + [EMPTY_HEAD] * 3, loc="vault", eq=0), subclass({}),
                        {"id": "gun", "h": 3, "loc": CID, "b": B_KINETIC, "eq": 1, "s": 0})
        want = {"mods": {B_HELMET: ["다이너모"]}, "parts": PARTS, "sub": "another-subclass"}
        failed = mv.apply_sockets(CID, ["helm", "sub", "gun", "not-mine"], want)
        self.assertEqual(self.posts, [])
        self.assertEqual(failed, ["시험 투구: 캐릭터에 없어 소켓을 바꾸지 않았습니다."])

    def test_fragments_follow_the_real_state_after_aspects(self):
        # 번지 응답: 상을 끼우면 조각 소켓 3칸(7, 8, 9)이 켜진다 (정의의 5칸이 아니라 실제 상태를 따른다)
        state = {}

        def respond(body):
            state[body["plug"]["socketIndex"]] = body["plug"]["plugItemHash"]
            return {"item": {"sockets": {"data": {"sockets": live(state, (7, 8, 9) if 5 in state and 6 in state else (7,))}}}}
        self.respond = respond
        mv = self.mover(subclass({}, enabled=(7,)))
        failed = mv.apply_sockets(CID, ["sub"], {"mods": {}, "parts": PARTS, "sub": "sub"})
        sent = self.sent()
        aspects = [s for s in sent if s[1] in (5, 6)]
        frags = [s for s in sent if s[1] >= 7]
        self.assertEqual(sorted(aspects), [("sub", 5, 510), ("sub", 6, 511)])
        self.assertLess(max(sent.index(a) for a in aspects), min(sent.index(f) for f in frags))   # 상 먼저, 조각 나중
        self.assertEqual(frags, [("sub", 7, 610), ("sub", 8, 611), ("sub", 9, 612)])
        self.assertEqual(sum(1 for f in failed if "조각 칸 부족" in f), 2)
        self.assertEqual(self.gets, [])                                        # 응답에 상태가 있으면 다시 읽지 않는다
        self.assertIn(("sub", 4, 230), sent)                                   # 수류탄은 소켓 분류에 맞는 해시로

    def test_state_is_read_again_when_the_response_has_none(self):
        self.item_get = {"sockets": {"data": {"sockets": live({5: 510, 6: 511}, (7, 8))}}}
        mv = self.mover(subclass({}, enabled=(7,)))
        mv.apply_sockets(CID, ["sub"], {"mods": {}, "parts": PARTS[4:], "sub": "sub"})
        self.assertEqual(len(self.gets), 1)
        self.assertIn("/Item/sub/?components=305", self.gets[0])
        self.assertEqual([s for s in self.sent() if s[1] >= 7], [("sub", 7, 610), ("sub", 8, 611)])

    def test_aspect_definition_is_the_last_resort_for_fragment_slots(self):
        mv = self.mover(subclass({}, enabled=(7,)))          # 응답에도 없고 다시 읽기도 실패 -> 상의 정의(2 + 3칸)
        mv.apply_sockets(CID, ["sub"], {"mods": {}, "parts": PARTS[4:], "sub": "sub"})
        self.assertEqual(len([s for s in self.sent() if s[1] >= 7]), 5)

    def test_refused_aspect_leaves_fragments_on_enabled_sockets_only(self):
        self.fail = {510: "DestinySocketPlugNotAllowed", 511: "DestinySocketPlugNotAllowed"}
        mv = self.mover(subclass({}, enabled=(7,)))
        failed = mv.apply_sockets(CID, ["sub"], {"mods": {}, "parts": PARTS[4:], "sub": "sub"})
        self.assertEqual([s for s in self.sent() if s[1] >= 7], [("sub", 7, 610)])
        self.assertEqual(sum(1 for f in failed if "상 " in f and "실패" in f), 2)

    def test_loadout_then_sockets_skips_sockets_after_a_fatal_equip_error(self):
        self.fail = {}
        mv = self.mover(helmet([EMPTY_GEN] + [EMPTY_HEAD] * 3, loc="vault", eq=0))

        def refuse(path, token=None, body=None):
            raise bungie.BungieError("DestinyCannotPerformActionAtThisLocation", "x")
        bungie.platform = refuse
        self.assertTrue(mv.loadout(CID, ["helm"]))
        self.assertTrue(mv.stopped)                    # server._action 은 stopped 이면 apply_sockets 를 부르지 않는다


class Wants(unittest.TestCase):
    BUILD = {"id": "b1", "cls": 2, "element": "solar", "elementName": "태양", "requires": [],
             "mods": [{"slot": "헬멧", "b": B_HELMET, "list": ["다이너모"]}],
             "parts": [dict(part("super", "광휘의 샘", 210), en="Well", label="궁극기"),
                       dict(part("aspect", "Unknown Aspect"), en="Unknown Aspect", miss=1),
                       dict(part("aspect", "이카루스 대시", 511), req="final_shape")]}

    def wants(self, snap, cid=CID):
        with mock.patch.object(builds, "resolved", lambda M_: {"builds": [self.BUILD]}):
            return builds.socket_wants("b1", snap, dict(M, damage={}), cid)

    def test_targets_come_from_the_catalog_build_and_my_subclass(self):
        snap = {"items": {"sub": subclass({})}, "chars": {CID: {"cls": 2}, OTHER: {"cls": 1}}, "ver": 0}
        w = self.wants(snap)
        self.assertEqual(w["mods"], {B_HELMET: ["다이너모"]})
        self.assertEqual(w["sub"], "sub")
        self.assertEqual([p["n"] for p in w["parts"]], ["광휘의 샘", "이카루스 대시"])      # 이름을 못 찾은 것은 뺀다
        self.assertIn("확장팩", w["parts"][1]["lock"])
        self.assertNotIn("lock", self.wants(dict(snap, ver=1024))["parts"][1])

    def test_other_class_or_locked_build_gets_nothing(self):
        snap = {"items": {"sub": subclass({})}, "chars": {CID: {"cls": 2}, OTHER: {"cls": 1}}, "ver": 0}
        self.assertIsNone(self.wants(snap, OTHER))
        self.assertIsNone(self.wants(dict(snap, items={})))        # 그 속성 하위 직업이 없다 = 잠긴 빌드
        with mock.patch.object(builds, "resolved", lambda M_: {"builds": [self.BUILD]}):
            self.assertIsNone(builds.socket_wants("nope", snap, M, CID))


ART = 900
PICKS = [(0, 11, 1, "가"), (1, 12, 1, "나"), (2, 21, 2, "다"), (3, 31, 3, "라")]
ART_WANT = {"h": ART, "n": "시험 유물", "slots": [1, 1, 2, 3], "picks": PICKS}


class Artifact(unittest.TestCase):
    """추천 유물 장착 계획과 실행 (가짜 응답)."""
    MX = dict(M, items=dict(M["items"], **{"10": plug(sockets.EMPTY_ART, "artifact_perks")}))

    def snap(self, p, worn=ART):
        return {"items": {}, "chars": {CID: {"cls": 2, "art": {"h": worn, "p": p}, "arts": {str(ART): {"id": "art", "p": p + [10]}}}}}

    def plan(self, p, worn=ART, want=ART_WANT):
        r = sockets.artifact_plan(self.snap(p, worn), self.MX, CID, want)
        return r["equip"], ops_of(r)

    def test_empty_artifact_gets_every_perk_in_a_legal_slot(self):
        equip, ops = self.plan([10] * 4, worn=1)
        self.assertTrue(equip)
        self.assertEqual({o[1] for o in ops}, {11, 12, 21, 31})
        tier = {h: t for _, h, t, _ in PICKS}
        self.assertTrue(all(ART_WANT["slots"][i] >= tier[h] for i, h, _ in ops))

    def test_perks_already_in_place_stay(self):
        self.assertEqual(self.plan([12, 11, 21, 31]), (False, []))
        self.assertEqual(self.plan([12, 10, 21, 31]), (False, [(1, 11, False)]))

    def test_blocking_duplicate_is_cleared_before_the_recommended_layout(self):
        self.assertEqual(self.plan([10, 12, 21, 11])[1], [(3, 10, True), (0, 11, False), (3, 31, False)])

    def test_slot_left_empty_by_the_source_is_untouched(self):
        want = dict(ART_WANT, picks=PICKS[:2])
        self.assertEqual(self.plan([11, 12, 77, 78], want=want)[1], [])

    def test_missing_artifact_is_reported(self):
        self.assertIsNotNone(sockets.artifact_plan({"chars": {CID: {}}}, self.MX, CID, ART_WANT)["note"])

    def run_it(self, fail=()):
        posts = []

        def fake(path, token=None, body=None):
            posts.append((path.rstrip("/").split("/")[-1], body["itemId"], (body.get("plug") or {}).get("plugItemHash")))
            if path in fail:
                raise bungie.BungieError("DestinyItemActionForbidden", "x")
            return {}
        hub = FakeHub({})
        hub.players["A"].snap = self.snap([10] * 4, worn=1)
        with mock.patch.object(bungie, "platform", fake), mock.patch.object(actions.time, "sleep", lambda s: None):
            mv = actions.Mover(hub, "A", self.MX)
            return mv.apply_artifact(CID, {"art": ART_WANT}), posts

    def test_equips_then_inserts(self):
        failed, posts = self.run_it()
        self.assertEqual(failed, [])
        self.assertEqual(posts[0], ("EquipItem", "art", None))
        self.assertEqual({p[2] for p in posts[1:]}, {11, 12, 21, 31})

    def test_refused_equip_changes_no_perks(self):
        failed, posts = self.run_it(fail=("/Destiny2/Actions/Items/EquipItem/",))
        self.assertEqual((len(failed), len(posts)), (1, 1))


class LoadoutGuard(unittest.TestCase):
    """게임 내 로드아웃에 저장된 방어구 보호."""
    WANT = {"mods": {B_HELMET: ["다이너모"]}, "guard": True}

    def test_mods_of_saved_armor_are_never_touched(self):
        saved = dict(helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]), lo=[2])
        for it, ok, guard, sent in ((saved, 1, True, 0), (saved, 1, False, 1), (helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]), 1, True, 1),
                                    (helmet([EMPTY_GEN, EMPTY_HEAD, EMPTY_HEAD, EMPTY_HEAD]), 0, True, 0)):
            posts, hub = [], FakeHub({"helm": it})
            hub.players["A"].snap["loOk"] = ok
            want = dict(self.WANT, guard=guard)
            with mock.patch.object(bungie, "platform", lambda *a: posts.append(a) or {}), mock.patch.object(actions.time, "sleep", lambda s: None):
                mv = actions.Mover(hub, "A", M)
                self.assertEqual(mv.apply_sockets(CID, ["helm"], want), [])
            self.assertEqual(len(posts), sent)
            self.assertEqual(sum(1 for s in sockets.plan_steps(mv.snap, M, CID, ["helm"], want) if not s.get("noop")), sent)

    def test_saved_armor_is_picked_only_when_nothing_else_fits(self):
        mx = dict(M, stats={str(h): {"n": "x"} for h in model.ARMOR_STATS}, sets={}, buckets={})
        a, b = dict(helmet([], i="a"), ab=[30] * 6, lo=[1]), dict(helmet([], i="b"), ab=[5] * 6)
        pick = lambda items, guard: judge.armor_plans({"items": items, "chars": {CID: {"cls": 2}}}, mx, CID, [1] * 6, [], guard=guard)[1]["build"]["slots"][0]
        self.assertEqual(pick({"a": a, "b": b}, False)["pick"], "a")
        self.assertEqual(pick({"a": a, "b": b}, True)["pick"], "b")
        only = pick({"a": a}, True)
        self.assertEqual(only["pick"], "a")
        self.assertIn("로드아웃 1번", only["why"][0])


class ManifestFields(unittest.TestCase):
    WL = {11: [GEN, "enhancements.rivens_curse"], 12: [HEAD], 13: ["armor_skins_empty"], 14: [], 21: ["warlock.solar.supers"]}

    def test_armor_layout_keeps_only_mod_sockets_from_the_definition(self):
        d = {"itemType": 2, "sockets": {"socketEntries": [
            {"socketTypeHash": 11, "singleInitialItemHash": 100}, {"socketTypeHash": 12, "singleInitialItemHash": 101},
            {"socketTypeHash": 13, "singleInitialItemHash": 7}, {"socketTypeHash": 14}, {"socketTypeHash": 12}]}}
        self.assertEqual(manifest._sock_layout(d, self.WL),
                         [[0, [GEN, "enhancements.rivens_curse"], 100], [1, [HEAD], 101], [4, [HEAD], 0]])

    def test_subclass_layout_keeps_every_typed_socket(self):
        d = {"itemType": 16, "sockets": {"socketEntries": [{"socketTypeHash": 21, "singleInitialItemHash": 5}, {"socketTypeHash": 14}]}}
        self.assertEqual(manifest._sock_layout(d, self.WL), [[0, ["warlock.solar.supers"], 5]])
        self.assertEqual(manifest._sock_layout({"itemType": 16}, self.WL), [])

    def test_plug_cost_and_aspect_capacity(self):
        base = {"displayProperties": {"name": "x"}, "itemType": 19}
        mod = manifest._slim_item(dict(base, plug={"plugCategoryIdentifier": HEAD, "energyCost": {"energyCost": 3}}), None, {})
        self.assertEqual((mod["pc"], mod["ec"]), (HEAD, 3))
        asp = manifest._slim_item(dict(base, plug={"plugCategoryIdentifier": "hunter.stasis.totems",
                                                   "energyCapacity": {"capacityValue": 2}}), None, {})
        self.assertEqual(asp["cap"], 2)
        other = manifest._slim_item(dict(base, plug={"plugCategoryIdentifier": "v460.plugs.armor.masterworks",
                                                     "energyCapacity": {"capacityValue": 10}}), None, {})
        self.assertNotIn("cap", other)
        self.assertNotIn("ec", other)

    def test_snapshot_keeps_live_plugs_of_layout_sockets_only(self):
        profile = {"profile": {"data": {"userInfo": {"membershipId": "1", "membershipType": 3}}},
                   "characters": {"data": {CID: {"classType": 2}}},
                   "characterEquipment": {"data": {CID: {"items": [{"itemHash": 1, "itemInstanceId": "helm", "bucketHash": B_HELMET}]}}},
                   "itemComponents": {"sockets": {"data": {"helm": {"sockets": [
                       {"plugHash": 120, "isEnabled": True}, {"plugHash": 112, "isEnabled": True}, {"isEnabled": False},
                       {"plugHash": 101, "isEnabled": True}, {"plugHash": 999, "isEnabled": True}]}}}}}
        snap, _ = model.build(profile, M, None)
        self.assertEqual(snap["items"]["helm"]["ms"], [[0, 120, 1], [1, 112, 1], [2, 0, 0], [3, 101, 1]])
        snap, _ = model.build(profile, dict(M, sockLayouts=[]), None)          # 예전 형식 매니페스트: 그냥 없다
        self.assertNotIn("ms", snap["items"]["helm"])

    def test_snapshot_keeps_equipped_artifact(self):
        profile = {"profile": {"data": {"userInfo": {"membershipId": "1", "membershipType": 3}}},
                   "characters": {"data": {CID: {"classType": 2}}},
                   "characterEquipment": {"data": {CID: {"items": [
                       {"itemHash": 3518286241, "itemInstanceId": "art", "bucketHash": model.B_ARTIFACT}]}}},
                   "characterInventories": {"data": {CID: {"items": [
                       {"itemHash": 1014202826, "itemInstanceId": "art2", "bucketHash": model.B_ARTIFACT}]}}},
                   "itemComponents": {"sockets": {"data": {"art": {"sockets": [{"plugHash": 5}, {"plugHash": 6}, {}]}}}}}
        snap, _ = model.build(profile, M, None)
        self.assertEqual(snap["chars"][CID]["art"], {"h": 3518286241, "p": [5, 6, 0]})   # 장착한 유물만, 칸별 특성
        self.assertNotIn("art", snap["items"])
        self.assertNotIn("art2", snap["items"])
        self.assertEqual(snap["chars"][CID]["arts"]["3518286241"], {"id": "art", "p": [5, 6, 0]})
        self.assertEqual(snap["chars"][CID]["arts"]["1014202826"]["id"], "art2")

    def test_snapshot_marks_armor_saved_in_game_loadouts(self):
        profile = {"profile": {"data": {"userInfo": {"membershipId": "1", "membershipType": 3}}},
                   "characters": {"data": {CID: {"classType": 2}}},
                   "characterInventories": {"data": {CID: {"items": [{"itemHash": 1, "itemInstanceId": i, "bucketHash": B_HELMET} for i in ("x", "y")]}}}}
        snap, _ = model.build(profile, M, None)
        self.assertEqual(snap["loOk"], 0)
        los = [{"items": [{"itemInstanceId": "0"}]}, {"items": [{"itemInstanceId": "x"}]}, {"items": [{"itemInstanceId": "x"}]}]
        snap, _ = model.build(dict(profile, characterLoadouts={"data": {CID: {"loadouts": los}}}), M, None)
        self.assertEqual((snap["loOk"], snap["items"]["x"]["lo"]), (1, [2, 3]))
        self.assertNotIn("lo", snap["items"]["y"])


if __name__ == "__main__":
    unittest.main()
