// 장비 검사 화면: 게임 속 캐릭터 화면처럼 무기는 왼쪽, 방어구는 오른쪽에 놓는다.
// 부위에 마우스를 올리거나(또는 누르거나 키보드로 고르면) 그 부위의 보유 장비 전체가 등급별로 옆에 펼쳐지고,
// 장비를 누르면 기존 장비검사 상세(inspect.js)가 그 목록 순서 그대로 열린다.
import { h, icon, img, ago, reconcile, V_LABEL, V_RANK, vLabel, vKey, vRank } from "./util.js";
import { S, def, selChar, verdictOf, loadArmor, isMine, on } from "./store.js";
import { makeTile, paintTile, applyFilter } from "./tile.js";
import { buildCard } from "./card.js";
import { openInspect, inspectOpen } from "./inspect.js";
import { renderColumn } from "./party.js";

const GRADES = ["god", "great", "ok", "meh", "trash", "na"];
const OPEN_MS = 110, SWAP_MS = 50, CLOSE_MS = 260;
const sheet = matchMedia("(max-width: 760px)");   // 좁은 화면: 목록이 아래에서 올라오는 판이라 눌러야만 연다 (app.css 와 같은 기준)
let root = null, who = null;                 // who: 보고 있는 수호자 (없으면 나)
let view = null, headEl = null, wrap = null, stage = null;   // wrap: 무대와 펼침 목록을 함께 담는 틀 (목록은 다시 그려도 그대로 둔다)
let fly = null, flyHead = null, flyList = null, flyPrev = null;
let cur = null;                              // 펼친 부위 { b, pin }. pin: 눌러서 고정 (마우스가 떠나도 닫지 않음)
let tOpen = 0, tClose = 0, tHide = 0, shown = null;
let quiet = false;                           // 코드가 포커스를 되돌리는 중 (이때는 목록을 펼치지 않는다)
const refocus = (el) => { quiet = true; el.focus({ preventScroll: true }); quiet = false; };
const btns = new Map();                      // 부위(bucket) -> 버튼

const target = () => (who && S.players.has(who) ? who : S.me.mid);
const isWeapon = (b) => S.defs.weaponBuckets.includes(b);
const whereOf = (p, it) => (it.loc === "vault" ? "보관함" : (S.defs.classes[(p.snap.chars[it.loc] || {}).cls] || "") + (it.eq ? " 장착 중" : it.pm ? " 우편함" : " 소지품"));

// 이 부위에 들어가는 보유 장비 전체: 장착, 소지품, 보관함, 다른 캐릭터. 방어구는 보고 있는 캐릭터의 직업 것만
function bucketItems(mid, b) {
  const p = S.players.get(mid), cls = (p.snap.chars[selChar(mid)] || {}).cls, weapon = isWeapon(b);
  return Object.values(p.snap.items).filter((it) => {
    if (it.b !== b) return false;
    const d = def(it.h) || {};
    return weapon ? d.it === 3 : d.it === 2 && (d.c === cls || d.c === 3);
  });
}

function grouped(mid, list) {
  const cid = selChar(mid);
  const near = (it) => (it.loc === cid ? (it.eq ? 0 : 1) : it.loc === "vault" ? 3 : 2);
  const g = Object.fromEntries(GRADES.map((k) => [k, []]));
  for (const it of list) g[vKey(verdictOf(mid, it))].push(it);
  for (const k of GRADES) {
    g[k].sort((a, b) => vRank(verdictOf(mid, b)) - vRank(verdictOf(mid, a)) || near(a) - near(b) || (b.pw || 0) - (a.pw || 0) || (a.id < b.id ? -1 : 1));
  }
  return g;
}

