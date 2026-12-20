// 내 인벤토리 창: 상단 바 오른쪽 끝 버튼으로 어느 화면에서나 연다. 로그인한 본인 장비만 보여 준다.
// 타일은 다른 화면과 같다 (클릭: 장비검사, 우클릭: 옮기기·장착, 검색·판정 필터 적용).
import { h, api, reconcile } from "./util.js";
import { S, selChar, loadArmor, on, emit } from "./store.js";
import { makeTile, paintTile, applyFilter } from "./tile.js";
import { toast } from "./actions.js";

const SLOT_MAX = 9;            // 부위마다 장착 중인 것 말고 들고 다닐 수 있는 수
let panel = null, btn = null, head = null, body = null, note = null, at = "char";   // at: char(캐릭터) / vault(보관함)
let job = null;                // 지금 새로 받는 중이면 { before, changed, timer }
const pulls = [];              // "새로 받기" 버튼들 (상단 바, 창)
const groups = new Map();      // 구역 이름 -> { el, count, grid }

const byPower = (a, b) => (b.eq ? 1 : 0) - (a.eq ? 1 : 0) || (b.pw || 0) - (a.pw || 0);

// 보여 줄 구역: [이름, 개수 글자, 장비 목록, 가득 찼는지]
export function sections(items, cid, place, defs) {
  const all = Object.values(items), out = [];
  for (const b of [...defs.weaponBuckets, ...defs.armorBuckets]) {
    const list = all.filter((it) => it.b === b && !it.pm && it.loc === (place === "vault" ? "vault" : cid)).sort(byPower);
    const n = list.filter((it) => !it.eq).length;
    out.push([defs.buckets[b], place === "vault" ? `${n}개` : `${n}/${SLOT_MAX}`, list, place !== "vault" && n >= SLOT_MAX]);
  }
  if (place !== "vault") {
    const known = new Set([...defs.weaponBuckets, ...defs.armorBuckets]);
    const post = all.filter((it) => it.pm && it.loc === cid && known.has(it.b)).sort(byPower);
    if (post.length) out.push(["우편함", `${post.length}개`, post, false]);
  }
  return out;
}

function group(name) {
  let g = groups.get(name);
  if (!g) {
    const count = h("span", { class: "inv-n" }), grid = h("div", { class: "vgrid" });
    g = { count, grid, el: h("section", { class: "inv-sec" }, h("h3", null, name, count), grid) };
    groups.set(name, g);
  }
  return g;
}

function paint() {
  if (!panel || panel.hidden) return;
  const mid = S.me.mid, p = S.players.get(mid);
  if (!p) { head.replaceChildren(); body.replaceChildren(h("p", { class: "note" }, "인벤토리 불러오는 중")); return; }
  const cid = selChar(mid);
  const chip = (label, pressed, onclick) => h("button", { type: "button", class: "chip", "aria-pressed": String(pressed), onclick }, label);
  head.replaceChildren(
    ...p.snap.order.map((c) => chip(`${S.defs.classes[p.snap.chars[c].cls] || ""} ${p.snap.chars[c].light}`, at === "char" && c === cid,
      () => { at = "char"; S.char[mid] = c; emit("char", { mid }); paint(); })),
    chip("보관함", at === "vault", () => { at = "vault"; paint(); }));
  const list = sections(p.snap.items, cid, at, S.defs);
  const els = list.map(([name, count, items, full]) => {
    const g = group(name);
    g.count.textContent = count;
    if (full) g.count.dataset.full = "1"; else delete g.count.dataset.full;
    reconcile(g.grid, items, (it) => it.id, (it) => makeTile(mid, it), (el, it) => paintTile(el, mid, it));
    for (const el of g.grid.children) {
      const it = p.snap.items[el.dataset.id];
      if (it && it.eq) el.dataset.eq = "1"; else delete el.dataset.eq;
    }
    return g.el;
  });
  // 구역이 그대로면 다시 붙이지 않는다 (스크롤·초점 유지)
  if (els.length !== body.children.length || els.some((el, i) => body.children[i] !== el)) body.replaceChildren(...els);
  applyFilter(panel);
}

