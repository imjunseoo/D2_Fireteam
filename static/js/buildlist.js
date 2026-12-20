// 빌드 목록: 필터 상태(세션 동안 유지) · 정렬 · 묶기 · 행 그리기. 화면 조립과 빌드 상세는 recommend.js.
// 행 하나는 서버가 준 목록 항목만 쓴다(추가 요청·무거운 계산 없음). 묶음은 접힌 채로 그리고 펼칠 때 행을 만든다.
import { h, icon, reveal } from "./util.js";

export const MODES = [["pve", "PvE"], ["crucible", "시련의 장"], ["ironbanner", "강철 깃발"], ["gambit", "갬빗"]];
export const MODE_NOTE = {
  crucible: "시련의 장(PvP) 빌드: 무기 목표 조합은 위시리스트의 PvP 추천을 씁니다. 유물은 오시리스의 시험·경쟁전에서 꺼집니다.",
  ironbanner: "강철 깃발(PvP) 빌드: 무기 목표 조합은 위시리스트의 PvP 추천을 씁니다. 시련의 장 플레이리스트라 유물이 켜집니다.",
  gambit: "갬빗은 PvE(전투원·원시체)와 PvP(침공)가 섞인 모드입니다. 무기 목표 조합은 PvE 추천을 씁니다.",
};
export const ELS = [["all", "전체"], ["solar", "태양"], ["void", "공허"], ["arc", "전기"], ["stasis", "시공"], ["strand", "초월"], ["prismatic", "프리즘"]];
export const SORTS = [["default", "기본"], ["usable", "사용 가능 우선"], ["popular", "인기순"], ["recent", "최신순"], ["name", "이름순"]];
export const GROUPINGS = [["exotic", "경이별 묶음"], ["weapon", "경이 무기별 묶음"], ["element", "속성별"], ["flat", "묶지 않음"]];
// 묶음 보기: 묶는 기준(첫 경이 방어구 / 첫 경이 무기)과 화면 문구
const GROUP_BY = {
  exotic: { of: (b) => (b.exotics || [])[0], title: "경이별 묶음", sub: "같은 핵심 경이 방어구로 굴러가는 빌드끼리" },
  weapon: { of: (b) => (b.xw || [])[0], title: "경이 무기별 묶음", sub: "같은 경이 무기를 쓰는 빌드끼리 (빌드의 첫 경이 무기 기준)" },
};
export const isGrouped = (g) => !!GROUP_BY[g];
const SORT_TIP = {
  default: "즐겨찾기한 빌드 먼저, 나머지는 카탈로그 순서. 경이별 묶음은 mobalytics 즐겨찾기 수가 가장 많은 빌드가 있는 묶음부터",
  popular: "mobalytics 즐겨찾기 수 기준. mobalytics 빌드가 아니면 뒤로",
  recent: "가장 최근 출처 날짜 기준",
};
const AUTO_OPEN = 14;     // 걸러진 빌드가 이 수 이하면 묶음을 모두 펼친다
const PAGE = 60;          // 구획 하나에 한 번에 그리는 행 수 (나머지는 "더 보기")
const TAG_TOP = 12;       // 태그 칩을 처음에 보여 주는 수

export const LIST_HREF = "/#recommend";
export const buildHref = (id) => "/#build/" + encodeURIComponent(id);

// ---------- 즐겨찾기 (이 브라우저에 저장) ----------
const FAV_KEY = "d2fav";
const SRC_KIND = { video: "영상", "builders.gg": "builders.gg", DIM: "DIM 로드아웃", guide: "가이드", usage: "사용 통계", secondary: "보조 출처", official: "공식" };
function loadFavs() { try { return new Set(JSON.parse(localStorage.getItem(FAV_KEY) || "[]")); } catch { return new Set(); } }
export const favs = loadFavs();
export function toggleFav(id) {
  favs.has(id) ? favs.delete(id) : favs.add(id);
  try { localStorage.setItem(FAV_KEY, JSON.stringify([...favs])); } catch { /* 저장 불가 */ }
}