// ---------- 부위 한 칸 ----------
function slotEl(mid, b, row) {
  const p = S.players.get(mid), cid = selChar(mid);
  const list = bucketItems(mid, b);
  const eq = list.find((it) => it.loc === cid && it.eq);
  const d = eq ? def(eq.h) || {} : {};
  const v = eq ? verdictOf(mid, eq) : null, vk = vKey(v);
  const name = S.defs.buckets[b] || "";
  // 장착한 것보다 등급이 높은 보유 장비 수
  const better = vk === "na" ? 0 : list.filter((it) => { const x = verdictOf(mid, it); return x && vKey(x) !== "na" && V_RANK[x.g] > V_RANK[v.g]; }).length;
  let tile;
  if (eq) {
    tile = paintTile(h("span"), mid, eq);          // 보기 전용 타일: 툴팁·클릭·끌기는 버튼이 대신한다
    delete tile.dataset.id;
    tile.draggable = false;
    tile.removeAttribute("aria-label");
  } else tile = h("span", { class: "it lo-none" });
  const verdict = vLabel(v) || (eq ? (d.it === 2 && !p.snap.public ? "판정 중" : "판정 없음") : "");
  const btn = h("button", { type: "button", class: "lo-btn", dataset: { b: String(b) }, "aria-haspopup": "dialog", "aria-controls": "lo-fly",
    "aria-expanded": String(!!cur && cur.b === b),
    "aria-label": `${name}: ${eq ? `${d.n} ${verdict}` : "장착한 장비 없음"}. 보유 ${list.length}개 펼치기` }, tile);
  btn.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse" && !sheet.matches) hoverIn(b); });
  btn.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") hoverOut(); });
  btn.addEventListener("focus", () => { if (!quiet && btn.matches(":focus-visible") && !(cur && cur.b === b)) openFly(b, false); });
  btn.addEventListener("blur", (e) => { if (!(e.relatedTarget && fly.contains(e.relatedTarget))) hoverOut(); });
  btn.addEventListener("click", (e) => {
    clearTimeout(tOpen);
    if (cur && cur.b === b && cur.pin) return closeFly();
    openFly(b, true);
    if (e.detail === 0) focusFirst();             // 키보드로 눌렀으면 목록 안으로
  });
  btn.addEventListener("keydown", (e) => {
    const into = isWeapon(b) ? "ArrowRight" : "ArrowLeft";
    if (e.key === into) { e.preventDefault(); openFly(b, true); focusFirst(); return; }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const col = isWeapon(b) ? S.defs.weaponBuckets : S.defs.armorBuckets;
    const next = btns.get(col[col.indexOf(b) + (e.key === "ArrowDown" ? 1 : -1)]);
    if (next) { e.preventDefault(); next.focus(); }
  });
  btns.set(b, btn);
  return h("div", { class: `lo-slot ${isWeapon(b) ? "lo-l" : "lo-r"}`, style: { "--r": String(row) }, dataset: vk === "na" ? {} : { v: vk } }, btn,
    h("div", { class: "lo-info" },
      h("div", { class: "lo-k" }, name, h("span", null, `${list.length}개`)),
      h("div", { class: "lo-nm" }, eq ? d.n : "비어 있음"),
      eq ? h("div", { class: "lo-meta" }, h("span", { class: "vlabel", dataset: { v: vk } }, verdict), h("span", null, d.t || "")) : null,
      better ? h("div", { class: "lo-up" }, `상위 등급 ${better}개 보유`) : null));
}

function subclassEl(mid) {
  const p = S.players.get(mid), cid = selChar(mid);
  const sub = Object.values(p.snap.items).find((it) => it.loc === cid && it.b === S.defs.subclassBucket && it.eq);
  if (!sub) return h("div", { class: "lo-slot lo-l lo-sub", style: { "--r": "1" } });
  const d = def(sub.h) || {};
  const sup = (sub.sk || []).map(([, ph]) => def(ph)).find((pd) => pd && /super/.test(pd.pc || ""));
  return h("div", { class: "lo-slot lo-l lo-sub", style: { "--r": "1" } }, makeTile(mid, sub),
    h("div", { class: "lo-info" }, h("div", { class: "lo-k" }, "하위 직업"), h("div", { class: "lo-nm" }, d.n || ""),
      sup ? h("div", { class: "lo-meta" }, h("span", null, `궁극기 ${sup.n}`)) : null));
}

// 최근 획득·선택 항목: 예전 장비검사 목록으로 가는 길 (내 장비만)
function recentEl(mid) {
  if (!isMine(mid)) return null;
  const fresh = Object.keys(S.players.get(mid).isNew || {}).length, n = S.sel.size;
  return h("div", { class: "lo-slot lo-l lo-recent", style: { "--r": "5" } },
    h("button", { type: "button", class: "lo-btn", "aria-label": "최근 획득한 장비를 차례로 검사", onclick: () => openInspect({ recent: true }) },
      h("span", { class: "it lo-new" }, h("b", null, fresh ? String(fresh) : ""))),
    h("div", { class: "lo-info" },
      h("div", { class: "lo-k" }, "최근 획득", h("kbd", null, "G")),
      h("div", { class: "lo-nm" }, fresh ? `새 장비 ${fresh}개` : "획득 순으로 보기"),
      n ? h("button", { type: "button", class: "linkbtn", onclick: () => openInspect() }, `선택 항목 ${n}개 검사`)
        : h("div", { class: "lo-meta" }, h("span", null, "차례로 넘겨 보며 판정"))));
}

