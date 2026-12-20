// 빌드·무기 조언 화면 조각: 소켓(개조 부품)·유물·세트 효과, 무기 개조 부품·기원 특성, 롤 점수 내역, 비슷한 무기, DIM 로드아웃 대조.
// 계산은 서버(d2/advice.py, d2/dimcheck.py)가 하고 여기서는 그리기만 한다.
// 출처 구분 배지: 공략 지정(초록) / 앱이 고름·앱 추측(주황) / 출처 미상(회색).
import { h, icon, api, perkBtn, tipData, fold } from "./util.js";
import { S } from "./store.js";

const perkIcon = (x, cls = "") => h("span", { class: "perk " + cls }, x && x.i ? icon(x.i, null, "") : null);

// inline: 설명을 눌러서 띄우는 글 카드 대신 줄 아래에 그대로 펼친다. 장비검사(dialog) 안에서는 글 카드(#tip)가 뜨지 않으므로
// (tooltip.js 가 dialog 안을 건너뛰고, #tip 은 dialog 의 top layer 뒤에 가려진다) 거기서는 이 방식으로 설명을 보여 준다.
const nameEl = (x, opts, inline) => perkBtn(inline ? { ...x, d: "" } : x, opts);       // 설명이 없으면 perkBtn 은 버튼이 아닌 글로 그린다
const descEl = (x, inline) => (inline && x && x.d ? h("p", { class: "adv-d" }, h("b", null, x.n), " ", x.d) : null);

// 무기 개조 부품 한 줄
export function modLine(mod, opts = {}) {
  if (!mod) return null;
  if (mod.none) return h("div", { class: "adv-l none" }, h("b", null, "개조 부품"), " ", mod.none);
  return [h("div", { class: "adv-l" },
    h("b", null, "개조 부품"), nameEl(mod, { sq: true, cls: "adv-n", small: mod.enh ? "(강화판 있음)" : null }, opts.inline),
    h("small", null, (mod.why || "") + (mod.alt ? ` · 다음 후보: ${mod.alt.n}` : "") + (mod.cur ? ` · 지금: ${mod.cur}` : ""))),
    descEl(mod, opts.inline)];
}

// 기원 특성 한 줄 (추천 + 지금 끼웠는지). 후보가 하나뿐이면 점수가 없다
export function originLine(o, opts = {}) {
  if (!o || !o.best) return null;
  const st = o.on === true ? "장착됨" : o.on === false ? "바꿔 끼우세요" : "";
  const pts = (x) => (x.score != null ? `${x.score}점` : "");
  return [h("div", { class: "adv-l" + (o.on === false ? " swap" : "") },
    h("b", null, "기원 특성"), nameEl(o.best, { cls: "adv-n", small: o.only ? "후보가 하나뿐" : pts(o.best) || null }, opts.inline),
    st ? h("em", null, st) : null, o.why ? h("small", null, o.why) : null,
    (o.others || []).length ? h("span", { class: "adv-others" }, o.others.map((x) => h("span", { class: "adv-o", title: `${x.n} ${pts(x)}` }, perkIcon(x), x.score != null ? `${x.score}` : ""))) : null),
    descEl(o.best, opts.inline)];
}

// opts.inline: 설명을 줄 아래에 펼친다 (장비검사 dialog 안)
export function adviceLines(a, opts = {}) {
  if (!a) return null;
  return h("div", { class: "adv" }, modLine(a.mod, opts), originLine(a.origin, opts));
}

// 롤 점수 내역 (장비검사)
export function qualityBlock(q) {
  if (!q) return null;
  return h("section", { class: "best qual", "aria-label": "롤 점수" },
    h("div", { class: "cmp-head" }, h("span", { class: "ins-h" }, "롤 점수"), h("strong", { class: "cmp-call" }, `${q.score} / 100`)),
    h("table", { class: "qual-t" }, h("tbody", null, q.parts.map(([k, v, max, text]) => h("tr", null,
      h("th", { scope: "row" }, k), h("td", { class: "qual-bar" }, h("i", { style: { "--f": String(max ? v / max : 0) } })),
      h("td", { class: "n" }, `${v}/${max}`), h("td", null, text))))),
    h("p", { class: "best-note" }, "롤 판정(위시리스트) 60 + 장비 티어 16 + 강화 특성 12 + 걸작 5 + 기원 특성 7. 등급 이름(갓롤·준갓롤…)은 위시리스트 판정 그대로이고, 같은 등급끼리는 이 점수로 순서를 정합니다."));
}

// 출처 구분 배지
export const srcBadge = (k, text) => h("span", { class: "art-badge", dataset: { k } }, text);

