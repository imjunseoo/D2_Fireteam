"""카탈로그 빌드를 출처의 DIM 공유 로드아웃과 해시로 대조한다 (PC 에서 손으로 실행. 서버 기능이 아니다).

  python destiny/web/tools/dim_verify.py                  DIM 공유 주소가 있는 빌드를 모두 대조하고 카탈로그에 기록
  python destiny/web/tools/dim_verify.py --check          기록하지 않고 결과만 보여 준다
  python destiny/web/tools/dim_verify.py --only <빌드 id> 한 빌드만
  python destiny/web/tools/dim_verify.py --cache <폴더>   받은 응답을 그 폴더에 두고 다시 쓴다 (프로젝트 밖 임시 폴더를 쓸 것)

하는 일
- sources 의 https://dim.gg/<id>/ 주소마다 https://api.destinyitemmanager.com/loadout_share?shareId=<id> 를 받는다.
  키가 필요 없는 공개 조회다. 보내는 것은 공유 id 뿐이고, 초당 2건 이하로 천천히 받는다. 다른 곳에는 접속하지 않는다.
- 로드아웃의 하위 직업 구성(socketOverrides)·경이 방어구·무기·개조 부품·유물 특성 해시를 로컬 슬림 매니페스트로
  영어 이름으로 바꿔 카탈로그와 견준다. 응답 원본과 아이템 인스턴스 id 는 카탈로그에 남기지 않는다.
- 빌드에 verify.dim 을 적는다:
    {"date": "YYYY-MM-DD", "url": 대조한 주소, "ok": [일치한 항목…],
     "diff": [{"k": 항목, "catalog": […], "dim": […]}], "na": [로드아웃에 정보가 없어 견주지 못한 항목…],
     "notes": [견주지 못한 이유 등…], "more": [같은 빌드의 다른 DIM 로드아웃 결과…], "error": 받지 못했을 때 이유}
  DIM 로드아웃이 여럿이면 차이가 가장 적은 것을 대표로 적고 나머지는 more 에 둔다.

**대조 결과로 카탈로그 구성을 덮어쓰지 않는다.** 차이는 기록만 한다(여러 출처를 합친 빌드는 차이가 나는 것이 정상일 수 있다).
예외는 무기별 특성뿐이다: 로드아웃의 무기에 선택된 특성(socketOverrides)이 있으면
weapon_traits: {"<무기 영어 이름>": ["특성 영어 이름", …]} 에 적는다(출처: DIM 로드아웃).

일치 기준
  super, class_ability, melee, grenade   이름이 같다
  aspects, fragments, artifact           집합이 같다
  mods.<부위>                            부위별 개조 부품 묶음(개수 포함)이 같다. 일반·조율 개조 부품은 카탈로그에 없어 보지 않는다
  exotics, exotic_weapons, weapons       로드아웃의 것이 카탈로그 목록에 모두 들어 있다(카탈로그는 대안을 함께 적는다)
"""
import argparse, collections, datetime, json, os, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog_lib as L   # noqa: E402

API = "https://api.destinyitemmanager.com/loadout_share?shareId="
GAP = 0.6                      # 요청 사이 간격(초) — 초당 2건 이하
MOD_SLOT = {"enhancements.v2_head": "helmet", "enhancements.v2_arms": "arms", "enhancements.v2_chest": "chest",
            "enhancements.v2_legs": "legs", "enhancements.v2_class_item": "class"}
SLOTS = ("helmet", "arms", "chest", "legs", "class")
_last = [0.0]


