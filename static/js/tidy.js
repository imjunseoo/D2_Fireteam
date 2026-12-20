// 정리: 주입 도우미(부위별 주입 재료 후보)와 중복 장비(같은 무기 사본 나란히 보기). 내 계정만.
import { h, icon, vLabel, vKey, vRank, reveal, entering } from "./util.js";
import { S, def, selChar, loadArmor, on } from "./store.js";
import { makeTile } from "./tile.js";
import { C } from "./card.js";

let root = null, seq = 0;

const where = (p, it) => (it.loc === "vault" ? "보관함" : (S.defs.classes[(p.snap.chars[it.loc] || {}).cls] || "") + (it.eq ? " 장착 중" : it.pm ? " 우편함" : " 소지품"));

function itemCell(mid, it) {
  const p = S.players.get(mid), d = def(it.h) || {};
  return h("div", { class: "rcell" }, makeTile(mid, it),
    h("div", null, h("div", { class: "nm" }, d.n), h("div", { class: "ty" }, `${d.t || ""}  ${where(p, it)}`)));
}

function infuseTable(mid, data) {
  const p = S.players.get(mid);
  return h("table", { class: "rtable" },
    h("thead", null, h("tr", null, h("th", null, "부위"), h("th", null, "장착 중"), h("th", { class: "n" }, "전투력"), h("th"),
      h("th", null, "주입 재료 후보"), h("th", { class: "n" }, "전투력"), h("th", { class: "n" }, "상승"), h("th", null, "재료로 써도 되는 이유"))),
    h("tbody", null, data.infuse.map((r) => {
      const cur = p.snap.items[r.cur], f = r.fodder && p.snap.items[r.fodder];
      if (!cur) return null;
      return h("tr", { class: f ? null : "same" },
        h("td", null, S.defs.buckets[r.b]), h("td", null, itemCell(mid, cur)), h("td", { class: "n" }, String(r.pw)),
        h("td", { class: "arrow-cell", "aria-hidden": "true" }, f ? "◂" : ""),
        h("td", null, f ? itemCell(mid, f) : h("span", { class: "ty" }, r.higher ? "안전한 재료 없음" : "더 높은 장비 없음")),
        h("td", { class: "n" }, f ? String(f.pw) : ""),
        h("td", { class: "n" }, f ? h("small", { class: "up" }, "+" + r.gain) : ""),
        h("td", null, h("ul", { class: "why" },
          f ? [h("li", null, r.why), r.n > 1 ? h("li", null, `조건에 맞는 재료 ${r.n}개 중 전투력이 가장 높은 것`) : null]
            : r.higher ? h("li", null, `전투력이 더 높은 장비 ${r.higher}개는 모두 잠금, 경이, 빌드용, 쓸만한 롤이라 제외`) : null)));
    })));
}

function dupGroups(mid) {
  const p = S.players.get(mid);
  const groups = new Map();
  for (const it of Object.values(p.snap.items)) {
    if (!it.v || !it.v.dup) continue;
    const d = def(it.h) || {};
    if (!groups.has(d.n)) groups.set(d.n, []);
    groups.get(d.n).push(it);
  }
  const out = [...groups.entries()].map(([name, list]) => {
    list.sort((a, b) => (b.v.best ? 1 : 0) - (a.v.best ? 1 : 0) || vRank(b.v) - vRank(a.v) || (b.pw || 0) - (a.pw || 0));
    return { name, list, d: def(list[0].h) || {} };
  });
  return out.sort((a, b) => b.list.length - a.list.length || a.name.localeCompare(b.name, "ko"));
}