// 방어구 개조 부품 (부위별 아이콘). 누가 정했는지는 trust.prov.mods: source 공략 지정 / app 앱이 고름 / 기록 없음 출처 미상
export function modsBlock(b) {
  if (!(b.mods || []).length) return null;
  const pv = b.trust ? (b.trust.prov || {}).mods : undefined;
  const badge = !b.trust ? null : pv === "source" ? srcBadge("src", "공략 지정") : pv === "app" ? srcBadge("auto", "앱이 고름") : srcBadge("unk", "출처 미상");
  return [h("div", { class: "ins-h" }, b.trust ? "방어구 개조 부품 (부위별)" : "출처의 개조 부품 (부위별)", badge),
    h("dl", { class: "mods icons" }, b.mods.map((m) => [h("dt", null, m.slot),
      h("dd", null, (m.items || (m.list || []).map((n) => ({ n }))).map((x) => perkBtn(x, { sq: true, cls: "part" })))])),
    b.trust && pv === "app" ? h("p", { class: "note" }, "출처에 부위별 개조 부품이 없어 앱이 조합한 것입니다.")
      : b.trust && pv !== "source" ? h("p", { class: "note" }, "출처가 이 개조 부품을 적었는지 기록이 없습니다. 출처 링크에서 확인하세요.") : null];
}

// 시즌 유물: 단계별 아이콘 격자, 추천에 표시. 출처 구성이면 펼치고, 앱 자동 추천이면 접어 둔다
export function artifactBlock(b) {
  const a = b.artifact;
  if (!a || !(a.list || []).length) return null;
  const rec = a.list[0];
  const TIER = ["", "1단계", "2단계", "3단계"];
  const slotLabel = (mx) => (mx === 1 ? "1단계 칸" : `${mx}단계까지`);
  const perkCell = (p) => h("div", { class: "art-slot" + (p.pick === 1 ? " pick" : p.pick === 2 ? " gen" : ""), tabindex: p.n && p.d ? "0" : null,
    dataset: tipData(p.n, p.d, (p.why || []).join(", ")) },
    h("small", { class: "art-sn" }, `${p.slot}칸 · ${slotLabel(p.max)}`),
    p.none ? h("span", { class: "note" }, "채울 특성 없음") : [perkIcon(p), h("b", null, p.n),
      h("small", null, `${TIER[p.tier] || ""} · ${p.pick === 2 ? "범용(연계 약함)" : "추천"}${(p.why || []).length ? " · " + p.why.join(", ") : ""}`)]);
  const best = (x) => (x.best ? [(x.best.els || []).length ? `원소 ${x.best.els.join("·")}` : null, (x.best.w || []).length ? `무기 ${x.best.w.join("·")}` : null].filter(Boolean).join(" / ") : "");
  const cur = a.cur;
  const auto = !rec.src;
  const empty = (rec.picks || []).filter((p) => p.none).length;
  // 출처 작성자의 DIM 로드아웃에는 유물이 있는데 카탈로그에 옮기지 않은 빌드(trust.art_dim): '출처에 유물 없음'이라고 하지 않는다
  const dimHas = auto && !!(b.trust && b.trust.art_dim);
  const title = [auto ? "유물 (자동 추천)" : "유물 (공략 지정)",
    srcBadge(auto ? "auto" : "src", !auto ? "공략 지정" : dimHas ? "앱 자동 추천 · 출처 구성 미반영" : "앱 추측 · 출처에 유물 없음"),
    h("span", { class: "ins-sub" }, `${rec.n} · 유물 ${a.count}종 중 · 특성 7칸`)];
  const body = [
    auto ? h("p", { class: "art-warn" }, (dimHas ? "출처 작성자의 DIM 로드아웃에는 유물 구성이 있지만 카탈로그에 옮기지 않았습니다(맨 아래 'DIM 로드아웃 대조 기록'의 유물 항목 참고). 아래는 그 구성이 아니라, "
      : "이 빌드의 출처(공략·DIM 로드아웃)에는 유물 구성이 없습니다. 아래는 ") + "앱이 효과 설명의 낱말(속성·무기·상태 효과)만 비교해 고른 자동 추천이라, 상·조각과 실제로 연계되지 않을 수 있습니다. '빌드 장착'의 유물 적용은 기본으로 꺼져 있습니다.") : null,
    h("div", { class: "art-head" }, rec.i ? h("span", { class: "gicon" }, icon(rec.i)) : null,
      h("div", null, h("div", { class: "nm" }, rec.n, h("small", null, auto ? ` 자동 추천 점수 ${rec.score}` : " 공략 지정 구성")),
        h("div", { class: "ty" }, (rec.why || []).join(" · ")), best(rec) ? h("div", { class: "ty" }, `번지 최고 조합: ${best(rec)}`) : null)),
    a.note ? h("p", { class: "note art-mode" }, a.note) : null,
    h("div", { class: "art-slots" }, (rec.picks || []).map(perkCell)),
    auto && empty ? h("p", { class: "note" }, `빌드와 맞는 특성을 찾지 못한 ${empty}칸은 비워 두었습니다(맞지 않는 특성으로 채우지 않습니다).`) : null,
    cur ? h("div", { class: "art-cur" }, h("div", { class: "ins-h" }, "지금 장착한 유물",
        h("span", { class: "ins-sub" }, `${cur.n || "-"}${cur.rank ? ` (이 빌드 기준 ${cur.rank}위)` : ""}`)),
      h("div", { class: "art-cur-p" }, (cur.perks || []).map((p, i) => h("span", { class: "art-p" + (p ? " on" : " empty"), tabindex: p ? "0" : null,
        dataset: p ? tipData(p.n, p.d, `${i + 1}칸`) : null, title: p ? null : `${i + 1}칸 비어 있음` }, p ? perkIcon(p) : h("span", { class: "perk" }, "–")))),
      (a.diff || []).length ? h("ul", { class: "art-diff" }, a.diff.map((x) => h("li", null, x))) : null)
      : h("p", { class: "note" }, "지금 장착한 유물을 읽지 못했습니다(다른 사람의 공개 프로필이거나 캐릭터 정보 없음)."),
    a.list.length > 1 ? h("details", { class: "art-alt" }, h("summary", null, `다른 유물 ${a.list.length - 1}개 (앱이 고름)`),
      a.list.slice(1).map((x) => h("div", { class: "art-alt-r" }, h("div", { class: "nm" }, x.n, h("small", null, ` 점수 ${x.score} · ${(x.why || []).join(" · ")}`)),
        h("div", { class: "art-cur-p" }, (x.picks || []).filter((p) => !p.none).map((p) => h("span", { class: "art-p" + (p.pick === 1 ? " pick" : " gen"), tabindex: "0",
          dataset: tipData(p.n, p.d, `${p.slot}칸`) }, perkIcon(p))))))) : null,
    auto ? null : h("p", { class: "note" }, "맨 위 유물은 빌드 출처의 작성자가 쓴 구성입니다. '다른 유물'은 아래 앱 규칙으로 고른 것입니다."),
    h("p", { class: "note" }, "앱 규칙(출처 아님): 유물마다 특성 7칸(앞 2칸은 1단계만, 3~5칸은 2단계까지, 6~7칸은 3단계까지, 같은 특성 중복 불가)을 빌드와의 연계 점수가 높은 순으로 채우고(점수가 음수인 특성은 넣지 않음), 채운 특성 점수 합 + 유물 설명의 '최고 조합' 일치(원소·무기 하나당 +2)로 유물을 고릅니다. 금색 = 추천, 점선 = 빈칸 채우기. 특성을 누르면 설명이 나옵니다.")];
  return h("div", { class: "b-sec art" },
    auto ? fold(`art|${b.id}`, false, { class: "sec-fold" }, h("summary", { class: "ins-h" }, title), body) : [h("div", { class: "ins-h" }, title), body]);
}

