"""DIM 커뮤니티 위시리스트(voltron)로 무기 롤 판정.

출처: https://github.com/48klocs/dim-wish-list-sources (voltron.txt, 공개 파일)
강화 특성 -> 기본 특성 대응표: DestinyItemManager/d2-additional-info (공개 파일)
저장: destiny/web/data/wishlist/  (voltron.txt, trait-to-enhanced-trait.json)
"""
import contextlib, json, os, re, threading, time
from . import bungie

DIR = os.path.join(bungie.DATA, "wishlist")
SRC = "https://raw.githubusercontent.com/48klocs/dim-wish-list-sources/master/voltron.txt"
T2E = "https://raw.githubusercontent.com/DestinyItemManager/d2-additional-info/master/output/trait-to-enhanced-trait.json"
TXT = os.path.join(DIR, "voltron.txt")
T2E_PATH = os.path.join(DIR, "trait-to-enhanced-trait.json")
MAX_AGE = 7 * 86400
WILDCARD = "-69420"
PREP_MAX = 1500       # prepared() 캐시에 두는 무기 수 (무기 하나에 100KB 안팎)
# 추천 메모의 걸작 표기: "Recommended MW: Handling or Stability", "MW - Reload", "Masterwork: Range" 등
MW_WORDS = {"reload speed": "reload", "reload": "reload", "handling": "handling", "stability": "stability", "range": "range",
            "charge time": "charge_time", "draw time": "draw_time", "accuracy": "accuracy", "blast radius": "blast_radius",
            "velocity": "projectile_speed", "projectile speed": "projectile_speed", "impact": "damage",
            "shield duration": "shield_duration", "persistence": "persistence", "heat efficiency": "heat_efficiency",
            "vent speed": "vent_speed"}
_MW = "|".join(sorted(MW_WORDS, key=len, reverse=True))
MW_NOTE = re.compile(rf"\b(?:mw|masterwork)\s*[:\-]\s*((?:{_MW})\b(?:(?:\s*(?:/|,|>|\bor\b|\band\b)\s*)+(?:{_MW})\b)*)", re.I)


def masterwork_keys(note):
    """메모 한 줄에서 추천 걸작 능력치 (적힌 순서, 없으면 빈 목록)."""
    m = MW_NOTE.search(note or "")
    return list(dict.fromkeys(MW_WORDS[w.lower()] for w in re.findall(_MW, m[1], re.I))) if m else []


LINE = re.compile(r"dimwishlist:item=(-?\d+)&perks=([\d,]*)(?:#notes:(.*))?")
TRAIT_PC = ("frames",)
# 무기 1·2열 부품의 종류 (plugCategoryIdentifier). 같은 묶음이면 같은 열로 본다
PART_GROUP = {"barrels": 1, "scopes": 1, "tubes": 1, "blades": 1, "bowstrings": 1, "hafts": 1,
              "magazines": 2, "magazines_gl": 2, "batteries": 2, "guards": 2, "arrows": 2}