function copyCard(mid, it) {
  const p = S.players.get(mid);
  const hit = new Set((it.v && it.v.hit) || []);
  const perks = (it.sk || []).filter(([cat]) => cat === C.W_PERKS);
  return h("div", { class: "copy" + (it.v.best ? " best" : "") },
    h("div", { class: "copy-top" }, makeTile(mid, it),
      h("div", null,
        h("div", { class: "copy-v" }, h("span", { class: "vlabel", dataset: { v: vKey(it.v) } }, vLabel(it.v)), it.v.best ? h("span", { class: "tag best" }, "최고") : null),
        h("div", { class: "ty" }, [where(p, it), it.s & 1 ? "잠금" : null, it.gt ? `티어 ${it.gt}` : null].filter(Boolean).join("  ")))),
    h("div", { class: "copy-perks" }, perks.map(([, ph]) => {
      const pd = def(ph) || {};
      return h("span", { class: "cmp-perk" + (hit.has(ph) ? " hit" : "") }, h("span", { class: "perk" }, icon(pd.i)), pd.n || "");
    })),
    h("div", { class: "ty" }, (it.v.r || [])[0] || ""));
}

async function render() {
  if (!root || S.view !== "tidy") return;
  const mid = S.me.mid, p = S.players.get(mid);
  if (!p) { root.replaceChildren(h("p", { class: "state-msg", role: "status" }, "인벤토리 불러오는 중")); return; }
  const cid = selChar(mid), ch = p.snap.chars[cid];
  const token = ++seq;
  if (!root.firstChild) root.replaceChildren(h("p", { class: "state-msg", role: "status" }, "인벤토리 불러오는 중"));
  const data = await loadArmor(mid, cid);
  if (token !== seq) return;
  if (!data) { root.replaceChildren(h("p", { class: "state-msg err", role: "alert" }, "번지 서버 연결 실패, 다시 시도")); return; }
  const groups = dupGroups(mid);
  const copies = groups.reduce((n, g) => n + g.list.length, 0);
  root.replaceChildren(h("div", { class: "recview tidy" },
    h("div", { class: "rec-head" },
      h("div", null, h("div", { class: "rec-who" }, `${p.snap.name} ${S.defs.classes[ch.cls]} 전투력 ${ch.light}`), h("h2", null, "정리")),
      h("div", { class: "chips", role: "group", "aria-label": "캐릭터" },
        p.snap.order.map((c) => h("button", { type: "button", class: "chip", "aria-pressed": String(c === cid), onclick: () => { S.char[mid] = c; render(); } }, S.defs.classes[p.snap.chars[c].cls])))),
    h("section", null,
      h("h3", { class: "sec-title" }, "주입 도우미"),
      infuseTable(mid, data),
      h("p", { class: "rec-foot" }, "재료 후보 기준: 같은 부위(방어구는 같은 직업)에서 전투력이 더 높고, 잠금·장착·경이가 아니며, 방어구는 어느 빌드에서도 2위 안에 들지 않는 것, 무기는 분해 판정이거나 더 좋은 사본이 있는 중복(갓롤 제외, 빌드 추천 무기 제외)입니다. 재료는 주입하면 사라집니다. 타일을 우클릭하면 이 캐릭터로 옮길 수 있습니다.")),
    h("section", null,
      h("h3", { class: "sec-title" }, "중복 장비", h("span", null, groups.length ? `무기 ${groups.length}종, 사본 ${copies}개` : "")),
      groups.length ? h("div", { class: "dups" }, groups.map((g) => h("div", { class: "dup" },
        h("div", { class: "dup-h" }, h("b", null, g.name), h("span", null, `${g.d.t || ""}  ${g.list.length}개`)),
        h("div", { class: "dup-copies" }, g.list.map((it) => copyCard(mid, it))))))
        : h("p", { class: "note" }, "같은 무기를 두 개 이상 가지고 있지 않습니다."),
      h("p", { class: "rec-foot" }, "'최고'는 같은 이름의 사본 중 판정, 완전 일치 여부, 티어, 강화된 특성 수, 전투력 순으로 가장 앞선 하나입니다. 테두리가 밝은 특성은 추천 롤과 일치한 특성입니다."))));
  if (entering()) reveal(root);         // 화면을 막 연 때만 (실시간 갱신으로 다시 그릴 때는 그대로)
}

export function initTidy(container) {
  root = container;
  on("player", () => { if (S.view === "tidy") render(); });
  on("view", render);
}