// 빌드가 원하는 방어구 세트 효과. 세트마다 공략 지정(src 1) / 앱이 고름(src 0). 앱이 고른 것뿐이면 접어 둔다
export function setBlock(b) {
  const ws = b.setWants || [];
  const sp = b.plan && b.plan.setPlan;
  const bySrc = ws.some((w) => w.src);
  const title = ["방어구 세트 효과", ws.length ? srcBadge(bySrc ? "src" : "auto", bySrc ? "공략 지정" : "앱 추측 · 출처에 세트 없음") : null,
    sp && sp.text ? h("span", { class: "ins-sub" }, sp.text) : null];
  const body = [
    ws.length ? ws.map((w) => h("div", { class: "set-w" }, h("div", { class: "nm" }, w.n, srcBadge(w.src ? "src" : "auto", w.src ? "공략 지정" : "앱이 고름"), h("small", null, ` 연계 점수 ${w.score}`)),
      h("ul", null, (w.perks || []).map((p) => h("li", { class: p.score > 0 ? "on" : "off" }, perkIcon(p),
        h("b", null, `${p.need}세트 ${p.n}`), h("span", null, p.d), (p.why || []).length ? h("small", null, p.why.join(", ")) : null)))))
      : h("p", { class: "note" }, "이 빌드와 연계되는 세트 효과를 찾지 못했습니다. 방어구는 능력치만으로 고릅니다."),
    h("p", { class: "note" }, "방어구 고르기: 공략이 지정한 세트의 2·4개 효과를 먼저 채우고, 그 안에서 필요 능력치가 가장 높은 조합을 씁니다. 앱이 고른 세트는 능력치가 같을 때만 반영합니다. 세트를 채울 보유 방어구가 없으면 능력치로만 고릅니다.")];
  return h("div", { class: "b-sec sets" },
    ws.length && !bySrc ? fold(`sets|${b.id}`, false, { class: "sec-fold" }, h("summary", { class: "ins-h" }, title), body) : [h("div", { class: "ins-h" }, title), body]);
}

