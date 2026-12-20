"""무기 사용 기록 모으기 (PC 에서 손으로 실행. Render 에서는 돌리지 않는다).

  python destiny/web/tools/collect_usage.py --count 15000      새로 시작하거나 이어서 모으기
  python destiny/web/tools/collect_usage.py --new --count 5000 처음부터 다시

번지 공식 API 의 활동 결과 보고서(PGCR)를 최근 번호 범위에서 무작위로 뽑아 무기 해시 x 모드별 개수만 더한다.
초당 10건으로 제한하고 요청 제한 응답이 오면 쉬었다가 다시 한다. 중간에 끊겨도 같은 명령으로 이어진다.
결과: builds/usage.json (저장소에 올라가는 파일). 이어하기 상태: data/usage-state.json (올라가지 않음).
플레이어 이름·ID, 보고서 원본은 어디에도 저장하지 않는다.
"""
import argparse, concurrent.futures as cf, json, os, random, secrets, sys, threading, time, urllib.request

WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)
from d2 import bungie, manifest, usage   # noqa: E402

URL = "https://stats.bungie.net/Platform/Destiny2/Stats/PostGameCarnageReport/%d/"
STATE = os.path.join(bungie.DATA, "usage-state.json")
BATCH = 200


class Pace:
    """여러 스레드가 함께 쓰는 초당 요청 수 제한."""

    def __init__(self, rate):
        self.gap, self.next, self.lock = 1 / rate, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            t = max(self.next, time.monotonic())
            self.next = t + self.gap
        time.sleep(max(0, t - time.monotonic()))


def fetch(i, pace, key, tries=6):
    """보고서 하나. 없는 번호면 None, 계속 실패하면 'fail'. 제한 응답이면 번지가 말한 시간(최소 30초)만큼 쉰다."""
    for n in range(tries):
        while bungie.paused():
            time.sleep(min(5, bungie.paused() + .1))
        pace.wait()
        try:
            req = urllib.request.Request(URL % i, headers={"X-API-Key": key, "Accept-Encoding": "gzip", "User-Agent": "Mozilla/5.0"})
            j = json.loads(bungie._open(req, 30))
            code = j.get("ErrorCode")
            if code in bungie.THROTTLE_CODES:
                bungie._throttle(j.get("ThrottleSeconds"))
                continue
            return j.get("Response") if code == 1 else None
        except bungie.BungieError as e:
            if e.status == "Throttled":
                continue
            if e.status != "Network" and e.http < 500:
                return None
            if e.code and e.http != 503:          # DestinyPGCRNotFound 같은 확정 응답
                return None
        except ValueError:
            pass
        time.sleep(min(30, 2 ** n))
    return "fail"


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def latest_id():
    """이 PC 주인의 가장 최근 활동 번호 근처 (정확한 번호를 남기지 않게 무작위로 조금 앞당긴다)."""
    sys.path.insert(0, bungie.ROOT)
    import sync
    c = sync.cfg()
    t = sync.access_token(c)
    path = f"/Destiny2/{t['membership_type']}/Profile/{t['destiny_membership_id']}/?components=200"
    best = 0
    for cid in sync.api(c, path, t)["characters"]["data"]:
        h = sync.api(c, f"/Destiny2/{t['membership_type']}/Account/{t['destiny_membership_id']}/Character/{cid}/Stats/Activities/?count=1&mode=0", t)
        for a in h.get("activities") or []:
            best = max(best, int(a["activityDetails"]["instanceId"]))
    if not best:
        sys.exit("최근 활동이 없어 시작 번호를 정하지 못했습니다. --from-id 로 정해 주세요.")
    return best - secrets.randbelow(20000)


def publish(st):
    out = {"version": 1, "source": "Bungie API PostGameCarnageReport", "from": st["from"], "to": st["to"],
           "collected": st["collected"], "sampled": st["pos"], "reports": st["ok"], "skipped": st["other"],
           "missing": st["missing"], "modes": st["counts"]}
    save(usage.PATH, out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--count", type=int, default=15000, help="모을 보고서 번호 수 (합계)")
    ap.add_argument("--span", type=int, default=2_000_000, help="최근 몇 개 번호 안에서 뽑을지")
    ap.add_argument("--rate", type=float, default=10, help="초당 요청 수 (최대 10)")
    ap.add_argument("--from-id", type=int, default=0)
    ap.add_argument("--new", action="store_true", help="이어하지 않고 처음부터")
    a = ap.parse_args()
    if not 0 < a.rate <= 10 or not 0 < a.count <= a.span // 2:
        ap.error("--rate 는 0 초과 10 이하, --count 는 1 이상 --span 의 절반 이하")
    M = manifest.load()
    bucket_of = lambda h: (lambda d: d.get("b") if d.get("it") == 3 else None)(M["items"].get(str(h)) or {})
    p = bungie.platform("/Destiny2/Manifest/")["jsonWorldComponentContentPaths"]["ko"]["DestinyActivityModeDefinition"]
    table = usage.mode_table(json.loads(bungie.raw_get(bungie.BASE + p)))
    st = None
    if not a.new and os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
        print(f"이어서: {st['pos']}개부터", flush=True)
    if not st:
        st = {"base": a.from_id or latest_id(), "span": a.span, "seed": secrets.randbits(32), "pos": 0, "ok": 0, "other": 0,
              "missing": 0, "from": None, "to": None, "collected": None, "counts": usage.empty_counts()}
    # 같은 seed 면 늘 같은 순서라 pos 만 알면 겹치지 않고 이어진다
    order = _prefix(random.Random(st["seed"]), st["span"], a.count)
    pace, key = Pace(a.rate), bungie.cfg()["api_key"]
    os.makedirs(bungie.DATA, exist_ok=True)
    with cf.ThreadPoolExecutor(10) as ex:
        while st["pos"] < a.count:
            ids = [st["base"] - 1 - x for x in order[st["pos"]:min(a.count, st["pos"] + BATCH)]]
            res = list(ex.map(lambda i: fetch(i, pace, key), ids))
            if sum(r == "fail" for r in res) > len(ids) // 10:
                sys.exit("요청이 계속 실패해 멈춥니다. 나중에 같은 명령으로 이어서 하세요.")     # 이 묶음은 저장하지 않았다
            for r in res:
                if not isinstance(r, dict):
                    st["missing"] += 1
                    continue
                st["ok"] += 1
                if not usage.add_report(st["counts"], r, table, bucket_of):
                    st["other"] += 1
                    continue
                day = (r.get("period") or "")[:10]
                if day:
                    st["from"], st["to"] = min(st["from"] or day, day), max(st["to"] or day, day)
            st["pos"] += len(ids)
            st["collected"] = time.strftime("%Y-%m-%d")
            save(STATE, st)
            publish(st)
            if st["pos"] % 1000 < BATCH:
                print(st["pos"], {g: (c["matches"], c["entries"]) for g, c in st["counts"].items()}, flush=True)
    print("끝:", usage.PATH)


def _prefix(rng, span, n):
    """겹치지 않는 무작위 번호 n 개. n 을 늘려도 앞부분이 같다 (random.sample 은 n 이 바뀌면 순서가 달라질 수 있다)."""
    seen, out = set(), []
    while len(out) < n:
        x = rng.randrange(span)
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


if __name__ == "__main__":
    main()
