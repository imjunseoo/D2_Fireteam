// 아이템 정보 카드 (게임 속 툴팁 모양). 툴팁과 장비검사가 같이 쓴다.
import { h, icon, TIER_NAME, vLabel, vKey } from "./util.js";
import { S, def, verdictOf, isMine } from "./store.js";

export const C = { INTRINSIC: 3956125808, W_PERKS: 4241085061, W_MODS: 2685412949, A_MODS: 590099826, A_PERKS: 3154740035 };

export function statBars(item, d, needIdx) {
  const dl = h("dl", { class: "bars" });
  if (d.it === 3) {
    const group = (S.defs.statGroups[d.sg] || []).filter(([sh]) => item.st && item.st[sh] != null);
    for (const [sh, numeric] of group) {
      const sd = S.defs.stats[sh];
      if (!sd) continue;
      const val = item.st[sh];
      dl.append(h("dt", null, sd.n));
      if (numeric) dl.append(h("dd", { class: "num-only" }, String(val)));
      else dl.append(h("div", { class: "bar-track" }, h("div", { class: "bar-fill", style: { "--f": Math.min(1, val / 100) } })), h("dd", null, String(val)));
    }
  } else if (d.it === 2 && item.ab) {
    S.defs.armorStats.forEach((sh, i) => {
      const sd = S.defs.stats[sh];
      const need = needIdx && needIdx.includes(i);
      dl.append(h("dt", { class: need ? "need" : null }, sd.n),
        h("div", { class: "bar-track" }, h("div", { class: "bar-fill", style: { "--f": Math.min(1, item.ab[i] / 35) } })),
        h("dd", null, String(item.ab[i])));
    });
    dl.append(h("dt", null, "총합"), h("dd", { class: "num-only" }, String(item.ab.reduce((a, b) => a + b, 0))));
  }
  return dl;
}

export function plugRow(ph, opts = {}) {
  const pd = def(ph);
  if (!pd) return null;
  return h("div", { class: "plug" + (opts.square ? " sq" : "") + (pd.i ? "" : " noicon") },
    pd.i ? h("span", { class: "perk" + (opts.hit ? " hit" : "") }, icon(pd.i)) : null,
    h("div", null, pd.n, opts.sub !== false && (opts.sub || pd.t) ? h("small", null, opts.sub || pd.t) : null));
}

// "다른 빌드 ◆ 이름" 칩: 이 방어구의 가치가 내 설정이 아닌 다른 빌드에서 나올 때
export function viaChip(v, max = 1) {
  if (!v || !v.via || !v.via.length) return null;
  const names = v.via.map((x) => x.name);
  const more = names.length > max ? ` 외 ${names.length - max}` : "";
  return h("span", { class: "via", title: names.join(", ") },
    h("span", { class: "via-k" }, v.exo ? "빌드" : v.other ? "다른 빌드" : "빌드"), h("i", { class: "dia" }), names.slice(0, max).join(", ") + more);
}

export function verdictBlock(v) {
  if (!v) return null;
  const sub = v.g === "god" && v.full ? "완전 일치" : null;
  const tags = (v.tags || []).join(" ");
  return h("div", { class: "verdict", dataset: { v: vKey(v) } },
    h("strong", null, vLabel(v), sub || tags ? h("small", null, [sub, tags].filter(Boolean).join(" ")) : null),
    h("ul", null, (v.r || []).map((r) => h("li", null, r))),
    v.via && v.via.length ? h("div", { class: "via-list" }, h("span", { class: "via-k" }, v.other ? "다른 빌드" : "빌드"),
      v.via.map((x) => h("span", { class: "via" }, h("i", { class: "dia" }), `${x.name}${v.exo ? "" : " " + x.rank + "위"}`))) : null);
}

export function needIndexes(mid, item) {
  // 이 아이템 직업 캐릭터의 빌드 가중치가 걸린 능력치 인덱스
  for (const [key, a] of S.armor) {
    if (key.startsWith(mid + "|") && a.verdicts[item.id]) return a.weights.map((w, i) => (w ? i : -1)).filter((i) => i >= 0);
  }
  return null;
}

export function buildCard(mid, item, { hint = true } = {}) {
  const d = def(item.h) || {};
  const p = S.players.get(mid);
  const dm = item.dm && S.defs.damage[item.dm];
  const head = h("div", { class: `card-head t${d.tt || 0}` },
    h("h4", null, d.n || "알 수 없는 아이템"),
    h("div", { class: "card-sub" }, h("span", null, d.t || ""), h("span", null, TIER_NAME[d.tt] || "")));
  const body = h("div", { class: "card-body" });
  if (d.it === 16) {
    const groups = new Map();
    for (const [cat, ph] of item.sk || []) {
      const name = (S.defs.socketCats[cat] || {}).n || "";
      if (!groups.has(name)) groups.set(name, []);
      groups.get(name).push(ph);
    }
    for (const [name, plugs] of groups) {
      if (name) body.append(h("div", { class: "card-sec" }, name));
      body.append(h("div", { class: "plugs" }, plugs.map((ph) => plugRow(ph, { sub: false, square: true }))));
    }
    return [head, body];
  }
  const tags = [];
  if (item.gt) tags.push(h("span", { class: "tag" }, `티어 ${item.gt}`));
  if (item.s & 4) tags.push(h("span", { class: "tag mw" }, "걸작"));
  if (item.s & 8) tags.push(h("span", { class: "tag" }, "제작"));
  if (item.pm) tags.push(h("span", { class: "tag" }, "우편함"));
  if (p && p.isNew[item.id]) tags.push(h("span", { class: "tag" }, "새 장비"));
  body.append(h("div", { class: "card-top" },
    dm && dm.ti ? icon(dm.ti, null, dm.n) : null,
    item.pw != null ? h("span", { class: "pw-big" }, String(item.pw)) : null,
    h("div", { class: "tags" }, tags)));
  body.append(statBars(item, d, needIndexes(mid, item)));
  const v = verdictOf(mid, item);
  const hit = new Set((v && v.hit) || []);
  const rows = [];
  for (const [cat, ph] of item.sk || []) {
    const pd = def(ph) || {};
    if (cat === C.INTRINSIC || pd.pc === "intrinsics") rows.unshift(plugRow(ph, { square: true, sub: (pd.d || "").split("\n")[0].slice(0, 90) || pd.t }));
    else if (cat === C.W_PERKS) rows.push(plugRow(ph, { hit: hit.has(ph) }));
    else if (pd.pc === "armor_archetypes") rows.unshift(plugRow(ph, { square: true, sub: "방어구 유형" }));
  }
  if (rows.length) body.append(h("div", { class: "plugs" }, rows));
  const mods = (item.sk || []).filter(([cat, ph]) => (cat === C.W_MODS || cat === C.A_MODS) && !/비어 있음/.test((def(ph) || {}).n || ""))
    .map(([, ph]) => (def(ph) || {}).n).filter(Boolean);
  if (mods.length) body.append(h("div", { class: "note" }, "개조 부품: " + mods.join(", ")));
  if (d.set && S.defs.sets[d.set]) {
    const set = S.defs.sets[d.set];
    body.append(h("div", { class: "note" }, `세트: ${set.n} (` + set.perks.map((sp) => `${sp.need}개 ${sp.n}`).join(", ") + ")"));
  }
  if (v) body.append(verdictBlock(v));
  if (hint) body.append(h("div", { class: "hint" }, isMine(mid) && d.it !== 16 ? "클릭: 장비검사  우클릭: 옮기기·장착  Shift+클릭: 선택" : "클릭: 장비검사  Shift+클릭: 선택"));
  return [head, body];
}
