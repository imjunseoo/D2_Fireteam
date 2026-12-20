// 작은 DOM 도우미. CSP(style-src 'self') 때문에 style 속성은 CSSOM 으로만 넣는다.
export const BNET = "https://www.bungie.net";
export const img = (p) => (p ? BNET + p : "");

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "style") for (const [p, val] of Object.entries(v)) el.style.setProperty(p, val);
      else if (k === "dataset") Object.assign(el.dataset, v);
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "text") el.textContent = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

export const icon = (path, cls, alt = "") =>
  h("img", { src: img(path), class: cls, alt, loading: "lazy", decoding: "async", draggable: "false" });

// 설명을 누르거나 초점을 주면 볼 수 있는 특성·부품 버튼 (title 속성은 터치·키보드로 볼 수 없다). 툴팁은 tooltip.js 가 [data-tipn] 을 보고 띄운다.
// x: { n, i, d }. opts: sq(네모 아이콘), sub(툴팁 둘째 줄), cls, small(이름 뒤 작은 글)
export const tipData = (n, d, sub) => (n && (d || sub) ? { tipn: n, tipd: d || "", tips: sub || "" } : null);
export function perkBtn(x, opts = {}) {
  const data = tipData(x.n, x.d, opts.sub);
  return h(data ? "button" : "span", { type: data ? "button" : null, class: "pk" + (opts.cls ? " " + opts.cls : ""), dataset: data },
    opts.noicon ? null : h("span", { class: "perk" + (opts.sq ? " sq" : "") }, x.i ? icon(x.i) : null),
    h("span", { class: "pk-n" }, x.n), opts.small ? h("small", null, opts.small) : null);
}

// 다시 그려도 펼침 상태가 유지되는 details 와 단순 켜짐 표시 (화면은 인벤토리가 바뀔 때마다 통째로 다시 그린다)
const folds = new Map();
export const flag = { has: (k) => folds.get(k) === true, set: (k, v) => { folds.set(k, !!v); } };
export function fold(key, open, attrs, summary, ...kids) {
  const st = folds.has(key) ? folds.get(key) : !!open;
  return h("details", { ...(attrs || {}), open: st || null, ontoggle: (e) => folds.set(key, e.currentTarget.open) }, summary, ...kids);
}

export function ago(iso) {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 90) return "방금";
  if (s < 3600) return `${Math.round(s / 60)}분 전`;
  if (s < 86400) return `${Math.round(s / 3600)}시간 전`;
  if (s < 86400 * 60) return `${Math.round(s / 86400)}일 전`;
  return `${Math.round(s / 86400 / 30)}달 전`;
}

export async function api(path, opts = {}) {
  const init = { credentials: "same-origin", headers: {} };
  if (opts.body !== undefined) {
    init.method = "POST";
    init.headers["Content-Type"] = "application/json";
    init.headers["X-D2"] = "1";
    init.body = JSON.stringify(opts.body);
  }
  let r;
  try {
    r = await fetch(path, init);
  } catch {
    throw Object.assign(new Error("서버에 연결할 수 없습니다"), { status: 0 });
  }
  let data = null;
  try { data = await r.json(); } catch { /* 본문 없음 */ }
  if (!r.ok) throw Object.assign(new Error((data && data.error) || "요청 실패"), { status: r.status, data });
  return data;
}

export const TIER_NAME = { 6: "경이", 5: "전설", 4: "희귀", 3: "고급", 2: "일반" };
export const V_LABEL = { god: "갓롤", great: "준갓롤", ok: "쓸만함", meh: "애매", trash: "분해", na: "정보 없음" };
export const V_RANK = { god: 5, great: 4, ok: 3, meh: 2, na: 1, trash: 0 };
// 판정 이름표. 추정 판정(est)은 위시리스트 일치가 아니므로 항상 "추정"을 붙이고, 잠금·하나뿐인 경이는 "보관".
export const vLabel = (v) => (!v ? "" : v.hold ? "보관" : (v.est && v.g !== "na" ? "추정 " : "") + V_LABEL[v.g]);
export const vRank = (v) => (!v ? 1 : V_RANK[v.g] - (v.est && v.g !== "na" ? 0.5 : 0));
// 타일·이름표 색에 쓰는 값: 보관은 색 없이
export const vKey = (v) => (!v || v.hold ? "na" : v.g);

// 키가 있는 자식 목록 맞추기: 바뀐 것만 만들고 옮긴다
export function reconcile(parent, items, keyOf, make, update) {
  const keys = new Set(items.map((it) => String(keyOf(it))));
  const have = new Map();
  for (const el of [...parent.children]) {
    if (keys.has(el.dataset.key)) have.set(el.dataset.key, el);
    else el.remove();                     // 사라진 것부터 치워야 나머지가 제자리에 남는다
  }
  let prev = null;
  for (const item of items) {
    const key = String(keyOf(item));
    let el = have.get(key);
    if (el) update(el, item);
    else { el = make(item); el.dataset.key = key; }
    const want = prev ? prev.nextSibling : parent.firstChild;
    if (el !== want) parent.insertBefore(el, want);
    prev = el;
  }
}

