// 사용법: 번호 단계(앱이 정리한 글을 문장 단위로, 구성 요소는 아이콘 + 굵은 이름) + 역할별 표(게임 속 설명 원문과 효과 낱말).
// 구조는 서버(d2/howto.py)가 만든다. 여기서 순서를 다시 해석하거나 연계를 지어내지 않는다.
import { h, icon, perkBtn, fold } from "./util.js";

const KIND_SQ = new Set(["aspect", "fragment", "mod", "exotic", "exotic_weapon", "weapon"]);
const sourceBadge = (k, text) => h("span", { class: "art-badge", dataset: { k } }, text);

// 단계 안의 토큰: 글 또는 구성 요소
function tokenEl(t) {
  if (t.t != null) return t.t;
  if (!t.n) return null;
  if (!t.i && !t.d) return h("b", { class: "flow-b" }, t.n);
  return perkBtn(t, { cls: "flow-tok", sq: KIND_SQ.has(t.kind) });
}

function stepsEl(steps) {
  return h("ol", { class: "flow" }, steps.map((s, i) => h("li", { class: "flow-step" },
    h("span", { class: "flow-no", "aria-hidden": "true" }, String(i + 1)), h("p", null, (s || []).map(tokenEl)))));
}

// 역할별 표의 한 줄
function rowEl(r, onOf, hub) {
  const on = r.h != null ? onOf.get(r.h) : undefined;
  const chips = (r.chips || []).map((c) => {
    const btn = h("button", { type: "button", class: "fx", "aria-pressed": "false", title: "같은 효과 낱말이 있는 줄 강조",
      onmouseenter: () => hub.light(c, true), onmouseleave: () => hub.light(c, false),
      onfocus: () => hub.light(c, true), onblur: () => hub.light(c, false), onclick: () => hub.pin(c) }, c);
    hub.add(c, btn);
    return btn;
  });
  const tr = h("tr", { class: r.miss ? "miss" : null },
    h("td", { class: "ht-i" }, h("span", { class: "perk" + (r.kind === "super" || r.kind === "class_ability" || r.kind === "melee" || r.kind === "grenade" ? "" : " sq") }, r.i ? icon(r.i) : null)),
    h("th", { scope: "row" }, h("b", null, r.n), h("span", { class: "ht-kind" }, r.label || ""),
      r.of ? h("small", null, r.of) : null,
      on === true ? h("small", { class: "on" }, "장착됨") : null),
    h("td", { class: "ht-d" },
      r.miss ? h("span", { class: "note" }, "게임 데이터에서 찾지 못함") : null,
      r.perk && r.perk.n ? h("b", { class: "ht-perk" }, r.perk.n) : null,
      r.d ? h("p", null, r.d) : r.miss ? null : h("span", { class: "note" }, "게임 속 설명 없음"),
      (r.dv || []).length ? h("div", { class: "ht-dv" }, r.dv.map((x) => h("span", { class: /^-/.test(x) ? "down" : "up" }, x))) : null),
    h("td", { class: "ht-fx" }, chips));
  for (const c of r.chips || []) hub.row(c, tr);
  return tr;
}

function groupEl(g, onOf, hub) {
  return h("div", { class: "tscroll" }, h("table", { class: "ht" },
    h("caption", { class: "vh" }, `${g.label} — 게임 속 설명`),
    h("thead", null, h("tr", null, h("th", { colspan: "2", scope: "col" }, g.label), h("th", { scope: "col" }, "게임 속 설명"), h("th", { scope: "col" }, "효과 낱말"))),
    h("tbody", null, (g.rows || []).map((r) => rowEl(r, onOf, hub)))));
}