// ---------- 필터 상태 (sessionStorage: 탭을 닫을 때까지 유지) ----------
const ST_KEY = "d2bl";
const has = (pairs, k) => pairs.some((p) => p[0] === k);
function loadState() {
  let o = {};
  try { o = JSON.parse(sessionStorage.getItem(ST_KEY) || "{}") || {}; } catch { /* 저장소 없음 */ }
  return {
    mode: has(MODES, o.mode) ? o.mode : "pve",
    el: has(ELS, o.el) ? o.el : "all",
    tags: Array.isArray(o.tags) ? o.tags.filter((t) => typeof t === "string").slice(0, 20) : [],
    sort: has(SORTS, o.sort) ? o.sort : "default",
    group: has(GROUPINGS, o.group) ? o.group : "exotic",
    q: typeof o.q === "string" ? o.q.slice(0, 80) : "",
    fav: o.fav === true,
  };
}
export const st = loadState();
export function saveState() { try { sessionStorage.setItem(ST_KEY, JSON.stringify(st)); } catch { /* 저장 불가 */ } }
const openOv = new Map();   // 묶음 펼침을 직접 바꾼 것: 키 -> true/false (없으면 자동)
const paged = new Set();    // "더 보기"를 누른 구획

// ---------- 순수 계산 (DOM 없음) ----------
export const modeOf = (b) => b.mode || "pve";
export function rowState(b) {
  const ex = b.exotics || [];
  return (b.locks || []).length ? "lock" : !ex.length || ex.some((x) => x.owned) ? "ok" : "part";
}
const STATE_RANK = { ok: 0, part: 1, lock: 2 };
const STATE_LABEL = { lock: "잠김", ok: "사용 가능", part: "경이 미보유" };

const hay = new WeakMap();
function hayOf(b) {
  let s = hay.get(b);
  if (s == null) {
    s = [b.name, b.summary, b.elementName, ...(b.exotics || []).map((x) => x.n), ...(b.xw || []).map((x) => x.n), ...(b.good || [])].filter(Boolean).join("\n").toLowerCase();
    hay.set(b, s);
  }
  return s;
}

// 현재 직업·모드의 태그와 개수 (많은 순, 같으면 이름순: 칩 순서가 필터에 따라 흔들리지 않는다)
export function tagCounts(list) {
  const m = new Map();
  for (const b of list) for (const t of b.good || []) m.set(t, (m.get(t) || 0) + 1);
  return [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "ko"));
}

// f: { el, tags, q, fav }. skip: 그 조건만 빼고 거른다 (칩 옆 개수용)
export function filterBuilds(list, f, skip) {
  const terms = (f.q || "").toLowerCase().split(/\s+/).filter(Boolean);
  const tags = skip === "tags" ? [] : f.tags || [];
  return list.filter((b) => {
    if (skip !== "el" && f.el && f.el !== "all" && b.element !== f.el) return false;
    if (f.fav && !favs.has(b.id)) return false;
    if (tags.length) { const g = b.good || []; if (!tags.every((t) => g.includes(t))) return false; }
    if (terms.length) { const s = hayOf(b); if (!terms.every((t) => s.includes(t))) return false; }
    return true;
  });
}

// 지금 이 목록(직업·모드)에 실제로 걸리는 필터: 다른 모드에서 고른 태그는 여기 없으면 쉬게 둔다
export function activeFilter(pool) {
  const avail = new Set(pool.flatMap((b) => b.good || []));
  return { el: st.el, tags: st.tags.filter((t) => avail.has(t)), q: st.q.trim(), fav: st.fav };
}
const isFiltered = (f) => f.el !== "all" || f.tags.length > 0 || !!f.q || f.fav;