class Wishlist:
    def __init__(self, items):
        self.items = items            # 슬림 매니페스트 items
        self.raw = {}                 # itemHash(str) -> [(perks str, note id)]
        self.notes = []
        self.title = ""
        self.loaded_at = 0
        self.count = 0
        self._prep = {}
        self._canon = {}
        self._lock = threading.Lock()
        self.pair_n = {}              # (무기 종류, 특성a, 특성b) -> 그 조합을 추천 롤로 가진 무기 수
        self.trait_n = {}             # (무기 종류, 특성) -> 무기 수
        self.known = set()            # 위시리스트 어딘가에 나온 특성
        self.type_n = {}              # 무기 종류 -> 위시리스트에 있는 무기 수

    # ---------- 불러오기 ----------
    def ensure_files(self, log=print):
        os.makedirs(DIR, exist_ok=True)
        for url, path in ((SRC, TXT), (T2E, T2E_PATH)):
            stale = not os.path.exists(path) or time.time() - os.path.getmtime(path) > MAX_AGE
            if not stale:
                continue
            try:
                log(f"[wishlist] 내려받는 중: {os.path.basename(path)}")
                body = bungie.raw_get(url, timeout=120)
                if len(body) < 1000:
                    raise bungie.BungieError("Short", "파일이 너무 작음")
                with open(path + ".tmp", "wb") as f:
                    f.write(body)
                os.replace(path + ".tmp", path)
            except bungie.BungieError as e:
                log(f"[wishlist] 내려받기 실패({e.status}) - " +
                    ("저장된 파일 사용" if os.path.exists(path) else "위시리스트 없이 진행"))

    def load(self, log=print):
        self.ensure_files(log)
        raw, notes, note_ix = {}, [], {}
        count = 0
        if os.path.exists(TXT):
            block = None
            with open(TXT, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("dimwishlist:"):
                        m = LINE.match(line)
                        if not m or not m.group(2):
                            continue
                        note = (m.group(3) or block or "").strip()
                        ni = -1
                        if note:
                            ni = note_ix.get(note)
                            if ni is None:
                                ni = note_ix[note] = len(notes)
                                notes.append(note)
                        raw.setdefault(m.group(1), []).append((m.group(2), ni))
                        count += 1
                    elif line.startswith("//notes:"):
                        block = line[8:]
                    elif not line.strip():
                        block = None
                    elif line.startswith("title:") and not self.title:
                        self.title = line[6:].strip()
        # 강화 특성 -> 기본 특성
        canon = {}
        try:
            with open(T2E_PATH, encoding="utf-8") as f:
                for base, enh in json.load(f).items():
                    canon[int(enh)] = int(base)
        except (OSError, ValueError):
            pass
        # 같은 이름의 특성(재출시판·강화판)은 하나로 본다
        groups = {}
        for h, d in self.items.items():
            if d.get("pc") in ("frames", "origins") and d.get("n"):
                groups.setdefault((d["pc"], d["n"]), []).append(int(h))
        for hs in groups.values():
            if len(hs) > 1:
                root = min(canon.get(h, h) for h in hs)
                for h in hs:
                    canon[h] = root
        with self._lock:
            self.raw, self.notes, self._canon, self._prep = raw, notes, canon, {}
            self.count, self.loaded_at = count, time.time()
        self._build_trends()
        log(f"[wishlist] 롤 {count}개, 무기 {len(raw)}종")

    def _build_trends(self):
        """무기 종류별로 어떤 특성·특성 조합이 추천 롤에 자주 나오는지 센다 (위시리스트에 없는 무기의 '추정' 판정용)."""
        pair, single, known, types = {}, {}, set(), {}
        tcache = {}

        def traits_of(perks):
            t = tcache.get(perks)
            if t is None:
                t = tcache[perks] = tuple(sorted({self.canon(int(x)) for x in perks.split(",")
                                                  if x and self._is_trait(int(x))}))
            return t

        for key, rolls in self.raw.items():
            d = self.items.get(key)
            if not d or d.get("it") != 3:
                continue
            st, name = d.get("st"), d.get("n")
            types.setdefault(st, set()).add(name)
            for ts in {traits_of(perks) for perks, _ in rolls}:
                for a in ts:
                    single.setdefault((st, a), set()).add(name)
                    known.add(a)
                for i, a in enumerate(ts):
                    for b in ts[i + 1:]:
                        pair.setdefault((st, a, b), set()).add(name)
        self.pair_n = {k: len(v) for k, v in pair.items()}
        self.trait_n = {k: len(v) for k, v in single.items()}
        self.known = known
        self.type_n = {k: len(v) for k, v in types.items()}

    def estimate(self, item_hash, sockets, tier=0):
        """위시리스트에 없는 무기의 추정 판정. 같은 종류 무기의 추천 경향만 근거로 삼는다.

        돌려주는 값은 judge() 와 같은 모양이지만 항상 est=1 이 붙는다 (위시리스트 일치가 아님).
        """
        d = self.items.get(str(item_hash)) or {}
        st = d.get("st")
        name = lambda h: (self.items.get(str(h)) or {}).get("n") or str(h)
        cols, enhanced, origin = [], 0, None
        for ph, opts in sockets:
            pd = self.items.get(str(ph)) or {}
            if pd.get("pc") == "origins":
                origin = ph
            if pd.get("pc") not in TRAIT_PC:
                continue
            if pd.get("tt") == 3:
                enhanced += 1
            cols.append([(self.canon(h), h, h == ph) for h in [ph] + list(opts) if self._is_trait(h)])
        facts = []
        if tier:
            facts.append(f"티어 {tier}")
        if enhanced:
            facts.append(f"강화된 속성 {enhanced}개")
        if origin:
            facts.append(f"기원 특성 {name(origin)}")
        fact_line = ", ".join(facts)
        out = {"est": 1, "full": False, "tags": [], "notes": [], "hit": [], "rec": []}
        flat = [t for col in cols for t in col]
        if not flat:
            out.update(g="na", r=["추천 롤 목록에 없는 무기", "특성 정보 없음"])
            return out
        best_pair = None
        for i, ca in enumerate(cols):
            for cb in cols[i + 1:]:
                for a in ca:
                    for b in cb:
                        n = self.pair_n.get((st,) + tuple(sorted((a[0], b[0]))), 0)
                        k = (n, a[2] + b[2])
                        if n and (best_pair is None or k > best_pair[0]):
                            best_pair = (k, a, b, n)
        singles = sorted(((self.trait_n.get((st, c), 0), on, h) for c, h, on in flat), reverse=True)
        top_n, _, top_h = singles[0]
        kind = d.get("t") or "무기"
        rec = sorted({h for n, _, h in singles if n >= 5})
        W = max(self.type_n.get(st, 0), 1)
        lift = 0
        if best_pair:
            _, a, b, n = best_pair
            na_, nb_ = self.trait_n.get((st, a[0]), 1), self.trait_n.get((st, b[0]), 1)
            lift = n * W / (na_ * nb_)
            line = f"{name(a[1])}+{name(b[1])}: 다른 {kind} {n}/{W}종의 추천 롤에 함께 있음 (연계 지수 {lift:.1f})"
        if best_pair and best_pair[3] >= 5 and lift >= 1.5:
            out.update(g="great", hit=[a[1], b[1]], r=[line, "추정 판정은 총열·탄창 검증이 없어 최고 준갓롤"])
        elif best_pair and best_pair[3] >= 3:
            out.update(g="ok", hit=[a[1], b[1]], r=[line + ("" if lift >= 1.5 else ", 따로따로 인기일 뿐 연계는 약함")])
        elif top_n >= 5:
            out.update(g="meh", hit=[top_h], r=[f"{name(top_h)}: 다른 {kind} {top_n}종의 추천 롤에 있음 (연계 조합 없음)"])
        elif all(c in self.known for c, _, _ in flat):
            out.update(g="trash", r=[f"다른 {kind}의 추천 롤에 거의 없는 특성 조합"])
        else:
            out.update(g="na", r=["추천 롤 목록에 없는 무기", "위시리스트에 근거가 없는 특성이라 판단 보류"])
        if best_pair and out["g"] in ("great", "ok"):
            need = [x[1] for x in (a, b) if not x[2]]
            if need:
                out["swap"] = need
                out["r"].append("선택 필요: " + ", ".join(name(h) for h in need))
        out["rec"] = rec
        if out["g"] != "na":
            out["r"].append("위시리스트에 없는 무기라 같은 종류 무기의 추천 경향으로 추정")
        if fact_line:
            out["r"].append(fact_line)
        return out

    def canon(self, h):
        return self._canon.get(h, h)

    def _is_trait(self, h):
        return (self.items.get(str(h)) or {}).get("pc") in TRAIT_PC

    @contextlib.contextmanager
    def transient(self):
        """이 구간에서 새로 준비한 항목은 구간이 끝날 때 캐시에서 지운다.

        무기 파밍 카드는 대체 후보와 그 판본들까지 수백 종을 한 번씩만 훑는다. 결과(조합·메모 수)는 부르는 쪽이 따로
        기억하므로 준비한 롤 목록을 남겨 둘 이유가 없다 (남기면 빌드 목록을 훑는 것만으로 캐시가 100MB 넘게 는다).
        다른 스레드가 같은 구간에 준비한 항목이 함께 지워질 수 있지만 다음에 다시 준비될 뿐이다.
        """
        with self._lock:
            before = set(self._prep)
        try:
            yield
        finally:
            with self._lock:
                for k in [k for k in self._prep if k not in before]:
                    del self._prep[k]

    def prepared(self, item_hash):
        """item_hash 에 해당하는 롤 목록 (lazy). 캐시는 PREP_MAX 개까지만 둔다 (넘으면 먼저 넣은 것부터 버린다)."""
        key = str(item_hash)
        with self._lock:
            p = self._prep.get(key)
            if p is not None:
                return p
            rolls, seen = [], set()
            for src, trash in ((key, False), ("-" + key, True), (WILDCARD, False)):
                for perks, ni in self.raw.get(src, ()):
                    orig = [int(x) for x in perks.split(",") if x]
                    ps = frozenset(self.canon(x) for x in orig)
                    k = (ps, ni, trash)
                    if k in seen:
                        continue
                    seen.add(k)
                    traits = frozenset(self.canon(x) for x in orig if self._is_trait(x))
                    rolls.append({"perks": ps, "traits": traits, "note": ni, "trash": trash})
            p = {"rolls": rolls, "all": frozenset().union(*[r["perks"] for r in rolls if not r["trash"]]) if rolls else frozenset()}
            self._prep[key] = p
            while len(self._prep) > PREP_MAX:
                del self._prep[next(iter(self._prep))]
            return p

    # ---------- 걸작 추천 ----------
    def _mw_notes(self, key):
        """무기 하나의 추천 메모에서 걸작 능력치: [(용도 집합, [능력치 키])] (메모마다 한 번)."""
        out = []
        for ni in {n for _, n in self.raw.get(str(key)) or [] if n >= 0}:
            keys = masterwork_keys(self.notes[ni])
            if keys:
                out.append((self.tags(ni) & {"PvE", "PvP"}, keys))
        return out

    @staticmethod
    def _mw_count(rows, mode):
        rows = [keys for tags, keys in rows if not tags or mode in tags]     # 용도 표시가 없는 메모는 양쪽에 센다
        c = {}
        for keys in rows:
            for k in keys:
                c[k] = c.get(k, 0) + 1
        return c, len(rows)

    def masterwork(self, item_hash, mode):
        """(능력치별 추천 메모 수, 메모 수). 걸작을 적은 메모가 없으면 ({}, 0)."""
        return self._mw_count(self._mw_notes(item_hash), mode)

    def masterwork_trend(self, type_name, mode):
        """같은 종류 무기 전체의 걸작 추천 경향 (처음 부를 때 한 번 센다)."""
        if getattr(self, "_mw_at", None) != self.loaded_at:
            tr = {}
            for key in self.raw:
                d = self.items.get(key)
                if d and d.get("it") == 3:
                    rows = self._mw_notes(key)
                    for m in ("PvE", "PvP"):
                        c, n = self._mw_count(rows, m)
                        t = tr.setdefault((d.get("t"), m), [{}, 0])
                        t[1] += n
                        for k, v in c.items():
                            t[0][k] = t[0].get(k, 0) + v
            self._mw_trend, self._mw_at = tr, self.loaded_at
        return tuple(self._mw_trend.get((type_name, mode)) or ({}, 0))

    # ---------- 판정 ----------
    def tags(self, ni):
        if ni < 0:
            return set()
        n = self.notes[ni]
        low = n.lower()
        out = set()
        head = low[:260]
        m = re.search(r"\|tags:([\w,+\- ]+)", low)
        if m:
            head = m.group(1)
        if "pve" in head:
            out.add("PvE")
        if "pvp" in head:
            out.add("PvP")
        if re.search(r"\bgod\b|-god\b", head):
            out.add("god")
        return out

    def note_text(self, ni, limit=260):
        if ni < 0:
            return None
        n = re.sub(r"\|tags:.*$", "", self.notes[ni]).strip()
        return n if len(n) <= limit else n[:limit].rsplit(" ", 1)[0] + " ..."

    @staticmethod
    def _fits(perks, cols):
        """perks 를 소켓(열)마다 하나씩 골라 모두 끼울 수 있는지. cols: [canon 집합] (열 단위)."""
        perks = sorted(perks, key=lambda c: sum(c in col for col in cols))
        used = [False] * len(cols)

        def go(i):
            if i == len(perks):
                return True
            for j, col in enumerate(cols):
                if not used[j] and perks[i] in col:
                    used[j] = True
                    if go(i + 1):
                        return True
                    used[j] = False
            return False
        return go(0)

    def _pairs(self, p):
        """이 무기의 '특성 2개 조합' -> 그 조합을 추천한 큐레이터(노트) 집합. (lazy, prepared 캐시에 저장)"""
        if "pairs" in p:
            return p
        pairs, spec, notes = {}, {}, set()
        for r in p["rolls"]:
            if r["trash"] or len(r["traits"]) < 2:
                continue
            notes.add(r["note"])
            ts = sorted(r["traits"])
            for i, a in enumerate(ts):
                for b in ts[i + 1:]:
                    pairs.setdefault((a, b), set()).add(r["note"])
                    if r["perks"] - r["traits"]:          # 총열·탄창까지 지정한 롤
                        spec[(a, b)] = True
        p.update(pairs=pairs, spec=spec, n_notes=len(notes))
        return p

    def _strength(self, p, pair):
        """특성 조합 하나의 지지도: (연계 조합인지, 추천한 큐레이터 수, 갓롤 표기 여부). p 는 _pairs() 를 거친 것."""
        ns = p["pairs"].get(pair) or set()
        god = any("god" in self.tags(n) for n in ns)
        sup = len(ns)
        # 연계 조합: 서로 다른 큐레이터 2명 이상이 같은 조합을 추천하고, 갓롤 표기가 있거나 30% 이상이 동의
        strong = sup >= 2 and (god or sup / max(p["n_notes"], 1) >= 0.3)
        return strong, sup, god

    @staticmethod
    def _perk_sup(p):
        """특성 하나 -> 그 특성을 추천 롤(쓰레기 롤 제외)에 넣은 큐레이터 수. 동점 조합을 줄 세울 때 쓴다."""
        per = {}
        for r in p["rolls"]:
            if not r["trash"]:
                for c in r["perks"]:
                    per.setdefault(c, set()).add(r["note"])
        return {c: len(ns) for c, ns in per.items()}

    def top_rolls(self, item_hash, mode=None, limit=3):
        """이 무기의 추천 특성 조합(3·4열)을 지지가 많은 순으로. 집계는 judge() 와 같은 것을 쓴다.

        mode 가 "PvE"/"PvP" 이면 그 용도로 표기된 조합(또는 용도 표기가 없는 조합)을 앞에 둔다.
        돌려주는 값: [{"pair": [특성 해시 둘], "sup": 추천 큐레이터 수, "of": 전체 큐레이터 수, "god", "strong", "tags"}]
        위시리스트에 없는 무기는 빈 목록.
        """
        p = self.prepared(item_hash)
        if not p["rolls"]:
            return []
        # 같은 지지도끼리는 두 특성 각각을 추천 롤에 넣은 큐레이터 수의 합으로 줄 세운다 (해시값 순서로 정하지 않는다)
        per = self._perk_sup(p)
        p = self._pairs(p)
        rows = []
        for pair, ns in p["pairs"].items():
            strong, sup, god = self._strength(p, pair)
            tags = set()
            for n in ns:
                tags |= self.tags(n)
            tags.discard("god")
            fits = not mode or mode in tags or not tags
            psup = sum(per.get(c, 0) for c in pair)
            rows.append(((fits, strong, sup, god, psup), pair, {"pair": list(pair), "sup": sup, "of": p["n_notes"], "god": god,
                                                                 "strong": strong, "tags": sorted(tags), "psup": psup}))
        rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
        return [r[2] for r in rows[:limit]]

    def _line_order(self, item_hash, perks):
        """특성들을 위시리스트 줄에 적힌 순서(대개 열 순서)로. 어느 열인지 알 수 없을 때만 쓴다."""
        want = set(perks)
        for src in (str(item_hash), WILDCARD):
            for line, _ in self.raw.get(src, ()):
                seq = [self.canon(int(x)) for x in line.split(",") if x]
                if want <= set(seq):
                    return sorted(want, key=seq.index)
        return sorted(want)

    def compare_top(self, item_hash, sockets, mode=None):
        """보유한 롤을 '1위 롤'과 열 단위로 비교한다.

        1위 롤 = top_rolls() 의 첫 번째 특성 조합(3·4열) + 그 조합을 담은 추천 롤이 지정한 총열·탄창.
        같은 조합에 총열·탄창 지정이 여러 가지면 judge() 처럼 내 장비와 가장 가까운 줄 하나를 고른다
        (열마다 따로 고르면 한 줄에 없는 조합을 '일치'로 보게 되어 판정과 어긋난다).
        sockets: [(plugged, [options])] 무기 특성 열 (총열, 탄창, 특성, 특성, 기원 ...).
        돌려주는 값: 위시리스트에 없는 무기는 None, 있으면
          {"pair","sup","of","god","strong","tags", "spec": 총열·탄창 지정이 있는지,
           "cols": [{"mine", "opts", "kind", "want": 해시 또는 None, "st": "match"|"avail"|"diff"|"none"}],
           "n": 1위 롤이 지정한 칸 수, "match": 지금 일치, "avail": 바꿔 끼우면 일치,
           "mine": 지금 끼운 특성 조합의 순위 {"rank","of","sup","pair"} (추천 조합이 아니면 None)}
        """
        tops = self.top_rolls(item_hash, mode, 10 ** 6)
        if not tops:
            return None
        p = self._pairs(self.prepared(item_hash))
        cols = []
        for ph, opts in sockets:
            have = {}
            for h in [ph] + list(opts):
                if h:
                    have.setdefault(self.canon(h), h)
            kind = next(((self.items.get(str(h)) or {}).get("pc") for h in [ph] + list(opts) if h), None) or ""
            cols.append({"mine": ph, "opts": [h for h in opts if h and h != ph], "kind": kind, "have": have,
                         "on": self.canon(ph) if ph else None, "want": None})
        plugged = {c["on"] for c in cols if c["on"]}
        avail = set().union(*[set(c["have"]) for c in cols]) if cols else set()
        # 지지가 똑같은 1위가 여럿이면 그중 내 장비와 가장 가까운 조합을 1위로 든다
        level = lambda t: (not mode or mode in t["tags"] or not t["tags"], t["strong"], t["sup"], t["god"])
        tied = [t for t in tops if level(t) == level(tops[0])]
        top = max(tied, key=lambda t: (len(set(t["pair"]) & plugged), len(set(t["pair"]) & avail)))
        pair = tuple(top["pair"])
        # 지금 끼운 특성 조합이 추천 조합 가운데 몇 위인지 (같은 지지는 같은 순위)
        mine = next((t for t in tops if set(t["pair"]) <= plugged), None)
        rank = None
        if mine:
            rank = {"rank": 1 + sum(1 for t in tops if level(t) > level(mine)), "of": len(tops), "sup": mine["sup"],
                    "pair": mine["pair"]}
        colsets = [set(c["have"]) for c in cols]
        specd = [r for r in p["rolls"] if not r["trash"] and set(pair) <= r["traits"] and r["perks"] - r["traits"]]
        sup = {}
        for r in specd:
            sup.setdefault(r["perks"], set()).add(r["note"])
        best = max(specd, key=lambda r: (self._fits(r["perks"], colsets), len(r["perks"] & plugged), len(r["perks"] & avail),
                                         len(sup[r["perks"]]), -len(r["perks"]), sorted(r["perks"])), default=None)
        want = set(best["perks"]) if best else set(pair)

        # 어느 열의 것인지: 내 장비의 그 열에 있으면 그 열, 없으면 종류가 같은 빈 열
        left = set(want)
        for c in sorted(want & avail, key=lambda c: (sum(c in s for s in colsets), c)):
            col = next((x for x in cols if x["want"] is None and c in x["have"]), None)
            if col:
                col["want"] = col["have"][c]
                left.discard(c)
        pc = lambda c: (self.items.get(str(c)) or {}).get("pc") or ""
        for c in self._line_order(item_hash, [c for c in left if pc(c) in TRAIT_PC]):
            col = next((x for x in cols if x["want"] is None and x["kind"] in TRAIT_PC), None)
            if col:
                col["want"] = c
        for c in sorted(c for c in left if pc(c) not in TRAIT_PC):
            col = next((x for x in cols if x["want"] is None and x["kind"] == pc(c)), None) or \
                next((x for x in cols if x["want"] is None and x["kind"] not in TRAIT_PC and PART_GROUP.get(x["kind"])
                      and PART_GROUP.get(x["kind"]) == PART_GROUP.get(pc(c))), None)
            if col:
                col["want"] = c
        out = []
        for col in cols:
            w = col["want"]
            if w is None:
                # 기원 특성 등은 1위 롤이 지정했을 때만 비교한다. 총열·탄창·특성 열은 "지정 없음"으로 남긴다
                if not (col["kind"] in TRAIT_PC or PART_GROUP.get(col["kind"])):
                    continue
                st = "none"
            elif self.canon(w) == col["on"]:
                st = "match"
            elif self.canon(w) in col["have"]:
                st = "avail"
            else:
                st = "diff"
            out.append({"mine": col["mine"], "opts": col["opts"], "kind": col["kind"], "want": w, "st": st})
        n = sum(1 for c in out if c["st"] != "none")
        return dict(top, spec=bool(best), cols=out, n=n, match=sum(1 for c in out if c["st"] == "match"),
                    avail=sum(1 for c in out if c["st"] == "avail"), mine=rank)

    def judge(self, item_hash, sockets):
        """sockets: [(plugged_hash, [option_hashes])] (무기 특성 소켓, 열 단위).

        등급 (위에서부터 엄격):
          god   갓롤    — 3·4열 특성 조합을 여러 큐레이터가 추천(또는 갓롤 표기)한 '연계 조합'이고,
                          총열·탄창까지 추천 롤과 전부 일치 (모든 퍽이 열마다 동시에 끼워질 수 있어야 함)
          great 준갓롤  — 연계 조합은 맞지만 총열·탄창이 추천과 다름
          ok    쓸만함  — 특성 조합이 큐레이터 1명의 추천 롤에만 있음
          meh   애매    — 추천 특성이 하나뿐 (조합 연계 없음)
          trash 분해    — 비추천 롤과 일치, 또는 추천 특성 없음
        돌려주는 값: {"g", "full", "r": [이유], "tags", "notes", "hit", "rec", "swap", "sup"}
        """
        p = self.prepared(item_hash)
        name = lambda h: (self.items.get(str(h)) or {}).get("n") or str(h)
        if not p["rolls"]:
            return {"g": "na", "r": ["추천 롤 목록에 없는 무기"]}
        p = self._pairs(p)
        cols, tcols, plugged, by_canon = [], [], set(), {}
        for ph, opts in sockets:
            col = set()
            for h in [ph] + list(opts):
                if h:
                    c = self.canon(h)
                    col.add(c)
                    by_canon.setdefault(c, h)
            if ph:
                plugged.add(self.canon(ph))
            cols.append(col)
            if any(self._is_trait(h) for h in [ph] + list(opts) if h):
                tcols.append(col)
        avail = set().union(*cols) if cols else set()
        rec = sorted(by_canon[c] for c in avail if c in p["all"])
        out = {"rec": rec}
        good = [r for r in p["rolls"] if not r["trash"]]
        trash = [r for r in p["rolls"] if r["trash"] and self._fits(r["perks"], cols)]
        strength = lambda pair: self._strength(p, pair)
        per = self._perk_sup(p)

        # 열이 다른 특성 2개 조합 후보 (한 열에서 둘을 고르는 불가능한 조합은 제외)
        cands = []
        for i, ca in enumerate(tcols):
            for cb in tcols[i + 1:]:
                for a in ca:
                    for b in cb:
                        if a == b:
                            continue
                        pair = tuple(sorted((a, b)))
                        if pair in p["pairs"]:
                            st, sup, god = strength(pair)
                            # 같은 지지도면 내 장비와 겹치는 것, 그다음 각 특성의 큐레이터 수 합 (해시값 순서로 정하지 않는다)
                            cands.append(((st, sup, len(set(pair) & plugged), sum(per.get(c, 0) for c in pair)), pair, sup, god))
        cands.sort(key=lambda x: x[0], reverse=True)

        def finish(g, pair, reasons, rs, is_full=False, extra=()):
            tags, notes = set(), []
            for r in rs[:40]:
                tags |= self.tags(r["note"])
            for r in rs[:8]:
                t = self.note_text(r["note"])
                if t and t not in notes and len(notes) < 2:
                    notes.append(t)
            hit = set(pair) | set(extra)
            out.update(g=g, full=is_full, r=reasons, tags=sorted(tags - {"god"}), god="god" in tags,
                       notes=notes, hit=sorted(by_canon[c] for c in hit if c in by_canon))
            need = [by_canon[c] for c in hit if c in by_canon and c not in plugged]
            if need:
                out["swap"] = need
                out["r"].append("선택 필요: " + ", ".join(name(h) for h in need))
            return out

        if cands:
            (strong, sup, _, _), pair, sup, god = cands[0]
            a, b = (name(by_canon[c]) for c in pair)
            out["sup"] = [sup, p["n_notes"]]
            who = f"추천 메모 {sup}/{p['n_notes']}개" + (", 갓롤 표기 있음" if god else "")
            rs = [r for r in good if set(pair) <= r["traits"]]
            if trash and not strong:
                return finish("trash", pair, ["비추천 롤 목록과 일치"], trash)
            if strong:
                full = [r for r in rs if self._fits(r["perks"], cols)]
                specd = [r for r in full if r["perks"] - r["traits"]]
                if specd or (full and not p["spec"].get(pair)):
                    best = max(specd or full, key=lambda r: len(r["perks"] & plugged))
                    extra = best["perks"] - best["traits"]
                    return finish("god", pair, [f"{a}+{b}: 연계 조합 ({who})",
                                                "총열·탄창까지 추천 롤과 전부 일치" if extra else "총열·탄창은 추천 롤에서 지정 없음"],
                                  full, True, extra)
                return finish("great", pair, [f"{a}+{b}: 연계 조합 ({who})", "총열·탄창이 추천 롤과 달라 갓롤에서 한 단계 아래"], rs)
            if god and any(self._fits(r["perks"], cols) for r in rs):
                return finish("great", pair, [f"{a}+{b}: 갓롤 표기 조합이지만 추천 메모가 {sup}/{p['n_notes']}개뿐",
                                              "여러 추천 메모의 합의가 없어 갓롤에서 한 단계 아래"], rs)
            return finish("ok", pair, [f"{a}+{b}: 추천 메모 {sup}/{p['n_notes']}개에만 있는 조합 (연계 근거 약함)"], rs)
        if trash:
            return finish("trash", (), ["비추천 롤 목록과 일치"], trash)
        # 특성 하나만 추천 롤에 있음
        freq = {}
        for r in good:
            for c in r["traits"]:
                if c in avail:
                    freq[c] = freq.get(c, 0) + 1
        if freq:
            top = max(freq, key=lambda c: (freq[c], c in plugged))
            rs = [r for r in good if top in r["traits"]]
            return finish("meh", (top,), [f"{name(by_canon[top])}만 추천 특성 (함께 연계되는 특성 없음)"], rs)
        out.update(g="trash", full=False, r=["추천 롤 목록에 없는 조합"], tags=[], notes=[], hit=[])
        return out