// 효과 낱말 칩: 같은 낱말이 있는 줄을 함께 강조 (마우스·초점은 잠깐, 누르면 고정)
function chipHub() {
  const rows = new Map(), btns = new Map();
  let pinned = null;
  const paint = (c, on) => {
    for (const tr of rows.get(c) || []) tr.classList.toggle("fx-hit", on);
    for (const b of btns.get(c) || []) b.classList.toggle("fx-on", on);
  };
  return {
    add: (c, b) => { if (!btns.has(c)) btns.set(c, []); btns.get(c).push(b); },
    row: (c, tr) => { if (!rows.has(c)) rows.set(c, []); rows.get(c).push(tr); },
    light: (c, on) => { if (pinned !== c) paint(c, on); },
    pin: (c) => {
      const prev = pinned;
      if (prev) { paint(prev, false); for (const b of btns.get(prev) || []) b.setAttribute("aria-pressed", "false"); }
      pinned = prev === c ? null : c;
      if (pinned) { paint(c, true); for (const b of btns.get(c) || []) b.setAttribute("aria-pressed", "true"); }
    },
  };
}

export function howtoBlock(b) {
  const ht = b.howto;
  const good = (b.good || []).length ? [h("div", { class: "ins-h b-gap" }, "어디에 좋은지"), h("div", { class: "tags" }, b.good.map((g) => h("span", { class: "tag" }, g)))] : null;
  if (!ht) {      // 옛 응답: 문단 그대로
    return h("section", { class: "howto", "aria-label": "사용법" }, h("div", { class: "wguide-h" }, h("h4", null, "사용법")),
      b.loop ? h("p", { class: "b-text" }, b.loop) : h("p", { class: "note" }, "출처에 운용 설명이 없습니다."), good);
  }
  const creator = !!ht.creator || (b.trust && b.trust.loop_src === "creator");
  const steps = ht.kind === "app" ? ht.steps || [] : [];
  const onOf = new Map((b.parts || []).filter((x) => x.h != null && x.on != null).map((x) => [x.h, x.on]));
  const hub = chipHub();
  const groups = (ht.groups || []).filter((g) => (g.rows || []).length);
  const folded = new Set(["fragments", "weapons"]);
  return h("section", { class: "howto", "aria-label": "사용법" },
    h("div", { class: "wguide-h" }, h("h4", null, "사용법"),
      steps.length ? (creator ? sourceBadge("auto", "제작자 메모 요약 (앱이 간추림)") : sourceBadge("auto", "앱이 정리 (제작자 글 아님)")) : null),
    steps.length ? [stepsEl(steps),
      h("p", { class: "note" }, creator ? "출처 제작자(또는 출처에 소개된 제출자)의 메모를 앱이 한국어로 간추린 글입니다. 원문 그대로가 아니니 자세한 것은 아래 출처 링크에서 확인하세요. 이름을 누르면 게임 속 설명이 나옵니다."
        : "앱이 빌드 구성과 게임 속 효과 설명을 보고 정리한 글입니다. 제작자가 쓴 운용법이 아니니 자세한 것은 아래 출처를 확인하세요. 이름을 누르면 게임 속 설명이 나옵니다.")]
      : h("p", { class: "howto-none" }, "출처에 운용 설명이 없습니다. 아래 구성 요소의 게임 속 설명과 출처 링크를 참고하세요."),
    groups.length ? [
      h("div", { class: "wg-k" }, "구성 요소가 하는 일", sourceBadge("game", "게임 속 설명"),
        h("span", null, "설명은 게임 원문 그대로입니다. 효과 낱말에 마우스를 올리거나 누르면 같은 낱말이 있는 줄이 함께 강조됩니다(연계를 단정하는 표시는 아님).")),
      groups.map((g) => (folded.has(g.k)
        ? fold(`howto|${b.id}|${g.k}`, false, { class: "ht-fold" }, h("summary", null, `${g.label} ${g.rows.length}개`, g.k === "weapons" ? h("small", null, " 무기 파밍 가이드와 겹칩니다") : null), groupEl(g, onOf, hub))
        : groupEl(g, onOf, hub)))] : null,
    good);
}
