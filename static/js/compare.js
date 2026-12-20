// 장비검사의 "착용 장비와 비교": 같은 부위에 지금 낀 장비와 나란히 놓고 바로 바꿀 만한지 알려 준다.
import { h, icon, vLabel, vKey, vRank } from "./util.js";
import { S, def, selChar, verdictOf } from "./store.js";
import { makeTile } from "./tile.js";
import { C } from "./card.js";

const EXOTIC = 6;
const CALL = { up: "지금 바꾸면 이득", same: "비슷함", down: "지금 바꾸면 손해", skip: "경이 — 빌드 핵심, 비교 제외", on: "지금 장착 중" };

const sum = (a) => a.reduce((x, y) => x + y, 0);
const signed = (n) => (n > 0 ? "+" + n : String(n));
const dcls = (n) => (n > 0 ? "up" : n < 0 ? "down" : null);

function armorData(mid, item) {
  for (const [key, a] of S.armor) if (key.startsWith(mid + "|") && a.verdicts[item.id]) return a;
  return null;
}

// 이 아이템을 낄 캐릭터: 방어구는 그 직업 캐릭터, 무기는 지금 보고 있는 캐릭터
export function compareChar(mid, item) {
  const p = S.players.get(mid), d = def(item.h) || {};
  if (!p) return null;
  if (d.it === 2) return p.snap.order.find((c) => p.snap.chars[c].cls === d.c) || null;
  return p.snap.chars[item.loc] ? item.loc : selChar(mid);
}

function equippedAt(p, cid, bucket) {
  for (const it of Object.values(p.snap.items)) if (it.loc === cid && it.b === bucket && it.eq) return it;
  return null;
}

function otherExotic(p, cid, buckets, exceptBucket) {
  for (const it of Object.values(p.snap.items)) {
    if (it.loc === cid && it.eq && buckets.includes(it.b) && it.b !== exceptBucket && (def(it.h) || {}).tt === EXOTIC) return it;
  }
  return null;
}

function side(mid, it, label) {
  const d = def(it.h) || {};
  return h("div", { class: "cmp-side" }, makeTile(mid, it),
    h("div", null, h("div", { class: "cmp-k" }, label), h("div", { class: "nm" }, d.n || ""),
      h("div", { class: "ty" }, [d.t, it.pw != null ? `전투력 ${it.pw}` : null].filter(Boolean).join("  "))));
}

function row(label, a, b, delta, need) {
  return h("tr", { class: need ? "need" : null }, h("th", { scope: "row" }, label), h("td", null, a), h("td", null, b),
    h("td", { class: dcls(delta) }, delta == null ? "" : delta === 0 ? "=" : signed(delta)));
}

function armorCompare(mid, item, eq, a) {
  const w = a ? a.weights : null;
  const need = S.defs.armorStats.map((_, i) => !!(w && w[i]));
  const rows = S.defs.armorStats.map((sh, i) => row(S.defs.stats[sh].n, String(item.ab[i]), String(eq.ab[i]), item.ab[i] - eq.ab[i], need[i]));
  const nA = sum(item.ab.filter((_, i) => need[i])), nB = sum(eq.ab.filter((_, i) => need[i]));
  rows.push(row("필요 능력치 합", String(nA), String(nB), nA - nB, true));
  rows.push(row("총합", String(sum(item.ab)), String(sum(eq.ab)), sum(item.ab) - sum(eq.ab)));
  if (item.pw != null && eq.pw != null) rows.push(row("전투력", String(item.pw), String(eq.pw), item.pw - eq.pw));
  // 판단: 필요 능력치의 가중 차이 (가장 큰 가중치를 1로 놓고 환산)
  const top = w ? Math.max(1, ...w) : 1;
  const score = w ? sum(item.ab.map((v, i) => (v - eq.ab[i]) * w[i])) / top : sum(item.ab) - sum(eq.ab);
  const call = score >= 4 ? "up" : score <= -4 ? "down" : "same";
  const notes = [w ? `필요 능력치 가중 차이 ${signed(Math.round(score))} (4 이상이면 이득, -4 이하면 손해)` : "빌드 필요 능력치를 아직 불러오지 못해 총합으로 비교"];
  if (call === "up" && item.pw != null && eq.pw != null && item.pw < eq.pw - 2) notes.push(`전투력이 ${eq.pw - item.pw} 낮음. 장착 장비를 재료로 주입하면 유지됩니다`);
  return { call, rows, notes };
}

function perkNames(it, v) {
  const hit = new Set((v && v.hit) || []);
  return (it.sk || []).filter(([cat]) => cat === C.W_PERKS).map(([, ph]) => {
    const pd = def(ph) || {};
    return h("span", { class: "cmp-perk" + (hit.has(ph) ? " hit" : "") }, h("span", { class: "perk" }, icon(pd.i)), pd.n || "");
  });
}