// ---------- 움직임 (Web Animations: transform·opacity 만) ----------
// 화면은 인벤토리가 바뀔 때마다 통째로 다시 그리므로 CSS 등장 애니메이션을 걸면 몇 초마다 다시 재생된다.
// 그래서 등장 효과는 사용자가 화면을 바꾸거나 필터를 고른 순간에만 여기서 직접 건다. 움직임 줄이기 설정이면 아무것도 하지 않는다.
const RM = typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : { matches: true };
export const calm = () => RM.matches || typeof Element === "undefined" || !Element.prototype.animate;
let rootCss = null;
const tok = (name) => (rootCss || (rootCss = getComputedStyle(document.documentElement))).getPropertyValue(name).trim();
const ms = (name, d) => {
  const v = tok(name), n = parseFloat(v);
  return Number.isNaN(n) ? d : v.endsWith("ms") ? n : v.endsWith("s") ? n * 1000 : n;
};
const ease = () => tok("--ease-out") || "ease-out";

let enterAt = -1e9;
export const noteEnter = () => { enterAt = performance.now(); };
export const entering = () => performance.now() - enterAt < 1600;   // 화면을 막 바꾼 직후인지 (늦게 그려지는 화면용)

// 화면(탭) 전환: 부드러운 페이드 + 살짝 올라오기
export function enterView(el) {
  if (!el || calm()) return;
  el.animate([{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { duration: ms("--dur-view", 320), easing: ease() });
}

// 카드가 순서대로 떠오르기. target: 상자(안의 카드들을 찾는다) 또는 요소 배열. 화면에 보이는 앞쪽 max 개만, 요소마다 한 번만.
const CARDS = ".bc, .bg, .cx-card, .ix-build, .ix-mate, .ix-acq, .ix-end, .item-sec, .wg-card, .dup, .copy, .slot, .lo-slot, .b-sec, .flow-step";
const risen = new WeakSet();
export function reveal(target, max = 24) {
  if (!target || calm()) return;
  const box = target.nodeType ? target : null;
  const list = box ? box.querySelectorAll(CARDS) : target;
  const step = ms("--stagger", 26), dur = ms("--dur-rise", 420), easing = ease(), vh = innerHeight;
  let i = 0;
  for (const el of list) {
    if (i >= max) break;
    if (!el || !el.animate || risen.has(el)) continue;
    if (box) {
      const outer = el.parentElement && el.parentElement.closest(CARDS);    // 카드 안의 카드는 바깥 카드와 함께 움직인다
      if (outer && outer !== box && box.contains(outer)) continue;
    }
    const r = el.getBoundingClientRect();
    if (!r.height || r.bottom < 0) continue;
    if (r.top > vh) break;
    risen.add(el);
    el.animate([{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }], { duration: dur, delay: i++ * step, easing, fill: "backwards" });
  }
}

// 상세 화면 머리(빌드·도감): 색 띠가 왼쪽에서 펼쳐지고 글이 차례로 올라온다
export function headIn(el) {
  if (!el || calm()) return;
  try {
    el.animate([{ transform: "scaleX(0)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: ms("--dur-band", 640), easing: ease(), pseudoElement: "::before" });
    // 색면 위의 일렁이는 결(::after)은 띠가 펼쳐진 뒤에 스며든다 (opacity 만 — 흐름은 CSS 애니메이션이 계속한다)
    el.animate([{ opacity: 0 }, { opacity: 0, offset: 0.45 }, { opacity: 1 }], { duration: ms("--dur-band", 640) * 1.6, easing: "ease-out", pseudoElement: "::after" });
  } catch { /* pseudoElement 를 모르는 브라우저: 띠는 그대로 */ }
  reveal([...el.children].flatMap((k) => (k.classList.contains("ix-title") ? [...k.children] : [k])), 10);
}

// 펼친 내용이 살짝 내려오며 나타나기
export function unfold(el) {
  if (!el || calm() || !el.animate) return;
  el.animate([{ opacity: 0, transform: "translateY(-6px)" }, { opacity: 1, transform: "none" }], { duration: ms("--dur-unfold", 260), easing: ease() });
}

// 칩·즐겨찾기를 눌렀을 때의 작은 반응
export function pop(el) {
  if (!el || calm() || !el.animate) return;
  el.animate([{ transform: "scale(0.92)" }, { transform: "scale(1.05)", offset: 0.6 }, { transform: "none" }], { duration: ms("--dur-pop", 260), easing: "ease-out" });
}

// 불러오는 동안의 반짝이는 자리표시. kind: card(도감 카드) · row(빌드 행) · block(상세 칸)
export const skeleton = (n = 6, kind = "card") =>
  h("div", { class: "skel-list skel-" + kind, "aria-hidden": "true" }, Array.from({ length: n }, () => h("span", { class: "skel-box" })));
