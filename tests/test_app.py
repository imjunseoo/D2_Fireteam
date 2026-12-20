"""네트워크 없이 도는 단위 시험: 보이는 범위(호스팅), 초대 링크, 토큰 보관, 옮기기·장착, 요청 제한.

실행:  python -m unittest discover -s destiny/web/tests -v
번지 API 는 부르지 않는다 (가짜 함수로 바꿔 끼움). 데이터 폴더는 임시 폴더를 쓴다.
"""
import os, sys, tempfile, unittest

_TMP = tempfile.mkdtemp(prefix="d2test-")
os.environ["D2_DATA"] = _TMP                       # d2 모듈을 들여오기 전에 정해야 한다
os.environ["INVITE_CODE"] = "test-invite-code-000000"
os.environ["TOKEN_KEY"] = "test-token-key-0000000000000"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from d2 import actions, auth as auth_mod, bungie, hub as hub_mod   # noqa: E402

HUNTER, WARLOCK = "c-hunter", "c-warlock"
B_KINETIC, B_HELMET, B_SUBCLASS = 1498876634, 3448274439, 3284755031


class FakeAuth:
    def __init__(self, users):
        self.users = users

    def public_users(self):
        return [{"mid": m, "mtype": 3, "name": m} for m in self.users]

    def access_token(self, mid):
        return "token-for-" + mid


def player(hub, mid, kind="user", online=True, party=()):
    p = hub_mod.Player(mid, 3, kind, mid)
    p.snap = {"mid": mid, "name": mid, "online": online, "party": [{"mid": m, "name": m} for m in party],
              "items": {}, "chars": {}, "order": [], "public": kind != "user"}
    p.version = 1
    hub.players[mid] = p
    return p


class Scoping(unittest.TestCase):
    def hub(self, scoped=True):
        h = hub_mod.Hub(FakeAuth(["A", "B", "C"]), 20, lambda *a: None, scoped=scoped)
        player(h, "A", party=["B", "G"])
        player(h, "B", party=["A", "G"])
        player(h, "C")
        player(h, "G", kind="guest")
        return h

    def test_fireteam_only(self):
        h = self.hub()
        self.assertEqual(h.visible("A"), {"A", "B", "G"})
        self.assertEqual(h.visible("C"), {"C"})
        self.assertFalse(h.can_see("C", "A"))
        self.assertFalse(h.can_see("A", "C"))
        self.assertTrue(h.can_see("A", "B"))

    def test_roster_never_lists_other_users(self):
        h = self.hub()
        self.assertEqual([r["mid"] for r in h.roster("C")], ["C"])
        self.assertEqual({r["mid"] for r in h.roster("A")}, {"A", "B", "G"})
        self.assertEqual(h.roster("A")[0]["mid"], "A")

    def test_payload_refused_outside_fireteam(self):
        h = self.hub()
        self.assertIsNone(h.player_payload("A", "C"))
        self.assertEqual(h.snap_for("A", "C"), (None, None))
        self.assertIsNotNone(h.player_payload("B", "A"))
        self.assertTrue(h.player_payload("G", "A")["snap"]["public"])       # 로그인하지 않은 분대원: 공개 정보만

    def test_offline_viewer_sees_only_self(self):
        h = self.hub()
        h.players["A"].snap["online"] = False
        self.assertEqual(h.visible("A"), {"A"})
        self.assertIsNone(h.player_payload("B", "A"))

    def test_events_go_only_to_those_who_can_see(self):
        h = self.hub()
        _, qa = h.subscribe("A")
        _, qb = h.subscribe("B")
        _, qc = h.subscribe("C")
        h.publish("patch", {"mid": "A"}, about="A")
        self.assertEqual((qa.qsize(), qb.qsize(), qc.qsize()), (1, 1, 0))
        h.publish_roster()
        self.assertNotIn(b'"mid":"A"', qc.get_nowait())

    def test_stream_cap_per_user(self):
        h = self.hub()
        ids = [h.subscribe("A")[0] for _ in range(hub_mod.MAX_STREAMS + 2)]
        mine = [c for c, (_, m) in h.clients.items() if m == "A"]
        self.assertEqual(len(mine), hub_mod.MAX_STREAMS)
        self.assertNotIn(ids[0], h.clients)

    def test_poll_floor(self):
        self.assertEqual(hub_mod.Hub(FakeAuth([]), 5, print, scoped=True).poll_s, 20)
        self.assertEqual(hub_mod.Hub(FakeAuth([]), 5, print, scoped=False).poll_s, 10)

    def test_only_active_viewers_are_polled(self):
        h = hub_mod.Hub(FakeAuth(["A", "B", "C"]), 20, lambda *a: None, scoped=True)
        h.touch("A")
        h._sync_players()
        self.assertEqual(set(h.players), {"A"})

    def test_local_mode_shows_everyone(self):
        h = self.hub(scoped=False)
        self.assertEqual(h.visible("C"), {"A", "B", "C", "G"})


