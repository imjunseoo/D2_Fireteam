"""빌드 조합별 무기 모으기 (PC 에서 손으로 실행. Render 에서는 돌리지 않는다). collect_usage.py 와 동시에 돌리지 말 것.

  python destiny/web/tools/collect_builds.py --minutes 60       새로 시작하거나 이어서 모으기
  python destiny/web/tools/collect_builds.py --new --minutes 60 처음부터 다시

1) 가장 최근 활동 결과 보고서(PGCR) 번호 범위에서 무작위로 보고서를 뽑고
2) 무기 처치가 기록된 참가자의 공개 장착 상태(컴포넌트 205 장착, 305 소켓)를 바로 읽어
3) 직업 x 하위 직업 x 경이 방어구 -> 무기·특성 개수만 더한다.
갬빗은 드물어서, 갬빗 참가자의 최근 갬빗 경기 목록으로 표본을 늘린다 (자주 하는 사람이 더 많이 뽑히는 치우침이 있다).

플레이어 이름·ID·캐릭터 ID, 응답 원본은 메모리에서만 쓰고 디스크에 남기지 않는다 (이어하기 파일에도 없다).
그래서 이어서 돌리면 앞 실행에서 센 사람이 다시 세어질 수 있다. 한 번 실행 안에서는 모드별로 한 캐릭터를 한 번만 센다.
"""
import argparse, concurrent.futures as cf, datetime as dt, json, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect_usage import Pace, fetch, latest_id, save   # noqa: E402
from d2 import bungie, manifest, usage                    # noqa: E402

STATE = os.path.join(bungie.DATA, "usage-builds-state.json")
PER_ROUND = {"pve": 300, "crucible": 250, "gambit": 200}   # 한 바퀴에 읽을 프로필 수
REPORTS = 400


def platform(path, pace, tries=2, timeout=20):
    """읽기 전용 공개 조회 (로그인 토큰 없이). 실패하면 None."""
    for n in range(tries):
        while bungie.paused():
            time.sleep(min(5, bungie.paused() + .1))
        pace.wait()
        try:
            return bungie.platform(path, timeout=timeout)
        except bungie.BungieError as e:
            if e.status not in ("Network", "Throttled") and e.http < 500:
                return None
        except (OSError, ValueError):
            pass
        time.sleep(1 + n)
    return None


def newest(ex, pace, key, start):
    """지금 나와 있는 가장 큰 보고서 번호 근처를 찾는다 (두 배씩 넓힌 뒤 이분 탐색)."""
    alive = lambda i: any(isinstance(r, dict) for r in ex.map(lambda x: fetch(x, pace, key, 2), [i - k * 37 for k in range(4)]))
    if not alive(start):
        sys.exit("시작 번호의 보고서를 읽지 못했습니다. 나중에 다시 하세요.")
    lo, step = start, 20000
    while alive(lo + step):
        lo, step = lo + step, step * 2
    hi = lo + step
    while hi - lo > 1000:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if alive(mid) else (lo, mid)
    return lo


def ended(r, e):
    """참가자가 경기를 마친 시각 (epoch)."""
    t = dt.datetime.fromisoformat(r["period"].replace("Z", "+00:00")).timestamp()
    v = lambda k: ((e.get("values") or {}).get(k) or {}).get("basic", {}).get("value") or 0
    return t + v("startSeconds") + v("timePlayedSeconds")