// ---------- 펼침 목록 ----------
function buildFly() {
  flyHead = h("div", { class: "lo-fly-h" });
  flyList = h("div", { class: "lo-fly-list" });
  flyPrev = h("aside", { class: "lo-prev", "aria-label": "고른 장비 정보" });
  fly = h("div", { id: "lo-fly", class: "lo-fly", role: "dialog", "aria-modal": "false", hidden: true },
    h("div", { class: "lo-fly-main" }, flyHead, flyList,
      h("div", { class: "lo-fly-f" }, h("span", null, h("i", { class: "k-eq" }), "장착 중"), h("span", null, h("i", { class: "k-here" }), "인벤토리"),
        h("span", null, h("i", { class: "k-vault" }), "보관함(흐리게)"), h("span", null, h("i", { class: "k-other" }), "다른 캐릭터"),
        h("span", null, h("i", { class: "k-est" }), "추정 판정"), h("span", { class: "lo-keys" }, h("kbd", null, "Esc"), " 닫기"))),
    flyPrev);
  fly.addEventListener("pointerenter", () => clearTimeout(tClose));
  fly.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") hoverOut(); });
  const pick = (e) => { const el = e.target.closest && e.target.closest(".it[data-id]"); if (el && fly.contains(el)) preview(el.dataset.id, el); };
  fly.addEventListener("pointerover", pick);
  fly.addEventListener("focusin", pick);
  fly.addEventListener("click", (e) => {
    const el = e.target.closest(".it[data-id]");
    if (!el || e.shiftKey || e.ctrlKey || e.metaKey) return;      // Shift+클릭 선택은 공통 처리(main.js)에 맡긴다
    e.stopPropagation();
    if (cur) { cur.pin = true; fly.classList.add("pin"); }          // 상세를 닫으면 이 목록으로 돌아온다
    const mid = el.dataset.mid;
    const queue = [...flyList.querySelectorAll(".it[data-id]")].map((x) => ({ mid, id: x.dataset.id }));
    openInspect({ queue, focus: el.dataset.id, title: `${S.players.get(mid).snap.name}, ${S.defs.buckets[cur ? cur.b : 0] || "장비"} ${queue.length}개 (등급순)` });
  });
  fly.addEventListener("keydown", (e) => {
    const tiles = [...flyList.querySelectorAll(".it[data-id]")], i = tiles.indexOf(document.activeElement);
    if (i < 0) return;
    let j;
    if (e.key === "ArrowRight") j = i + 1;
    else if (e.key === "ArrowLeft") j = i - 1;
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") j = rowStep(tiles, i, e.key === "ArrowDown" ? 1 : -1);
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = tiles.length - 1;
    else return;
    e.preventDefault();
    if (tiles[j]) tiles[j].focus();
  });
}

// 위·아래 줄에서 가장 가까운 타일 (등급 묶음을 넘어간다)
function rowStep(tiles, i, dir) {
  const r = tiles[i].getBoundingClientRect();
  let best = -1, gap = Infinity, top = null;
  for (let k = i + dir; k >= 0 && k < tiles.length; k += dir) {
    const q = tiles[k].getBoundingClientRect();
    if (Math.abs(q.top - r.top) < 4) continue;
    if (top == null) top = q.top; else if (Math.abs(q.top - top) > 4) break;
    if (Math.abs(q.left - r.left) < gap) { gap = Math.abs(q.left - r.left); best = k; }
  }
  return best;
}

function mark(el, it, cid) {
  el.draggable = false;
  el.classList.toggle("eq", it.loc === cid && !!it.eq);
  el.classList.toggle("here", it.loc === cid && !it.eq);
  el.classList.toggle("vault", it.loc === "vault");
  el.classList.toggle("other", it.loc !== "vault" && it.loc !== cid);
  return el;
}

