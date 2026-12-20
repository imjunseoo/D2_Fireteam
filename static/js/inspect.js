// 장비검사 상세(모달): 고른 부위·최근 획득·선택 장비를 넘겨 보며 판정과 이유, 1위와의 비교, 착용 장비와의 비교를 본다.
// 들어오는 길은 장비 검사 화면(loadout.js)의 펼침 목록, 분대 현황의 타일, 최근 획득(G).
import { h, icon, img, TIER_NAME, V_LABEL, vLabel, vKey } from "./util.js";
import { S, def, selChar, verdictOf, loadArmor, isMine, on } from "./store.js";
import { makeTile } from "./tile.js";
import { C, statBars, needIndexes, plugRow } from "./card.js";
import { hideTip } from "./tooltip.js";
import { comparePanel } from "./compare.js";
import { actionRow } from "./actions.js";
import { bestPanel } from "./best.js";

const dlg = document.getElementById("inspect");
let queue = [], pos = 0, title = "", listEl = null, detailEl = null, tallyEl = null;

const newer = (a, b) => (BigInt(b.id) > BigInt(a.id) ? 1 : BigInt(b.id) < BigInt(a.id) ? -1 : 0);
const gearOnly = (it) => { const d = def(it.h); return d && (d.it === 2 || d.it === 3); };

export function recentQueue() {
  const mid = S.me.mid, p = S.players.get(mid);
  if (!p) return [];
  const cid = selChar(mid);
  const all = Object.values(p.snap.items).filter(gearOnly);
  const fresh = all.filter((it) => p.isNew[it.id]).sort((a, b) => p.isNew[b.id] - p.isNew[a.id]);
  const mine = all.filter((it) => it.loc === cid && !p.isNew[it.id]).sort(newer);
  return [...fresh, ...mine].slice(0, 60).map((it) => ({ mid, id: it.id }));
}

function cidForArmor(mid, item) {
  const p = S.players.get(mid), d = def(item.h) || {};
  return p.snap.order.find((c) => p.snap.chars[c].cls === d.c) || null;
}

function entry(q) {
  const p = S.players.get(q.mid);
  const item = p && p.snap.items[q.id];
  return item ? { mid: q.mid, item, d: def(item.h) || {}, v: verdictOf(q.mid, item) } : null;
}

function renderList() {
  const tally = { god: 0, great: 0, ok: 0, meh: 0, trash: 0 };
  listEl.replaceChildren(...queue.map((q, i) => {
    const e = entry(q);
    if (!e) return h("div", { class: "ins-row" }, h("span", { class: "ty" }, "사라진 아이템"));
    if (tally[vKey(e.v)] != null) tally[vKey(e.v)]++;
    return h("button", { type: "button", class: "ins-row", role: "option", "aria-selected": String(i === pos), onclick: () => go(i) },
      makeTile(e.mid, e.item),
      h("div", null, h("div", { class: "nm" }, e.d.n), h("div", { class: "ty" }, e.d.t)),
      h("span", { class: "vlabel", dataset: { v: vKey(e.v) } }, vLabel(e.v)));
  }));
  tallyEl.replaceChildren(
    h("span", { class: "god" }, "갓롤 ", h("b", null, String(tally.god))),
    h("span", { class: "great" }, "준갓롤 ", h("b", null, String(tally.great))),
    h("span", { class: "ok" }, "쓸만함 ", h("b", null, String(tally.ok))),
    h("span", { class: "meh" }, "애매 ", h("b", null, String(tally.meh))),
    h("span", { class: "trash" }, "분해 ", h("b", null, String(tally.trash))));
  const cur = listEl.children[pos];
  if (cur) cur.scrollIntoView({ block: "nearest" });
}

function perkMatrix(e) {
  const rec = new Set((e.v && e.v.rec) || []);
  const colsEl = h("div", { class: "matrix" });
  for (const [cat, ph, opts] of e.item.sk || []) {
    if (cat !== C.W_PERKS) continue;
    const pd = def(ph) || {};
    const col = h("div", { class: "mcol" }, h("div", { class: "mcol-h" }, pd.t || "특성"));
    for (const x of [ph, ...(opts || [])]) {
      const xd = def(x);
      if (!xd) continue;
      col.append(h("div", { class: "mperk" + (x === ph ? " on" : "") + (rec.has(x) ? " is-rec" : ""), title: xd.d || "" },
        h("span", { class: "perk" }, icon(xd.i)),
        h("div", null, xd.n, rec.has(x) ? h("small", null, "추천 롤에 포함") : null)));
    }
    colsEl.append(col);
  }
  return colsEl;
}

