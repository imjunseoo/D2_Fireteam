// 도감 목록(#codex): 전설·경이 무기와 방어구 전부. 구획 탭(경이 무기 · 경이 방어구 · 전설 무기 · 전설 방어구) · 필터 · 정렬 · 카드 그리드.
// 자료는 /api/codex 한 번(서버가 번지 매니페스트·빌드 카탈로그·light.gg 파일로 만들어 두고 ETag 로 다시 확인한다). 카드는 #item/<해시> 링크(새 탭 가능).
// 필터·정렬은 sessionStorage(d2cx)에, 스크롤 위치와 "더 보기"로 펼친 수는 이 탭의 메모리에 둔다 (상세에서 돌아오면 그대로).
import { h, icon, api, reveal, skeleton } from "./util.js";
import { S, on } from "./store.js";

const PAGE = 120;                         // 한 번에 그리는 카드 수
const REFRESH_MS = 5 * 60 * 1000;         // 다시 들어왔을 때 이보다 오래됐으면 서버에 다시 확인한다 (바뀌지 않았으면 304)
const ST_KEY = "d2cx";
const SORTS = [["name", "이름"], ["recent", "최근 시즌"], ["builds", "빌드 많은 순"], ["popular", "많이 쓰는 순"]];
const SORT_TIP = { recent: "가장 최근 판본의 출시 시즌 순", builds: "빌드 카탈로그에서 이 장비를 쓰는 빌드 수 순", popular: "light.gg 사본 수 순 (통계가 없는 장비는 뒤로)" };
const AMMO = [[1, "주 무기"], [2, "특수"], [3, "중화기"]];
const AMMO_NAME = { 1: "주 무기 탄약", 2: "특수 탄약", 3: "중화기 탄약" };
const EL_KEY = { 1: "kinetic", 2: "arc", 3: "solar", 4: "void", 6: "stasis", 7: "strand" };
const collator = typeof Intl !== "undefined" ? new Intl.Collator("ko") : { compare: (a, b) => (a < b ? -1 : a > b ? 1 : 0) };

let root = null, data = null, view = null, loadedAt = 0, job = null;
let shown = PAGE, scrollMem = 0;

// ---------- 상태 (sessionStorage) ----------
const BLANK = { sec: "xw", q: "", t: "", dm: "", a: 0, slot: 0, c: -1, part: 0, set: "", nb: false, lg: false, sort: "name" };
function loadState() {
  let o = {};
  try { o = JSON.parse(sessionStorage.getItem(ST_KEY) || "{}") || {}; } catch { /* 저장소 없음 */ }
  const st = { ...BLANK };
  for (const [k, v] of Object.entries(BLANK)) if (typeof o[k] === typeof v) st[k] = o[k];
  if (!["xw", "xa", "lw", "la"].includes(st.sec)) st.sec = "xw";
  if (!SORTS.some((s) => s[0] === st.sort)) st.sort = "name";
  st.q = st.q.slice(0, 80);
  return st;
}
const st = loadState();
const save = () => { try { sessionStorage.setItem(ST_KEY, JSON.stringify(st)); } catch { /* 저장 불가 */ } };
const isWeapon = () => st.sec === "xw" || st.sec === "lw";
// 지금 구획에 실제로 걸리는 필터만 (무기 필터는 방어구 구획에서 쉬게 둔다)
const activeKeys = () => (isWeapon() ? ["t", "dm", "a", "slot", "nb", "lg"] : ["c", "part", "set", "nb", "lg"]);
const filtered = () => !!st.q.trim() || activeKeys().some((k) => st[k] !== BLANK[k]);
function resetFilters() { for (const k of ["q", "t", "dm", "a", "slot", "c", "part", "set", "nb", "lg"]) st[k] = BLANK[k]; }

// ---------- 자료 ----------
function prep(d) {
  const secOf = (r) => (r.it === 3 ? (r.tt === 6 ? "xw" : "lw") : r.tt === 6 ? "xa" : "la");
  for (const r of d.rows) {
    r.sec = secOf(r);
    r._k = (r.n + " " + (r.e || "")).toLowerCase();
    const dmg = r.dm != null ? (S.defs.damage || {})[r.dm] : null;
    r.el = dmg ? EL_KEY[dmg.e] || "" : "";
  }
  return d;
}
const sig = (d) => [d.rows.length, d.catalog, d.lightgg && d.lightgg.date, d.lightgg && d.lightgg.n, d.rows.reduce((n, r) => n + (r.nb || 0), 0)].join("|");

