// 빌드: 출처가 있는 인기 빌드 카탈로그 + 내 인벤토리 분석, 그리고 능력치를 직접 정하는 "내 설정".
// 화면이 둘이다: 목록(#recommend — 필터·정렬·묶기·행은 buildlist.js)과 빌드 하나의 상세(#build/<빌드 id>, "내 설정"은 #build/user).
import { h, icon, vLabel, vKey, perkBtn, reveal, headIn, skeleton } from "./util.js";
import { S, def, selChar, loadArmor, loadBuilds, loadBuild, setWeights, isMine, on, openItem } from "./store.js";
import { makeTile } from "./tile.js";
import { loadout } from "./actions.js";
import { adviceLines, modsBlock, artifactBlock, setBlock, equivList, dimBlock, srcBadge } from "./advice.js";
import { inUsageMark, buildUsage } from "./usage.js";
import { farmGuide } from "./farm.js";
import { howtoBlock } from "./howto.js";
import { trustBar, trustDetail, TRUST_ID, SOURCE_KIND } from "./trust.js";
import { MODES, MODE_NOTE, LIST_HREF, st, saveState, favs, toggleFav, mobaBadge, buildHref, modeOf, neighbors, listView, listKey } from "./buildlist.js";

let root = null, target = null, plan = null, seq = 0;
let confirming = null;        // 장착 계획을 펼쳐 둔 빌드 id
let running = false;
let result = null;            // { id, steps, failed }
let ownedOnly = false;        // "보유 기준으로 보기": 지금 낄 수 있는 것만
let withSockets = true;       // 빌드 장착 때 소켓(개조 부품·하위 직업 구성)도 적용
const artPick = new Map();    // 빌드 id -> 빌드 장착 때 유물도 적용할지 (고르지 않았으면: 공략 지정 유물은 켜짐, 앱 자동 추천은 꺼짐)
let guardLoadouts = true;     // 게임 내 로드아웃에 저장된 방어구는 추천에서 빼고 개조 부품도 건드리지 않는다
let ghost = null;             // 캐릭터가 없는 직업 번호: 그 직업의 빌드를 보유 분석 없이 본다 (무기 파밍 가이드·사용법·신뢰도는 그대로)
// 화면 상태. 필터·정렬·보기 방식은 buildlist.js 의 st(sessionStorage), 즐겨찾기는 localStorage, 아래는 이 탭의 메모리에만 둔다
let lv = null, lvSig = [];    // 목록 화면 조각(검색창·펼침 상태를 지닌 채 재사용)과 마지막으로 그린 재료
let screen = { kind: null, key: null };     // 지금 화면에 그려져 있는 것: list / detail(빌드 id)
let listMem = null, detailMem = null;       // 스크롤 위치 기억: { key, y } / { id, y }
let pendList = null, pendDetail = null, pendFocus = null;   // 화면을 그린 뒤 되돌릴 스크롤·초점
let lastOpened = null, lastView = null;

function favButton(id, rerender) {
  const on = favs.has(id);
  return h("button", { type: "button", class: "favbtn", "aria-pressed": String(on), title: on ? "즐겨찾기 해제" : "즐겨찾기에 저장",
    onclick: (e) => { e.stopPropagation(); toggleFav(id); rerender(); } }, on ? "★ 즐겨찾기됨" : "☆ 즐겨찾기");
}

const PLAN_LABEL = { keep: "지금 낀 경이 유지", best: "능력치 최고 경이", none: "경이 없이", build: "빌드 경이" };

function weightString(w) {
  return S.defs.statKeys.map((k, i) => (w[i] ? `${k}:${w[i]}` : null)).filter(Boolean).join(",");
}
const statDefs = () => S.defs.armorStats.map((sh) => S.defs.stats[sh]);
const statName = (key) => (statDefs()[S.defs.statKeys.indexOf(key)] || {}).n || key;

function cell(mid, id) {
  const p = S.players.get(mid), it = id && p.snap.items[id];
  if (!it) return h("div", { class: "rcell" }, h("span", { class: "ty" }, "없음"));
  const d = def(it.h) || {};
  return h("div", { class: "rcell" }, makeTile(mid, it), h("div", null, h("div", { class: "nm" }, d.n), h("div", { class: "ty" }, `${d.t || ""} ${it.pw ?? ""}`)));
}

function delta(n) {
  return n ? h("small", { class: n > 0 ? "up" : "down" }, (n > 0 ? "+" : "") + n) : null;
}

// 부위별 방어구 표 (현재 → 추천, 능력치와 이유)
function planTable(mid, pl, w) {
  const p = S.players.get(mid), stats = statDefs();
  return h("div", { class: "tscroll" }, h("table", { class: "rtable" },
    h("thead", null, h("tr", null, h("th", null, "부위"), h("th", null, "현재"), h("th"), h("th", null, "추천"),
      stats.map((sd) => h("th", { class: "n" }, sd.n)), h("th", { class: "n" }, "총합"), h("th", null, "이유"))),
    h("tbody", null, pl.slots.map((s) => {
      const it = s.pick && p.snap.items[s.pick], cur = s.cur && p.snap.items[s.cur];
      const same = s.pick && s.pick === s.cur;
      return h("tr", { class: same ? "same" : null },
        h("td", null, S.defs.buckets[s.b]),
        h("td", null, cell(mid, s.cur)),
        h("td", { class: "arrow-cell", "aria-hidden": "true" }, same ? "=" : "▸"),
        h("td", null, cell(mid, s.pick)),
        stats.map((_, i) => {
          const v = it && it.ab ? it.ab[i] : 0;
          return h("td", { class: "n" + (w[i] ? " need" : "") }, String(v), it && cur && cur.ab && !same ? delta(v - cur.ab[i]) : null);
        }),
        h("td", { class: "n" }, it && it.ab ? String(it.ab.reduce((a, b) => a + b, 0)) : ""),
        h("td", null, h("ul", { class: "why" }, s.why.map((x) => h("li", null, x)))));
    })),
    h("tfoot", null, h("tr", null, h("td", { colspan: "4" }, "방어구 합계 (개조 부품, 조각 보너스 제외)"),
      stats.map((_, i) => h("td", { class: "n" + (w[i] ? " need" : "") }, String(pl.total[i]), delta(pl.total[i] - pl.cur[i]))),
      h("td", { class: "n" }, String(pl.total.reduce((a, b) => a + b, 0))),
      h("td", null, pl.setPlan && pl.setPlan.text ? pl.setPlan.text : (pl.sets || []).length ? "세트 " + pl.sets.map((s) => `${s.n} ${s.count}개`).join(", ") : "")))));
}

