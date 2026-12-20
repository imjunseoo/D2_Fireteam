// 옮기기·장착: 로그인한 본인 아이템만. 우클릭 메뉴, 끌어다 놓기, 결과 알림(되돌리기).
import { h, api } from "./util.js";
import { S, def, selChar, isMine } from "./store.js";
import { hideTip } from "./tooltip.js";

const dlg = document.getElementById("inspect");
let toastBox = null, toastTimer = 0, menu = null;

const mine = () => S.players.get(S.me.mid);
const className = (cid) => S.defs.classes[((mine() || { snap: { chars: {} } }).snap.chars[cid] || {}).cls] || "캐릭터";

// ---------- 알림 ----------
export function toast(text, { undo = null, error = false, lines = null } = {}) {
  clearTimeout(toastTimer);
  if (!toastBox) toastBox = h("div", { class: "toast", role: "status", "aria-live": "polite" });
  const close = () => { clearTimeout(toastTimer); toastBox.remove(); };
  toastBox.className = "toast" + (error ? " err" : "");
  // replaceChildren 은 null 을 "null" 글자로 넣으므로 빈 것은 걸러서 넘긴다
  toastBox.replaceChildren(...[
    h("div", { class: "toast-text" }, h("b", null, text), lines && lines.length ? h("ul", null, lines.map((l) => h("li", null, l))) : null),
    undo ? h("button", { type: "button", class: "btn", onclick: () => { close(); move(undo); } }, "되돌리기") : null,
    h("button", { type: "button", class: "btn", "aria-label": "알림 닫기", onclick: close }, "닫기")].filter(Boolean));
  // 장비검사(모달) 가 열려 있으면 그 안에 넣어야 누를 수 있다
  (dlg.open ? dlg : document.body).append(toastBox);
  toastTimer = setTimeout(close, error ? 12000 : 9000);
}

const busy = new Set();
function mark(id, on) {
  on ? busy.add(id) : busy.delete(id);
  for (const el of document.querySelectorAll(`.it[data-id="${id}"]`)) el.classList.toggle("moving", on);
}

// body: { id, to: "vault" | 캐릭터 id, equip? }
export async function move(body) {
  if (busy.has(body.id)) return null;
  mark(body.id, true);
  try {
    const r = await api("/api/action/move", { body });
    toast(r.text, { undo: r.undo });
    return r;
  } catch (e) {
    const done = ((e.data && e.data.steps) || []).filter((s) => s.ok).map((s) => s.text);
    toast(e.message, { error: true, lines: done.length ? ["여기까지는 완료: " + done.join(", ")] : null });
    return null;
  } finally {
    mark(body.id, false);
  }
}

// extra: 소켓(개조 부품·하위 직업 구성)이나 유물도 적용할 때 { build, sockets, artifact, guard }
export async function loadout(cid, items, extra = null) {
  try {
    const r = await api("/api/action/loadout", { body: { cid, items, ...(extra || {}) } });
    toast(r.text, { error: !r.ok, lines: r.failed });
    return r;
  } catch (e) {
    toast(e.message, { error: true });
    return { ok: false, steps: (e.data && e.data.steps) || [], failed: [e.message] };
  }
}

// ---------- 이 아이템으로 할 수 있는 일 ----------
export function optionsFor(item) {
  const p = mine();
  const d = def(item.h) || {};
  if (!p || !(d.it === 2 || d.it === 3)) return [];
  if (item.pm) return [{ label: `우편함에서 꺼내기 (${className(item.loc)})`, body: { id: item.id, to: item.loc } }];
  const out = [];
  for (const cid of p.snap.order) {
    const cls = p.snap.chars[cid].cls;
    const here = item.loc === cid;
    const wearable = d.it === 3 || d.c === cls || d.c === 3 || d.c == null;
    if (wearable && !(here && item.eq)) out.push({ label: `${className(cid)}에 장착`, body: { id: item.id, to: cid, equip: true }, kind: "equip" });
    if (!here && !item.eq) out.push({ label: `${className(cid)} 인벤토리로`, body: { id: item.id, to: cid } });
  }
  if (item.loc !== "vault" && !item.eq) out.push({ label: "보관함으로", body: { id: item.id, to: "vault" } });
  return out;
}

export function actionRow(item) {
  const opts = optionsFor(item);
  if (!opts.length) return null;
  return h("div", { class: "acts", role: "group", "aria-label": "옮기기와 장착" },
    opts.map((o) => h("button", { type: "button", class: "btn", onclick: () => move(o.body) }, o.label)),
    item.eq ? h("span", { class: "note" }, "장착 중인 장비는 다른 장비를 장착해야 옮길 수 있습니다.") : null);
}