async function load(force) {
  if (job) return job;
  if (data && !force) return data;
  job = api("/api/codex").then((d) => {
    loadedAt = Date.now();
    if (!data || sig(d) !== sig(data)) { data = prep(d); if (view) view.paint(); }
    return data;
  }).catch(() => data).finally(() => { job = null; });
  return job;
}

function matches(r, terms) {
  if (terms.length && !terms.every((t) => r._k.includes(t))) return false;
  if (st.nb && !r.nb) return false;
  if (st.lg && !r.lg) return false;
  if (r.it === 3) {
    if (st.t && r.t !== st.t) return false;
    if (st.dm && String(r.dm) !== st.dm) return false;
    if (st.a && r.a !== st.a) return false;
    if (st.slot && r.b !== st.slot) return false;
  } else {
    if (st.c >= 0 && r.c !== st.c) return false;
    if (st.part && r.b !== st.part) return false;
    if (st.set && String(r.set || "") !== st.set) return false;
  }
  return true;
}
const termsOf = () => st.q.toLowerCase().split(/\s+/).filter(Boolean);

function sortRows(rows) {
  const name = (x, y) => collator.compare(x.n, y.n) || (x.c ?? -1) - (y.c ?? -1);
  const cmp = {
    name,
    recent: (x, y) => (y.s || 0) - (x.s || 0) || name(x, y),
    builds: (x, y) => (y.nb || 0) - (x.nb || 0) || name(x, y),
    popular: (x, y) => (y.cp ?? -1) - (x.cp ?? -1) || name(x, y),
  }[st.sort] || name;
  return rows.slice().sort(cmp);
}

// ---------- 그리기 ----------
const fill = (box, ...kids) => box.replaceChildren(...kids.flat(Infinity).filter((k) => k != null && k !== false));
const msg = (text, cls = "") => h("p", { class: "state-msg" + (cls ? " " + cls : ""), role: cls ? "alert" : "status" }, text);
const clsName = (c) => (c === 3 || c == null ? "공용" : (S.defs.classes || {})[c] || "");

function card(r) {
  const dmg = r.dm != null ? (S.defs.damage || {})[r.dm] : null;
  const wm = r.w != null ? data.wms[r.w] : null;
  const season = r.s ? (data.seasons || {})[r.s] : null;
  const sub = r.it === 3 ? [r.t, dmg && dmg.n, AMMO_NAME[r.a]] : [r.t, clsName(r.c)];
  return h("a", { class: "cx-card", href: "/#item/" + r.h, dataset: { tt: String(r.tt), el: r.el || null } },
    h("span", { class: `gicon cx-ic t${r.tt}` }, r.i ? icon(r.i) : null, wm ? icon(wm, "cx-wm") : null),   // 시즌 워터마크는 게임처럼 아이콘 위에 겹친다
    h("span", { class: "cx-main" },
      h("span", { class: "cx-name" }, r.n),
      h("span", { class: "cx-sub" }, sub.filter(Boolean).join(" · ")),
      h("span", { class: "cx-meta" },
        r.s ? h("span", { title: season || null }, `시즌 ${r.s}`) : h("span", null, "시즌 확인 불가"),
        r.nv > 1 ? h("span", { title: "같은 이름의 판본 수 (재출시·홀로포일 등)" }, `판본 ${r.nv}`) : null,
        r.set ? h("span", { class: "cx-set" }, (data.sets || {})[r.set] || "") : null),
      r.nb || r.lg ? h("span", { class: "cx-badges" },
        r.nb ? h("em", { class: "cx-badge", dataset: { k: "b" }, title: "빌드 카탈로그에서 이 장비를 쓰는 빌드 수" }, `빌드 ${r.nb}`) : null,
        r.lg ? h("em", { class: "cx-badge", dataset: { k: "lg" }, title: `light.gg 커뮤니티 롤 통계 · 사본 ${r.lg}` }, "light.gg") : null) : null));
}