const collator = typeof Intl !== "undefined" ? new Intl.Collator("ko") : { compare: (a, b) => (a < b ? -1 : a > b ? 1 : 0) };
export function sortBuilds(list, key) {
  const fav = (x) => (favs.has(x.id) ? 0 : 1);
  const cmp = {
    default: (x, y) => fav(x) - fav(y),
    usable: (x, y) => STATE_RANK[rowState(x)] - STATE_RANK[rowState(y)] || fav(x) - fav(y),
    popular: (x, y) => (y.moba ?? -1) - (x.moba ?? -1) || fav(x) - fav(y),
    recent: (x, y) => (y.date || "").localeCompare(x.date || "") || fav(x) - fav(y),
    name: (x, y) => collator.compare(x.name, y.name),
  }[key] || ((x, y) => fav(x) - fav(y));
  return list.slice().sort(cmp);      // 안정 정렬: 같은 값이면 카탈로그 순서
}

function byElement(list) {
  const out = [];
  for (const [el, title] of ELS.slice(1)) {
    const bs = list.filter((b) => b.element === el);
    if (bs.length) out.push({ kind: "sec", key: el, el, title, builds: bs });
  }
  const known = new Set(ELS.map((e) => e[0]));
  const etc = list.filter((b) => !known.has(b.element));
  if (etc.length) out.push({ kind: "sec", key: "etc", el: null, title: "기타", builds: etc });
  return out;
}

// 화면에 놓을 순서대로 구획을 만든다. 경이별 묶음: 같은 핵심 경이 방어구(exotics[0])를 쓰는 빌드가 2개 이상이면 한 묶음, 나머지는 속성별.
// 경이 무기별 묶음: 같은 첫 경이 무기(xw[0])로 같은 규칙. 경이 무기가 없는 빌드는 속성별 구획으로.
export function arrange(list, grouping, sortKey) {
  const sorted = sortBuilds(list, sortKey);
  if (grouping === "flat") return sorted.length ? [{ kind: "sec", key: "all", el: null, title: "", builds: sorted }] : [];
  const gb = GROUP_BY[grouping];
  if (!gb) return byElement(sorted);
  const by = new Map();
  const exo = (b) => (gb.of(b) || {}).n || "";
  for (const b of sorted) { const n = exo(b); if (n) { if (!by.has(n)) by.set(n, []); by.get(n).push(b); } }
  const groups = [], rest = [];
  for (const b of sorted) {
    const g = by.get(exo(b));
    if (!g || g.length < 2) { rest.push(b); continue; }
    if (g[0] !== b) continue;
    const els = ELS.slice(1).filter(([el]) => g.some((x) => x.element === el));
    groups.push({ kind: "group", key: grouping[0] + "|" + exo(b), by: grouping, name: exo(b), icon: (gb.of(b) || {}).i, builds: g, els,
      owned: g.some((x) => (gb.of(x) || {}).owned), usable: g.filter((x) => rowState(x) === "ok").length,
      moba: Math.max(-1, ...g.map((x) => x.moba ?? -1)) });
  }
  if (sortKey === "default") groups.sort((x, y) => y.moba - x.moba || y.builds.length - x.builds.length);
  return [...groups, ...byElement(rest)];
}
export const flatOrder = (sections) => sections.flatMap((s) => s.builds);

// 상세 화면의 이전/다음: 지금 걸러진 목록 순서 기준. 그 빌드가 걸러진 목록에 없으면(다른 화면에서 열었을 때) 직업·모드 전체 기준
export function neighbors(all, b) {
  const pool = all.filter((x) => x.cls === b.cls && modeOf(x) === modeOf(b));
  const f = activeFilter(pool);
  let list = filterBuilds(pool, f), filtered = isFiltered(f);
  if (!list.some((x) => x.id === b.id)) { list = pool; filtered = false; }
  const flat = flatOrder(arrange(list, st.group, st.sort));
  const i = flat.findIndex((x) => x.id === b.id);
  return { i, n: flat.length, prev: i > 0 ? flat[i - 1] : null, next: i >= 0 && i < flat.length - 1 ? flat[i + 1] : null, filtered };
}