function weaponCompare(mid, item, eq) {
  const d = def(item.h) || {}, ed = def(eq.h) || {};
  const v = verdictOf(mid, item), ev = verdictOf(mid, eq);
  const dp = (item.pw || 0) - (eq.pw || 0);
  const rows = [
    h("tr", null, h("th", { scope: "row" }, "판정"),
      h("td", null, h("span", { class: "vlabel", dataset: { v: vKey(v) } }, vLabel(v) || "정보 없음")),
      h("td", null, h("span", { class: "vlabel", dataset: { v: vKey(ev) } }, vLabel(ev) || "정보 없음")), h("td")),
    row("전투력", String(item.pw ?? ""), String(eq.pw ?? ""), dp),
    h("tr", null, h("th", { scope: "row" }, "특성"), h("td", null, h("div", { class: "cmp-perks" }, perkNames(item, v))),
      h("td", null, h("div", { class: "cmp-perks" }, perkNames(eq, ev))), h("td")),
  ];
  const notes = [];
  if (d.t === ed.t && item.st && eq.st) {
    for (const [sh] of S.defs.statGroups[d.sg] || []) {
      const sd = S.defs.stats[sh];
      if (!sd || item.st[sh] == null || eq.st[sh] == null) continue;
      rows.push(row(sd.n, String(item.st[sh]), String(eq.st[sh]), item.st[sh] - eq.st[sh]));
    }
  } else notes.push(`무기 종류가 다름 (${d.t || "?"} / ${ed.t || "?"}). 능력치는 비교하지 않고 판정과 전투력만 봅니다`);
  const known = (x) => x && vKey(x) !== "na";
  let call;
  if (!known(v) || !known(ev)) {
    call = dp >= 3 ? "up" : dp <= -3 ? "down" : "same";
    notes.push("롤 판정이 없는 쪽이 있어 전투력만 비교");
  } else {
    const dv = vRank(v) - vRank(ev);
    if (dv > 0) { call = dp >= -3 ? "up" : "same"; if (call === "same") notes.push(`롤은 더 좋지만 전투력이 ${-dp} 낮음. 주입한 뒤 바꾸면 이득`); }
    else if (dv < 0) { call = dp >= 8 ? "same" : "down"; if (call === "same") notes.push(`전투력은 ${dp} 높지만 롤 판정이 낮음`); }
    else call = dp >= 3 ? "up" : dp <= -3 ? "down" : "same";
    notes.push(`판정 ${dv > 0 ? "우세" : dv < 0 ? "열세" : "동급"}, 전투력 ${signed(dp)}`);
  }
  if ((v && v.est) || (ev && ev.est)) notes.push("추정 판정이 섞여 있음 (위시리스트 일치 아님)");
  return { call, rows, notes };
}

export function comparePanel(mid, item) {
  const p = S.players.get(mid), d = def(item.h) || {};
  if (!p || p.snap.public || !(d.it === 2 || d.it === 3) || item.b == null) return null;
  const cid = compareChar(mid, item);
  if (!cid) return null;
  const who = `${S.defs.classes[p.snap.chars[cid].cls] || ""} 착용 장비와 비교`;
  const wrap = (call, body, notes) => h("section", { class: "cmp", dataset: { c: call }, "aria-label": who },
    h("div", { class: "cmp-head" }, h("span", { class: "ins-h" }, who), h("strong", { class: "cmp-call" }, CALL[call])),
    body, notes && notes.length ? h("ul", { class: "cmp-notes" }, notes.map((n) => h("li", null, n))) : null);

  const eq = equippedAt(p, cid, item.b);
  const isArmor = d.it === 2;
  const buckets = isArmor ? S.defs.armorBuckets : S.defs.weaponBuckets;
  const clash = d.tt === EXOTIC ? otherExotic(p, cid, buckets, item.b) : null;
  const clashNote = clash ? `경이 ${isArmor ? "방어구" : "무기"}는 1개만 장착 가능. 지금은 ${(def(clash.h) || {}).n} 장착 중이라, 이걸 끼면 그쪽은 전설로 바꿔야 합니다` : null;

  if (eq && eq.id === item.id) return wrap("on", null, ["이 캐릭터가 지금 장착하고 있는 장비입니다."]);
  if (isArmor && d.tt === EXOTIC) {
    return wrap("skip", eq ? h("div", { class: "cmp-pair" }, side(mid, item, "이 장비"), side(mid, eq, "장착 중")) : null,
      ["경이 방어구는 고유 효과가 빌드를 정하므로 능력치로 교체를 판단하지 않습니다. 어떤 경이를 쓸지는 빌드에 따릅니다.", clashNote].filter(Boolean));
  }
  if (!eq) return wrap("same", null, ["이 부위에 장착한 장비가 없습니다."]);
  const ed = def(eq.h) || {};
  if (isArmor && ed.tt === EXOTIC) {
    return wrap("skip", h("div", { class: "cmp-pair" }, side(mid, item, "이 장비"), side(mid, eq, "장착 중")),
      [`이 부위에는 경이 ${ed.n} 장착 중. 경이는 빌드 핵심이라 전설 장비와 능력치로 비교하지 않습니다.`,
        "경이를 다른 부위 것으로 바꿀 때 이 장비가 후보가 됩니다 (빌드 화면의 내 인벤토리 분석 참고)."]);
  }
  if (isArmor && (!item.ab || !eq.ab)) return null;
  const r = isArmor ? armorCompare(mid, item, eq, armorData(mid, item)) : weaponCompare(mid, item, eq);
  const v = verdictOf(mid, item);
  if (isArmor && v && v.other && v.via) r.notes.push(`이 장비의 가치는 다른 빌드 기준입니다 (${v.via.map((x) => x.name).join(", ")}). 그 빌드로 바꿀 때 끼고, 분해하지 마세요`);
  if (clashNote) r.notes.push(clashNote);
  return wrap(r.call,
    h("div", null, h("div", { class: "cmp-pair" }, side(mid, item, "이 장비"), side(mid, eq, "장착 중")),
      h("table", { class: "cmp-table" },
        h("thead", null, h("tr", null, h("th"), h("th", { scope: "col" }, "이 장비"), h("th", { scope: "col" }, "장착 중"), h("th", { scope: "col" }, "차이"))),
        h("tbody", null, r.rows))),
    r.notes);
}