// 공략 지정 전설과 비슷한 무기 (앱이 고름). 옛 응답(cards 없음)에서만 슬롯 칸에 그린다
export function equivList(t, onOwned) {
  const eq = t.equiv || [];
  if (!eq.length) return null;
  return h("details", { class: "equiv", open: !(t.owned || []).length || null },
    h("summary", null, `비슷한 무기 ${eq.length}개 (앱이 고름)`, (t.keys || []).length ? h("small", null, ` 핵심 특성: ${t.keys.join(", ")}`) : null),
    h("ul", null, eq.map((e) => h("li", { class: (e.owned ? "own" : "") + (e.lock ? " locked" : "") },
      h("span", { class: "gicon" }, e.i ? icon(e.i) : null),
      h("div", null, h("div", { class: "nm" }, e.n, e.owned ? h("em", null, " 보유") : null, h("small", null, ` ${e.t} · ${(S.defs.damage[e.dm] || {}).n || ""}`)),
        h("div", { class: "ty" }, e.match), h("div", { class: "ty" }, [e.season, e.src].filter(Boolean).join(" · ") + (e.lock ? ` · 잠김 — ${e.lock}` : ""))),
      e.owned && onOwned ? onOwned(e) : null))),
    h("p", { class: "note" }, "같은 종류·탄약 필수, 속성 +3 · 프레임 +3 · 핵심 특성 하나당 +2 · 기원 특성 +1. 같은 칸 > 점수 > 보유 > 최근 시즌 순. 보유한 비슷한 무기는 '빌드 장착'에서 대체로 씁니다."));
}

// DIM 로드아웃 대조 결과
function dimResult(r) {
  if (r.error) return h("p", { class: "note err" }, r.error);
  return h("div", { class: "dim-r" },
    h("div", { class: "nm" }, `${r.name || "DIM 로드아웃"} — ${r.of}개 항목 중 ${r.hit}개 일치`, r.cls_ok ? null : h("em", null, " (다른 직업 로드아웃)")),
    h("ul", null, r.rows.map((x) => h("li", { class: x.ok ? "ok" : "fail" }, h("b", null, x.k),
      ` ${x.hit.length}/${x.want.length}` + (x.any ? " (하나 이상이면 일치)" : ""),
      x.miss.length ? h("small", null, ` 로드아웃에 없음: ${x.miss.join(", ")}`) : null))),
    ["parts", "mods", "weapons", "exo"].some((k) => r.extra[k].length) ? h("p", { class: "note" }, "로드아웃에만 있는 것: " +
      [...r.extra.exo, ...r.extra.weapons, ...r.extra.parts, ...r.extra.mods].join(", ")) : null);
}

export function dimBlock(b) {
  const out = h("div", { class: "dimbox" });
  const ta = h("textarea", { rows: "2", placeholder: "https://app.destinyitemmanager.com/loadouts?loadout=… 또는 로드아웃 JSON", "aria-label": "DIM 로드아웃 주소" });
  const res = h("div");
  const btn = h("button", { type: "button", class: "btn", onclick: async () => {
    btn.disabled = true;
    try { res.replaceChildren(dimResult(await api("/api/dimcheck", { body: { build: b.id, text: ta.value } }))); }
    catch (e) { res.replaceChildren(h("p", { class: "note err" }, e.message)); }
    btn.disabled = false;
  } }, "대조");
  out.append(h("div", null, h("div", { class: "ins-h" }, "DIM 로드아웃으로 검증"),
    (b.dimChecks || []).length ? h("div", null, h("p", { class: "note" }, "카탈로그에 적힌 출처 작성자의 DIM 로드아웃:"), b.dimChecks.map(dimResult)) : null,
    h("p", { class: "note" }, "출처 작성자가 공유한 DIM 로드아웃 주소를 붙여 넣으면 이 빌드의 경이·하위 직업 구성·개조 부품·무기와 대조합니다. 주소 안의 내용만 읽고 외부에 접속하지 않습니다. dim.gg 짧은 링크는 DIM API 키가 필요해 지원하지 않습니다."),
    h("div", { class: "dim-in" }, ta, btn), res));
  return out;
}
