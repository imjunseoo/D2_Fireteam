// 분대 현황: 플레이어마다 한 열. 바뀐 칸만 다시 그린다.
import { h, icon, img, ago, api, reconcile } from "./util.js";
import { S, def, selChar, loadArmor, verdictOf, on, emit } from "./store.js";
import { makeTile, paintTile, applyFilter, itemName } from "./tile.js";
import { C, viaChip } from "./card.js";

const cols = new Map();        // mid -> { el, parts }
const vaultOpen = new Map();   // mid -> bool
let root = null;

const bucketName = (b) => S.defs.buckets[b] || "";
const total = (it) => (it.ab ? it.ab.reduce((a, b) => a + b, 0) : 0);

function itemsAt(p, loc, bucket) {
  const out = [];
  for (const it of Object.values(p.snap.items)) if (it.loc === loc && it.b === bucket) out.push(it);
  return out;
}

function sortVault(list) {
  return list.sort((a, b) => {
    const da = def(a.h) || {}, db = def(b.h) || {};
    if (da.it === 2) return total(b) - total(a) || (da.n || "").localeCompare(db.n || "", "ko");
    return (da.t || "").localeCompare(db.t || "", "ko") || (da.n || "").localeCompare(db.n || "", "ko") || (b.pw || 0) - (a.pw || 0);
  });
}

// ---------- 열 뼈대 ----------
function makeColumn(mid) {
  const plate = h("header", { class: "plate" });
  const statline = h("div", { class: "statline" });
  const status = h("div");
  const gear = h("div", { class: "sec gear" });
  const vault = h("div", { class: "sec vault" });
  const body = h("div", { class: "pl-body" }, gear, vault);
  const el = h("section", { class: "pl", dataset: { mid }, "aria-label": "수호자" }, plate, statline, status, body);
  return { el, plate, statline, status, gear, vault, body, slots: new Map(), groups: new Map() };
}

function renderPlate(col, mid) {
  const p = S.players.get(mid);
  const r = S.roster.find((x) => x.mid === mid) || {};
  const cid = selChar(mid);
  const ch = p.snap.chars[cid];
  col.plate.style.backgroundImage = ch && ch.emblemBg ? `url("${img(ch.emblemBg)}")` : "";
  const state = p.snap.online ? "게임 중" : `오프라인, ${ago(p.snap.lastPlayed)} 접속`;
  col.plate.replaceChildren(
    h("div", { class: "plate-id" },
      h("h2", null, p.snap.name, p.snap.code ? h("span", { class: "code" }, "#" + p.snap.code) : null),
      h("div", { class: "plate-meta" },
        ch ? h("span", null, S.defs.classes[ch.cls] || "") : null,
        ch ? h("span", { class: "light" }, String(ch.light)) : null,
        h("span", null, state),
        r.inParty ? h("span", null, "분대원") : null,
        p.snap.public ? h("span", null, "공개 정보만 표시") : null)),
    h("nav", { class: "chars", "aria-label": "캐릭터 선택" }, p.snap.order.map((c) => {
      const cc = p.snap.chars[c];
      return h("button", { type: "button", class: "char", "aria-pressed": String(c === cid), dataset: { cid: c },
        onclick: () => { S.char[mid] = c; renderColumn(mid); emit("char", { mid }); } },
        `${S.defs.classes[cc.cls] || ""} ${cc.light}`);
    })));
  col.statline.replaceChildren(...S.defs.armorStats.map((sh) => {
    const sd = S.defs.stats[sh];
    return h("div", { class: "stat", title: sd.n }, icon(sd.i, null, ""), String(ch ? ch.stats[sh] ?? 0 : 0), h("span", null, sd.n));
  }));
}

function renderStatus(col, mid) {
  const r = S.roster.find((x) => x.mid === mid) || {};
  if (r.error) {
    col.status.replaceChildren(h("div", { class: "state-msg err", role: "alert" }, r.error,
      h("button", { type: "button", class: "btn", onclick: () => api("/api/refresh", { body: {} }).catch(() => {}) }, "다시 시도")));
  } else col.status.replaceChildren();
}