// ---------- 그리기 ----------
// mobalytics 커뮤니티 빌드에서 가져온 빌드 표시 (즐겨찾기 수 포함)
export function mobaBadge(fav) {
  return h("span", { class: "moba", title: `mobalytics 커뮤니티 빌드 · 즐겨찾기 ${fav}` }, h("i", { "aria-hidden": "true" }, "M"), "mobalytics", fav ? h("em", null, ` ♥${fav}`) : null);
}

// 빌드 행. o: { noChar, sel(고른 태그 Set), inGroup, onFav }
export function rowEl(b, o) {
  const exos = b.exotics || [], ex = exos[0], have = exos.some((x) => x.owned);
  const s = rowState(b), locks = b.locks || [], fav = favs.has(b.id);
  const good = b.good || [];
  const tags = o.sel && o.sel.size ? [...good.filter((t) => o.sel.has(t)), ...good.filter((t) => !o.sel.has(t))] : good;
  const href = buildHref(b.id);
  return h("li", { class: "bc", dataset: { el: b.element } },
    h("a", { class: "bc-link", href, dataset: { nav: "1", fk: "row|" + b.id }, title: locks.join(", ") || null },
      h("span", { class: "gicon" + (have || o.noChar ? "" : " off") }, ex && ex.i ? icon(ex.i) : null),
      h("span", { class: "bc-main" },
        h("span", { class: "bc-name" }, b.name),
        b.summary ? h("span", { class: "bc-sum" }, b.summary) : null,
        h("span", { class: "bc-meta" },
          h("span", { class: "bc-el" }, b.elementName),
          ex && o.inGroup !== "exotic" ? h("span", { class: "bc-ex" }, ex.n) : null,
          o.inGroup !== "weapon" && (b.xw || [])[0] ? h("span", { class: "bc-xw", title: "경이 무기" }, b.xw[0].n) : null,
          tags.slice(0, 4).map((t) => h("span", { class: "bc-tag" + (o.sel && o.sel.has(t) ? " on" : "") }, t)),
          tags.length > 4 ? h("span", { class: "bc-tag more", title: tags.slice(4).join(", ") }, `+${tags.length - 4}`) : null,
          b.moba != null ? mobaBadge(b.moba) : b.sources ? h("span", { class: "bc-src" }, (SRC_KIND[b.srcKind] || "출처") + (b.sources > 1 ? ` 외 ${b.sources - 1}개` : "")) : null,
          b.date ? h("time", { class: "bc-date", datetime: b.date }, b.date) : null))),
    h("div", { class: "bc-side" },
      h("div", { class: "bc-st" },
        b.warn ? h("span", { class: "warn-k", title: `출처와 어긋나 확인이 필요한 점 ${b.warn}건` }, "구성 확인 필요") : null,
        b.old ? h("span", { class: "past-mark", title: "3시즌 이상 지난 출처입니다 (가장 최근 갱신 기준). 지금 버전과 다를 수 있으니 출처 날짜를 확인하세요." }, "지난 시즌") : null,
        o.noChar ? h("span", { class: "bstate" }, "캐릭터 없음") : h("span", { class: "bstate", dataset: { s }, title: locks.join(", ") || null }, STATE_LABEL[s])),
      h("div", { class: "bc-act" },
        h("button", { type: "button", class: "bc-fav", "aria-pressed": String(fav), "aria-label": `${b.name} 즐겨찾기`, title: fav ? "즐겨찾기 해제" : "즐겨찾기에 저장",
          dataset: { fk: "fav|" + b.id }, onclick: () => { toggleFav(b.id); o.onFav(); } }, fav ? "★" : "☆"),
        h("a", { class: "bc-new", href, target: "_blank", rel: "noopener", title: "브라우저 새 탭에서 열기", "aria-label": `${b.name} 새 탭에서 열기` }, "새 탭 ↗"))));
}