function makeView() {
  const tabs = h("div", { class: "chips mode-tabs cx-tabs", role: "tablist", "aria-label": "도감 구획" });
  let timer = null;
  const search = h("input", { class: "search bl-search cx-search", type: "search", placeholder: "이름 검색 (한국어·영어)", "aria-label": "도감 이름 검색", value: st.q,
    oninput: (e) => { clearTimeout(timer); const v = e.target.value; timer = setTimeout(() => { st.q = v; shown = PAGE; save(); paint(); }, 120); } });
  const side = h("aside", { class: "bl-side cx-side", "aria-label": "도감 필터" });
  const sum = h("div", { class: "bl-sum cx-sum", role: "status" });
  const grid = h("div", { class: "cx-grid" });
  const more = h("div", { class: "cx-more" });
  const foot = h("div", { class: "bl-foot" });
  const el = h("div", { class: "cx" },
    h("div", { class: "cx-head" }, h("h2", null, "도감"), h("p", { class: "cx-lead" }, "전설·경이 무기와 방어구 전부 — 번지 공식 데이터(매니페스트). 카드를 누르면 획득처·종결 롤·빌드가 나옵니다.")),
    h("div", { class: "bl-top" }, tabs, h("div", { class: "bl-tools" }, search)),
    h("div", { class: "bl-body" }, side, h("div", { class: "bl-main" }, sum, grid, more, foot)));
  const change = (fn) => () => { fn(); shown = PAGE; save(); paint(); reveal(grid); };
  const chip = (fk, label, on, fn, title) => h("button", { type: "button", class: "chip", "aria-pressed": String(on), dataset: { fk }, title: title || null, onclick: change(fn) }, label);
  const group = (label, aria, kids) => h("div", { class: "bl-f" }, h("h3", { class: "bl-k" }, label), h("div", { class: "bl-chips", role: "group", "aria-label": aria }, kids));
  const select = (fk, label, value, opts, fn) => h("div", { class: "bl-f" }, h("label", { class: "bl-k", for: "cx-" + fk }, label),
    h("select", { id: "cx-" + fk, class: "cx-sel", dataset: { fk }, onchange: (e) => { fn(e.target.value); shown = PAGE; save(); paint(); reveal(grid); } },
      opts.map(([v, text]) => h("option", { value: v, selected: v === value || null }, text))));

  function draw() {
    const all = data.rows;
    const terms = termsOf();
    const secs = data.sections || [];
    const inSec = all.filter((r) => r.sec === st.sec);
    const hits = sortRows(inSec.filter((r) => matches(r, terms)));
    const secName = (secs.find((s) => s.k === st.sec) || {}).n || "";

    // 구획 탭: 검색어가 있으면 구획마다 걸린 수 (다른 구획에 있는지 바로 보이게)
    fill(tabs, secs.map((s) => {
      const n = terms.length ? all.filter((r) => r.sec === s.k && terms.every((t) => r._k.includes(t))).length : s.count;
      return h("button", { type: "button", role: "tab", class: "chip", "aria-selected": String(s.k === st.sec), "aria-pressed": String(s.k === st.sec), dataset: { fk: "sec|" + s.k },
        onclick: change(() => { st.sec = s.k; }) }, s.n, h("small", null, ` ${n}`));
    }));

    // 필터 칸
    const has = (k) => inSec.some((r) => r[k]);
    const kids = [];
    if (isWeapon()) {
      const types = new Map();
      for (const r of inSec) if (r.t) types.set(r.t, (types.get(r.t) || 0) + 1);
      kids.push(select("t", "무기 종류", st.t, [["", `전체 (${inSec.length})`], ...[...types].sort((a, b) => b[1] - a[1] || collator.compare(a[0], b[0])).map(([t, n]) => [t, `${t} (${n})`])], (v) => { st.t = v; }));
      const dms = [...new Set(inSec.map((r) => r.dm).filter((x) => x != null))].map(String)
        .sort((a, b) => (((S.defs.damage || {})[a] || {}).e || 0) - (((S.defs.damage || {})[b] || {}).e || 0));
      kids.push(group("속성", "속성", [chip("dm|", "전체", !st.dm, () => { st.dm = ""; }),
        dms.map((k) => { const x = (S.defs.damage || {})[k] || {}; return h("button", { type: "button", class: "chip", "aria-pressed": String(st.dm === k), dataset: { fk: "dm|" + k, el: EL_KEY[x.e] || "" }, onclick: change(() => { st.dm = st.dm === k ? "" : k; }) }, x.n || k); })]));
      kids.push(group("탄약", "탄약", [chip("a|0", "전체", !st.a, () => { st.a = 0; }), AMMO.map(([k, label]) => chip("a|" + k, label, st.a === k, () => { st.a = st.a === k ? 0 : k; }))]));
      kids.push(group("칸", "무기 칸", [chip("slot|0", "전체", !st.slot, () => { st.slot = 0; }),
        (S.defs.weaponBuckets || []).map((b) => chip("slot|" + b, ((S.defs.buckets || {})[b] || "").replace(/ 무기$/, ""), st.slot === b, () => { st.slot = st.slot === b ? 0 : b; }))]));
    } else {
      kids.push(group("직업", "직업", [chip("c|-1", "전체", st.c < 0, () => { st.c = -1; }),
        [0, 1, 2].filter((c) => (S.defs.classes || {})[c]).map((c) => chip("c|" + c, S.defs.classes[c], st.c === c, () => { st.c = st.c === c ? -1 : c; }))]));
      kids.push(group("부위", "부위", [chip("part|0", "전체", !st.part, () => { st.part = 0; }),
        (S.defs.armorBuckets || []).map((b) => chip("part|" + b, (S.defs.buckets || {})[b] || "", st.part === b, () => { st.part = st.part === b ? 0 : b; }))]));
      if (has("set")) {
        const sets = new Map();
        for (const r of inSec) if (r.set) sets.set(String(r.set), (sets.get(String(r.set)) || 0) + 1);
        kids.push(select("set", "방어구 세트", st.set, [["", "전체"], ...[...sets].sort((a, b) => collator.compare((data.sets || {})[a[0]] || "", (data.sets || {})[b[0]] || ""))
          .map(([k, n]) => [k, `${(data.sets || {})[k] || k} (${n})`])], (v) => { st.set = v; }));
      }
    }
    const flags = [];
    if (has("nb")) flags.push(chip("nb", "빌드 있음", st.nb, () => { st.nb = !st.nb; }, "빌드 카탈로그에서 쓰는 빌드가 있는 장비만"));
    if (has("lg")) flags.push(chip("lg", "light.gg 통계 있음", st.lg, () => { st.lg = !st.lg; }, "light.gg 커뮤니티 롤 통계가 있는 무기만"));
    if (flags.length) kids.push(group("표시", "표시", flags));
    kids.push(group("정렬", "정렬", SORTS.filter(([k]) => (k !== "builds" || has("nb")) && (k !== "popular" || has("lg")))
      .map(([k, label]) => chip("sort|" + k, label, st.sort === k, () => { st.sort = k; }, SORT_TIP[k]))));
    kids.push(h("button", { type: "button", class: "btn bl-reset", disabled: !filtered(), dataset: { fk: "reset" }, onclick: change(() => { resetFilters(); search.value = ""; }) }, "필터 초기화"));
    fill(side, kids);

    // 결과
    const on = filtered();
    fill(sum, h("b", null, `${secName} ${inSec.length}개` + (on ? ` 중 ${hits.length}개` : "")),
      h("span", null, SORTS.find((s) => s[0] === st.sort)[1] + " 순"),
      on ? h("span", { class: "bl-sum-act" }, h("button", { type: "button", class: "linkbtn", dataset: { fk: "reset2" }, onclick: change(() => { resetFilters(); search.value = ""; }) }, "필터 초기화")) : null);
    if (!hits.length) {
      const elsewhere = terms.length ? secs.filter((s) => s.k !== st.sec && all.some((r) => r.sec === s.k && terms.every((t) => r._k.includes(t)))) : [];
      fill(grid, h("div", { class: "bl-empty" }, h("b", null, "조건에 맞는 장비가 없습니다"),
        elsewhere.length ? h("span", null, "다른 구획에 있습니다: ", elsewhere.map((s) => h("button", { type: "button", class: "linkbtn", onclick: change(() => { st.sec = s.k; }) }, s.n))) : null,
        on ? h("button", { type: "button", class: "btn", dataset: { fk: "reset3" }, onclick: change(() => { resetFilters(); search.value = ""; }) }, "필터 초기화") : null));
      fill(more);
    } else {
      const n = Math.min(shown, hits.length);
      fill(grid, hits.slice(0, n).map(card));
      fill(more, n < hits.length ? h("button", { type: "button", class: "btn cx-morebtn", dataset: { fk: "more" }, onclick: () => {
        const from = shown;
        shown += PAGE;
        const add = hits.slice(from, Math.min(shown, hits.length)).map(card);
        grid.append(...add);
        reveal(add);
        if (shown >= hits.length) fill(more); else more.firstChild.textContent = `더 보기 (${hits.length - shown}개 남음)`;
      } }, `더 보기 (${hits.length - n}개 남음)`) : null);
    }
    const lg = data.lightgg;
    fill(foot,
      h("p", { class: "note" }, "번지 매니페스트(공식 데이터) 기준입니다. 같은 이름(방어구는 직업까지)의 판본은 하나로 묶었고, 카드의 시즌은 가장 최근 판본의 출시 시즌입니다. 카드를 누르면 대표 판본(light.gg 통계가 있는 판본 > 최근 시즌 판본)의 상세가 열립니다."),
      h("p", { class: "note" }, `"빌드 n" = 빌드 카탈로그(${data.catalog || "?"} 기준)에서 이 장비를 쓰는 빌드 수. "light.gg" = 커뮤니티 롤 통계가 있는 무기` + (lg ? ` (${lg.date} 수집, ${lg.n}개 판본)` : "") + ". 지금 얻을 수 있는지는 번지 데이터로 확인되지 않습니다."),
      h("p", { class: "note bl-keys" }, "키보드: / 검색 · Tab 으로 카드 이동 · Enter 열기 · 가운데 클릭이나 Ctrl+클릭은 새 탭"));
  }

  // 다시 그려도 초점이 제자리에 남게
  function paint() {
    const a = document.activeElement;
    const fk = a && a.dataset && el.contains(a) ? a.dataset.fk : null;
    draw();
    if (!fk || a.isConnected) return;
    for (const x of el.querySelectorAll("[data-fk]")) if (x.dataset.fk === fk) { x.focus({ preventScroll: true }); break; }
  }
  draw();
  return { el, paint, focusSearch() { search.focus(); search.select(); } };
}