class Invite(unittest.TestCase):
    def test_code_and_cookie(self):
        a = auth_mod.Auth(hosted=True)
        self.assertTrue(a.invite_code_ok("test-invite-code-000000"))
        self.assertFalse(a.invite_code_ok("test-invite-code-000001"))
        self.assertFalse(a.invite_code_ok(""))
        cookie = a.invite_value()
        self.assertTrue(a.invite_cookie_ok(cookie))
        self.assertFalse(a.invite_cookie_ok(cookie[:-1] + ("0" if cookie[-1] != "0" else "1")))
        self.assertFalse(a.invite_cookie_ok(None))
        self.assertNotIn("test-invite-code", cookie)

    def test_rotation_invalidates_old_cookie(self):
        old = auth_mod.Auth(hosted=True).invite_value()
        os.environ["INVITE_CODE"] = "rotated-invite-code-99999"
        try:
            self.assertFalse(auth_mod.Auth(hosted=True).invite_cookie_ok(old))
        finally:
            os.environ["INVITE_CODE"] = "test-invite-code-000000"

    def test_local_mode_has_no_invite(self):
        a = auth_mod.Auth(hosted=False)
        self.assertFalse(a.invite_code_ok("test-invite-code-000000"))

    def test_hosted_never_uses_pc_login(self):
        a = auth_mod.Auth(local_owner=True, hosted=True)
        self.assertFalse(a.local_enabled)
        self.assertIsNone(a.local_owner())
        with self.assertRaises(bungie.BungieError):
            a._local_access_token()


class TokenStore(unittest.TestCase):
    TOK = {"access_token": "a", "refresh_token": "r", "expires_at": 1}

    def test_hosted_never_writes_plain_tokens(self):
        a = auth_mod.Auth(hosted=True)
        u = {"mid": "A"}
        a._set_tokens(u, dict(self.TOK))
        self.assertNotIn("tokens", u)
        if a.encrypted:
            self.assertNotIn("refresh_token", u["tok"])
        else:
            self.assertNotIn("tok", u)                 # cryptography 가 없으면 메모리에만
        self.assertEqual(a._tokens(u), self.TOK)
        a._set_tokens(u, None)
        self.assertIsNone(a._tokens(u))

    def test_local_fallback_is_plain_file(self):
        a = auth_mod.Auth(hosted=False)
        u = {"mid": "A"}
        a._set_tokens(u, dict(self.TOK))
        self.assertEqual(a._tokens(u), self.TOK)
        self.assertTrue(("tok" in u) if a.encrypted else ("tokens" in u))


class FakeHub:
    def __init__(self, items):
        self.auth = FakeAuth(["A"])
        p = hub_mod.Player("A", 3, "user", "A")
        p.snap = {"items": items, "chars": {HUNTER: {"cls": 1}, WARLOCK: {"cls": 2}}, "order": [HUNTER, WARLOCK]}
        self.players = {"A": p}
        self.expected = []

    def expect(self, mid, iid, **kw):
        self.expected.append((iid, kw))


M = {"classes": {"1": "헌터", "2": "워록"},
     "items": {"1": {"n": "시험 소총", "it": 3, "tt": 5}, "2": {"n": "시험 투구", "it": 2, "tt": 5, "c": 2},
               "3": {"n": "시험 경이", "it": 3, "tt": 6}, "9": {"n": "하위 직업", "it": 16, "tt": 0}}}


def item(i, h=1, loc="vault", b=B_KINETIC, eq=0, **kw):
    return dict({"id": i, "h": h, "loc": loc, "b": b, "eq": eq, "s": 0}, **kw)