function preview(id, el) {
  const mid = target(), p = S.players.get(mid), it = p && p.snap.items[id];
  for (const x of flyList.querySelectorAll(".it.cur")) x.classList.remove("cur");
  if (!it) { shown = null; flyPrev.replaceChildren(h("p", { class: "note" }, "장비에 올리면 판정과 특성이 여기에 나옵니다.")); return; }
  const tile = el || flyList.querySelector(`.it[data-id="${id}"]`);
  if (tile) {
    tile.classList.add("cur");
    for (const x of flyList.querySelectorAll(".it[tabindex='0']")) x.tabIndex = -1;
    tile.tabIndex = 0;                               // Tab 은 목록에 한 번만 멈춘다 (안에서는 화살표)
  }
  shown = id;
  flyPrev.replaceChildren(
    h("div", { class: "lo-where" }, whereOf(p, it)),
    ...buildCard(mid, it, { hint: false }),
    h("div", { class: "lo-prev-f" }, isMine(mid) ? "클릭: 자세히 · 우클릭: 옮기기·장착 · Shift+클릭: 선택" : "클릭: 자세히 · Shift+클릭: 선택"));
}

function fillFly() {
  const mid = target(), p = S.players.get(mid), b = cur.b, cid = selChar(mid);
  const list = bucketItems(mid, b), g = grouped(mid, list);
  const name = S.defs.buckets[b] || "";
  fly.setAttribute("aria-label", `${name} 보유 장비 ${list.length}개, 등급순`);
  fly.dataset.side = isWeapon(b) ? "l" : "r";
  flyHead.replaceChildren(
    h("h3", null, name), h("span", { class: "count" }, `${list.length}개`),
    h("div", { class: "tally" }, GRADES.filter((k) => g[k].length).map((k) => h("span", { class: k }, V_LABEL[k] + " ", h("b", null, String(g[k].length))))),
    h("button", { type: "button", class: "btn lo-x", onclick: () => closeFly(true) }, "닫기"));
  const keys = GRADES.filter((k) => g[k].length);
  const fillGroup = (sec, k) => {
    sec.firstChild.lastChild.textContent = String(g[k].length);
    reconcile(sec.lastChild, g[k], (it) => it.id, (it) => mark(makeTile(mid, it), it, cid), (el, it) => mark(paintTile(el, mid, it), it, cid));
  };
  reconcile(flyList, keys, (k) => k, (k) => {
    const sec = h("section", { class: "lo-g", dataset: { v: k } }, h("h4", null, h("i"), V_LABEL[k], h("b")), h("div", { class: "lo-grid" }));
    fillGroup(sec, k);
    return sec;
  }, fillGroup);
  let note = flyList.querySelector(".lo-fly-note");
  const text = !list.length ? "이 부위에 보유한 장비가 없습니다." : p.snap.public ? "아직 로그인하지 않은 수호자라 장착한 장비만 보입니다." : "";
  if (text) { if (!note) note = flyList.appendChild(h("p", { class: "note lo-fly-note" })); note.textContent = text; }
  else if (note) note.remove();
  for (const el of flyList.querySelectorAll(".it[data-id]")) el.tabIndex = -1;
  const keep = shown && list.some((it) => it.id === shown) ? shown : (list.find((it) => it.loc === cid && it.eq) || g[keys[0]] && g[keys[0]][0] || {}).id;
  preview(keep);
  if (!keep) { const first = flyList.querySelector(".it[data-id]"); if (first) first.tabIndex = 0; }
  applyFilter(fly);
}

// 부위 옆에 붙인다: 무기는 타일 오른쪽, 방어구는 타일 왼쪽. 위치는 열 때 한 번만 잡고 움직임은 transform/opacity 로만
function place() {
  const btn = cur && btns.get(cur.b);
  if (!btn || !stage) return;
  for (const k of ["left", "right", "top", "max-width", "max-height"]) fly.style.removeProperty(k);
  if (getComputedStyle(fly).position === "fixed") return;         // 좁은 화면: 아래에서 올라오는 판 (CSS)
  const sr = wrap.getBoundingClientRect(), br = btn.getBoundingClientRect(), gap = 16;
  if (isWeapon(cur.b)) {
    fly.style.setProperty("left", `${Math.round(br.right - sr.left + gap)}px`);
    fly.style.setProperty("max-width", `${Math.round(sr.right - br.right - gap - 8)}px`);
  } else {
    fly.style.setProperty("right", `${Math.round(sr.right - br.left + gap)}px`);
    fly.style.setProperty("max-width", `${Math.round(br.left - sr.left - gap - 8)}px`);
  }
  const bar = document.querySelector(".bar");
  const top = Math.max(sr.top, (bar ? bar.getBoundingClientRect().bottom : 0)) + 8, bottom = Math.min(sr.bottom, innerHeight) - 8;
  fly.style.setProperty("max-height", `${Math.max(260, Math.round(bottom - top))}px`);
  const y = Math.max(top, Math.min(br.top - 14, bottom - fly.offsetHeight));
  fly.style.setProperty("top", `${Math.round(y - sr.top)}px`);
  fly.style.setProperty("--caret", `${Math.round(br.top + br.height / 2 - y)}px`);
}