async function render() {
  if (!root || S.view !== "codex") return;
  document.title = "도감 · 분대 현황";
  if (data && view) {
    if (!view.el.isConnected) { root.replaceChildren(view.el); window.scrollTo(0, scrollMem); }
    if (Date.now() - loadedAt > REFRESH_MS) load(true);       // 카탈로그·light.gg 파일이 바뀌었으면 다시 그린다 (그대로면 304)
    return;
  }
  root.replaceChildren(h("div", { class: "cx loading" }, msg("도감 불러오는 중"), skeleton(12, "card")));
  const d = await load();
  if (S.view !== "codex") return;
  if (!d) {
    root.replaceChildren(h("div", { class: "cx" }, msg("도감을 불러오지 못했습니다. 잠시 후 다시 시도하세요.", "err"),
      h("button", { type: "button", class: "btn", onclick: () => render() }, "다시 시도")));
    return;
  }
  view = makeView();
  root.replaceChildren(view.el);
  window.scrollTo(0, scrollMem);
  reveal(view.el);
}

// 상단의 / 키: 도감 화면이면 도감 검색창
export function focusCodexSearch() {
  if (S.view !== "codex" || !view || !view.el.isConnected) return false;
  view.focusSearch();
  return true;
}

export function initCodex(container) {
  root = container;
  on("view", render);
  addEventListener("scroll", () => { if (S.view === "codex" && view && view.el.isConnected) scrollMem = window.scrollY; }, { passive: true });
}