def people(r):
    """보고서 -> [(계정 종류, 계정 ID, 캐릭터 ID, 기록된 무기들, 끝난 시각)] (메모리에서만 쓴다)."""
    out = []
    for e in r.get("entries") or []:
        u = (e.get("player") or {}).get("destinyUserInfo") or {}
        ws = [w["referenceId"] for w in (e.get("extended") or {}).get("weapons") or [] if w.get("referenceId")]
        if ws and u.get("membershipId") and u.get("membershipType"):
            out.append((u["membershipType"], u["membershipId"], e["characterId"], ws, ended(r, e)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--minutes", type=float, default=60, help="이번 실행에서 모을 시간(분)")
    ap.add_argument("--rate", type=float, default=10, help="초당 요청 수 (최대 10)")
    ap.add_argument("--window", type=int, default=40000, help="가장 최근 몇 개 번호 안에서 뽑을지")
    ap.add_argument("--hours", type=float, default=6, help="갬빗 경기 목록에서 몇 시간 안의 경기까지 쓸지")
    ap.add_argument("--from-id", type=int, default=0)
    ap.add_argument("--new", action="store_true")
    a = ap.parse_args()
    if not 0 < a.rate <= 10:
        ap.error("--rate 는 0 초과 10 이하")
    M = manifest.load()
    p = bungie.platform("/Destiny2/Manifest/")["jsonWorldComponentContentPaths"]["ko"]["DestinyActivityModeDefinition"]
    table = usage.mode_table(json.loads(bungie.raw_get(bungie.BASE + p)))
    st = {"from": None, "to": None, "collected": None, "reports": 0, "counts": usage.empty_builds()}
    if not a.new and os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
        print("이어서 모읍니다", flush=True)
    pace, key = Pace(a.rate), bungie.cfg()["api_key"]
    top = a.from_id or latest_id()
    seen_r, seen_p, asked = set(), {g: set() for g in usage.GROUPS}, set()
    stop = time.time() + a.minutes * 60
    with cf.ThreadPoolExecutor(8) as ex:
        while time.time() < stop:
            top = newest(ex, pace, key, top)
            ids = [i for i in {top - random.randrange(a.window) for _ in range(REPORTS)} if i not in seen_r]
            found = {g: [] for g in usage.GROUPS}

            def take(ids):
                seen_r.update(ids)
                for r in ex.map(lambda i: fetch(i, pace, key, 3), ids):
                    if isinstance(r, dict):
                        st["reports"] += 1
                        g = usage.group_of(r.get("activityDetails") or {}, table)
                        if g:
                            found[g] += people(r)
                            day = r["period"][:10]
                            st["from"], st["to"] = min(st["from"] or day, day), max(st["to"] or day, day)

            take(ids)
            for _ in range(2):        # 갬빗 참가자 -> 그 사람의 최근 갬빗 경기 -> 그 참가자들
                ask = [x for x in found["gambit"] if x[2] not in asked][:40]
                asked.update(x[2] for x in ask)
                more = set()
                for h in ex.map(lambda x: platform(f"/Destiny2/{x[0]}/Account/{x[1]}/Character/{x[2]}/Stats/Activities/?mode=64&count=10", pace), ask):
                    for act in (h or {}).get("activities") or []:
                        t = dt.datetime.fromisoformat(act["period"].replace("Z", "+00:00")).timestamp()
                        if time.time() - t < a.hours * 3600:
                            more.add(int(act["activityDetails"]["instanceId"]))
                take([i for i in more if i not in seen_r])

            for g in usage.GROUPS:
                c, todo = st["counts"][g], []
                random.shuffle(found[g])
                for x in sorted(found[g], key=lambda x: -x[4]) if g == "gambit" else found[g]:
                    if x[2] not in seen_p[g] and len(todo) < PER_ROUND[g]:
                        seen_p[g].add(x[2])
                        todo.append(x)

                def load(x):
                    r = platform(f"/Destiny2/{x[0]}/Profile/{x[1]}/Character/{x[2]}/?components=205,305", pace)
                    return x, r, time.time()

                for x, r, now in ex.map(load, todo):
                    c["tried"] += 1
                    if r is None:
                        c["failed"] += 1
                    elif usage.add_loadout(c, usage.read_loadout(r, M), x[3], M):
                        c["delay"] += max(0, round((now - x[4]) / 60))
            st["collected"] = time.strftime("%Y-%m-%d")
            save(STATE, st)
            save(usage.BUILD_PATH, {"version": 1, "source": "Bungie API PostGameCarnageReport + Character(205,305)", "from": st["from"],
                                    "to": st["to"], "collected": st["collected"], "reports": st["reports"], "modes": usage.publishable(st["counts"])})
            print(time.strftime("%H:%M"), st["reports"], {g: [c[k] for k in ("tried", "failed", "private", "changed", "odd", "counted")] for g, c in st["counts"].items()}, flush=True)
    print("끝:", usage.BUILD_PATH)


if __name__ == "__main__":
    main()