function weaponGrid(mid, list, empty) {
  const p = S.players.get(mid);
  return h("div", { class: "wgrid" }, list.map((ws) =>
    h("div", { class: "wcol" }, h("div", { class: "ins-h" }, S.defs.buckets[ws.b]),
      ws.top.length ? ws.top.map((t) => {
        const it = p.snap.items[t.id];
        if (!it) return null;
        const d = def(it.h) || {};
        return h("div", { class: "wpick" }, makeTile(mid, it), h("div", null,
          h("div", { class: "nm" }, d.n, " ", h("span", { class: "vlabel", dataset: { v: vKey(it.v) } }, vLabel(it.v))),
          h("ul", { class: "why" }, t.why.map((x) => h("li", null, x)))));
      }) : h("p", { class: "note" }, empty))));
}

// ---------- 내 설정 ----------
function userPanel(mid, cid, data, rerender) {
  const rec = data.rec, w = data.weights, stats = statDefs();
  const chosen = plan && rec.plans[plan] ? plan : rec.chosen;
  const weights = h("div", { class: "weights", role: "group", "aria-label": "빌드 필요 능력치" }, stats.map((sd, i) =>
    h("button", { type: "button", class: "wbtn", dataset: { w: String(w[i]) }, "aria-label": `${sd.n} 중요도 ${w[i]}`,
      onclick: () => { const nw = [...w]; nw[i] = (nw[i] + 1) % 4; setWeights(mid, cid, weightString(nw) || "none"); rerender(); } },
      icon(sd.i), h("span", null, sd.n), h("span", { class: "pips" }, h("i"), h("i"), h("i")))));
  const ctl = h("div", { class: "rec-ctl" },
    h("div", null, h("div", { class: "ctl-label" }, h("span", null, data.auto ? "빌드 필요 능력치: 자동 (현재 능력치가 높은 순)" : "빌드 필요 능력치: 직접 설정 (눌러서 중요도 0~3)"),
      data.auto ? null : h("button", { type: "button", class: "linkbtn", onclick: () => { setWeights(mid, cid, ""); rerender(); } }, "자동으로 되돌리기")), weights),
    h("div", null, h("div", { class: "ctl-label" }, "경이 방어구"),
      h("div", { class: "chips", role: "group" }, Object.keys(rec.plans).map((k) =>
        h("button", { type: "button", class: "chip", "aria-pressed": String(k === chosen), onclick: () => { plan = k; rerender(); } }, PLAN_LABEL[k] || k)))));
  return h("div", { class: "bdetail" },
    h("div", { class: "b-title" }, h("div", { class: "b-kicker" }, "카탈로그에 없는 빌드를 쓸 때"), h("h3", null, "내 설정")),
    h("p", { class: "b-lead" }, "올리고 싶은 능력치를 직접 정하면 부위별로 무엇을 낄지 보여 줍니다. 여기서 정한 능력치는 방어구 판정의 '내 설정' 기준으로도 쓰입니다."),
    ctl, planTable(mid, rec.plans[chosen], w),
    h("div", null, h("div", { class: "ins-h" }, "무기 (슬롯별 상위 후보)"), weaponGrid(mid, rec.weapons, "추천 롤과 일치하는 무기 없음")),
    h("p", { class: "rec-foot" }, "기준: 방어구는 빌드 필요 능력치의 가중 합이 가장 높은 것을 부위별로 고릅니다. (내 설정은 세트 효과를 따지지 않습니다. 카탈로그 빌드는 세트 효과를 먼저 채웁니다.) 경이 방어구와 경이 무기는 각각 1개만 낄 수 있습니다. 무기는 판정, 사용 가능한 전투력, 하위 직업 속성 일치 순으로 정렬합니다. 능력치는 끼워 둔 능력치 개조 부품을 뺀 값입니다."));
}

// ---------- 빌드 상세 ----------
const whereOf = (p, it) => (it.loc === "vault" ? "보관함" : (S.defs.classes[(p.snap.chars[it.loc] || {}).cls] || "") + (it.eq ? " 장착 중" : it.pm ? " 우편함" : " 소지품"));
const dmgName = (hash) => (S.defs.damage[hash] || {}).n || "";

// 장비 이름: 누르면 도감 상세로
function itemLink(x, mid, b) {
  if (!x.h || x.miss) return x.n;
  return h("button", { type: "button", class: "ilink", title: "도감에서 보기 (획득처·종결 롤)", onclick: () => openItem(x.h, mid, { id: b.id, name: b.name }) }, x.n);
}

function gearLine(x, mid, kindLabel, b) {
  const p = S.players.get(mid);
  const owned = (x.owned || []).map((id) => p.snap.items[id]).filter(Boolean);
  const where = owned.map((it) => (it.loc === "vault" ? "보관함" : S.defs.classes[(p.snap.chars[it.loc] || {}).cls] + (it.eq ? " 장착 중" : ""))).join(", ");
  return h("div", { class: "gline" + (owned.length ? "" : " off") },
    owned.length ? makeTile(mid, owned[0]) : h("span", { class: "gicon" }, x.i ? icon(x.i) : null),
    h("div", null,
      h("div", { class: "nm" }, itemLink(x, mid, b), kindLabel ? h("span", { class: "ty" }, " " + kindLabel) : null),
      x.note ? h("div", { class: "ty" }, x.note) : null,
      owned.length ? h("div", { class: "have" }, `보유 ${owned.length}개 (${where})`)
        : x.lock ? h("div", { class: "lack locked" }, `잠김 — ${x.lock}`)
          : h("div", { class: "lack" }, x.miss ? "이름을 매니페스트에서 찾지 못함" : (b.cid ? "미보유 — 획득처: " : "획득처: ") + (x.where || x.get || (x.src || "").replace(/^출처:\s*/, "") || "확인 필요"))));
}

// 목표 조합 한 줄: "보유 롤: 쓸만함 → 목표 조합: A + B (추천 메모 3/4개, 갓롤 표기)". 추천 메모는 위시리스트의 추천 롤 메모 수(사람 수 아님)
function rollText(f) {
  const have = f.have ? `보유 롤: ${vLabel(f.have)}` : "";
  if (!f.roll) return have ? `${have} · 위시리스트에 목표 조합 없음` : "";
  const r = f.roll;
  const memo = r.sup ? `추천 메모 ${r.sup}/${r.of}개` : r.by === "guide_trait" ? "출처가 이 무기에 적은 조합 · 추천 메모 없음" : "추천 메모 없음";
  const sup = memo + (r.god ? ", 갓롤 표기" : "") + ((r.tags || []).length ? ", " + r.tags.join("·") : "") + (r.weak ? ", 근거 약함" : "");
  return `${have ? have + " → " : ""}목표 조합: ${(r.names || []).join(" + ")} (${sup})`;
}