function syncButtons() {
  for (const [b, btn] of btns) btn.setAttribute("aria-expanded", String(!!cur && cur.b === b));
}

function openFly(b, pin) {
  clearTimeout(tOpen); clearTimeout(tClose); clearTimeout(tHide);
  if (!stage || !S.players.get(target())) return;
  const same = cur && cur.b === b;
  cur = { b, pin: !!pin || !!(cur && cur.pin) };      // 한번 고정하면 다른 부위로 옮겨 가도 고정
  const grew = fly.classList.contains("pin") !== cur.pin;
  fly.classList.toggle("pin", cur.pin);
  if (same && !fly.hidden) { if (grew) place(); return syncButtons(); }
  shown = null;
  fly.hidden = false;
  fillFly();
  flyList.scrollTop = 0;
  place();
  syncButtons();
  void fly.offsetWidth;                       // 등장 전환이 시작되게
  fly.classList.add("show");
}

function closeFly(now) {
  clearTimeout(tOpen); clearTimeout(tClose);
  if (!fly || !cur) return;
  const inside = fly.contains(document.activeElement), btn = btns.get(cur.b);
  cur = null;
  syncButtons();
  fly.classList.remove("show", "pin");
  clearTimeout(tHide);
  if (now === true) fly.hidden = true;
  else tHide = setTimeout(() => { if (!cur) fly.hidden = true; }, 220);
  if (inside && btn) refocus(btn);
}

function hoverIn(b) {
  clearTimeout(tClose); clearTimeout(tOpen);
  if (cur && cur.b === b) return;
  tOpen = setTimeout(() => openFly(b, false), cur ? SWAP_MS : OPEN_MS);
}

function hoverOut() {
  clearTimeout(tOpen); clearTimeout(tClose);
  tClose = setTimeout(function later() {
    if (!cur || cur.pin) return;
    // 아직 그 위에 있거나, 키보드로 안을 보고 있으면 그대로 둔다
    if (fly.matches(":hover") || fly.contains(document.activeElement) || [...btns.values()].some((x) => x.matches(":hover") || x.matches(":focus-visible"))) return;
    // 우클릭 메뉴나 상세가 떠 있는 동안에는 닫지 않는다
    if (document.querySelector(".menu") || inspectOpen()) { tClose = setTimeout(later, CLOSE_MS); return; }
    closeFly();
  }, CLOSE_MS);
}

function focusFirst() {
  const el = flyList.querySelector(".it[tabindex='0']") || flyList.querySelector(".it[data-id]");
  if (el) el.focus({ preventScroll: true });
}

// ---------- 화면 ----------
function chip(label, pressed, onclick) {
  return h("button", { type: "button", class: "chip", "aria-pressed": String(pressed), onclick }, label);
}