def fetch(share_id, cache=None, timeout=30):
    """공유 로드아웃(dict) 또는 (None, 이유). 캐시 폴더가 있으면 거기 것을 먼저 쓴다."""
    path = os.path.join(cache, share_id + ".json") if cache else None
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f), None
    wait = GAP - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.monotonic()
    req = urllib.request.Request(API + share_id, headers={"User-Agent": "d2-build-check/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except (OSError, ValueError) as e:
        return None, type(e).__name__
    if not isinstance(data.get("loadout"), dict):
        return None, "응답에 로드아웃 없음"
    if path:
        os.makedirs(cache, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
    return data, None


def picked_traits(G, weapon_hash, plug_hashes):
    """로드아웃이 그 무기에 골라 둔 plug 가운데 3·4열 특성의 영어 이름들.

    강화 특성은 풀에 기본판으로만 들어 있어서 해시가 아니라 한국어 이름으로 맞춘다("강화된 " 머리말은 뗀다).
    """
    from d2 import gamedata                      # 서버 모듈: 특성 풀의 열 판정을 그대로 쓴다
    pool = {}
    for col in gamedata.perk_pool(weapon_hash, G.M):
        if col.get("k") in ("perk3", "perk4"):
            for p in col["perks"]:
                pool[p["n"]] = p["h"]
    out = []
    for h in plug_hashes:
        d = G.items.get(str(h)) or {}
        n = (d.get("n") or "")
        n = n[4:] if n.startswith("강화된 ") else n
        if n in pool:
            en = G.name_of(pool[n])
            if en and en not in out:
                out.append(en)
    return out


def read_loadout(G, data):
    """DIM 로드아웃 -> 카탈로그와 같은 모양의 영어 이름 묶음 (슬림 매니페스트에 없는 해시는 건너뛴다: 우주선·고스트 등)."""
    lo = data["loadout"]
    out = {"class": lo.get("classType"), "parts": collections.defaultdict(list), "exotics": [], "exotic_weapons": [],
           "weapons": [], "mods": collections.defaultdict(list), "artifact": [], "weapon_traits": {}, "subclass": None}
    for it in lo.get("equipped") or []:
        d = G.items.get(str(it.get("hash")))
        so = it.get("socketOverrides") or {}
        plugs = [G.items.get(str(h)) for _, h in sorted(so.items(), key=lambda kv: int(kv[0]))]
        arts = [p for p in plugs if p and p.get("pc") == "artifact_perks"]
        if arts:                                     # 유물 아이템: 칸에 꽂은 특성들 (빈 칸 plug 는 뺀다)
            out["artifact"] += [p.get("e") or p.get("n") for p in arts if not (p.get("e") or "").startswith("Empty ")]
            continue
        if not d:
            continue
        if d.get("it") == 16:
            out["subclass"] = d.get("e") or d.get("n")
            for p in plugs:
                k = L.cat_kind(p.get("pc")) if p else None
                if k:
                    out["parts"][k].append(p.get("e") or p.get("n"))
        elif d.get("it") == 3:
            en = d.get("e") or d.get("n")
            out["exotic_weapons" if d.get("tt") == 6 else "weapons"].append(en)
            if so and d.get("tt") != 6:
                traits = picked_traits(G, it.get("hash"), so.values())
                if traits:
                    out["weapon_traits"][en] = traits
        elif d.get("it") == 2 and d.get("tt") == 6:
            out["exotics"].append(d.get("e") or d.get("n"))
    par = lo.get("parameters") or {}
    for h in par.get("mods") or []:
        d = G.items.get(str(h))
        slot = MOD_SLOT.get((d or {}).get("pc"))
        if slot:
            out["mods"][slot].append(d.get("e") or d.get("n"))
    au = par.get("artifactUnlocks") or {}
    if au.get("unlockedItemHashes"):                 # 옛 유물 체계의 해금 목록: 지금 유물 칸 구성과 견줄 수 없다
        out["old_artifact"] = {"season": au.get("seasonNumber"), "n": len(au["unlockedItemHashes"])}
    return out


def low(xs):
    return sorted(x.lower() for x in xs)


def compare(b, lo):
    """(ok, diff, na)"""
    ok, diff, na = [], [], []

    def put(k, cat, dim, same):
        if not dim:
            na.append(k)
        elif same:
            ok.append(k)
        else:
            diff.append({"k": k, "catalog": list(cat), "dim": list(dim)})

    for k in L.ABILITY_SLOTS:
        c, d = [b[k]] if b.get(k) else [], lo["parts"].get(k) or []
        put(k, c, d, low(c) == low(d))
    for k, kind in (("aspects", "aspect"), ("fragments", "fragment")):
        c, d = b.get(k) or [], lo["parts"].get(kind) or []
        put(k, c, d, low(c) == low(d))
    c = [x.get("en") for x in b.get("exotics") or [] if x.get("en")]
    put("exotics", c, lo["exotics"], set(low(lo["exotics"])) <= set(low(c)))
    for k in ("exotic_weapons", "weapons"):
        c = b.get(k) or []
        put(k, c, lo[k], set(low(lo[k])) <= set(low(c)))
    mods = b.get("mods") or {}
    for s in SLOTS:
        c, d = mods.get(s) or [], lo["mods"].get(s) or []
        put("mods." + s, c, d, low(c) == low(d))
    art = b.get("artifact") if isinstance(b.get("artifact"), dict) else {}
    c = [str(x) for x in art.get("perks") or []]
    put("artifact", c, lo["artifact"], low(c) == low(lo["artifact"]))
    return ok, diff, na


def verify_build(b, G, today, cache=None, log=print):
    """빌드 하나의 verify.dim 값과 weapon_traits(있으면)를 돌려준다."""
    results, traits = [], {}
    for sid, url in L.dim_share_ids(b):
        data, err = fetch(sid, cache)
        if err:
            results.append({"url": url, "ok": [], "diff": [], "error": f"공유 로드아웃을 받지 못했습니다 ({err})"})
            log(f"  {b['id']} {url}: {err}")
            continue
        lo = read_loadout(G, data)
        r = {"url": url}
        if lo["class"] is not None and lo["class"] != L.CLASS_NUM.get(b.get("class")):
            r.update(ok=[], diff=[], error="로드아웃의 직업이 빌드와 다릅니다")
        else:
            ok, diff, na = compare(b, lo)
            r.update(ok=ok, diff=diff, na=na)
            if lo.get("old_artifact") and "artifact" in na:
                oa = lo["old_artifact"]
                r["notes"] = [f"로드아웃에는 예전 유물 체계의 해금 목록(시즌 {oa['season']}, {oa['n']}개)만 있어 유물은 견주지 않았습니다."]
            for w, ts in lo["weapon_traits"].items():
                if w.lower() in {x.lower() for x in b.get("weapons") or []}:
                    traits.setdefault(w, ts)
        results.append(r)
    if not results:
        return None, {}
    best = min(results, key=lambda r: (bool(r.get("error")), len(r["diff"]), -len(r["ok"])))
    out = dict({"date": today}, **best)
    more = [r for r in results if r is not best]
    if more:
        out["more"] = more
    return out, traits


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="카탈로그에 기록하지 않는다")
    ap.add_argument("--only", action="append", help="이 빌드 id 만 (여러 번 줄 수 있다)")
    ap.add_argument("--cache", help="응답을 두고 다시 쓸 폴더")
    ap.add_argument("--catalog", default=L.CATALOG)
    ap.add_argument("--date", default=datetime.date.today().isoformat(), help="기록할 대조 날짜")
    a = ap.parse_args()
    M = L.load_manifest()
    if not M:
        sys.exit("슬림 매니페스트(data/manifest/web-ko-*.json)가 없습니다. 서버를 한 번 띄워 만든 뒤 다시 하세요.")
    G = L.Game(M)
    cat = L.read_catalog(a.catalog)
    n = same = differ = failed = 0
    keys = collections.Counter()
    for b in cat["builds"]:
        if not L.dim_share_ids(b) or (a.only and b["id"] not in a.only):
            continue
        v, traits = verify_build(b, G, a.date, a.cache)
        n += 1
        if v.get("error"):
            failed += 1
        elif v["diff"]:
            differ += 1
        else:
            same += 1
        for d in v["diff"]:
            keys[d["k"]] += 1
        print(f"{b['id']}: 일치 {len(v['ok'])} · 차이 {len(v['diff'])}" + (f" ({', '.join(d['k'] for d in v['diff'])})" if v["diff"] else "")
              + (f" · {v['error']}" if v.get("error") else "") + (f" · 다른 로드아웃 {len(v['more'])}개" if v.get("more") else ""))
        b["verify"] = dict(b.get("verify") or {}, dim=v)
        if traits:
            b["weapon_traits"] = dict(b.get("weapon_traits") or {}, **traits)
    print(f"\n대조한 빌드 {n}개: 차이 없음 {same} · 차이 있음 {differ} · 받지 못함 {failed}")
    if keys:
        print("차이 난 항목:", ", ".join(f"{k} {v}" for k, v in keys.most_common()))
    if a.check:
        print("--check: 카탈로그는 쓰지 않았습니다.")
    elif L.write_catalog(cat, a.catalog):
        print("저장:", a.catalog)
    else:
        print("바뀐 것이 없습니다.")


if __name__ == "__main__":
    main()