function sectionEl(s, key, row) {
  const all = paged.has(key) || s.builds.length <= PAGE + 10;
  const ul = h("ul", { class: "bc-list" }, (all ? s.builds : s.builds.slice(0, PAGE)).map((b) => row(b, false)));
  const more = all ? null : h("button", { type: "button", class: "btn bs-more", onclick: () => {
    paged.add(key);
    const extra = s.builds.slice(PAGE).map((b) => row(b, false));
    ul.append(...extra);
    more.remove();
    reveal(extra);
  } }, `나머지 ${s.builds.length - PAGE}개 더 보기`);
  return h("section", { class: "bs", dataset: s.el ? { el: s.el } : null },
    s.title ? h("h4", { class: "bs-h" }, h("i", { class: "elbar", "aria-hidden": "true" }), s.title, h("small", null, `${s.builds.length}개`)) : null,
    ul, more);
}

function groupEl(g, key, open, noChar, row) {
  let body = null;
  // 묶음 띠의 일렁이는 결 색: 빌드 속성이 하나면 그 속성색(data-el), 여럿이면 프리즘 결(data-mix)
  const sec = h("section", { class: "bg", dataset: { open: String(open), ...(g.els.length === 1 ? { el: g.els[0][0] } : g.els.length > 1 ? { mix: "1" } : {}) } });
  const set = (v) => {
    openOv.set(key, v);
    sec.dataset.open = String(v);
    btn.setAttribute("aria-expanded", String(v));
    if (v && !body) { body = h("ul", { class: "bc-list" }, g.builds.map((b) => row(b, true))); sec.append(body); reveal(body, 16); }
    else if (!v && body) { body.remove(); body = null; }
  };
  const n = g.builds.length;
  const state = noChar ? null : g.usable ? h("span", { class: "bstate", dataset: { s: "ok" } }, `사용 가능 ${g.usable}/${n}`)
    : g.owned ? h("span", { class: "bstate", dataset: { s: "lock" } }, "잠김") : h("span", { class: "bstate", dataset: { s: "part" } }, "경이 미보유");
  const btn = h("button", { type: "button", class: "bg-btn", "aria-expanded": String(open), dataset: { nav: "1", fk: "grp|" + g.name },
    onclick: () => set(btn.getAttribute("aria-expanded") !== "true") },
    h("span", { class: "gicon" + (g.owned || noChar ? "" : " off") }, g.icon ? icon(g.icon) : null),
    h("span", { class: "bg-main" },
      h("span", { class: "bg-name" }, g.name, h("small", null, " 기반")),
      h("span", { class: "bg-sub" }, h("b", null, `빌드 ${n}개`), g.els.map(([el, name]) => h("span", { class: "bg-el", dataset: { el } }, name)))),
    h("span", { class: "bg-meta" },
      g.moba > 0 ? h("span", { class: "bg-fav", title: `이 묶음에서 mobalytics 즐겨찾기가 가장 많은 빌드: ${g.moba}` }, `최고 ♥${g.moba}`) : null, state),
    h("span", { class: "bg-chev", "aria-hidden": "true" }, "▸"));
  sec.append(h("h4", { class: "bg-h" }, btn));
  if (open) { body = h("ul", { class: "bc-list" }, g.builds.map((b) => row(b, true))); sec.append(body); }
  return sec;
}

// replaceChildren 은 null 을 "null" 글자로 넣는다: 빈 값과 중첩 배열을 걸러서 넣는다
const fill = (box, ...kids) => box.replaceChildren(...kids.flat(Infinity).filter((k) => k != null && k !== false));

// 다시 그려도 초점이 제자리에 남게 (칩·행·묶음 머리는 data-fk 로 찾는다)
function keepFocus(box, fn) {
  const a = document.activeElement;
  const fk = a && a.dataset && box.contains(a) ? a.dataset.fk : null;
  fn();
  if (!fk || a.isConnected) return;
  for (const x of box.querySelectorAll("[data-fk]")) if (x.dataset.fk === fk) { x.focus({ preventScroll: true }); break; }
}