// 파밍 목록 (옛 응답용: cards 가 없을 때만. 지금은 farm.js 의 무기 파밍 가이드가 이 자리를 쓴다)
function farmList(mid, b) {
  if (!b.farm || !b.farm.length) return null;
  return h("div", { class: "farm" },
    h("div", { class: "ins-h" }, `파밍 목록 ${b.farm.length}개`, h("span", { class: "ins-sub" }, "공략 지정 장비 중 없는 것, 갓롤이 아닌 전설. 이름을 누르면 도감 상세")),
    h("ul", { class: "farm-l" }, b.farm.map((f) => h("li", { class: f.lock ? "locked" : null },
      h("span", { class: "gicon" }, f.i ? icon(f.i) : null),
      h("div", null, h("div", { class: "nm" }, itemLink(f, mid, b), h("span", { class: "ty" }, " " + f.kind)),
        rollText(f) ? h("div", { class: "roll" }, rollText(f)) : null),
      h("div", { class: "farm-w" }, f.lock ? h("b", null, f.lock) : null, f.lock ? " · " : null, f.where)))));
}

// 공략 지정 무기 한 줄 (보유 위치, 잠김). full: 옛 응답에서만 목표 조합·비슷한 무기까지 여기에 그린다 (지금은 무기 파밍 가이드에 있다)
function topLine(mid, t, b, adv, full) {
  const p = S.players.get(mid);
  const own = (t.owned || []).map((id) => p.snap.items[id]).filter(Boolean);
  const f = t.farm;
  return h("div", { class: "wpick" + (own.length ? "" : " off") },
    own.length ? makeTile(mid, own[0]) : h("span", { class: "gicon" }, t.i ? icon(t.i) : null),
    h("div", null,
      h("div", { class: "nm" }, itemLink(t, mid, b), " ", own.length ? h("span", { class: "vlabel", dataset: { v: vKey(own[0].v) } }, vLabel(own[0].v)) : null, inUsageMark(t)),
      h("div", { class: "ty" }, [t.exo ? "경이" : null, t.t, dmgName(own.length ? own[0].dm : t.dm)].filter(Boolean).join(" · ")),
      own.length ? h("div", { class: "have" }, `보유 · ${whereOf(p, own[0])} ${own[0].pw ?? ""}` + (own.length > 1 ? ` 외 ${own.length - 1}개` : "") + (t.use ? " · 이 조합에 사용" : ""))
        : t.lock ? h("div", { class: "lack locked" }, `잠김 — ${t.lock}`) : h("div", { class: "lack" }, full ? "미보유" : "미보유 — 위 무기 파밍 가이드 참고"),
      t.note ? h("div", { class: "ty" }, t.note) : null,
      full && f ? h("div", { class: "goal" }, h("b", null, "파밍 목표"), ` ${f.where}`, rollText(f) ? h("span", null, rollText(f)) : null) : null,
      full || own.length ? adviceLines(adv && adv[String(t.h)]) : null, full ? equivList(t) : null));
}

function pickLine(mid, id, label, why, adv) {
  const p = S.players.get(mid), it = p.snap.items[id];
  if (!it) return null;
  const d = def(it.h) || {};
  return h("div", { class: "wpick" }, makeTile(mid, it), h("div", null,
    h("div", { class: "nm" }, d.n, " ", h("span", { class: "vlabel", dataset: { v: vKey(it.v) } }, vLabel(it.v))),
    h("div", { class: "ty" }, [label, d.t, dmgName(it.dm), whereOf(p, it)].filter(Boolean).join(" · ")),
    why ? h("ul", { class: "why" }, why.map((x) => h("li", null, x))) : null,
    adviceLines(adv && adv["i" + id])));
}

const maxLine = (mid, id) => {
  const p = S.players.get(mid), it = id && p.snap.items[id];
  return it ? h("p", { class: "maxpw" }, h("b", null, "최고 전투력"), ` ${(def(it.h) || {}).n} ${it.pw} (${whereOf(p, it)})`) : null;
};
const SUB_NOTE = "공략 지정 아님 · 보유 장비 중 판정·전투력 기준";
const SRC_LABEL = { top: "공략 지정", sub: "앱이 고른 대체", fit: "빌드 특성·속성 기준" };

// 무기 칸별 공략 지정 무기(보유 여부)와 내 보유 대체(앱이 고른 것). 목표 조합·획득처·비슷한 무기는 무기 파밍 가이드에 있다
function slotGrid(mid, b, full) {
  const fitOf = (s) => ((b.fit || []).find((f) => f.b === s.b) || { top: [] }).top.find((t) => t.id === s.pick);
  return h("div", { class: "wgrid slots" }, b.slots.map((s) => {
    const head = h("div", { class: "ins-h" }, S.defs.buckets[s.b]);
    if (ownedOnly) {
      return h("div", { class: "wcol" }, head,
        (s.pick && pickLine(mid, s.pick, SRC_LABEL[s.src], null, s.adv)) || h("p", { class: "note" }, "지금 낄 만한 보유 무기 없음"), maxLine(mid, s.maxpw));
    }
    const fit = s.src === "fit" ? fitOf(s) : null;
    const subs = s.subs || [];
    return h("div", { class: "wcol" }, head,
      h("div", { class: "slot-k" }, "공략 지정 무기"),
      (s.top || []).length ? s.top.map((t) => topLine(mid, t, b, s.adv, full)) : h("p", { class: "note" }, "공략이 이 칸을 정하지 않았습니다"),
      subs.length || fit || s.note ? [
        h("div", { class: "slot-k sub" }, "내 보유 대체", h("span", null, fit ? "공략 지정 아님 · 빌드 특성·속성에 맞는 보유 무기" : SUB_NOTE)),
        subs.map((u) => pickLine(mid, u.id, u.exo ? "경이 대체" : u.equiv ? "비슷한 무기" : null, u.why, s.adv)),
        fit ? pickLine(mid, s.pick, null, fit.why, s.adv) : null, s.note ? h("p", { class: "note" }, s.note) : null] : null,
      maxLine(mid, s.maxpw));
  }));
}