// ---------- 장착 장비 한 칸 ----------
function slotInfo(mid, eq) {
  const d = def(eq.h) || {};
  const info = h("div", { class: "slot-info" }, h("div", { class: "slot-name" }, d.n || ""));
  const type = h("div", { class: "slot-type" }, h("span", null, d.t || ""));
  info.append(type);
  if (d.it === 3) {
    const hit = new Set((eq.v && eq.v.hit) || []);
    const perks = (eq.sk || []).filter(([cat]) => cat === C.W_PERKS).slice(0, 5);
    info.append(h("div", { class: "perks" }, perks.map(([, ph]) => {
      const pd = def(ph) || {};
      return h("span", { class: "perk" + (hit.has(ph) ? " hit" : ""), title: pd.n }, icon(pd.i, null, pd.n));
    })));
  } else if (d.it === 2 && eq.ab) {
    const a = [...S.armor.entries()].find(([k, v]) => k.startsWith(mid + "|") && v.verdicts[eq.id]);
    const w = a ? a[1].weights : null;
    info.append(h("div", { class: "ministats" }, eq.ab.map((v, i) => { const sd = S.defs.stats[S.defs.armorStats[i]]; return h(w && w[i] ? "b" : "span", { class: w && w[i] ? "need" : null, title: sd.n }, icon(sd.i, null, sd.n), String(v)); }),
    ));
    type.append(h("span", null, `총합 ${total(eq)}`));
    const v = verdictOf(mid, eq);
    const chip = v && v.other ? viaChip(v) : null;      // 가치가 다른 빌드에서 나오는 방어구
    if (chip) info.append(chip);
  } else if (d.it === 16) {
    const sup = (eq.sk || []).map(([, ph]) => def(ph)).find((pd) => pd && /super/.test(pd.pc || ""));
    if (sup) type.append(h("span", null, `궁극기 ${sup.n}`));
    const extra = (eq.sk || []).filter(([, ph]) => /aspect|fragment/.test((def(ph) || {}).pc || "")).slice(0, 8);
    info.append(h("div", { class: "perks" }, extra.map(([, ph]) => h("span", { class: "perk", title: def(ph).n }, icon(def(ph).i, null, def(ph).n)))));
  }
  return info;
}

function renderSlot(col, mid, bucket) {
  const p = S.players.get(mid);
  const cid = selChar(mid);
  let slot = col.slots.get(bucket);
  if (!slot) {
    const eqBox = h("div", { class: "slot-eq" });
    const infoBox = h("div");
    const inv = h("div", { class: "slot-inv" });
    const el = h("div", { class: "slot", dataset: { b: bucket } }, eqBox, infoBox, inv);
    slot = { el, eqBox, infoBox, inv };
    col.slots.set(bucket, slot);
    col.gear.append(el);
  }
  const all = itemsAt(p, cid, bucket);
  const eq = all.find((it) => it.eq);
  if (eq) {
    reconcile(slot.eqBox, [eq], (it) => it.id, (it) => makeTile(mid, it), (el, it) => paintTile(el, mid, it));
    slot.infoBox.replaceChildren(slotInfo(mid, eq));
  } else {
    slot.eqBox.replaceChildren(h("div", { class: "skel still", style: { animation: "none", opacity: "0.3" } }));
    slot.infoBox.replaceChildren(h("div", { class: "slot-empty" }, `${bucketName(bucket)} 없음`));
  }
  const rest = all.filter((it) => !it.eq).sort((a, b) => (b.pw || 0) - (a.pw || 0));
  reconcile(slot.inv, rest, (it) => it.id, (it) => makeTile(mid, it), (el, it) => paintTile(el, mid, it));
}

// ---------- 보관함 ----------
function vaultBuckets(p, cid) {
  return [...S.defs.weaponBuckets, ...S.defs.armorBuckets];
}

function renderVaultGroup(col, mid, bucket) {
  const p = S.players.get(mid);
  const cls = (p.snap.chars[selChar(mid)] || {}).cls;
  let g = col.groups.get(bucket);
  if (!g) return;
  let list = itemsAt(p, "vault", bucket);
  if (S.defs.armorBuckets.includes(bucket)) list = list.filter((it) => (def(it.h) || {}).c === cls);
  sortVault(list);
  g.count.textContent = String(list.length);
  g.el.hidden = !list.length;
  reconcile(g.grid, list, (it) => it.id, (it) => makeTile(mid, it), (el, it) => paintTile(el, mid, it));
}

function renderVault(col, mid) {
  const p = S.players.get(mid);
  if (p.snap.public) {
    col.vault.replaceChildren(h("div", { class: "sec-head" }, h("h3", null, "보관함")),
      h("p", { class: "note" }, "아직 로그인하지 않은 수호자. 로그인하면 보관함과 소지품이 표시됩니다."));
    col.groups.clear();
    return;
  }
  const n = Object.values(p.snap.items).filter((it) => it.loc === "vault").length;
  const open = vaultOpen.has(mid) ? vaultOpen.get(mid) : col.el.clientWidth >= 940 || S.roster.length <= 1;
  if (!col.vaultHead) {
    col.vaultCount = h("span", { class: "count" });
    col.vaultBtn = h("button", { type: "button", class: "btn", onclick: () => { vaultOpen.set(mid, col.vaultBody.hidden); renderVault(col, mid); applyFilter(col.el); } });
    col.vaultHead = h("div", { class: "sec-head" }, h("h3", null, "보관함"), col.vaultCount, col.vaultBtn);
    col.vaultBody = h("div", { class: "vault-body" });
    col.vault.replaceChildren(col.vaultHead, col.vaultBody);
  }
  col.vaultCount.textContent = `${n}개`;
  col.vaultBtn.textContent = open ? "접기" : "펼치기";
  col.vaultBtn.setAttribute("aria-expanded", String(open));
  col.vaultBody.hidden = !open;
  if (!open) return;
  for (const b of vaultBuckets(p)) {
    if (!col.groups.has(b)) {
      const count = h("span");
      const grid = h("div", { class: "vgrid" });
      const el = h("div", { class: "vgroup" }, h("h4", null, bucketName(b) + " ", count), grid);
      col.groups.set(b, { el, grid, count });
      col.vaultBody.append(el);
    }
    renderVaultGroup(col, mid, b);
  }
}