// ---------- 우클릭 메뉴 ----------
function closeMenu() {
  if (menu) { menu.remove(); menu = null; }
}

function openMenu(el, x, y) {
  const p = mine();
  const item = p && p.snap.items[el.dataset.id];
  if (!item) return;
  const opts = optionsFor(item);
  closeMenu();
  hideTip();
  const d = def(item.h) || {};
  menu = h("div", { class: "menu", role: "menu", "aria-label": `${d.n || ""} 옮기기와 장착` },
    h("div", { class: "menu-h" }, d.n || ""),
    opts.length ? opts.map((o) => h("button", { type: "button", role: "menuitem", class: "menu-i", onclick: () => { closeMenu(); move(o.body); } }, o.label))
      : h("div", { class: "menu-note" }, "옮길 수 없는 아이템입니다."),
    item.eq ? h("div", { class: "menu-note" }, "장착 중: 다른 장비를 장착하면 옮길 수 있습니다.") : null);
  document.body.append(menu);
  const w = menu.offsetWidth, hh = menu.offsetHeight;
  const px = Math.max(8, Math.min(x, innerWidth - w - 8)), py = Math.max(8, Math.min(y, innerHeight - hh - 8));
  menu.style.translate = `${Math.round(px)}px ${Math.round(py)}px`;      // 등장 애니메이션이 transform 을 쓰므로 위치는 translate 로
  const first = menu.querySelector(".menu-i");
  if (first) first.focus();
}

// ---------- 끌어다 놓기 ----------
let dragId = null, dropEl = null;

function dropTarget(target) {
  if (!dragId || !target.closest) return null;
  const col = target.closest(`.pl[data-mid="${S.me.mid}"]`);
  if (!col) return null;
  const p = mine();
  const item = p && p.snap.items[dragId];
  if (!item) return null;
  const cid = selChar(S.me.mid);
  const chr = target.closest(".char[data-cid]");
  if (chr) return chr.dataset.cid === item.loc && !item.pm ? null : { el: chr, body: { id: dragId, to: chr.dataset.cid } };
  const eq = target.closest(".slot-eq");
  const slot = target.closest(".slot");
  if (eq && slot && Number(slot.dataset.b) === item.b && !(item.loc === cid && item.eq)) return { el: eq, body: { id: dragId, to: cid, equip: true } };
  const gear = target.closest(".sec.gear");
  if (gear) return item.loc === cid && !item.pm ? null : { el: gear, body: { id: dragId, to: cid } };
  const vault = target.closest(".sec.vault");
  if (vault) return item.loc === "vault" ? null : { el: vault, body: { id: dragId, to: "vault" } };
  return null;
}

function setDrop(el) {
  if (dropEl === el) return;
  if (dropEl) dropEl.classList.remove("drop-on");
  dropEl = el;
  if (dropEl) dropEl.classList.add("drop-on");
}

export function initActions() {
  const app = document.getElementById("app");
  document.addEventListener("contextmenu", (e) => {
    const el = e.target.closest && e.target.closest(".it[data-id]");
    if (!el || el.closest("dialog") || !isMine(el.dataset.mid)) return;
    e.preventDefault();
    const r = el.getBoundingClientRect();
    // 키보드(메뉴 키)로 열면 좌표가 0 이라 타일 옆에 띄운다
    openMenu(el, e.clientX || r.right, e.clientY || r.top);
  });
  document.addEventListener("pointerdown", (e) => { if (menu && !menu.contains(e.target)) closeMenu(); });
  document.addEventListener("scroll", closeMenu, { passive: true, capture: true });
  document.addEventListener("keydown", (e) => {
    if (!menu) return;
    if (e.key === "Escape") { e.stopPropagation(); closeMenu(); return; }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const items = [...menu.querySelectorAll(".menu-i")];
    const i = items.indexOf(document.activeElement);
    const next = items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length];
    if (next) next.focus();
  }, true);

  document.addEventListener("dragstart", (e) => {
    const el = e.target.closest && e.target.closest(".it[data-id]");
    if (!el || !el.draggable || !isMine(el.dataset.mid)) return;
    dragId = el.dataset.id;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", (def((mine().snap.items[dragId] || {}).h) || {}).n || "");
    hideTip(); closeMenu();
    app.classList.add("dragging");
  });
  document.addEventListener("dragover", (e) => {
    const t = dropTarget(e.target);
    setDrop(t ? t.el : null);
    if (t) { e.preventDefault(); e.dataTransfer.dropEffect = "move"; }
  });
  document.addEventListener("drop", (e) => {
    const t = dropTarget(e.target);
    if (t) { e.preventDefault(); move(t.body); }
  });
  document.addEventListener("dragend", () => { dragId = null; setDrop(null); app.classList.remove("dragging"); });
}