// 경이 방어구: 빌드 경이가 없을 때 같은 속성의 다른 빌드가 쓰는 보유 경이
function armorAlt(mid, b) {
  if (!b.exotics.length || b.exotics.some((x) => (x.owned || []).length)) return null;
  const p = S.players.get(mid);
  return h("div", { class: "alt" },
    h("div", { class: "slot-k sub" }, "경이 방어구: 내 보유 대체", h("span", null, `공략 지정 아님 · 다른 ${b.elementName} 빌드가 쓰는 보유 경이`)),
    (b.armorAlt || []).length ? h("div", { class: "alt-l" }, b.armorAlt.map((a) => {
      const it = p.snap.items[a.id];
      return it ? h("div", { class: "wpick" }, makeTile(mid, it), h("div", null, h("div", { class: "nm" }, a.n),
        h("div", { class: "ty" }, `${whereOf(p, it)} ${it.pw ?? ""}`),
        h("div", { class: "ty" }, `다른 빌드: ${a.builds.slice(0, 2).join(", ")}` + (a.builds.length > 2 ? ` 외 ${a.builds.length - 2}개` : "")))) : null;
    })) : h("p", { class: "note" }, `빌드 경이가 없고, 다른 ${b.elementName} 빌드가 쓰는 경이도 보유하지 않았습니다. 방어구는 전설만으로 구성합니다.`));
}

function armorMax(mid, b) {
  const p = S.players.get(mid);
  const list = (b.armorMax || []).map((x) => [x.b, p.snap.items[x.id]]).filter(([, it]) => it);
  if (!list.length) return null;
  return h("p", { class: "maxpw" }, h("b", null, "최고 전투력"), " " +
    list.map(([bk, it]) => `${S.defs.buckets[bk]} ${(def(it.h) || {}).n} ${it.pw} (${whereOf(p, it)})`).join(" · "));
}

// 주 출처가 공략이 아니라 실사용 집계인 빌드 (trust.prov — tools/catalog_fix.py 가 적는다): '공략 지정'이라고 쓰지 않는다
const provOf = (b) => (b.trust && b.trust.prov) || {};
const aggBadge = (text) => srcBadge("auto", text);

function partsBlock(b) {
  const groups = new Map();
  for (const x of b.parts || []) { if (!groups.has(x.label)) groups.set(x.label, []); groups.get(x.label).push(x); }
  const sub = b.subclass;
  // 도구가 종류에 맞는 칸으로 옮긴 구성 요소 (trust.issues[].moved, 영어 이름): 출처 재확인 전이라 표시한다
  const moved = new Set(((b.trust && b.trust.issues) || []).flatMap((x) => x.moved || []).map((n) => String(n).toLowerCase()));
  const isMoved = (x) => moved.has(String(x.en || "").toLowerCase());
  const mark = (x) => [x.lock ? x.lock : x.miss ? "게임 데이터에서 찾지 못함" : x.on ? "장착됨" : null, isMoved(x) ? "앱이 칸을 옮김 · 확인 필요" : null].filter(Boolean).join(" · ") || null;
  return h("div", { class: "b-sec" },
    h("div", { class: "ins-h" }, `하위 직업: ${b.elementName}` + (!b.cid ? "" : sub && sub.id ? ` (${sub.n}${sub.eq ? ", 장착 중" : ", 미장착"})` : " (이 캐릭터에 없음)"),
      provOf(b).comp === "app" ? aggBadge("실사용 집계 · 앱이 조립") : null),
    h("dl", { class: "parts" }, [...groups].map(([label, list]) => [
      h("dt", null, label),
      h("dd", null, list.map((x) => perkBtn(x, { cls: "part" + (x.on ? " on" : "") + (x.lock ? " locked" : "") + (x.miss ? " miss" : "") + (isMoved(x) ? " moved" : ""), sq: true,
        small: mark(x) })))])),
    provOf(b).comp === "app" ? h("p", { class: "note" }, "이 구성은 공략 제작자가 정한 것이 아니라, 실사용 집계에서 많이 나온 것을 앱이 골라 조립한 것입니다. 표본과 고른 근거는 맨 아래 '확인하지 못한 점'에 있습니다.") : null,
    moved.size ? h("p", { class: "note" }, "'앱이 칸을 옮김'은 출처에 다른 능력 칸으로 적혀 있던 것을 앱이 게임 데이터의 종류에 맞는 칸으로 옮긴 항목입니다. 출처 링크에서 확인하세요.") : null,
    h("p", { class: "note" }, "이름을 누르면 게임 속 설명이 나옵니다." + (sub && sub.id ? " '장착됨'은 그 하위 직업에 지금 끼워 둔 것입니다. 내 캐릭터라면 아래 '빌드 장착'이 이 구성과 개조 부품까지 끼웁니다. 해금 여부는 번지 API로 미리 확인할 수 없어, 해금되지 않은 것은 장착 결과에 실패로 나옵니다." : "")));
}

