// 업그레이드 화면 조각: 단계마다 오르는 능력치, 걸작 때 값, 원하는 걸작 능력치·방어구 원형. 계산은 서버(d2/upgrade.py)가 한다. 실제 업그레이드는 하지 않는다.
import { h, icon } from "./util.js";
import { S } from "./store.js";

const box = (call, state, kids) => h("section", { class: "best upg", dataset: { s: state }, "aria-label": "업그레이드" },
  h("div", { class: "cmp-head" }, h("span", { class: "ins-h" }, "업그레이드"), call ? h("strong", { class: "cmp-call" }, call) : null), kids);
const note = (t) => h("p", { class: "best-note" }, t);
const val = (v) => (v == null ? "계산 불가" : String(v));

// 원하는 걸작 능력치 (PvE / PvP 따로)
export function idealList(list) {
  return h("div", { class: "upg-ideal" }, list.map((x) => h("div", null,
    h("div", { class: "slot-k" }, `${x.mode} 원하는 걸작 능력치`, h("span", null, x.src === "큐레이터 추천" ? `추천 메모 기준 (추천 메모 ${x.n}개)` : `앱 규칙 (${x.n ? `같은 종류 무기의 추천 메모 ${x.n}개 경향` : "나올 수 있는 능력치가 하나"})`)),
    h("ol", null, x.list.map((r, i) => h("li", { class: r.want ? "want" : null }, h("b", null, `${i + 1}. ${r.n}`), h("small", null, ` ${r.why}`)))),
    x.hit === undefined ? null : h("div", { class: "upg-hit", dataset: { v: x.hit ? "yes" : "no" } }, x.hit ? `✓ 원하는 능력치가 떴음 (${x.rank}순위)` : `✗ 아님${x.rank ? ` (${x.rank}순위)` : ""}`))));
}

function weaponBlock(u) {
  const c = u.cur;
  const full = c && c.lv >= c.max;
  return box(c ? (full ? `걸작: ${c.n}` : `${c.n} ${c.lv}단계`) : "걸작 능력치 없음", c && u.ideal.some((x) => x.hit) ? "match" : "none", [
    c ? h("div", { class: "upg-cur" }, h("b", null, c.n), full ? ` 걸작 완료 (+${c.max}) · 지금 ${val(c.now)}` : [` ${c.lv}단계 (+${c.lv}) · 지금 ${val(c.now)} → 걸작 `, h("b", null, val(c.top))]) : note(u.state),
    c && c.steps.length ? h("div", { class: "upg-steps", title: "단계마다 내부 수치 +1" }, c.steps.map(([n, v]) => h("span", null, h("small", null, n === c.max ? "걸작" : `${n}단계`), val(v)))) : null,
    idealList(u.ideal),
    h("p", { class: "best-note" }, `이 무기에 나올 수 있는 걸작 능력치: ${u.cand.join(", ")}`), u.change ? note(u.change) : null, u.bonus ? note(u.bonus) : null]);
}

function armorBlock(u) {
  const names = S.defs.armorStats.map((sh) => S.defs.stats[sh].n);
  const call = u.done ? "업그레이드 완료" : `${u.sys === "old" ? "에너지 " : ""}${u.lv}/${u.max}단계`;
  return box(call, (u.fits || []).some((f) => f.hit) ? "match" : "none", [
    note(u.sys === "3.0" ? `한 단계마다 가장 낮은 능력치 3개(${u.low.join(", ")})가 +1씩 오릅니다. 걸작(5단계)까지 각각 최대 +5.`
      : "이전 방식 방어구: 1~9단계는 에너지만 +1, 10단계(걸작)에서 모든 능력치가 +2 오릅니다."),
    h("table", { class: "upg-t" }, h("thead", null, h("tr", null, h("th", null, ""), names.map((n) => h("th", { scope: "col" }, n)), h("th", { scope: "col" }, "총합"))),
      h("tbody", null,
        h("tr", null, h("th", { scope: "row" }, "지금"), u.now.map((v) => h("td", null, String(v))), h("td", null, String(u.sum[0]))),
        h("tr", null, h("th", { scope: "row" }, "걸작"), u.top.map((v, i) => h("td", { class: v > u.now[i] ? "up" : null }, v > u.now[i] ? `${v} (+${v - u.now[i]})` : String(v))), h("td", null, String(u.sum[1]))))),
    u.arch ? h("div", { class: "upg-arch" }, u.arch.i ? icon(u.arch.i) : null, h("span", null, h("b", null, u.arch.n), ` 원형 · ${u.arch.stats.join(" > ")}`, u.tune ? ` · 조정 능력치 ${u.tune}` : "")) : note("원형이 없는 이전 방식 방어구입니다."),
    u.want && u.want.length ? [h("div", { class: "slot-k" }, "내 빌드가 원하는 원형", h("span", null, `기준 ${u.of}개 · 원형은 부위와 상관없이 같음`)),
      h("p", { class: "best-note" }, u.want.map((w) => `${w.n}(${w.stats.join("·")}) ${w.c}개`).join(", ")),
      h("ul", { class: "upg-fit" }, u.fits.map((f) => h("li", { class: f.hit ? "want" : null }, h("b", null, f.name), ` ${f.arch}(${f.stats.join("·")}) + ${f.third} · `,
        h("strong", null, `이 장비 ${f.pct}%`), f.hit ? " ✓ 원하는 원형" : "")))] : null,
    note("개조·조정 부품의 증감은 뺀 값입니다. %는 5단계 방어구의 최상 조합(주 30·보조 25·세 번째 20)을 걸작까지 올렸을 때와 견준 가중 점수(세트 효과는 따지지 않음).")]);
}

export function upgradeBlock(u) {
  if (!u) return null;
  if (u.none) return box("없음", "none", [note(u.none)]);
  return u.kind === "weapon" ? weaponBlock(u) : armorBlock(u);
}

// 도감 상세: 사본 없이 무기 자체의 원하는 걸작 능력치
export function upgradeWant(u) {
  if (!u) return null;
  return h("section", { class: "item-sec" }, h("div", { class: "ins-h" }, "원하는 걸작 능력치"),
    u.none ? h("p", { class: "note" }, u.none) : [idealList(u.ideal), h("p", { class: "note" }, `나올 수 있는 능력치: ${u.cand.join(", ")}`)]);
}