function render() {
  if (!root || S.view !== "inspect") return;
  const mid = target(), p = S.players.get(mid);
  if (!p) {
    closeFly(true);
    root.replaceChildren(h("p", { class: "state-msg", role: "status" }, "인벤토리 불러오는 중"));
    return;
  }
  if (!view) {
    buildFly();
    wrap = h("div", { class: "lo-wrap" }, fly);
    view = h("div", { class: "loview" }, wrap);
  }
  const cid = selChar(mid), ch = p.snap.chars[cid] || {};
  if (!p.snap.public) loadArmor(mid, cid);
  const act = document.activeElement;
  const focusB = stage && stage.contains(act) ? act.dataset.b : null;
  const focusG = headEl && headEl.contains(act) && act.parentNode.getAttribute("aria-label");
  const players = S.roster.map((r) => r.mid).filter((m) => S.players.has(m)).sort((a, b) => (b === S.me.mid) - (a === S.me.mid));
  const armor = S.armor.get(`${mid}|${cid}`), need = armor ? armor.weights : null;
  btns.clear();
  const head = h("header", { class: "lo-head" },
    h("h2", null, "장비 검사"),
    players.length > 1 ? h("div", { class: "lo-chips", role: "group", "aria-label": "수호자 선택" },
      players.map((m) => chip(S.players.get(m).snap.name, m === mid, () => { who = m; closeFly(true); render(); }))) : null,
    h("div", { class: "lo-chips", role: "group", "aria-label": "캐릭터 선택" }, p.snap.order.map((c) =>
      chip(`${S.defs.classes[p.snap.chars[c].cls] || ""} ${p.snap.chars[c].light}`, c === cid, () => { S.char[mid] = c; closeFly(true); renderColumn(mid); render(); }))),
    p.snap.public ? h("span", { class: "note" }, "공개 정보만: 장착한 장비만 보입니다") : null,
    h("div", { class: "lo-legend", "aria-label": "등급 색" },
      GRADES.slice(0, 5).map((k) => h("span", { dataset: { v: k } }, h("i"), V_LABEL[k]))));
  const w = S.defs.weaponBuckets, a = S.defs.armorBuckets;
  const next = h("div", { class: "lo-stage" },
    h("div", { class: "lo-center" },
      h("div", { class: "lo-rings", "aria-hidden": "true" }),
      h("div", { class: "lo-plate", style: ch.emblemBg ? { "background-image": `url("${img(ch.emblemBg)}")` } : {} },
        h("b", null, p.snap.name), h("span", null, [S.defs.classes[ch.cls], p.snap.online ? "게임 중" : `${ago(p.snap.lastPlayed)} 접속`].filter(Boolean).join(" · "))),
      h("p", { class: "lo-hint" }, "부위에 마우스를 올리거나 누르면 그 부위의 보유 장비가 등급순으로 펼쳐집니다.")),
    subclassEl(mid), w.map((b, i) => slotEl(mid, b, i + 2)), recentEl(mid),
    h("div", { class: "lo-power" }, h("span", null, "전투력"), h("strong", null, String(ch.light ?? ""))),
    h("div", { class: "lo-stats", role: "group", "aria-label": "능력치" }, S.defs.armorStats.map((sh, i) => {
      const sd = S.defs.stats[sh];
      return h("div", { class: "lo-stat" + (need && need[i] ? " need" : ""), title: need && need[i] ? `${sd.n} (내 설정의 필요 능력치)` : sd.n },
        h("span", null, sd.n), h("b", null, String(ch.stats ? ch.stats[sh] ?? 0 : 0)), icon(sd.i, null, ""));
    })),
    a.map((b, i) => slotEl(mid, b, i + 1)));
  if (headEl) headEl.replaceWith(head); else view.prepend(head);
  if (stage) stage.replaceWith(next); else wrap.prepend(next);
  headEl = head; stage = next;
  if (view.parentNode !== root) root.replaceChildren(view);
  if (cur && btns.has(cur.b)) { fillFly(); place(); syncButtons(); }
  else if (cur) closeFly(true);
  if (focusB && btns.has(Number(focusB))) refocus(btns.get(Number(focusB)));
  else if (focusG) { const el = [...head.querySelectorAll("[role=group]")].find((x) => x.getAttribute("aria-label") === focusG); if (el) (el.querySelector("[aria-pressed=true]") || el.firstChild).focus({ preventScroll: true }); }
}

export function initLoadout(container) {
  root = container;
  on("view", () => { if (S.view === "inspect") render(); else closeFly(true); });
  on("player", (e) => { if (S.view === "inspect" && (!e || e.mid === target())) render(); });
  on("armor", (e) => { if (S.view === "inspect" && (!e || e.mid === target())) render(); });
  on("roster", () => { if (S.view === "inspect") render(); });
  on("selection", () => { if (S.view === "inspect") render(); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !cur || S.view !== "inspect" || inspectOpen() || document.querySelector(".menu")) return;
    e.preventDefault();
    closeFly();
  });
  document.addEventListener("pointerdown", (e) => {
    if (!cur || S.view !== "inspect" || inspectOpen()) return;
    const t = e.target;
    if (t.closest && (t.closest(".lo-fly, .lo-btn[data-b], .menu, .toast"))) return;
    closeFly();
  });
  addEventListener("resize", () => { if (cur && S.view === "inspect") place(); });
}