function equipBlock(mid, b, rerender) {
  if (!isMine(mid)) return null;
  const steps = b.steps || [];
  const hasSock = steps.some((s) => s.sock);
  const hasArt = steps.some((s) => s.art);
  // 출처에 유물 구성이 없어 앱이 고른 유물(artAuto)은 묻지 않고 끼우지 않는다: 기본 꺼짐, 사용자가 켜면 적용
  const artAuto = !!b.artAuto || steps.some((s) => s.art && s.auto);
  const withArtifact = artPick.has(b.id) ? artPick.get(b.id) : !artAuto;
  const shown = steps.filter((s) => (!s.sock || withSockets) && (!s.art || withArtifact));
  const todo = steps.filter((s) => !s.noop);            // 버튼을 켤지: 소켓 변경만 남아 있어도 누를 수 있다
  const doing = shown.filter((s) => !s.noop);
  const nSock = todo.filter((s) => s.sock).length, nArt = todo.filter((s) => s.art).length;
  const res = result && result.id === b.id ? result : null;
  const act = ownedOnly ? "이 조합 장착" : "빌드 장착";
  const box = h("div", { class: "equip" });
  if ((b.locks || []).length) {
    box.append(h("button", { type: "button", class: "btn btn-primary btn-act", disabled: true }, act), h("span", { class: "note" }, "잠긴 빌드라 장착하지 않습니다."));
  } else if (!steps.length) {
    box.append(h("button", { type: "button", class: "btn btn-primary btn-act", disabled: true }, act), h("span", { class: "note" }, "장착할 장비를 찾지 못했습니다."));
  } else if (!todo.length) {
    box.append(h("button", { type: "button", class: "btn btn-primary btn-act", disabled: true }, act), h("span", { class: "note" }, "추천 구성을 이미 장착하고 있습니다."));
  } else if (confirming !== b.id) {
    box.append(h("button", { type: "button", class: "btn btn-primary btn-act", onclick: () => { confirming = b.id; result = null; rerender(); } }, act),
      h("span", { class: "note" }, `옮기기·장착 ${todo.length - nSock - nArt}건${nSock ? `, 소켓 변경 ${nSock}줄` : ""}${nArt ? (withArtifact ? ", 유물" : ", 유물 제외(앱 자동 추천)") : ""}. 누르면 계획을 먼저 보여 줍니다.`));
  } else {
    box.append(h("div", { class: "equip-plan" },
      h("div", { class: "ins-h" }, `장착 계획 (${S.defs.classes[b.cls]})`),
      h("ol", null, shown.map((s) => h("li", { class: s.noop ? "noop" : null }, s.text))),
      hasSock ? h("label", { class: "equip-opt" },
        h("input", { type: "checkbox", checked: withSockets, disabled: running, onchange: (e) => { withSockets = e.target.checked; rerender(); } }),
        "소켓(개조 부품·하위 직업)도 적용") : null,
      hasArt ? h("label", { class: "equip-opt" },
        h("input", { type: "checkbox", checked: withArtifact, disabled: running, onchange: (e) => { artPick.set(b.id, e.target.checked); rerender(); } }),
        artAuto ? "유물도 적용 (앱 자동 추천 — 출처의 구성이 아니라 기본으로 꺼 둠)" : "유물도 적용 (공략 지정 구성)") : null,
      h("p", { class: "note" }, withSockets && hasSock
        ? "장비를 옮겨 장착한 뒤, 출처의 개조 부품과 하위 직업 구성(궁극기·능력·상·조각)을 끼웁니다. 이미 끼워진 것은 건너뛰고, 해금되지 않았거나 에너지가 모자라 번지가 거절한 것은 결과에 실패로 표시하고 나머지를 계속합니다. 조각 칸 수는 상을 끼운 뒤 실제 상태로 다시 정합니다. 활동 중에는 번지가 장착·소켓 변경을 막을 수 있습니다(궤도, 탑, 사교 공간에서는 가능)."
        : "장비만 옮기고 장착합니다. 하위 직업의 상·조각과 개조 부품은 바꾸지 않습니다. 활동 중에는 번지가 장착을 막을 수 있습니다(궤도, 탑, 사교 공간에서는 가능)."),
      h("div", { class: "equip-go" },
        h("button", { type: "button", class: "btn btn-primary btn-act", disabled: running || !doing.length, onclick: async () => {
          running = true; rerender();
          const r = await loadout(b.cid, b.equip, (withSockets && hasSock) || (withArtifact && hasArt)
            ? { build: b.id, sockets: withSockets && hasSock, artifact: withArtifact && hasArt, guard: guardLoadouts } : null);
          running = false; confirming = null;
          result = { id: b.id, steps: r.steps || [], failed: r.failed || [] };
          rerender();
        } }, running ? "장착하는 중" : "이대로 장착"),
        h("button", { type: "button", class: "btn", disabled: running, onclick: () => { confirming = null; rerender(); } }, "취소"))));
  }
  if (res) {
    box.append(h("div", { class: "equip-plan" }, h("div", { class: "ins-h" }, res.failed.length ? "장착 결과: 일부 실패" : "장착 결과"),
      h("ol", null, res.steps.map((s) => h("li", { class: s.ok ? "ok" : "fail" }, s.text + (s.ok ? "" : ` 실패: ${s.error || ""}`))),
        res.failed.filter((f) => !res.steps.some((s) => !s.ok && f.includes(s.text))).map((f) => h("li", { class: "fail" }, f)))));
  }
  return box;
}