class Moving(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.fail = None
        self._real, self._sleep = bungie.platform, actions.time.sleep

        def fake(path, token=None, body=None):
            self.calls.append((path.strip("/").split("/")[-1], body))
            if self.fail:
                raise bungie.BungieError(self.fail, self.fail)
            return {}
        bungie.platform = fake
        actions.time.sleep = lambda s: None

    def tearDown(self):
        bungie.platform, actions.time.sleep = self._real, self._sleep

    def mover(self, items):
        self.hub = FakeHub({x["id"]: x for x in items})
        return actions.Mover(self.hub, "A", M)

    def test_vault_to_character_is_one_call(self):
        mv = self.mover([item("1")])
        mv.move("1", HUNTER)
        self.assertEqual([c[0] for c in self.calls], ["TransferItem"])
        body = self.calls[0][1]
        self.assertEqual((body["transferToVault"], body["characterId"], body["itemId"], body["membershipType"]), (False, HUNTER, "1", 3))
        self.assertEqual(self.hub.expected[-1], ("1", {"loc": HUNTER, "eq": 0, "pm": 0}))
        self.assertEqual(mv.steps[-1]["text"], "시험 소총: 보관함 → 헌터")

    def test_character_to_character_goes_through_vault(self):
        mv = self.mover([item("1", loc=HUNTER)])
        mv.move("1", WARLOCK)
        self.assertEqual([(c[0], c[1]["transferToVault"], c[1]["characterId"]) for c in self.calls],
                         [("TransferItem", True, HUNTER), ("TransferItem", False, WARLOCK)])

    def test_equipped_item_cannot_move(self):
        mv = self.mover([item("1", loc=HUNTER, eq=1)])
        with self.assertRaises(actions.ActionError):
            mv.move("1", "vault")
        self.assertEqual(self.calls, [])

    def test_full_bucket_is_refused_before_calling(self):
        mv = self.mover([item("1")] + [item(f"x{i}", loc=HUNTER) for i in range(9)])
        with self.assertRaises(actions.ActionError) as e:
            mv.move("1", HUNTER)
        self.assertIn("가득", e.exception.message)
        self.assertEqual(self.calls, [])

    def test_postmaster_pull(self):
        mv = self.mover([item("1", loc=HUNTER, pm=1)])
        mv.move("1", HUNTER)
        self.assertEqual([c[0] for c in self.calls], ["PullFromPostmaster"])

    def test_subclass_and_unknown_items(self):
        mv = self.mover([item("9", h=9, loc=HUNTER, b=B_SUBCLASS, eq=1)])
        with self.assertRaises(actions.ActionError):
            mv.move("9", "vault")
        with self.assertRaises(actions.ActionError):
            mv.move("nope", "vault")
        self.assertEqual(self.calls, [])

    def test_equip_from_vault_moves_then_equips(self):
        mv = self.mover([item("1"), item("old", loc=HUNTER, eq=1)])
        mv.equip("1", HUNTER)
        self.assertEqual([c[0] for c in self.calls], ["TransferItem", "EquipItem"])
        self.assertIn(("old", {"loc": HUNTER, "eq": 0, "pm": 0}), self.hub.expected)
        self.assertEqual(self.hub.expected[-1], ("1", {"loc": HUNTER, "eq": 1, "pm": 0}))

    def test_other_class_armor_is_not_equipped(self):
        mv = self.mover([item("2", h=2, b=B_HELMET)])
        with self.assertRaises(actions.ActionError):
            mv.equip("2", HUNTER)
        self.assertEqual(self.calls, [])

    def test_bungie_refusal_becomes_korean_message(self):
        mv = self.mover([item("1", loc=HUNTER), item("old", loc=HUNTER, eq=1)])
        self.fail = "DestinyItemUniqueEquipRestricted"
        with self.assertRaises(actions.ActionError) as e:
            mv.equip("1", HUNTER)
        self.assertIn(actions.ERR["DestinyItemUniqueEquipRestricted"], e.exception.message)
        self.assertFalse(e.exception.steps[-1]["ok"])
        self.assertEqual(self.hub.expected, [])            # 실패하면 화면 상태를 바꾸지 않는다

    def test_loadout_equips_exotic_last(self):
        mv = self.mover([item("ex", h=3), item("leg", h=1, b=B_HELMET)])
        self.assertEqual(mv.loadout(HUNTER, ["ex", "leg"]), [])
        self.assertEqual([c[1]["itemId"] for c in self.calls if c[0] == "EquipItem"], ["leg", "ex"])

    def test_plan_makes_no_calls(self):
        snap = {"items": {"1": item("1"), "2": item("2", loc=HUNTER, eq=1)}, "chars": {HUNTER: {"cls": 1}}}
        plan = actions.plan_loadout(snap, M, HUNTER, ["1", "2"])
        self.assertEqual([p["text"] for p in plan], ["시험 소총: 보관함 → 헌터, 장착", "시험 소총: 이미 장착 중"])
        self.assertEqual(self.calls, [])


class Limits(unittest.TestCase):
    def test_window(self):
        import server
        rl = server.RateLimit()
        limit = server.LIMITS["inv"][0]
        self.assertTrue(all(rl.ok("inv", "1.2.3.4") for _ in range(limit)))
        self.assertFalse(rl.ok("inv", "1.2.3.4"))
        self.assertTrue(rl.ok("inv", "5.6.7.8"))            # 다른 주소는 따로 센다
        self.assertFalse(rl.ok("inv", "1.2.3.4", count=False))


class WeaponGrade(unittest.TestCase):
    """퍽 연계 등급: 갓롤 > 준갓롤 > 쓸만함 > 애매 > 분해."""
    def wl(self, lines):
        from d2 import wishlist
        items = {str(h): {"pc": "frames", "n": f"T{h}"} for h in (11, 12, 13, 21, 22, 23)}
        items.update({str(h): {"pc": "barrels", "n": f"B{h}"} for h in (1, 2)})
        w = wishlist.Wishlist(items)
        w.notes = [f"curator {i}" for i in range(4)] + ["god-pve |tags:god,pve"]
        w.raw = {"100": lines}
        return w

    def test_tiers(self):
        lines = [("1,11,21", 0), ("1,11,21", 1), ("12,22", 2), ("13,23", 4)]
        w = self.wl(lines)
        g = lambda socks: w.judge(100, socks)["g"]
        self.assertEqual(g([(1, []), (11, []), (21, [])]), "god")       # 2명 합의 + 총열 일치
        self.assertEqual(g([(2, []), (11, []), (21, [])]), "great")     # 총열 다름
        self.assertEqual(g([(2, []), (13, []), (23, [])]), "great")     # 1명이지만 갓롤 표기
        self.assertEqual(g([(2, []), (12, []), (22, [])]), "ok")        # 1명만 추천
        self.assertEqual(g([(2, []), (11, []), (23, [])]), "meh")       # 연계 없는 조합
        # 같은 열에서 두 특성을 동시에 고를 수는 없다
        self.assertEqual(g([(1, []), (11, [21]), (13, [])]), "meh")


# ---------- 장비 추천: 슬롯별 최고점과 내 보유 대체 ----------
B_ENERGY, B_POWER = 2465295065, 953998645
DM_KINETIC, DM_SOLAR, DM_VOID = 1, 3, 4
FINAL_SHAPE = 1024
HC, SMG, SNIPER, ROCKET = 9, 24, 12, 10          # 무기 종류 (매니페스트 itemSubType)


def wdef(n, st, b=B_ENERGY, dm=DM_SOLAR, tt=5, a=1):
    return {"n": n, "it": 3, "tt": tt, "st": st, "t": f"종류{st}", "b": b, "dm": dm, "a": a}


BM = {"damage": {str(DM_KINETIC): {"n": "물리", "e": 1}, str(DM_SOLAR): {"n": "태양", "e": 3}, str(DM_VOID): {"n": "공허", "e": 4}},
      "buckets": {str(B_KINETIC): "물리 무기", str(B_ENERGY): "에너지 무기", str(B_POWER): "파워 무기"},
      "items": {
          "100": wdef("출처 핸드 캐논", HC), "101": wdef("보유 핸드 캐논", HC), "102": wdef("다른 핸드 캐논", HC),
          "103": wdef("공허 핸드 캐논", HC, dm=DM_VOID), "110": wdef("기관단총", SMG),
          "200": wdef("출처 경이 저격총", SNIPER, tt=6, a=2), "201": wdef("보유 경이 저격총", SNIPER, b=B_POWER, tt=6, a=3),
          "202": wdef("물리 경이 저격총", SNIPER, b=B_KINETIC, dm=DM_KINETIC, tt=6, a=2),
          "203": wdef("경이 핸드 캐논", HC, tt=6), "210": wdef("전설 저격총", SNIPER, a=2),
          "300": wdef("출처 로켓", ROCKET, b=B_POWER, a=3), "301": wdef("보유 로켓", ROCKET, b=B_POWER, a=3)}}


def weapon(i, h, g="ok", pw=300, loc="vault", est=0, **kw):
    d = BM["items"][str(h)]
    v = {"g": g, "r": [g]}
    if est:
        v["est"] = 1
    return dict({"id": i, "h": h, "loc": loc, "b": d["b"], "eq": 0, "s": 0, "pw": pw, "dm": d["dm"], "v": v, "sk": []}, **kw)


def top(h, **kw):
    return dict({"n": BM["items"][str(h)]["n"], "h": h, "hs": [h], "srcs": []}, **kw)


def build(weapons=(), exotic_weapons=(), element="solar"):
    return {"id": "t", "element": element, "weapons": list(weapons), "exoticWeapons": list(exotic_weapons), "good": []}


def snapshot(rows, ver=0):
    return {"items": {r["id"]: r for r in rows}, "chars": {HUNTER: {"cls": 1, "light": 300}}, "order": [HUNTER], "ver": ver}


class Substitutes(unittest.TestCase):
    def slots(self, b, rows, ver=0, fit=()):
        from d2 import builds
        out = builds.weapon_slots(b, snapshot(rows, ver), BM, HUNTER, fit)
        return {s["b"]: s for s in out}

    def test_owned_top_pick_needs_no_substitute(self):
        s = self.slots(build([top(100)]), [weapon("a", 100, "meh"), weapon("b", 101, "god", 350)])[B_ENERGY]
        self.assertEqual((s["pick"], s["src"], s["subs"]), ("a", "top", []))
        self.assertEqual(s["top"][0]["owned"], ["a"])
        self.assertEqual(s["maxpw"], "b")                       # 전투력이 더 높은 보유 무기는 따로 알려 준다

    def test_god_roll_beats_higher_power_ok(self):
        s = self.slots(build([top(100)]), [weapon("god", 101, "god", 300), weapon("ok", 102, "ok", 350)])[B_ENERGY]
        self.assertEqual((s["pick"], s["src"]), ("god", "sub"))
        self.assertEqual(s["subs"][0]["for"], "출처 핸드 캐논")
        self.assertEqual(s["maxpw"], "ok")

    def test_estimate_ranks_half_a_step_lower_then_power(self):
        s = self.slots(build([top(100)]), [weapon("est", 101, "great", 350, est=1), weapon("real", 102, "great", 300)])[B_ENERGY]
        self.assertEqual(s["pick"], "real")
        s = self.slots(build([top(100)]), [weapon("lo", 101, "ok", 300), weapon("hi", 102, "ok", 320)])[B_ENERGY]
        self.assertEqual(s["pick"], "hi")

    def test_same_type_is_required_before_anything_else(self):
        rows = [weapon("smg", 110, "god", 350), weapon("hc", 101, "meh", 300)]
        s = self.slots(build([top(100)]), rows)[B_ENERGY]
        self.assertEqual(s["pick"], "hc")
        self.assertIn("같은 종류(", s["subs"][0]["why"][0])
        # 같은 종류가 하나도 없을 때만 그 슬롯의 다른 종류를 쓰고, 그렇다고 적는다
        s = self.slots(build([top(100)]), rows[:1])[B_ENERGY]
        self.assertEqual(s["pick"], "smg")
        self.assertIn("같은 종류 보유 없음", s["subs"][0]["why"][0])

    def test_same_element_is_preferred_within_the_type(self):
        s = self.slots(build([top(100)]), [weapon("void", 103, "god", 350), weapon("solar", 101, "ok", 300)])[B_ENERGY]
        self.assertEqual(s["pick"], "solar")
        self.assertIn("속성 다름", self.slots(build([top(100)]), [weapon("void", 103)])[B_ENERGY]["subs"][0]["why"][1])

    def test_missing_exotic_is_replaced_by_owned_exotic_of_same_type(self):
        rows = [weapon("kin", 202, "na", 350), weapon("pow", 201, "na", 300), weapon("exhc", 203, "na", 360),
                weapon("leg", 210, "ok", 300)]
        s = self.slots(build(exotic_weapons=[top(200)]), rows)
        self.assertEqual((s[B_POWER]["pick"], s[B_POWER]["src"]), ("pow", "sub"))       # 같은 종류 + 속성 일치가 전투력보다 먼저
        self.assertTrue(s[B_POWER]["subs"][0]["exo"])
        self.assertEqual(s[B_ENERGY]["subs"][0]["slot"], B_POWER)                         # 원래 자리에는 어디에 끼는지 알려 준다
        self.assertEqual(s[B_ENERGY]["pick"], "leg")                                      # 그 자리는 전설로 채운다
        picks = [x["pick"] for x in s.values() if x["pick"]]
        exo = [i for i in picks if BM["items"][str(next(r["h"] for r in rows if r["id"] == i))]["tt"] == 6]
        self.assertEqual(exo, ["pow"])                                                    # 경이 무기는 하나만

    def test_no_owned_exotic_of_that_type_falls_back_to_legendary(self):
        s = self.slots(build(exotic_weapons=[top(200)]), [weapon("exhc", 203, "na", 360), weapon("leg", 210, "ok", 300)])
        self.assertEqual((s[B_ENERGY]["pick"], s[B_ENERGY]["src"]), ("leg", "sub"))
        self.assertFalse(s[B_ENERGY]["subs"][0]["exo"])

    def test_owned_build_exotic_keeps_other_slots_legendary(self):
        b = build([top(300)], [top(200), top(203)])
        rows = [weapon("still", 200, "na"), weapon("exhc", 203, "na"), weapon("rocket", 301, "ok")]
        s = self.slots(b, rows)
        self.assertEqual((s[B_ENERGY]["pick"], s[B_ENERGY]["src"]), ("still", "top"))
        self.assertIn("1개만", next(t for t in s[B_ENERGY]["top"] if t["h"] == 203)["note"])
        self.assertEqual(s[B_POWER]["pick"], "rocket")

    def test_exotic_substitute_never_displaces_an_owned_source_legendary(self):
        b = build([top(300)], [top(200)])
        s = self.slots(b, [weapon("pow", 201, "na"), weapon("src", 300, "ok")])
        self.assertEqual((s[B_POWER]["pick"], s[B_POWER]["src"]), ("src", "top"))
        self.assertIsNone(s[B_ENERGY]["pick"])

    def test_locked_item_is_not_usable(self):
        b = build(exotic_weapons=[top(200, req="final_shape")])
        rows = [weapon("leg", 210, "ok")]
        s = self.slots(b, rows, ver=0)[B_ENERGY]
        self.assertIn("필요", s["top"][0]["lock"])
        self.assertEqual((s["pick"], s["src"]), ("leg", "sub"))
        self.assertNotIn("lock", self.slots(b, rows, ver=FINAL_SHAPE)[B_ENERGY]["top"][0])   # 확장팩이 있으면 그냥 미보유
        owned = self.slots(b, rows + [weapon("still", 200, "na")], ver=0)[B_ENERGY]          # 이미 가진 것은 잠겼다고 하지 않는다
        self.assertEqual((owned["pick"], owned["top"][0].get("lock")), ("still", None))

    def test_slot_without_source_pick_uses_build_fit(self):
        fit = [{"b": B_KINETIC, "cur": None, "top": [{"id": "x", "why": [], "exo": True}, {"id": "y", "why": [], "exo": False}]}]
        s = self.slots(build(exotic_weapons=[top(200)]), [weapon("leg", 210)], fit=fit)[B_KINETIC]
        self.assertEqual((s["pick"], s["src"]), ("y", "fit"))       # 빌드에 경이 무기가 따로 있으면 경이를 더 고르지 않는다


class Farming(unittest.TestCase):
    def wl(self):
        from d2 import wishlist
        items = dict(BM["items"], **{str(h): {"pc": "frames", "n": f"T{h}"} for h in (11, 12, 21, 22)})
        w = wishlist.Wishlist(items)
        w.notes = ["a |tags:pve", "b |tags:pve,god", "c |tags:pvp"]
        w.raw = {"100": [("11,21", 0), ("11,21", 1), ("12,22", 2), ("12,21", 2), ("12,21", 0)]}
        return w, dict(BM, items=items)

    def test_top_rolls_order_and_mode(self):
        w, _ = self.wl()
        first = w.top_rolls(100)[0]
        self.assertEqual((first["pair"], first["sup"], first["of"], first["god"]), ([11, 21], 2, 3, True))
        self.assertEqual(w.top_rolls(100, "PvP", 1)[0]["pair"], [12, 21])     # 그 용도로 표기된 조합이 먼저
        self.assertEqual(w.top_rolls(999), [])

    def test_farm_entry(self):
        from d2 import builds
        w, M2 = self.wl()
        x = top(100, srcs=["시험 활동"])
        e = builds.farm_entry(x, "무기", [], w, "PvE", M2)
        self.assertEqual((e["where"], e["roll"]["names"]), ("시험 활동", ["T11", "T21"]))
        self.assertNotIn("have", e)
        e = builds.farm_entry(x, "무기", [weapon("a", 100, "ok", sk=[[1, 11, [12]], [1, 22, []]])], w, "PvE", M2)
        self.assertEqual((e["have"]["g"], e["roll"]["names"]), ("ok", ["T11", "T21"]))      # 보유 롤 -> 목표 롤
        both = weapon("a", 100, "ok", sk=[[1, 11, [12]], [1, 22, [21]]])                    # 목표 조합을 이미 고를 수 있는 사본
        self.assertIsNone(builds.farm_entry(x, "무기", [both], w, "PvE", M2))
        self.assertIsNone(builds.farm_entry(x, "무기", [weapon("a", 100, "god")], w, "PvE", M2))
        self.assertIsNone(builds.farm_entry(top(200), "경이 무기", [weapon("s", 200, "na")], w, "PvE", M2))
        e = builds.farm_entry(top(200), "경이 무기", [], w, "PvE", M2, "확장팩 X 필요")
        self.assertEqual((e["where"], e["lock"]), (builds.NO_SOURCE, "확장팩 X 필요"))   # 획득처를 지어내지 않는다
        self.assertNotIn("roll", e)


# ---------- 장비검사: 1위 롤·1위 방어구와 나란히 비교 ----------
C_PERKS = 4241085061
B_ARMS = 3551918588


class TopRollCompare(unittest.TestCase):
    """내 롤과 1위 롤의 열 단위 비교: 일치 / 선택 가능 / 다름 / 지정 없음."""
    def wl(self, lines):
        from d2 import wishlist
        items = {str(h): {"pc": "frames", "n": f"T{h}", "t": "속성"} for h in (11, 12, 13, 21, 22, 23, 111)}
        items.update({str(h): {"pc": "barrels", "n": f"B{h}", "t": "총열"} for h in (1, 2)})
        items.update({str(h): {"pc": "magazines", "n": f"M{h}", "t": "탄창"} for h in (5, 6)})
        items["31"] = {"pc": "origins", "n": "O31", "t": "기원 속성"}
        items["100"] = wdef("시험 핸드 캐논", HC)
        items["200"] = wdef("시험 경이", SNIPER, tt=6)
        w = wishlist.Wishlist(items)
        w.notes = ["a |tags:pve", "b |tags:pve,god", "c |tags:pvp", "d |tags:pvp"]
        w.raw = {"100": lines}
        w._canon = {111: 11}                       # 강화 특성 -> 기본 특성
        return w, {"items": items}

    SPEC = [("1,5,11,21", 0), ("1,5,11,21", 1), ("2,6,11,21", 2), ("12,22", 2)]
    BY_MODE = [("1,5,11,21", 0), ("1,5,11,21", 1), ("12,22", 2), ("12,22", 3)]      # PvE 는 11+21, PvP 는 12+22

    def st(self, w, socks, mode=None):
        c = w.compare_top(100, socks, mode)
        return [x["st"] for x in c["cols"]], c

    def test_every_column_matches(self):
        w, _ = self.wl(self.SPEC)
        sts, c = self.st(w, [(1, []), (5, []), (11, []), (21, [])])
        self.assertEqual(sts, ["match"] * 4)
        self.assertEqual((c["pair"], c["sup"], c["of"], c["god"], c["spec"], c["n"], c["match"]), ([11, 21], 3, 3, True, True, 4, 4))

    def test_one_column_differs(self):
        w, _ = self.wl(self.SPEC)
        sts, c = self.st(w, [(1, []), (6, []), (11, []), (21, [])])       # 탄창만 다름: 큐레이터가 많은 줄(1,5)을 기준으로
        self.assertEqual(sts, ["match", "diff", "match", "match"])
        self.assertEqual([x["want"] for x in c["cols"]], [1, 5, 11, 21])

    def test_selectable_option_is_not_a_mismatch(self):
        w, _ = self.wl(self.SPEC)
        sts, c = self.st(w, [(1, []), (5, []), (12, [11]), (21, [])])
        self.assertEqual(sts, ["match", "match", "avail", "match"])
        self.assertEqual((c["match"], c["avail"]), (3, 1))

    def test_closest_recommended_line_is_used_like_the_verdict(self):
        w, _ = self.wl(self.SPEC)
        socks = [(2, []), (6, []), (11, []), (21, [])]                     # 다른 큐레이터의 총열·탄창과 전부 일치
        sts, c = self.st(w, socks)
        self.assertEqual(sts, ["match"] * 4)
        self.assertEqual(w.judge(100, socks)["g"], "god")                   # 판정과 어긋나지 않는다

    def test_tied_top_rolls_prefer_the_one_i_hold(self):
        w, _ = self.wl([("11,21", 0), ("11,21", 1), ("12,22", 2), ("12,22", 3)])      # 2명씩 추천한 조합 둘 (갓롤 표기는 11+21)
        w.notes = ["a", "b", "c", "d"]
        for socks, pair in (([(1, []), (5, []), (12, []), (22, [])], [12, 22]), ([(1, []), (5, []), (11, []), (21, [])], [11, 21])):
            c = w.compare_top(100, socks)
            self.assertEqual((c["pair"], c["match"], c["mine"]["rank"], c["mine"]["of"]), (pair, 2, 1, 2))

    def test_rank_of_my_plugged_pair(self):
        w, _ = self.wl(self.SPEC)
        c = w.compare_top(100, [(1, []), (5, []), (12, []), (22, [])])
        self.assertEqual((c["pair"], c["mine"]["rank"], c["mine"]["of"], c["mine"]["sup"]), ([11, 21], 2, 2, 1))
        self.assertIsNone(w.compare_top(100, [(1, []), (5, []), (12, [22]), (13, [])])["mine"])   # 끼운 조합이 추천 목록에 없음

    def test_unspecified_barrel_and_magazine(self):
        w, _ = self.wl([("11,21", 0), ("11,21", 1)])
        sts, c = self.st(w, [(1, []), (5, []), (11, []), (21, [])])
        self.assertEqual(sts, ["none", "none", "match", "match"])
        self.assertEqual((c["spec"], c["n"], c["match"]), (False, 2, 2))

    def test_traits_missing_from_my_copy_follow_wishlist_column_order(self):
        w, _ = self.wl(self.SPEC)
        sts, c = self.st(w, [(1, []), (5, []), (13, []), (23, [])])
        self.assertEqual(sts, ["match", "match", "diff", "diff"])
        self.assertEqual([x["want"] for x in c["cols"]][2:], [11, 21])
        sts, c = self.st(w, [(1, []), (5, []), (13, []), (11, [])])         # 4열에 있는 특성은 4열에, 나머지는 남은 열에
        self.assertEqual((sts[2:], [x["want"] for x in c["cols"]][2:]), (["diff", "match"], [21, 11]))

    def test_enhanced_trait_counts_as_the_base_trait(self):
        w, _ = self.wl(self.SPEC)
        sts, c = self.st(w, [(1, []), (5, []), (111, []), (21, [])])
        self.assertEqual(sts, ["match"] * 4)
        self.assertEqual(c["cols"][2]["want"], 111)                         # 내 장비에 끼워진 그 특성을 가리킨다

    def test_origin_column_only_when_the_roll_names_it(self):
        w, _ = self.wl(self.SPEC)
        sts, _ = self.st(w, [(1, []), (5, []), (11, []), (21, []), (31, [])])
        self.assertEqual(len(sts), 4)
        w, _ = self.wl([("1,5,11,21,31", 0), ("1,5,11,21,31", 1)])
        sts, c = self.st(w, [(1, []), (5, []), (11, []), (21, []), (31, [])])
        self.assertEqual((sts, c["n"]), (["match"] * 5, 5))

    def test_mode_and_unknown_weapon(self):
        w, _ = self.wl(self.BY_MODE)
        self.assertEqual(w.compare_top(100, [(1, []), (5, []), (12, []), (22, [])])["pair"], [11, 21])
        self.assertEqual(w.compare_top(100, [(1, []), (5, []), (12, []), (22, [])], "PvP")["pair"], [12, 22])
        self.assertIsNone(w.compare_top(999, [(1, []), (5, []), (11, []), (21, [])]))

    def test_summary_line(self):
        from d2 import best
        w, M2 = self.wl(self.SPEC)
        sk = lambda *cols: [[C_PERKS, ph, opts] for ph, opts in cols]
        text = lambda *cols: best.weapon_best(weapon("a", 100, sk=sk(*cols)), M2, w)["tops"][0]
        t = text((1, []), (5, []), (11, []), (21, []))
        self.assertEqual((t["text"], [c["k"] for c in t["cols"]]), ("4칸 모두 일치", ["총열", "탄창", "3열 특성", "4열 특성"]))
        self.assertEqual(text((1, []), (6, []), (11, []), (21, []))["text"], "4칸 중 3칸 일치 · 탄창만 다름")
        self.assertEqual(text((1, []), (5, []), (12, [11]), (21, []))["text"], "4칸 중 3칸 일치 · 3열 특성은 바꿔 끼우면 일치")
        self.assertEqual(text((2, []), (5, []), (12, [11]), (23, []))["text"],
                         "4칸 중 1칸 일치 · 3열 특성은 바꿔 끼우면 일치 · 총열·4열 특성 다름")
        t = text((1, []), (5, []), (12, [11]), (21, []))
        self.assertEqual((t["cols"][2]["mine"]["n"], [o["n"] for o in t["cols"][2]["opts"]], t["cols"][2]["want"]["n"]), ("T12", ["T11"], "T11"))
        w2, _ = self.wl([("11,21", 0), ("11,21", 1)])
        t = best.weapon_best(weapon("a", 100, sk=sk((1, []), (5, []), (11, []), (21, []))), M2, w2)["tops"][0]
        self.assertEqual(t["text"], "2칸 모두 일치 · 총열·탄창 지정 없음")
        self.assertIsNone(t["cols"][0]["want"])

    def test_modes_listed_only_when_their_top_roll_differs(self):
        from d2 import best
        w, M2 = self.wl(self.BY_MODE)
        mine = weapon("a", 100, sk=[[C_PERKS, 1, []], [C_PERKS, 5, []], [C_PERKS, 11, []], [C_PERKS, 21, []]])
        r = best.weapon_best(mine, M2, w)
        self.assertEqual([(t["label"], t["tags"], t["match"]) for t in r["tops"]], [("전체", ["PvE"], 4), ("PvP", ["PvP"], 0)])
        w, M2 = self.wl(self.SPEC)                 # 용도별 1위가 전체 1위와 같으면 한 번만
        self.assertEqual([t["label"] for t in best.weapon_best(mine, M2, w)["tops"]], ["전체"])

    def test_no_top_roll_for_estimates_and_exotics(self):
        from d2 import best
        w, M2 = self.wl(self.SPEC)
        M2["items"]["101"] = wdef("목록에 없는 무기", HC)
        r = best.weapon_best(dict(weapon("a", 100, est=1, sk=[[C_PERKS, 11, []]]), h=101), M2, w)
        self.assertEqual((r["tops"], r["why"]), ([], "est"))
        r = best.weapon_best(dict(weapon("a", 100, sk=[]), h=200), M2, w)
        self.assertEqual((r["tops"], r["why"]), ([], "exotic"))


class BestArmor(unittest.TestCase):
    """방어구는 같은 부위에서 가장 많은 기준(내 설정 + 쓸 수 있는 빌드)의 1위인 것과 비교한다."""
    M = {"items": {"500": {"n": "전설 건틀릿", "it": 2, "tt": 5, "c": 1, "b": B_ARMS},
                   "600": {"n": "경이 건틀릿", "it": 2, "tt": 6, "c": 1, "b": B_ARMS},
                   "700": {"n": "워록 건틀릿", "it": 2, "tt": 5, "c": 2, "b": B_ARMS}}}
    PROFS = [{"id": "user", "name": "내 설정", "w": [3, 0, 0, 0, 0, 0], "ex": ()},
             {"id": "b1", "name": "빌드1", "w": [0, 3, 0, 0, 0, 0], "ex": {"경이 건틀릿"}},
             {"id": "b2", "name": "빌드2", "w": [0, 3, 1, 0, 0, 0], "ex": ()}]

    def run_best(self, iid, rows):
        from unittest import mock
        from d2 import best, builds
        snap = {"items": {r["id"]: r for r in rows}, "chars": {HUNTER: {"cls": 1, "light": 300}}, "order": [HUNTER]}
        with mock.patch.object(builds, "profiles", lambda *a: self.PROFS):
            return best.armor_best(snap["items"][iid], snap, self.M, HUNTER, [3, 0, 0, 0, 0, 0])

    def arm(self, i, ab, h=500, **kw):
        return dict({"id": i, "h": h, "loc": "vault", "b": B_ARMS, "eq": 0, "s": 0, "pw": 300, "ab": ab}, **kw)

    def test_piece_that_tops_the_most_builds_wins(self):
        rows = [self.arm("mine", [30, 5, 0, 0, 0, 0]), self.arm("melee", [5, 30, 5, 0, 0, 0]), self.arm("low", [10, 10, 0, 0, 0, 0]),
                self.arm("exo", [40, 40, 40, 0, 0, 0], h=600), self.arm("lock", [40, 40, 40, 0, 0, 0], h=700)]
        r = self.run_best("mine", rows)
        self.assertEqual((r["best"]["id"], r["best"]["wins"], r["best"]["names"], r["of"], r["n"]), ("melee", 2, ["빌드1", "빌드2"], 3, 3))
        self.assertEqual((r["me"]["wins"], r["me"]["rank"], r["same"]), (1, 1, False))     # 내 설정으로는 1위지만 빌드 둘은 다른 것을 꼽는다
        self.assertTrue(self.run_best("melee", rows)["same"])

    def test_tie_goes_to_my_setting(self):
        profs, self.PROFS = self.PROFS, self.PROFS[:2]
        try:
            r = self.run_best("b", [self.arm("a", [30, 0, 0, 0, 0, 0]), self.arm("b", [0, 30, 0, 0, 0, 0])])
        finally:
            self.PROFS = profs
        self.assertEqual((r["best"]["id"], r["best"]["wins"], r["me"]["wins"]), ("a", 1, 1))

    def test_exotic_is_compared_with_its_own_copies_only(self):
        rows = [self.arm("e1", [10, 10, 0, 0, 0, 0], h=600), self.arm("e2", [5, 30, 0, 0, 0, 0], h=600), self.arm("leg", [40, 40, 0, 0, 0, 0])]
        r = self.run_best("e1", rows)
        self.assertEqual((r["exo"], r["n"], r["of"], r["best"]["id"], r["me"]["wins"]), (True, 2, 2, "e1", 1))   # 내 설정 + 이 경이를 쓰는 빌드1, 동률은 내 설정
        self.assertEqual(self.run_best("leg", rows)["n"], 1)


if __name__ == "__main__":
    unittest.main()