// 목록 화면. props: { key(누구·직업), builds(그 직업의 모든 모드), clsName, noChar, updated }
export function listView(props) {
  let P = props, moreTags = false;
  const change = (fn) => () => { fn(); saveState(); paint(); reveal(res); };     // 고른 필터의 결과가 차례로 떠오른다
  const chip = (fk, label, on, fn, x = {}) => h("button", { type: "button", class: "chip" + (x.cls ? " " + x.cls : ""), "aria-pressed": String(on),
    dataset: { fk, ...(x.data || {}) }, title: x.title || null, onclick: change(fn) }, label, x.n != null ? h("small", null, ` ${x.n}`) : null);
  const reset = () => { st.el = "all"; st.tags = []; st.q = ""; st.fav = false; search.value = ""; };

  const tabs = h("div", { class: "chips mode-tabs", role: "tablist", "aria-label": "빌드 모드" });
  const search = h("input", { class: "search bl-search", type: "search", placeholder: "빌드 이름·요약·경이 검색", "aria-label": "빌드 검색", value: st.q,
    oninput: (e) => { st.q = e.target.value; saveState(); paint(); } });
  const user = h("a", { class: "btn bl-user", href: buildHref("user"), title: "카탈로그에 없는 빌드를 쓸 때: 능력치 중요도를 직접 정해 부위별 추천을 봅니다" }, "내 설정");
  const side = h("aside", { class: "bl-side", "aria-label": "빌드 필터" });
  const sum = h("div", { class: "bl-sum", role: "status" });
  const res = h("div", { class: "bl-res" });
  const foot = h("div", { class: "bl-foot" });
  const el = h("div", { class: "bl" },
    h("div", { class: "bl-top" }, tabs, h("div", { class: "bl-tools" }, search, user)),
    h("div", { class: "bl-body" }, side, h("div", { class: "bl-main" }, sum, res, foot)));

  function draw() {
    const modeName = MODES.find((m) => m[0] === st.mode)[1];
    const inMode = P.builds.filter((b) => modeOf(b) === st.mode);
    const f = activeFilter(inMode);
    const shown = filterBuilds(inMode, f);
    const on = isFiltered(f);
    const sel = new Set(f.tags);
    user.hidden = !!P.noChar;

    tabs.replaceChildren(...MODES.map(([k, label]) => h("button", { type: "button", role: "tab", class: "chip", "aria-selected": String(k === st.mode), "aria-pressed": String(k === st.mode),
      dataset: { fk: "mode|" + k }, onclick: change(() => { st.mode = k; }) }, label, h("small", null, ` ${P.builds.filter((b) => modeOf(b) === k).length}`))));

    // 필터 칸: 속성, 태그, 보기, 정렬
    const noEl = filterBuilds(inMode, f, "el");
    const elN = (k) => (k === "all" ? noEl.length : noEl.filter((b) => b.element === k).length);
    const tags = tagCounts(inMode);
    const tagN = new Map(tagCounts(shown));
    const tagList = moreTags ? tags : tags.filter(([t], i) => i < TAG_TOP || sel.has(t));
    const group = (label, aria, kids, extra) => h("div", { class: "bl-f" }, h("h3", { class: "bl-k" }, label, extra || null), h("div", { class: "bl-chips", role: "group", "aria-label": aria }, kids));
    fill(side,
      group("속성", "속성", ELS.map(([k, label]) => chip("el|" + k, label, k === st.el, () => { st.el = k; }, { n: elN(k), cls: k !== "all" && !elN(k) ? "empty" : "", data: { el: k } }))),
      tags.length ? group("태그", "태그 (여러 개 고르면 모두 포함한 빌드만)", [
        tagList.map(([t]) => chip("tag|" + t, t, sel.has(t), () => { st.tags = sel.has(t) ? st.tags.filter((x) => x !== t) : [...st.tags, t]; },
          { n: tagN.get(t) || 0, cls: !sel.has(t) && !tagN.get(t) ? "empty" : "", title: sel.has(t) ? "이 태그 조건 빼기" : "이 태그가 달린 빌드만 보기" })),
        tags.length > TAG_TOP ? h("button", { type: "button", class: "linkbtn bl-more", dataset: { fk: "tagmore" }, onclick: () => { moreTags = !moreTags; paint(); } },
          moreTags ? "접기" : `태그 ${tags.length - tagList.length}개 더 보기`) : null,
      ], sel.size ? h("button", { type: "button", class: "linkbtn", onclick: change(() => { st.tags = []; }) }, `${sel.size}개 선택 해제`) : h("small", null, "여러 개 = 모두 포함")) : null,
      group("보기", "보기 방식", GROUPINGS.map(([k, label]) => chip("view|" + k, label, k === st.group, () => { st.group = k; }))),
      group("정렬", "정렬", [
        SORTS.map(([k, label]) => chip("sort|" + k, label, k === st.sort, () => { st.sort = k; }, { title: SORT_TIP[k] })),
        chip("fav", "★만 보기", st.fav, () => { st.fav = !st.fav; }, { n: inMode.filter((b) => favs.has(b.id)).length, title: "즐겨찾기한 빌드만 보기", cls: "bl-favchip" })]),
      h("button", { type: "button", class: "btn bl-reset", disabled: !on, dataset: { fk: "reset" }, onclick: change(reset) }, "필터 초기화"));

    // 결과
    const sections = arrange(shown, st.group, st.sort);
    const groups = sections.filter((s) => s.kind === "group");
    const secs = sections.filter((s) => s.kind === "sec");
    const gkey = (g) => `${P.key}|${st.mode}|${g.key}`;
    const auto = shown.length <= AUTO_OPEN;
    const isOpen = (g) => (openOv.has(gkey(g)) ? openOv.get(gkey(g)) : auto);
    const row = (b, inGroup) => rowEl(b, { noChar: P.noChar, sel, inGroup: inGroup ? st.group : false, onFav: paint });
    const usable = P.noChar ? 0 : shown.filter((b) => !(b.locks || []).length).length;
    fill(sum,
      h("b", null, `${P.clsName} ${modeName} 빌드 ${inMode.length}개` + (on ? ` 중 ${shown.length}개` : "")),
      h("span", null, P.noChar ? "캐릭터 없음 · 보기 전용" : `사용 가능 ${usable}개`),
      h("span", { class: "bl-sum-act" },
        groups.length ? [
          h("button", { type: "button", class: "linkbtn", dataset: { fk: "openall" }, onclick: () => { groups.forEach((g) => openOv.set(gkey(g), true)); paint(); } }, "모두 펼치기"),
          h("button", { type: "button", class: "linkbtn", dataset: { fk: "closeall" }, onclick: () => { groups.forEach((g) => openOv.set(gkey(g), false)); paint(); } }, "모두 접기")] : null,
        on ? h("button", { type: "button", class: "linkbtn", dataset: { fk: "reset2" }, onclick: change(reset) }, "필터 초기화") : null));

    if (!shown.length) {
      const why = !inMode.length ? ["준비된 빌드 없음", `${P.clsName} ${modeName}: 확인된 출처가 있는 빌드를 찾지 못해 비워 두었습니다.`]
        : f.fav && !inMode.some((b) => favs.has(b.id)) ? ["즐겨찾기한 빌드가 없습니다", "빌드 행의 ☆ 버튼이나 빌드 화면 제목 옆의 즐겨찾기 버튼으로 저장하세요."]
          : ["조건에 맞는 빌드가 없습니다", [f.q ? `검색어 "${f.q}"` : null, f.el !== "all" ? ELS.find((e) => e[0] === f.el)[1] : null, ...f.tags, f.fav ? "★만 보기" : null].filter(Boolean).join(" · ") + " 조건을 모두 만족하는 빌드가 없습니다."];
      fill(res, h("div", { class: "bl-empty" }, h("b", null, why[0]), h("span", null, why[1]),
        on ? h("button", { type: "button", class: "btn", dataset: { fk: "reset3" }, onclick: change(reset) }, "필터 초기화") : null));
    } else {
      const loose = secs.reduce((n, s) => n + s.builds.length, 0);
      fill(res,
        isGrouped(st.group) ? null : h("h3", { class: "vh" }, "빌드 목록"),
        groups.length ? [h("h3", { class: "bl-h" }, `${GROUP_BY[st.group].title} ${groups.length}개`, h("small", null, GROUP_BY[st.group].sub)),
          h("div", { class: "bl-groups" }, groups.map((g) => groupEl(g, gkey(g), isOpen(g), P.noChar, row)))] : null,
        isGrouped(st.group) && secs.length ? h("h3", { class: "bl-h" }, groups.length ? `묶이지 않은 빌드 ${loose}개` : `빌드 ${loose}개`, h("small", null, "속성별")) : null,
        secs.map((s) => sectionEl(s, `${P.key}|${st.mode}|${st.group}|${s.key}`, row)));
    }
    fill(foot,
      MODE_NOTE[st.mode] ? h("p", { class: "note" }, MODE_NOTE[st.mode]) : null,
      h("p", { class: "note" }, `카탈로그 ${P.updated || ""} 기준. 출처는 각 빌드 화면 아래에 있고, 잠긴 빌드는 이유를 함께 표시합니다. 고른 필터와 정렬은 이 탭을 닫을 때까지 유지됩니다.`),
      h("p", { class: "note bl-keys" }, "키보드: ↑↓ 또는 J/K 이동 · Enter 열기 · → ← 묶음 펼치기/접기 · / 검색 · 가운데 클릭이나 Ctrl+클릭은 새 탭"));
  }
  function paint() { keepFocus(el, draw); }
  draw();

  return {
    el,
    get key() { return P.key; },
    update(p) { P = p; paint(); },
    // 상세에서 돌아왔을 때: 방금 본 빌드의 행에 초점 (묶음이 접혀 있으면 묶음 머리)
    focusRow(b) {
      const want = ["row|" + b.id, "grp|" + (((b.exotics || [])[0] || {}).n || ""), "grp|" + (((b.xw || [])[0] || {}).n || "")];
      for (const fk of want) for (const x of el.querySelectorAll("[data-fk]")) if (x.dataset.fk === fk) { x.focus({ preventScroll: true }); return true; }
      return false;
    },
    focusSearch() { search.focus(); search.select(); },
  };
}

// 목록에서 ↑↓(J/K): 묶음 머리와 빌드 행 사이를 오간다. → ←: 묶음 펼치기/접기
export function listKey(box, key) {
  const dir = key === "ArrowDown" || key === "j" || key === "ㅓ" ? 1 : key === "ArrowUp" || key === "k" || key === "ㅏ" ? -1 : 0;
  const a = document.activeElement;
  const cur = a && box.contains(a) ? (a.dataset.nav ? a : (a.closest(".bc") || { querySelector: () => null }).querySelector("[data-nav]")) : null;
  if (!dir) {
    if ((key !== "ArrowRight" && key !== "ArrowLeft") || !cur || !cur.hasAttribute("aria-expanded")) return false;
    if ((cur.getAttribute("aria-expanded") === "true") !== (key === "ArrowRight")) cur.click();
    return true;
  }
  const navs = [...box.querySelectorAll("[data-nav]")];
  if (!navs.length) return false;
  const i = cur ? navs.indexOf(cur) : -1;
  const next = navs[i < 0 ? (dir > 0 ? 0 : navs.length - 1) : Math.max(0, Math.min(navs.length - 1, i + dir))];
  next.focus();
  return true;
}