function buildPanel(mid, b, rerender) {
  const cls = S.defs.classes[b.cls];
  const locks = b.locks || [], stats = b.stats || [], exotics = b.exotics || [], exoW = b.exoticWeapons || [], sources = b.sources || [];
  const noChar = !b.cid;          // 이 직업 캐릭터가 없는 응답: 보유 분석 없이 구성·무기 파밍 가이드·사용법·신뢰도만 온다
  const hasCards = Array.isArray(b.cards) && b.cards.length > 0;      // 없으면 옛 응답: 예전 파밍 목록과 슬롯 칸으로 그린다
  const shown = (x) => !ownedOnly || (x.owned || []).length > 0;
  const state = noChar ? h("span", { class: "bstate" }, "이 직업 캐릭터 없음")
    : locks.length ? h("span", { class: "bstate", dataset: { s: "lock" } }, "잠김")
      : exotics.some((x) => (x.owned || []).length) || !exotics.length ? h("span", { class: "bstate", dataset: { s: "ok" } }, "사용 가능")
        : h("span", { class: "bstate", dataset: { s: "part" } }, "경이 미보유");
  const latest = sources.map((s) => s.date).filter(Boolean).sort().pop();
  const src = h("ul", { class: "sources" }, b.verified ? h("li", { class: "verified" }, `카탈로그 확인일 ${b.verified}`) : latest ? h("li", { class: "verified" }, `가장 최근 출처 날짜 ${latest} (카탈로그 확인일 미기록)`) : null, sources.map((s) => h("li", null,
    h("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" }, s.title || s.url),
    h("span", null, [s.author, s.date, SOURCE_KIND[s.kind] || s.kind].filter(Boolean).join("  ")))));
  const modeDef = MODES.find((m) => m[0] === b.mode);
  const pvStats = b.trust ? (b.trust.prov || {}).stats : undefined;
  const statsBadge = !b.trust || !stats.length ? null : pvStats === "source" ? srcBadge("src", "공략 지정") : pvStats === "app" ? srcBadge("auto", "앱이 정함")
    : pvStats === "estimate" ? srcBadge("auto", "추정") : srcBadge("unk", "출처 미상");
  const oneOf = (b.exoticOneOf || []).length > 1;
  return h("div", { class: "bdetail", dataset: { el: b.element } },
    // 1. 제목·요약
    h("div", { class: "b-title" },
      h("div", { class: "b-kicker" }, h("i", { class: "elbar" }), `${cls}  ${b.elementName}`, b.mode && b.mode !== "pve" && modeDef ? h("span", { class: "bstate mode", dataset: { m: b.mode } }, modeDef[1]) : null, state,
        sources.some((s) => s.kind === "mobalytics") ? mobaBadge(Math.max(...sources.filter((s) => s.kind === "mobalytics").map((s) => s.favorites || 0))) : null,
        b.trust ? null : [b.old ? h("span", { class: "past-mark", title: "3시즌 이상 지난 출처입니다 (가장 최근 갱신 기준). 지금 버전과 다를 수 있으니 출처 날짜를 확인하세요." }, "지난 시즌") : null, b.partial ? h("span", { class: "bstate", dataset: { s: "part" } }, "부분 검증") : null]),
      h("h3", null, b.name, " ", favButton(b.id, rerender))),
    locks.length ? h("ul", { class: "locks", role: "note" }, locks.map((l) => h("li", null, l))) : null,
    h("p", { class: "b-lead" }, b.summary),
    MODE_NOTE[b.mode] ? h("p", { class: "note" }, MODE_NOTE[b.mode]) : null,
    // 2. 신뢰도 요약 줄
    trustBar(b),
    // 3. 무기 파밍 가이드
    ownedOnly ? null : hasCards ? farmGuide(mid, b) : farmList(mid, b),
    // 4. 핵심 경이 · 하위 직업
    h("div", { class: "b-grid" },
      h("div", { class: "b-sec" }, h("div", { class: "ins-h" }, ownedOnly ? "핵심 경이 (보유한 것)" : "핵심 경이",
        !b.trust ? null : provOf(b).exotics === "usage" || (!exotics.length && provOf(b).weapons === "app") ? aggBadge("실사용 집계의 조합") : srcBadge("src", "공략 지정")),
        exotics.filter(shown).map((x) => gearLine(x, mid, "방어구", b)), exoW.filter(shown).map((x) => gearLine(x, mid, "무기", b)),
        ownedOnly && ![...exotics, ...exoW].some(shown) ? h("p", { class: "note" }, "보유한 빌드 경이 없음") : null,
        !exotics.length && !exoW.length && !ownedOnly ? h("p", { class: "note" }, "공략이 경이를 정하지 않았습니다.") : null,
        exotics.length > 1 && !ownedOnly ? h("p", { class: "note" }, "경이 방어구는 위에서부터 우선입니다. 보유한 것 중 가장 위의 것으로 분석합니다.") : null,
        oneOf && !ownedOnly ? h("p", { class: "note" }, `공략이 경이 무기를 ${b.exoticOneOf.length}개 적었습니다. 경이 무기는 하나만 장착할 수 있어 이 중 하나를 고릅니다(택1).`) : null),
      partsBlock(b)),
    // 5. 사용법
    howtoBlock(b),
    // 6. 능력치 · 개조 부품
    h("div", { class: "b-grid" },
      h("div", { class: "b-sec" }, h("div", { class: "ins-h" }, "필요 능력치 우선순위", statsBadge),
        stats.length ? h("ol", { class: "prio" }, stats.map((k) => h("li", null, statName(k)))) : h("p", { class: "note" }, "출처에 없음"),
        b.stats_note ? h("p", { class: "note" }, b.stats_note) : null,
        (b.traits || []).length ? [h("div", { class: "ins-h b-gap" }, provOf(b).weapons === "app" ? "집계에서 고른 무기 특성" : "공략이 적은 무기 특성",
          !b.trust ? null : provOf(b).weapons === "app" ? aggBadge("실사용 집계 · 앱이 고름") : srcBadge("src", "공략 지정")),
          h("div", { class: "tags" }, b.traits.map((t) => perkBtn(t, { cls: "tag", noicon: true })))] : null),
      h("div", { class: "b-sec" }, modsBlock(b) || [h("div", { class: "ins-h" }, "방어구 개조 부품"), h("p", { class: "note" }, "출처에 없음")])),
    // 7. 내 인벤토리 분석 → 8. 내 보유 무기 → 9. 유물·세트 → 10. 실사용 통계
    h("div", { class: "b-analysis" },
      noChar ? h("p", { class: "note" }, "이 직업의 캐릭터가 없어 보유 장비 분석과 빌드 장착은 생략했습니다. 위의 무기 파밍 가이드와 사용법은 보유 여부와 상관없이 볼 수 있습니다.") : [
        h("div", { class: "b-ahead" },
          h("div", { class: "b-atitle" }, h("h4", null, "내 인벤토리 분석"),
            b.slots ? h("button", { type: "button", class: "chip", "aria-pressed": String(ownedOnly), title: "지금 낄 수 있는 장비만 슬롯별로 하나씩 봅니다",
              onclick: () => { ownedOnly = !ownedOnly; confirming = null; rerender(); } }, "보유 기준으로 보기") : null,
            h("button", { type: "button", class: "chip", "aria-pressed": String(guardLoadouts), disabled: running, title: "게임 안 로드아웃에 저장된 방어구는 추천에서 빼고, 개조 부품도 바꾸지 않습니다",
              onclick: () => { guardLoadouts = !guardLoadouts; confirming = null; rerender(); } }, "인게임 로드아웃 방어구 제외")),
          equipBlock(mid, b, rerender)),
        ownedOnly ? h("p", { class: "note" }, "지금 보유한 장비로 맞춘 조합입니다. 공략 지정 장비가 있으면 그것을, 없으면 앱이 보유 장비에서 고른 대체를 씁니다.") : null,
        !b.plan ? null : stats.length || b.plan.setPlan ? [planTable(mid, b.plan, b.w || []),
          stats.length ? null : h("p", { class: "note" }, "출처에 능력치 우선순위가 없어 공략 지정 세트와 경이를 먼저 맞추고(앱이 고른 세트는 능력치가 같을 때만 반영), 나머지는 능력치 총합이 높은 것을 골랐습니다.")]
          : h("p", { class: "note" }, "출처에 능력치 우선순위가 없어 방어구는 추천하지 않습니다. 경이만 맞추고 나머지는 '내 설정'으로 고르세요."),
        b.slots ? [stats.length ? armorMax(mid, b) : null, armorAlt(mid, b),
          h("section", { class: "wsrc by-guide" },
            h("div", { class: "wsrc-h" }, h("span", { class: "wsrc-badge" }, "내 보유"), h("h4", null, ownedOnly ? "내 보유 무기 (칸별로 지금 낄 것)" : "내 보유 무기")),
            h("p", { class: "note" }, hasCards ? "공략 지정 무기를 가졌는지와, 없을 때 앱이 보유 장비에서 고른 대체입니다. '빌드 장착'은 이 목록만 씁니다. 목표 조합·획득처·비슷한 무기는 위 '무기 파밍 가이드'에 있습니다."
              : "아래 '출처'의 공략·제작자 로드아웃이 지정한 무기와, 앱이 고른 비슷한 무기·내 보유 대체입니다. '빌드 장착'은 이 목록만 씁니다."),
            slotGrid(mid, b, !hasCards))] : null],
      noChar && !b.artifact && !(b.setWants || []).length ? null : h("div", { class: "b-grid" }, artifactBlock(b), setBlock(b)),
      noChar ? null : [
        ownedOnly ? null : buildUsage(b, mid, (hash) => openItem(hash, mid, { id: b.id, name: b.name })),
        ownedOnly || !b.fit ? null : h("div", null, h("div", { class: "ins-h" }, b.slots ? "빌드 특성·속성에 맞는 다른 보유 무기 (칸별)" : "어울리는 보유 무기 (칸별)"), weaponGrid(mid, b.fit, "빌드 속성이나 특성에 맞는 보유 무기 없음")),
        !b.farm && !hasCards && (b.missing || []).length ? h("div", null, h("div", { class: "ins-h" }, "없는 것"),
          h("ul", { class: "missing" }, b.missing.map((m) => h("li", null, h("b", null, m.n), h("span", null, m.kind), (m.get || "").replace(/^출처:\s*/, "") || "획득처 확인 필요")))) : null]),
    // 11. 출처·검증 상세 (신뢰도 요약 줄이 여기로 내려온다)
    h("div", { class: "b-src", id: TRUST_ID, tabindex: "-1" },
      h("div", null, h("div", { class: "ins-h" }, "출처"), src),
      (b.unverified || []).length ? h("div", null, h("div", { class: "ins-h" }, "확인하지 못한 점"), h("ul", { class: "unv" }, b.unverified.map((u) => h("li", null, u)))) : null,
      trustDetail(b),
      dimBlock(b)));
}

