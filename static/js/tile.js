// 아이템 타일 (아이콘 + 전투력 + 판정 표시)
import { h, icon, vKey } from "./util.js";
import { S, def, verdictOf, isMine } from "./store.js";

export function itemName(item) { return (def(item.h) || {}).n || "알 수 없는 아이템"; }

function signature(mid, item, v, isNew) {
  return [item.h, item.pw, item.s, item.dm, v ? v.g : "", v && v.est ? 1 : 0, v && v.hold ? 1 : 0, v && v.other ? 1 : 0,
    isNew ? 1 : 0, S.sel.has(item.id) ? 1 : 0].join("|");
}

export function paintTile(el, mid, item) {
  const d = def(item.h) || {};
  const p = S.players.get(mid);
  const isNew = !!(p && p.isNew[item.id]);
  const v = verdictOf(mid, item);
  const sig = signature(mid, item, v, isNew);
  if (el._sig === sig) return el;
  el._sig = sig;
  el.className = `it t${d.tt || 0}` + (item.s & 4 ? " mw" : "") + (S.sel.has(item.id) ? " sel" : "") +
    (el.classList.contains("match") ? " match" : "");
  el.dataset.id = item.id;
  el.dataset.mid = mid;
  const vk = vKey(v);
  if (vk !== "na") el.dataset.v = vk; else delete el.dataset.v;
  if (v && v.est && vk !== "na") el.dataset.est = "1"; else delete el.dataset.est;
  // 자기 장비만 끌어서 옮길 수 있다 (하위 직업 제외)
  el.draggable = isMine(mid) && d.it !== 16;
  el.setAttribute("aria-label", `${d.n || ""} ${d.t || ""}${item.pw ? " 전투력 " + item.pw : ""}`);
  const kids = [icon(d.i, "ic")];
  if (d.w) kids.push(icon(d.w, "wm"));
  if (item.pw != null && d.it !== 16) {
    const dm = item.dm && S.defs.damage[item.dm];
    kids.push(h("span", { class: "pw" }, dm && dm.ti && dm.e !== 1 ? icon(dm.ti) : null, String(item.pw)));
  }
  if (vk !== "na") kids.push(h("i", { class: "vd" }));
  if (v && v.other) kids.push(h("i", { class: "ob" }));     // 다른 빌드에서 가치가 있는 방어구
  if (isNew) kids.push(h("i", { class: "nw" }));
  el.replaceChildren(...kids);
  return el;
}

export function makeTile(mid, item) {
  return paintTile(h("button", { type: "button" }), mid, item);
}

// 검색어·판정 필터
export function matches(mid, item) {
  const f = S.filter;
  if (f.v) {
    const v = verdictOf(mid, item);
    if (!v || vKey(v) !== f.v) return false;
  }
  if (f.q) {
    const d = def(item.h) || {};
    const hay = [d.n, d.e, d.t];
    for (const [, ph] of item.sk || []) { const pd = def(ph); if (pd) hay.push(pd.n, pd.e); }
    if (!hay.filter(Boolean).join(" ").toLowerCase().includes(f.q)) return false;
  }
  return true;
}

export function applyFilter(root = document) {
  const active = !!(S.filter.q || S.filter.v);
  document.getElementById("app").classList.toggle("dim", active);
  if (!active) return;
  for (const el of root.querySelectorAll(".it[data-id]")) {
    const p = S.players.get(el.dataset.mid);
    const item = p && p.snap.items[el.dataset.id];
    el.classList.toggle("match", !!item && matches(el.dataset.mid, item));
  }
}