export function toggleInventory(open = !!(panel && panel.hidden)) {
  if (!panel || panel.hidden === !open) return;
  panel.hidden = !open;
  btn.setAttribute("aria-expanded", String(open));
  if (open) {
    paint();
    // 방어구 판정은 캐릭터별로 따로 받는다
    const p = S.players.get(S.me.mid);
    if (p) for (const c of p.snap.order) loadArmor(S.me.mid, c);
  } else if (panel.contains(document.activeElement)) btn.focus();
}
export const inventoryOpen = () => !!panel && !panel.hidden;

// ---------- 지금 새로 받기: 자동 확인(약 20초)을 기다리지 않고 번지에서 바로 다시 받는다 ----------
function say(text, state = "") {
  note.textContent = text;
  note.dataset.state = state;
  for (const b of pulls) b.title = text || "번지에서 내 인벤토리를 지금 다시 받기 (U)";
}
function finish(text, state) {
  if (!job) return;
  clearTimeout(job.timer);
  job = null;
  for (const b of pulls) { b.disabled = false; b.removeAttribute("data-busy"); }
  say(text, state);
  if (panel.hidden) toast(text, { error: state === "error" });      // 창이 닫혀 있으면 알림으로
}
const fetchedAt = () => (S.players.get(S.me.mid) || { fetched: 0 }).fetched;
const myError = () => (S.roster.find((r) => r.mid === S.me.mid) || {}).error;

export async function pullNow() {
  if (job) return;
  job = { before: fetchedAt(), changed: new Set(), timer: setTimeout(() => finish("번지 응답이 늦습니다. 잠시 뒤 다시 눌러 주세요.", "error"), 20000) };
  for (const b of pulls) { b.disabled = true; b.dataset.busy = "1"; }
  say("번지에서 받는 중");
  try {
    const r = await api("/api/refresh", { body: {} });
    if (r.wait > 0) finish(`방금 받았습니다. ${Math.ceil(r.wait)}초 뒤에 다시 누를 수 있습니다.`, "");
  } catch (e) { finish(e.message, "error"); }
}
// 새 응답이 도착했는지: 확인 시각이 바뀌면 끝 (바뀐 장비가 없어도 시각은 온다)
function arrived() {
  if (!job) return;
  if (myError()) return finish(myError(), "error");
  if (fetchedAt() === job.before) return;
  const n = job.changed.size;
  const t = new Date().toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  finish(`${t} 받음 · ${n ? `바뀐 장비 ${n}개` : "바뀐 장비 없음"}`, "ok");
}

// 상단 바에 넣을 버튼과 창을 만든다
export function initInventory() {
  btn = h("button", { type: "button", class: "btn inv-btn", "aria-expanded": "false", "aria-controls": "inv-panel", title: "내 장비를 어느 화면에서나 바로 보기 (I)",
    onclick: () => toggleInventory() }, "내 인벤토리");
  const pull = (label, cls = "") => { const b = h("button", { type: "button", class: "btn " + cls, onclick: pullNow }, label); pulls.push(b); return b; };
  note = h("p", { class: "note inv-note", role: "status" });
  const quick = pull("새로 받기", "inv-pull");
  head = h("div", { class: "inv-chars", role: "group", "aria-label": "볼 곳" });
  body = h("div", { class: "inv-body" });
  panel = h("aside", { id: "inv-panel", class: "inv-panel", hidden: true, "aria-label": "내 인벤토리" },
    h("div", { class: "inv-head" }, h("h2", null, "내 인벤토리"), pull("지금 새로 받기"), h("button", { type: "button", class: "btn", "aria-label": "내 인벤토리 닫기", onclick: () => toggleInventory(false) }, "닫기")),
    note, head, body, h("p", { class: "note" }, "클릭하면 장비검사, 우클릭하면 옮기기·장착. 밝은 테두리는 장착 중입니다."));
  say("");
  on("player", (e) => {
    if (e.mid !== S.me.mid) return;
    if (job && e.changed) for (const id of e.changed) job.changed.add(id);
    paint();
    arrived();
  });
  on("live", arrived); on("roster", arrived);
  on("armor", (e) => { if (e.mid === S.me.mid) paint(); });
  on("char", (e) => { if (e.mid === S.me.mid) paint(); });
  on("selection", paint);
  return { btn, quick, panel };
}