// ---------- 화면: 목록(#recommend) · 상세(#build/<id>) ----------
const msg = (text, cls = "") => h("p", { class: "state-msg" + (cls ? " " + cls : ""), role: cls ? "alert" : "status" }, text);
const listKeyOf = () => (lv ? `${lv.key}|${st.mode}` : "");
const whoText = (p, cls, ch) => (ch ? `${p.snap.name} ${S.defs.classes[cls]} 전투력 ${ch.light}` : `${p.snap.name} ${S.defs.classes[cls]} (캐릭터 없음 · 빌드 보기 전용)`);

function listHead(mid, p, cid, data, ownedCls) {
  const ch = p.snap.chars[cid];
  const sub = data.rec.subclass && p.snap.items[data.rec.subclass];
  const users = S.roster.filter((r) => r.kind === "user" && S.players.has(r.mid));
  return h("div", { class: "rec-head" },
    h("div", null, h("div", { class: "rec-who" }, whoText(p, ghost != null ? ghost : ch.cls, ghost != null ? null : ch)), h("h2", null, "빌드")),
    sub && ghost == null ? h("div", { class: "rec-sub" }, makeTile(mid, sub), h("span", null, (def(sub.h) || {}).n)) : null,
    h("div", { class: "chips", role: "group", "aria-label": "캐릭터" },
      users.length > 1 ? users.map((u) => h("button", { type: "button", class: "chip", "aria-pressed": String(u.mid === mid), onclick: () => { target = u.mid; plan = null; ghost = null; render(); } }, u.name)) : null,
      p.snap.order.map((c) => h("button", { type: "button", class: "chip", "aria-pressed": String(ghost == null && c === cid), onclick: () => { S.char[mid] = c; plan = null; ghost = null; render(); } }, S.defs.classes[p.snap.chars[c].cls])),
      [0, 1, 2].filter((c) => S.defs.classes[c] && !ownedCls.has(c)).map((c) => h("button", { type: "button", class: "chip ghost", "aria-pressed": String(ghost === c),
        title: "이 직업 캐릭터가 없습니다. 빌드의 무기 파밍 가이드·사용법·출처만 봅니다(보유 분석·장착 없음).",
        onclick: () => { ghost = c; plan = null; confirming = null; render(); } }, S.defs.classes[c], h("small", null, " 캐릭터 없음")))));
}

async function renderList(mid, p, token) {
  const cid = selChar(mid);
  if (!root.firstChild) root.replaceChildren(h("div", { class: "recview loading" }, msg("인벤토리 불러오는 중"), skeleton(8, "row")));
  const [list, data] = await Promise.all([loadBuilds(mid, cid), loadArmor(mid, cid)]);
  if (token !== seq) return;
  if (!list || !data) { screen = { kind: null, key: null }; root.replaceChildren(msg("번지 서버 연결 실패, 다시 시도", "err")); return; }
  // 캐릭터가 없는 직업도 고를 수 있다: 그 직업의 빌드는 서버가 보유 분석 없이(cid: null) 무기 파밍 가이드·사용법·신뢰도만 준다
  const ownedCls = new Set(p.snap.order.map((c) => p.snap.chars[c].cls));
  if (ghost != null && ownedCls.has(ghost)) ghost = null;
  const viewCls = ghost != null ? ghost : p.snap.chars[cid].cls;
  const sig = [list, data, mid, cid, ghost];
  const onScreen = screen.kind === "list" && lv && lv.el.isConnected;
  if (onScreen && sig.every((x, i) => x === lvSig[i])) return;      // 바뀐 것이 없으면 다시 그리지 않는다 (다른 분대원의 갱신 등)
  lvSig = sig;
  const props = { key: `${mid}|${viewCls}`, builds: list.builds.filter((b) => b.cls === viewCls), clsName: S.defs.classes[viewCls], noChar: ghost != null, updated: list.updated };
  const head = listHead(mid, p, cid, data, ownedCls);
  if (lv && lv.key === props.key) lv.update(props); else lv = listView(props);
  const fresh = !(onScreen && lv.el.isConnected);       // 새로 붙인 목록이면 끝에서 카드가 떠오른다
  if (!fresh) lv.el.previousSibling.replaceWith(head);
  else root.replaceChildren(h("div", { class: "recview bl-view" }, head, lv.el));
  screen = { kind: "list", key: listKeyOf() };
  if (pendList) {
    // 상세에서 돌아왔을 때: 같은 목록이면 보던 자리로, 방금 본 빌드의 행에 초점
    window.scrollTo(0, pendList.key === listKeyOf() ? pendList.y : 0);
    if (pendFocus) lv.focusRow(pendFocus);
  }
  pendList = pendFocus = null;
  if (fresh) reveal(lv.el);
}