function renderDetail(animate = true) {
  const e = entry(queue[pos] || {});
  if (!e) {
    detailEl.replaceChildren(h("p", { class: "ins-empty" }, queue.length ? "이 아이템은 더 이상 인벤토리에 없습니다." : "검사할 장비가 없습니다. 분대 현황에서 장비를 클릭하거나 Shift+클릭으로 선택하세요."));
    return;
  }
  const { mid, item, d } = e;
  if (d.it === 2 && !e.v) {
    const cid = cidForArmor(mid, item);
    if (cid) loadArmor(mid, cid).then(() => { if (entry(queue[pos] || {})?.item === item) { renderDetail(false); renderList(); } });
  }
  const v = e.v;
  const dm = item.dm && S.defs.damage[item.dm];
  const p = S.players.get(mid);
  const where = item.loc === "vault" ? "보관함" : (S.defs.classes[(p.snap.chars[item.loc] || {}).cls] || "") + (item.eq ? " 장착 중" : " 소지품");
  const left = h("div", null,
    h("div", { class: "ins-title" },
      h("div", { class: "ins-kicker" },
        h("span", { class: "tierbar", style: { "--tc": `var(--tier-${{ 6: "exotic", 5: "legendary", 4: "rare", 3: "uncommon" }[d.tt] || "common"})` } }),
        h("span", null, `${TIER_NAME[d.tt] || ""} ${d.t || ""}`),
        dm ? h("span", null, dm.n) : null,
        item.pw != null ? h("span", { class: "light" }, String(item.pw)) : null,
        item.gt ? h("span", null, `티어 ${item.gt}`) : null,
        h("span", null, `${p.snap.name}, ${where}`)),
      h("h3", null, d.n),
      d.e ? h("div", { class: "en" }, d.e) : null),
    h("div", { class: "stamp", dataset: { v: vKey(v) } },
      h("div", { class: "stamp-word" },
        v && v.est && vKey(v) !== "na" ? h("span", { class: "stamp-est" }, "추정") : null,
        v ? (v.hold ? "보관" : V_LABEL[v.g]) : "판정 중",
        v && (v.full || (v.tags || []).length || v.dup) ? h("span", { class: "stamp-sub" },
          [v.g === "god" && v.full ? "완전 일치" : null, ...(v.tags || []), v.dup ? `같은 무기 ${v.dup}개 보유` : null,
            v.best ? "보유한 것 중 최고" : null].filter(Boolean).join("  ")) : null),
      h("div", null,
        h("ul", null, ((v && v.r) || []).map((r) => h("li", null, r)),
          v && v.better ? h("li", null, "더 좋은 롤의 같은 무기 보유") : null),
        v && v.via && v.via.length ? h("div", { class: "via-list" }, h("span", { class: "via-k" }, v.other ? "다른 빌드" : "빌드"),
          v.via.map((x) => h("span", { class: "via" }, h("i", { class: "dia" }), `${x.name}${v.exo ? "" : " " + x.rank + "위"}`))) : null)));
  const best = bestPanel(mid, item, (id) => jump(mid, id));
  if (best) left.append(best);
  const cmp = comparePanel(mid, item);
  if (cmp) left.append(cmp);
  const acts = isMine(mid) ? actionRow(item) : null;
  if (acts) left.append(acts);
  const colsWrap = h("div", { class: "ins-cols" });
  if (d.it === 3) {
    colsWrap.append(h("div", { class: "ins-h" }, "이 장비의 특성 전체"), perkMatrix(e),
      h("div", { class: "legend" }, h("span", null, h("i", { class: "l-on" }), "현재 선택"), h("span", null, h("i", { class: "l-rec" }), "추천 롤에 포함")));
  } else {
    const rows = (item.sk || []).filter(([, ph]) => { const pd = def(ph) || {}; return pd.pc === "armor_archetypes" || pd.pc === "intrinsics"; })
      .map(([, ph]) => plugRow(ph, { square: true, sub: ((def(ph) || {}).d || "").slice(0, 160) }));
    if (rows.length) colsWrap.append(h("div", { class: "ins-h" }, "방어구 특성"), h("div", { class: "plugs" }, rows));
    if (d.set && S.defs.sets[d.set]) {
      const set = S.defs.sets[d.set];
      colsWrap.append(h("div", { class: "ins-h", style: { "margin-top": "16px" } }, `세트 ${set.n}`),
        h("div", { class: "plugs" }, set.perks.map((sp) => h("div", { class: "plug sq" }, h("span", { class: "perk" }, icon(sp.i)),
          h("div", null, `${sp.need}개: ${sp.n}`, h("small", null, sp.d.slice(0, 140)))))));
    }
  }
  left.append(colsWrap);
  const side = h("aside", { class: "ins-side" }, h("div", null, h("div", { class: "ins-h" }, "능력치"), statBars(item, d, needIndexes(mid, item))));
  const mods = (item.sk || []).filter(([cat, ph]) => (cat === C.W_MODS || cat === C.A_MODS || cat === C.INTRINSIC) && !/비어 있음/.test((def(ph) || {}).n || ""));
  if (mods.length) side.append(h("div", null, h("div", { class: "ins-h" }, d.it === 3 ? "프레임과 개조 부품" : "개조 부품"),
    h("div", { class: "plugs" }, mods.map(([, ph]) => plugRow(ph, { square: true, sub: false })))));
  if (d.it === 3) {
    const src = h("div", { class: "source" }, v && v.est
      ? "판정 기준(추정): DIM 커뮤니티 위시리스트(voltron)에 없는 무기입니다. 같은 종류 무기들의 추천 롤에 자주 나오는 특성 조합인지로 추정했고, 위시리스트 일치가 아닙니다."
      : `판정 기준: DIM 커뮤니티 위시리스트(voltron), 롤 ${S.defs.wishlist.rolls.toLocaleString("ko")}개. 두 특성이 추천 롤과 같으면 갓롤, 하나만 같으면 쓸만함.`);
    for (const n of (v && v.notes) || []) src.append(h("q", { lang: "en" }, n));
    side.append(src);
  } else {
    const a = [...S.armor.entries()].find(([k, x]) => k.startsWith(mid + "|") && x.verdicts[item.id]);
    const n = a ? a[1].profiles.length - 1 : 0;
    side.append(h("div", { class: "source" }, `판정 기준: 내 설정과 이 직업이 쓸 수 있는 카탈로그 빌드 ${n}개 각각에서 부위별 순위를 매깁니다. 어느 하나에서라도 2위 안이면 분해로 보지 않고, 잠근 장비와 하나뿐인 경이도 분해 제안에서 뺍니다. 끼워 둔 능력치 개조 부품의 증감은 빼고 비교합니다.`));
  }
  if (d.fl) side.append(h("div", { class: "flavor" }, d.fl));
  const content = h("div", { class: "ins-content" + (animate ? " swap" : "") }, left, side);
  detailEl.replaceChildren(h("div", { class: "ins-shot", style: d.s ? { "background-image": `url("${img(d.s)}")` } : {} }), content);
  if (animate) detailEl.scrollTop = 0;
}