// ---------- 열 전체 ----------
export function renderColumn(mid) {
  const col = cols.get(mid);
  const p = S.players.get(mid);
  if (!col) return;
  renderStatus(col, mid);
  if (!p) {
    col.plate.replaceChildren(h("div", { class: "plate-id" }, h("h2", null, (S.roster.find((x) => x.mid === mid) || {}).name || "수호자")));
    col.gear.replaceChildren(h("div", { class: "state-msg", role: "status" }, "인벤토리 불러오는 중"),
      ...Array.from({ length: 4 }, () => h("div", { class: "slot" }, h("div", { class: "skel" }))));
    col.slots.clear();
    col.loaded = false;
    return;
  }
  if (!col.loaded) {
    col.gear.replaceChildren(h("div", { class: "sec-head" }, h("h3", null, "장착 장비")));
    col.slots.clear();
    col.loaded = true;
  }
  renderPlate(col, mid);
  for (const b of [S.defs.subclassBucket, ...S.defs.weaponBuckets, ...S.defs.armorBuckets]) renderSlot(col, mid, b);
  renderVault(col, mid);
  applyFilter(col.el);
  loadArmor(mid, selChar(mid));
}

function seat() {
  return h("section", { class: "pl seat", "aria-label": "빈 자리" },
    h("div", { class: "seat-mark" }),
    h("b", null, "아직 로그인하지 않은 수호자"),
    h("span", null, "분대원이 이 서버에 번지 계정으로 로그인하면 이 자리에 표시됩니다."));
}

export function renderParty() {
  if (!root) return;
  const mids = S.roster.map((r) => r.mid);
  // 내가 맨 앞
  mids.sort((a, b) => (b === S.me.mid) - (a === S.me.mid));
  for (const mid of [...cols.keys()]) if (!mids.includes(mid)) { cols.get(mid).el.remove(); cols.delete(mid); }
  const order = [];
  for (const mid of mids) {
    if (!cols.has(mid)) cols.set(mid, makeColumn(mid));
    order.push(cols.get(mid).el);
  }
  root.querySelectorAll(".seat").forEach((el) => el.remove());
  const seats = Math.max(0, 3 - mids.length);
  for (let i = 0; i < seats; i++) order.push(seat());
  root.style.gridTemplateColumns = [...mids.map(() => "minmax(0, 1fr)"), ...Array(seats).fill("minmax(0, 220px)")].join(" ");
  order.forEach((el, i) => { if (root.children[i] !== el) root.insertBefore(el, root.children[i] || null); });
  for (const mid of mids) renderColumn(mid);
}

export function initParty(container) {
  root = h("div", { class: "party" });
  container.append(root);
  on("roster", renderParty);
  on("player", (ev) => {
    const col = cols.get(ev.mid);
    if (!col) return renderParty();
    const p = S.players.get(ev.mid);
    if (ev.full || ev.chars || !col.loaded) return renderColumn(ev.mid);
    if (ev.meta) renderPlate(col, ev.mid);
    const cid = selChar(ev.mid);
    let vaultTouched = false;
    for (const key of ev.buckets || []) {
      const [loc, b] = key.split("|");
      if (loc === cid && col.slots.has(Number(b))) renderSlot(col, ev.mid, Number(b));
      else if (loc === "vault") { vaultTouched = true; if (col.groups.has(Number(b)) && !col.vaultBody.hidden) renderVaultGroup(col, ev.mid, Number(b)); }
    }
    if (vaultTouched && col.vaultCount) col.vaultCount.textContent = `${Object.values(p.snap.items).filter((it) => it.loc === "vault").length}개`;
    for (const id of ev.arrived || []) {
      const el = col.el.querySelector(`.it[data-id="${id}"]`);
      if (el) el.classList.add("arrive");
    }
    applyFilter(col.el);
    loadArmor(ev.mid, cid);
  });
  on("armor", ({ mid }) => {
    const col = cols.get(mid);
    const p = S.players.get(mid);
    if (!col || !p) return;
    for (const el of col.el.querySelectorAll(".it[data-id]")) {
      const it = p.snap.items[el.dataset.id];
      if (it && it.ab) paintTile(el, mid, it);
    }
    const cid = selChar(mid);
    for (const b of S.defs.armorBuckets) if (col.slots.has(b)) {
      const eq = itemsAt(p, cid, b).find((it) => it.eq);
      if (eq) col.slots.get(b).infoBox.replaceChildren(slotInfo(mid, eq));
    }
    applyFilter(col.el);
  });
  on("selection", () => {
    for (const el of root.querySelectorAll(".it[data-id]")) el.classList.toggle("sel", S.sel.has(el.dataset.id));
  });
  renderParty();
}

export { itemsAt, itemName };