function stepLink(b, label, rel) {
  return b ? h("a", { class: "btn bd-step", href: buildHref(b.id), rel, title: b.name }, label, h("span", null, b.name))
    : h("span", { class: "btn bd-step off", "aria-disabled": "true" }, label);
}
// 상세 위·아래의 이동 줄: 목록으로, 지금 걸러진 목록 기준 이전/다음
function detailNav(nb, who, foot) {
  return h("nav", { class: "bd-nav" + (foot ? " foot" : ""), "aria-label": foot ? "빌드 이동 (아래)" : "빌드 이동" },
    h("a", { class: "btn bd-back", href: LIST_HREF, title: "빌드 목록으로 (Esc)" }, "← 빌드 목록"),
    who ? h("span", { class: "bd-who" }, who) : null,
    nb && nb.i >= 0 ? h("span", { class: "bd-steps" },
      h("span", { class: "bd-pos" }, `${nb.i + 1} / ${nb.n}`, h("small", null, nb.filtered ? " 걸러진 목록 기준" : " 이 직업·모드 목록 기준")),
      stepLink(nb.prev, "‹ 이전", "prev"), stepLink(nb.next, "다음 ›", "next")) : null);
}

async function renderDetail(mid, p, token) {
  const id = S.build.id;
  const same = screen.kind === "detail" && screen.key === id;
  const frame = (...kids) => root.replaceChildren(h("div", { class: "recview bd" }, h("h2", { class: "vh" }, "빌드 상세"), kids));
  if (!same) {
    screen = { kind: null, key: null };
    confirming = null;
    frame(detailNav(null), h("div", { class: "loading" }, msg("빌드 불러오는 중"), skeleton(4, "block")));
  }
  const done = (title, ...kids) => {
    frame(...kids);
    screen = { kind: "detail", key: id };
    document.title = title ? `${title} · 분대 현황` : "분대 현황";
    if (!same) {
      window.scrollTo(0, pendDetail && pendDetail.id === id ? pendDetail.y : 0);
      const back = root.querySelector(".bd-back");
      if (back) back.focus({ preventScroll: true });
      headIn(root.querySelector(".bdetail > .b-title"));
      reveal(root);
    }
    pendDetail = null;
  };
  const cid0 = selChar(mid);
  const [list, data] = await Promise.all([loadBuilds(mid, cid0), id === "user" ? loadArmor(mid, cid0) : true]);
  if (token !== seq) return;
  if (!list || !data) return done("", detailNav(null), msg("번지 서버 연결 실패, 다시 시도", "err"));
  if (id === "user") return done("내 설정", detailNav(null, whoText(p, p.snap.chars[cid0].cls, p.snap.chars[cid0])), userPanel(mid, cid0, data, render));
  const b = list.builds.find((x) => x.id === id);
  if (!b) return done("", detailNav(null), msg("이 주소의 빌드를 카탈로그에서 찾지 못했습니다. 이름이 바뀌었거나 카탈로그에서 빠진 빌드일 수 있습니다. 빌드 목록에서 다시 골라 주세요."));
  // 빌드의 직업에 맞는 캐릭터로 분석한다. 그 직업 캐릭터가 없으면 '캐릭터 없음' 보기(ghost). 목록으로 돌아가면 그 빌드가 있는 직업·모드가 나온다
  const owned = p.snap.order.some((c) => p.snap.chars[c].cls === b.cls);
  const cid = owned && b.cid && p.snap.chars[b.cid] ? b.cid : cid0;
  if (owned) { ghost = null; if (cid !== cid0) S.char[mid] = cid; } else ghost = b.cls;
  if (st.mode !== modeOf(b)) { st.mode = modeOf(b); saveState(); }
  const detail = await loadBuild(mid, cid, id, guardLoadouts);
  if (token !== seq) return;
  lastOpened = b;
  const nb = neighbors(list.builds, b);
  done(b.name, detailNav(nb, whoText(p, b.cls, owned ? p.snap.chars[cid] : null)),
    detail ? buildPanel(mid, detail, render) : msg("번지 서버 연결 실패, 다시 시도", "err"), detailNav(nb, null, true));
}

async function render() {
  if (!root || (S.view !== "recommend" && S.view !== "build")) return;
  const mid = target && S.players.has(target) ? target : S.me.mid;
  const p = S.players.get(mid);
  const token = ++seq;
  if (!p || p.snap.public) {
    screen = { kind: null, key: null };
    root.replaceChildren(p ? h("p", { class: "state-msg" }, "아직 로그인하지 않은 수호자. 빌드는 로그인한 계정만 볼 수 있습니다.") : msg("인벤토리 불러오는 중"));
    return;
  }
  return S.view === "build" ? renderDetail(mid, p, token) : renderList(mid, p, token);
}

export function initRecommend(container) {
  root = container;
  on("player", () => { if ((S.view === "recommend" || S.view === "build") && !running) render(); });
  on("view", () => {
    const v = S.view;
    if (v === "recommend" && lastView !== "recommend") { pendList = listMem; pendFocus = lastView === "build" ? lastOpened : null; }
    if (v === "build") pendDetail = lastView === "item" ? detailMem : null;      // 도감 상세를 보고 돌아오면 보던 자리로
    else document.title = "분대 현황";
    if (v !== lastView) screen = { kind: null, key: null };
    lastView = v;
    render();
  });
  // 지금 그려진 화면의 스크롤 위치를 기억해 둔다 (화면이 바뀌는 순간의 값은 믿을 수 없어 평소에 적어 둔다)
  addEventListener("scroll", () => {
    if (S.view === "recommend" && screen.kind === "list") listMem = { key: listKeyOf(), y: window.scrollY };
    else if (S.view === "build" && screen.kind === "detail" && screen.key === S.build.id) detailMem = { id: screen.key, y: window.scrollY };
  }, { passive: true });
}
export function showRecommend(mid) { if (mid) target = mid; render(); }
// 목록 화면의 키보드 이동(↑↓·J/K·→←)과 검색창 초점. main.js 의 단축키 처리에서 부른다
export const recommendKey = (key) => !!lv && lv.el.isConnected && screen.kind === "list" && listKey(lv.el, key);
export function focusBuildSearch() {
  if (!lv || !lv.el.isConnected || screen.kind !== "list") return false;
  lv.focusSearch();
  return true;
}
// 다른 화면에서 빌드 하나를 열 때 (도감 상세의 "이 경이를 쓰는 빌드"). cid: 그 빌드 직업의 캐릭터.
// 주소가 #build/<id> 로 바뀌고, 그 직업 캐릭터가 없으면 상세가 '캐릭터 없음' 보기로 열린다
export function openBuild(mid, cid, id) {
  target = mid;
  if (cid) S.char[mid] = cid;
  location.hash = "build/" + encodeURIComponent(id);
}