function go(i) {
  if (!queue.length) return;
  pos = (i + queue.length) % queue.length;
  for (const [k, el] of [...listEl.children].entries()) el.setAttribute("aria-selected", String(k === pos));
  const cur = listEl.children[pos];
  if (cur) cur.scrollIntoView({ block: "nearest" });
  renderDetail();
}

// 목록에 없는 장비(예: 같은 부위 1위 방어구)는 지금 보던 것 바로 뒤에 끼워 넣고 연다
function jump(mid, id) {
  let i = queue.findIndex((q) => q.id === id);
  if (i < 0) { i = pos + 1; queue.splice(i, 0, { mid, id }); renderList(); }
  go(i);
}

// opts: { queue, focus, title } 고른 목록 / { recent: true } 최근 획득 / 없으면 선택 항목, 그것도 없으면 최근 획득
export function openInspect(opts = {}) {
  hideTip();
  if (opts.queue) { queue = opts.queue; title = opts.title || "장비검사"; }
  else if (S.sel.size && !opts.recent) {
    queue = [];
    for (const [mid, p] of S.players) for (const id of S.sel) if (p.snap.items[id]) queue.push({ mid, id });
    title = `선택 항목 ${queue.length}개`;
  } else { queue = recentQueue(); title = "최근 획득"; }
  pos = Math.max(0, opts.focus ? queue.findIndex((q) => q.id === opts.focus) : 0);
  tallyEl = h("div", { class: "tally" });
  listEl = h("div", { class: "ins-list", role: "listbox", "aria-label": title });
  detailEl = h("div", { class: "ins-detail" });
  dlg.replaceChildren(
    h("div", { class: "ins-bar" }, h("h2", null, "장비검사"), h("span", { class: "who" }, title), tallyEl,
      h("div", { class: "keys" }, h("span", null, h("kbd", null, "↑"), h("kbd", null, "↓"), " 이동"), h("span", null, h("kbd", null, "Esc"), " 닫기"),
        h("button", { type: "button", class: "btn", onclick: () => dlg.close() }, "닫기"))),
    h("div", { class: "ins-main" }, listEl, detailEl));
  renderList();
  renderDetail();
  if (!dlg.open) dlg.showModal();
  const cur = listEl.children[pos];
  if (cur && cur.focus) cur.focus();
}

export function initInspect() {
  dlg.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "j") { e.preventDefault(); go(pos + 1); }
    else if (e.key === "ArrowUp" || e.key === "k") { e.preventDefault(); go(pos - 1); }
    else if (e.key === "g" || e.key === "G" || e.key === "ㅎ") { e.preventDefault(); dlg.close(); }
  });
  // 열려 있는 동안 인벤토리가 바뀌면 새 장비를 목록 앞에 끼운다
  on("player", (ev) => {
    if (!dlg.open) return;
    if (title === "최근 획득" && ev.arrived && ev.arrived.length) {
      const cur = queue[pos];
      queue = recentQueue();
      pos = Math.max(0, queue.findIndex((q) => cur && q.id === cur.id));
    }
    renderList();
    if (ev.changed && queue[pos]) renderDetail(false);        // 비교 대상(착용 장비)이 바뀌었을 수도 있다
  });
  on("armor", () => { if (dlg.open) { renderList(); const e = entry(queue[pos] || {}); if (e && e.d.it === 2) renderDetail(false); } });
  on("char", () => { if (dlg.open) renderDetail(false); });
}

export const inspectOpen = () => dlg.open;
