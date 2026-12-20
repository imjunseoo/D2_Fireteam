// 도감 상세: 장비 하나의 획득처(판본별), 보유 사본, 종결 롤(전설 무기), 같이 쓰면 좋은 무기, 이 장비를 쓰는 빌드, 경이 고유 효과·세트 효과, 특성 풀, 기본 능력치.
// 주소는 #item/<아이템 해시> (#codex/<해시> 도 같은 화면). 목록은 codex.js(#codex). 자료는 /api/item (도감 값은 응답의 codex 칸).
// 출처 구분 낱말: 위시리스트 추천 메모 / light.gg 실사용 / 앱 규칙 / 게임 속 설명 / 빌드 카탈로그 / 번지 데이터.
import { h, icon, vLabel, vKey, TIER_NAME, perkBtn, fold, reveal, headIn, skeleton } from "./util.js";
import { S, selChar, loadItem, on } from "./store.js";
import { makeTile } from "./tile.js";
import { openBuild } from "./recommend.js";
import { adviceLines } from "./advice.js";
import { weaponUsage } from "./usage.js";
import { upgradeWant } from "./upgrade.js";
import { poolEl, perkEl, supText, POOL_NOTE } from "./pool.js";
import { popBlock, rollBlock, tagRow } from "./farm.js";
import { MODES, favs, mobaBadge } from "./buildlist.js";

let root = null, seq = 0, painted = null;       // painted: 지금 화면에 그려 둔 상세의 해시
let mem = { hash: null, y: 0 }, entering = false; // 상세의 스크롤 위치 (빌드를 보고 돌아오면 보던 자리로)
const endMode = new Map();                       // 해시 -> 종결 롤에서 고른 용도 (PvE/PvP, 이 탭 메모리)
const OWN_SHOW = 6;                              // 보유 사본 중 먼저 보여 주는 수
const USE_SHOW = 5;                              // 빌드 묶음마다 먼저 보여 주는 수 (나머지는 "더 보기")
const EL_KEY = { 1: "kinetic", 2: "arc", 3: "solar", 4: "void", 6: "stasis", 7: "strand" };   // 머리 색 띠용 (codex.js 와 같은 표)
const AMMO = { 1: "주 무기 탄약", 2: "특수 탄약", 3: "중화기 탄약" };
const MODE_NAME = Object.fromEntries(MODES);

const whereOf = (p, it) => (it.loc === "vault" ? "보관함" : (S.defs.classes[(p.snap.chars[it.loc] || {}).cls] || "") + (it.eq ? " 장착 중" : it.pm ? " 우편함" : " 소지품"));
const msg = (text, cls = "") => h("p", { class: "state-msg " + cls, role: "status" }, text);
const dmgName = (hash) => ((S.defs.damage || {})[hash] || {}).n || "";
const sec = (cls, title, sub, ...kids) => h("section", { class: "item-sec" + (cls ? " " + cls : "") },
  h("div", { class: "ins-h" }, title, sub ? h("span", { class: "ins-sub" }, sub) : null), ...kids);

function backBar() {
  const from = S.item.from;
  return h("nav", { class: "item-back", "aria-label": "돌아가기" },
    h("a", { class: "btn", href: "/#codex" }, "← 도감 목록"),
    from ? h("a", { class: "btn", href: "/#build/" + encodeURIComponent(from.id) }, `← ${from.name} 빌드로 돌아가기`) : null);
}

// ---------- 머리: 이름, 등급·종류·속성·직업, 플레이버 글, 시즌·워터마크 ----------
function head(d, own) {
  const cx = d.codex || {};
  const dm = d.it === 3 && S.defs.damage[d.dm];
  const sn = d.season;
  return h("header", { class: "item-head ix-head", dataset: dm && EL_KEY[dm.e] ? { el: EL_KEY[dm.e] } : null },
    h("span", { class: `gicon t${d.tt || 0}` }, d.i ? icon(d.i) : null),
    h("div", { class: "ix-title" },
      h("div", { class: "b-kicker" }, [TIER_NAME[d.tt], d.t, dm ? dm.n : null, d.it === 3 ? AMMO[d.a] : null,
        d.cls != null && d.cls !== 3 ? S.defs.classes[d.cls] : d.it === 2 ? "공용" : null].filter(Boolean).join(" · "),
        h("span", { class: "bstate", dataset: { s: own ? "ok" : d.lock ? "lock" : "part" } }, own ? "보유" : d.lock ? "잠김" : "미보유")),
      h("h2", null, d.n), d.en ? h("div", { class: "item-en" }, d.en) : null,
      cx.fl ? h("blockquote", { class: "ix-flavor" }, cx.fl) : null,
      h("div", { class: "ix-chips" },
        h("span", { class: "ix-chip", title: sn && sn.start ? `${sn.start} 시작` : "워터마크로 출시 시즌을 찾지 못했습니다" }, cx.w ? icon(cx.w, "wm") : null,
          sn ? `${sn.name} · 시즌 ${sn.num}` : "출시 시즌 확인 불가"),
        cx.nv > 1 ? h("span", { class: "ix-chip", title: "같은 이름의 판본 수 (재출시·홀로포일 등). 판본마다 획득처·특성이 다를 수 있습니다" }, `판본 ${cx.nv}개`) : null,
        (d.flags || []).map((f) => h("span", { class: "ix-chip" }, f)),
        cx.lg ? h("a", { class: "ix-chip", dataset: { k: "pop" }, href: cx.lg.url, target: "_blank", rel: "noopener", title: "light.gg 에서 보기 (새 탭)" },
          `light.gg 사본 ${cx.lg.copies || "?"}` + (cx.lg.date ? ` · ${cx.lg.date} 수집` : "")) : null)));
}

// ---------- 획득처: 판본별 문구 + 사실 꼬리표(상인 목록·확장팩·시즌) + 카탈로그 메모 + 확장팩 보유 여부 ----------
function expLine(d, hasDlcTag) {
  const e = d.exp;
  if (!e) return null;
  if (e.state === "unknown") return hasDlcTag ? null : h("p", { class: "item-exp", title: "번지 데이터에 이 장비의 확장팩 조건이 적혀 있지 않습니다. 무료라는 뜻은 아닙니다." }, e.text);
  const why = e.why ? ` · 근거: ${e.why}` : "";
  if (e.state === "need" && d.lock) return h("p", { class: "item-exp" }, `근거: ${e.why}`);
  return h("p", { class: "item-exp" }, e.text + (e.state === "need" ? " (장비는 이미 보유)" : "") + why);
}

function acqBlock(d, strong) {
  const acq = (d.codex || {}).acq || { where: [], tags: [] };
  const tags = (acq.tags || []).filter((t) => t.k !== "unknown");
  const vendorTag = tags.some((t) => t.k === "vendor");
  const extra = vendorTag ? [] : d.vendors || [];          // 다른 판본만 상인 목록에 있을 때 (꼬리표는 이 판본 기준)
  const none = !acq.where.length && !(d.notes || []).length && !tags.some((t) => t.k === "vendor" || t.k === "dlc") && !extra.length;
  return h("section", { class: "item-sec ix-acq" + (strong ? " strong" : ""), "aria-label": "획득처" },
    h("div", { class: "ins-h" }, "획득처", h("span", { class: "ins-sub" }, "번지 데이터의 획득처 문구·상인 목록·입장 조건 (꼬리표를 누르면 근거)")),
    d.lock ? h("p", { class: "item-lock" }, `잠김 — ${d.lock}`) : null,
    acq.where.length ? h("ul", { class: "ix-where" }, acq.where.map((w) => h("li", { class: w.cur ? "cur" : null },
      h("b", null, w.text),
      h("small", null, w.cur ? [w.season, w.snum ? `시즌 ${w.snum}` : null].filter(Boolean).join(" · ") || "이 판본"
        : `시즌 ${w.snum || "?"} 판본의 획득처 (이 판본과 다름)`)))) : null,
    (d.notes || []).length ? h("ul", { class: "ix-where" }, d.notes.map((s) => h("li", null, h("b", null, s), h("small", null, "빌드 카탈로그 메모")))) : null,
    extra.length ? h("p", { class: "item-exp" }, `판매·교환 목록에 이 장비(다른 판본 포함)가 있는 상인: ${extra.join(", ")} — 지금 판매 여부는 아님`) : null,
    tagRow(tags),
    none ? h("p", { class: "b-text ix-none" }, "획득처 확인 불가 — 번지 데이터에 이 장비의 획득처 문구·상인 목록·입장 조건이 없습니다. 게임 속 수집품에서 확인하세요.") : null,
    expLine(d, tags.some((t) => t.k === "dlc")));
}

// ---------- 보유 사본 ----------
const VRANK = { god: 5, great: 4, ok: 3, meh: 2, trash: 1 };
const vrank = (it) => (it.v ? VRANK[vKey(it.v)] || 0 : 0);
function ownedBlock(mid, d) {
  const p = S.players.get(mid);
  const own = d.owned.map((id) => p.snap.items[id]).filter(Boolean);
  const row = (it) => h("div", { class: "wpick" }, makeTile(mid, it), h("div", null,
    h("div", { class: "nm" }, `${whereOf(p, it)} · 전투력 ${it.pw ?? "?"}`, " ", it.v ? h("span", { class: "vlabel", dataset: { v: vKey(it.v) } }, vLabel(it.v)) : null),
    it.v && it.v.r && it.v.r.length ? h("div", { class: "ty" }, it.v.r[0]) : null));
  // 사본이 많으면(예: 25개) 옆 칸과 높이 차이로 빈자리가 크게 생긴다 -> 판정 좋은 순으로 OWN_SHOW 개만 펼치고 나머지는 접는다
  const sorted = own.slice().sort((a, b) => vrank(b) - vrank(a) || (b.pw || 0) - (a.pw || 0));
  const head = sorted.slice(0, OWN_SHOW), rest = sorted.slice(OWN_SHOW);
  return sec("", own.length ? `보유 ${own.length}개` : "보유", null,
    own.length ? h("div", { class: "item-own" }, head.map(row),
      rest.length ? fold(`own|${d.h}`, false, { class: "ix-more" }, h("summary", null, `더 보기 ${rest.length}개`), rest.map(row)) : null)
      : h("p", { class: "b-text" }, "미보유"));
}

// ---------- 경이: 고유 효과 ----------
const perkRow = (x, sub) => h("li", { class: "ix-perk" }, h("span", { class: "perk sq" }, x.i ? icon(x.i) : null),
  h("div", null, h("b", null, x.n, sub ? h("small", null, ` ${sub}`) : null), x.d ? h("p", null, x.d) : null));

function exoticEffect(d) {
  const cx = d.codex || {};
  if (d.it === 2) {
    if (!cx.xp) return d.tt === 6 ? sec("ix-fx", "경이 고유 효과", "게임 속 설명", h("p", { class: "note" }, "번지 데이터에서 고유 효과를 하나로 정할 수 없는 장비입니다(경이 직업 아이템·영겁 장갑 등). 게임 속에서 확인하세요.")) : null;
    return sec("ix-fx", "경이 고유 효과", "게임 속 설명", h("ul", { class: "ix-perks" }, perkRow(cx.xp)));
  }
  if (!(cx.fixed || []).length && !(cx.choices || []).length) return null;
  return sec("ix-fx", "고유 특성", "경이 무기 · 게임 속 설명",
    (cx.fixed || []).length ? h("ul", { class: "ix-perks" }, cx.fixed.map((x, i) => perkRow(x, i === 0 ? "고유" : "고정"))) : null,
    (cx.choices || []).map((c) => h("div", { class: "ix-choice" }, h("div", { class: "slot-k" }, `${c.col}열 · ${c.n}개 중 하나`, h("span", null, c.random ? "무작위 롤" : "골라 끼움")),
      (c.perks || []).length ? h("ul", { class: "ix-perks" }, c.perks.map((x) => perkRow(x))) : h("p", { class: "note" }, "선택지가 많아 아래 '특성'에서 전체를 보여 줍니다."))));
}

// ---------- 방어구: 능력치·세트 효과 ----------
function armorStats(d) {
  const st = (d.codex || {}).astats;
  if (d.it !== 2 || !(st || []).length) return null;
  return sec("", "능력치", "사본마다 다름",
    h("div", { class: "ix-statnames" }, st.map((n) => h("span", { class: "tag" }, n))),
    h("p", { class: "note" }, "방어구 능력치 값은 사본마다 정해집니다(번지 정의에 고정값이 없음). 가진 사본의 값은 장비검사에서 확인하세요."));
}

function setEffect(d) {
  const s = (d.codex || {}).set;
  if (!s) return null;
  return sec("ix-set", `세트 효과 · ${s.n}`, "게임 속 설명", h("ul", { class: "ix-perks" },
    (s.perks || []).map((p) => perkRow(p, p.need ? `${p.need}세트` : ""))));
}

// ---------- 전설 무기: 종결 롤 ----------
const verText = (v) => [v.season, v.snum ? `시즌 ${v.snum}` : null].filter(Boolean).join(" · ");

function endBody(d, e) {
  const v = e.ver || {};
  const r = e.roll || {};
  const does = e.does || [];
  return [
    h("p", { class: "wg-ver" }, `표시 판본: ${verText(v) || "시즌 확인 불가"}`,
      e.h !== d.h ? h("span", null, " · 이 페이지의 판본과 다릅니다(같은 이름의 판본 중 최근 시즌 기준)") : null,
      v.old ? h("span", null, ` · ${v.note || "위시리스트가 옛 판본에만 있어 그 판본 기준"}`) : null),
    e.frame ? h("div", { class: "wg-frame" }, h("small", null, "프레임"), perkBtn(e.frame, { sq: true })) : null,
    rollBlock({ roll: r }),
    does.length ? h("div", { class: "ix-does" },
      h("div", { class: "wg-k" }, "이 조합이 하는 일", h("span", null, "1순위 조합의 특성 · 게임 속 설명 그대로")),
      h("ul", { class: "ix-perks" }, does.map((p) => perkRow(p, p.col ? `${p.col}열` : "")))) : null];
}

function endBlock(d) {
  const end = (d.codex || {}).end;
  if (!end) return null;
  const modes = ["PvE", "PvP"].filter((m) => end[m]);
  if (!modes.length) return null;
  let m = endMode.get(d.h) || (d.mode && end[d.mode] ? d.mode : modes[0]);
  if (!end[m]) m = modes[0];
  const body = h("div", { class: "ix-end-body" }, endBody(d, end[m]));
  const tabs = modes.length > 1 ? h("div", { class: "chips ix-modes", role: "group", "aria-label": "용도" }, modes.map((k) =>
    h("button", { type: "button", class: "chip", "aria-pressed": String(k === m), onclick: (ev) => {
      endMode.set(d.h, k);
      for (const b of ev.currentTarget.parentNode.children) b.setAttribute("aria-pressed", String(b === ev.currentTarget));
      body.replaceChildren(...endBody(d, end[k]).flat(Infinity).filter(Boolean));
    } }, k))) : null;
  return h("section", { class: "item-sec ix-end", "aria-label": "종결 롤" },
    h("div", { class: "ix-end-h" }, h("h3", null, "종결 롤"), tabs,
      h("span", { class: "ins-sub" }, "목표 조합·총열·탄창 = 위시리스트 추천 메모 · 많이 쓰는 조합 = light.gg 실사용 · 기원 특성·개조 부품 = 앱 규칙 · 특성 설명 = 게임 속 설명")),
    body,
    h("p", { class: "note" }, "추천 메모는 위시리스트의 추천 롤 메모 수입니다(사람 수가 아닙니다). 같은 지지 수준의 조합은 같은 순위이고, 추천 메모가 1개 이하면 '근거 약함'입니다. 공략 제작자가 정한 순위가 아닙니다."));
}

// 판본별 위시리스트 추천 (판본이 여럿일 때만, 접어서)
function versionRolls(d) {
  const vs = (d.versions || []).filter((v) => v.rolls.length);
  if (d.it !== 3 || d.tt === 6 || vs.length < 2) return null;
  return fold("verrolls|" + d.h, false, { class: "item-sec ix-fold" }, h("summary", { class: "ins-h" }, "판본별 위시리스트 추천", h("span", { class: "ins-sub" }, `판본 ${vs.length}개 · 상위 4개 조합`)),
    vs.map((v, i) => h("div", { class: "item-ver" },
      h("div", { class: "item-ver-h" }, v.w ? icon(v.w, "wm") : null, [`판본 ${i + 1}`, v.season, v.srcs[0], v.owned ? `보유 ${v.owned}개` : null].filter(Boolean).join(" · ")),
      h("ol", { class: "item-rolls" }, v.rolls.map((r) => h("li", null,
        h("span", { class: "item-pair" }, perkEl(r.a), h("i", { "aria-hidden": "true" }, "+"), perkEl(r.b)),
        h("span", { class: "item-sup" }, supText(r.sup, r.of) + (r.god ? " · 갓롤 표기" : "") + (r.tags.length ? " · " + r.tags.join("·") : ""))))))));
}

// ---------- 전설 무기: 같이 쓰면 좋은 무기 ----------
function matesBlock(d) {
  const mt = (d.codex || {}).mates;
  if (!mt || !(mt.rows || []).length) return null;
  const typeBased = mt.by === "type";
  return sec("ix-mates", "같이 쓰면 좋은 무기", typeBased ? "앱이 고름(같은 종류 무기 빌드 기준)" : "빌드 카탈로그 기준",
    h("ul", { class: "ix-mate-list" }, mt.rows.map((x) => h("li", null, h("a", { class: "ix-mate", href: "/#item/" + x.h },
      h("span", { class: `gicon t${x.tt || 0}` }, x.i ? icon(x.i) : null),
      h("span", { class: "ix-mate-main" },
        h("b", null, x.n, x.tt === 6 ? h("small", null, " 경이") : null, x.same ? h("small", null, " · 같은 칸") : null),
        h("small", null, [(S.defs.buckets || {})[x.b], x.t, dmgName(x.dm)].filter(Boolean).join(" · ")),
        h("small", { class: "ix-mate-k" }, typeBased ? `${d.t}·${dmgName(d.dm)} 무기를 쓰는 빌드 ${mt.n}개 중 ${x.k}개에서 함께` : `이 무기를 쓰는 빌드 ${mt.n}개 중 ${x.k}개에서 함께`)))))),
    h("p", { class: "note" }, typeBased ? `카탈로그에 이 무기를 쓰는 빌드가 없어, 같은 종류·속성(${d.t}·${dmgName(d.dm)}) 전설 무기를 쓰는 빌드에 함께 들어간 무기를 셌습니다. 공략 제작자의 추천이 아닙니다.`
      : "빌드 카탈로그에서 이 무기와 한 빌드에 함께 들어간 무기를 셌습니다(다른 칸 무기 먼저)."));
}

// ---------- 이 장비를 쓰는 빌드 (직업·모드별 묶음) ----------
function useRow(mid, u) {
  return h("li", { class: "ix-build", dataset: { el: u.element } },
    h("a", { class: "ix-build-link", href: "/#build/" + encodeURIComponent(u.id), title: u.cid ? "이 빌드 열기 (가운데 클릭·Ctrl+클릭은 새 탭)" : "이 직업 캐릭터가 없습니다. 보유 분석 없이 빌드의 무기 파밍 가이드·사용법·출처를 엽니다",
      // 그냥 누르면 보던 수호자·캐릭터 기준으로 연다. 새 탭으로 여는 클릭은 브라우저에 맡긴다
      onclick: (e) => { if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return; e.preventDefault(); openBuild(mid, u.cid, u.id); } },
      h("span", { class: "bc-main" },
        h("span", { class: "bc-name" }, favs.has(u.id) ? h("span", { class: "ix-fav", "aria-label": "즐겨찾기" }, "★ ") : null, u.name),
        u.summary ? h("span", { class: "bc-sum" }, u.summary) : null,
        h("span", { class: "bc-meta" },
          h("span", { class: "bc-el" }, u.elementName),
          u.note ? h("span", { class: "bc-ex" }, u.note) : null,
          (u.good || []).slice(0, 3).map((t) => h("span", { class: "bc-tag" }, t)),
          u.moba != null ? mobaBadge(u.moba) : null)),
      h("span", { class: "bc-st" },
        u.warn ? h("span", { class: "warn-k", title: `출처와 어긋나 확인이 필요한 점 ${u.warn}건` }, "구성 확인 필요") : null,
        u.old ? h("span", { class: "past-mark", title: "3시즌 이상 지난 출처입니다 (가장 최근 갱신 기준). 출처 날짜를 확인하세요." }, "지난 시즌") : null,
        h("span", { class: "bstate", dataset: { s: u.locked ? "lock" : "ok" } }, !u.cid ? "캐릭터 없음" : u.locked ? "잠김" : ""))));
}

function usesBlock(mid, d) {
  if (d.it === 2 && d.tt !== 6) return null;           // 전설 방어구는 카탈로그가 이름으로 정하지 않는다
  const uses = d.uses || [];
  const exo = d.tt === 6;
  const title = exo ? "이 경이를 쓰는 빌드" : "이 무기를 쓰는 빌드";
  if (!uses.length) return sec("ix-uses", title, "빌드 카탈로그", h("p", { class: "b-text" }, exo ? "카탈로그에 이 경이를 쓰는 빌드가 아직 없습니다." : "카탈로그에 이 무기를 쓰는 빌드가 아직 없습니다."));
  // 직업·모드별 묶음. 보던 캐릭터의 직업을 먼저, 모드는 PvE → 시련의 장 → 강철 깃발 → 갬빗
  const p = S.players.get(mid);
  const myCls = p && p.snap.chars[selChar(mid)] ? p.snap.chars[selChar(mid)].cls : null;
  const modeRank = (m) => { const i = MODES.findIndex((x) => x[0] === m); return i < 0 ? 9 : i; };
  const groups = new Map();
  for (const u of uses) {
    const k = `${u.cls}|${u.mode || "pve"}`;
    if (!groups.has(k)) groups.set(k, { cls: u.cls, mode: u.mode || "pve", rows: [] });
    groups.get(k).rows.push(u);
  }
  const list = [...groups.values()].sort((a, b) => (a.cls !== myCls) - (b.cls !== myCls) || a.cls - b.cls || modeRank(a.mode) - modeRank(b.mode));
  const rank = (u) => [favs.has(u.id) ? 0 : 1, -(u.moba ?? -1)];
  return sec("ix-uses", title, `빌드 카탈로그 · ${uses.length}개 · 누르면 빌드 추천`,
    list.map((g) => {
      const rows = g.rows.slice().sort((x, y) => { const a = rank(x), b = rank(y); return a[0] - b[0] || a[1] - b[1]; });
      const rest = rows.slice(USE_SHOW);
      return h("div", { class: "ix-ugroup" },
        h("h4", { class: "ix-ugroup-h" }, `${S.defs.classes[g.cls] || ""} · ${MODE_NAME[g.mode] || g.mode}`, h("small", null, ` ${rows.length}개`)),
        h("ul", { class: "bc-list" }, rows.slice(0, USE_SHOW).map((u) => useRow(mid, u))),
        rest.length ? fold(`uses|${d.h}|${g.cls}|${g.mode}`, false, { class: "ix-more" }, h("summary", null, `더 보기 ${rest.length}개`),
          h("ul", { class: "bc-list" }, rest.map((u) => useRow(mid, u)))) : null);
    }),
    h("p", { class: "note" }, "★ 내 즐겨찾기 → mobalytics 즐겨찾기 많은 순. '지난 시즌'은 3시즌 이상 지난 출처, '구성 확인 필요'는 출처와 어긋난 점이 있는 빌드입니다."));
}

// ---------- 무기: 특성 풀·기본 능력치 ----------
function statsBlock(d) {
  if (d.it !== 3 || !(d.stats || []).length) return null;
  return sec("", "기본 능력치", "특성·개조 부품 적용 전",
    h("ul", { class: "item-stats" }, d.stats.map((s) => h("li", null, h("span", null, s.n),
      s.bar ? h("i", { class: "item-bar", "aria-hidden": "true" }, h("b", { style: { width: Math.max(0, Math.min(100, s.v)) + "%" } })) : h("i", null),
      h("em", null, s.v)))));
}

function poolBlock(d) {
  const pools = d.pools || [];
  if (d.it !== 3 || !pools.length) return null;
  const head = (p) => [p.season, p.src, p.flags.join(", "), p.owned ? `보유 ${p.owned}개` : null, p.random ? null : "특성 고정",
    p.of ? `위시리스트 추천 메모 ${p.of}개` : "위시리스트에 없음"].filter(Boolean).join(" · ");
  return h("section", { class: "item-sec item-pool" },
    h("div", { class: "ins-h" }, d.tt === 6 ? "특성" : "특성 풀", h("span", { class: "ins-sub" }, "이 무기에 붙을 수 있는 특성 전체 (번지 데이터)")),
    pools.map((p, i) => (i === 0
      ? h("div", { class: "pool" }, h("div", { class: "item-ver-h" }, p.w ? icon(p.w, "wm") : null, head(p)), poolEl(p))
      : h("details", { class: "pool" }, h("summary", { class: "item-ver-h" }, p.w ? icon(p.w, "wm") : null, `다른 판본 · ${head(p)}`), poolEl(p)))),
    d.morePools ? h("p", { class: "note" }, `오래된 판본 ${d.morePools}개는 생략했습니다.`) : null,
    h("p", { class: "note" }, POOL_NOTE + " 특성에 마우스를 올리거나 누르면 설명이 나옵니다."));
}

// 경이 무기에 light.gg 자료가 있을 때만 (전설 무기는 종결 롤 안에 있다)
function popSection(d) {
  if (d.tt !== 6) return null;
  const p = (d.pools || []).find((x) => x.pop);
  return p ? h("section", { class: "item-sec" }, popBlock(p.pop)) : null;
}

const adviceSec = (d) => (d.advice ? sec("", "개조 부품·기원 특성", "앱 규칙 (출처 아님)", adviceLines(d.advice)) : null);
const grid = (...kids) => { const k = kids.flat(Infinity).filter(Boolean); return k.length ? h("div", { class: "item-grid" }, k) : null; };

// 장비 종류마다 놓는 순서: 경이는 획득처를 맨 위에, 전설 무기는 종결 롤을 맨 위에
function layout(mid, d) {
  const exo = d.tt === 6, weapon = d.it === 3;
  if (exo) {
    return [acqBlock(d, true), grid(exoticEffect(d), ownedBlock(mid, d)), usesBlock(mid, d),
      weapon ? [grid(weaponUsage(d.usage), statsBlock(d), adviceSec(d), popSection(d)), poolBlock(d)] : grid(armorStats(d), setEffect(d))];
  }
  if (weapon) {
    return [endBlock(d), grid(acqBlock(d), ownedBlock(mid, d)), grid(matesBlock(d), usesBlock(mid, d)), versionRolls(d),
      grid(weaponUsage(d.usage), upgradeWant(d.upgrade), statsBlock(d), adviceSec(d)), poolBlock(d)];
  }
  return [grid(acqBlock(d), ownedBlock(mid, d)), grid(setEffect(d), armorStats(d))];
}

async function render() {
  if (!root || S.view !== "item") return;
  const hash = S.item.hash;
  if (!hash) { location.hash = "codex"; return; }
  const mid = S.item.mid && S.players.has(S.item.mid) ? S.item.mid : S.me.mid;
  const p = S.players.get(mid);
  if (!p) { painted = null; root.replaceChildren(msg("인벤토리 불러오는 중")); return; }
  if (p.snap.public) { painted = null; root.replaceChildren(msg("로그인한 계정의 장비만 볼 수 있습니다.")); return; }
  const token = ++seq;
  const enter = entering;
  entering = false;
  const fresh = painted !== hash || !root.querySelector(".itemview");
  if (fresh) { root.replaceChildren(h("div", { class: "itemview" }, backBar(), h("div", { class: "loading" }, msg("장비 정보 불러오는 중"), skeleton(3, "block")))); window.scrollTo(0, 0); }
  else if (enter) window.scrollTo(0, mem.hash === hash ? mem.y : 0);
  const d = await loadItem(mid, selChar(mid), hash);
  if (token !== seq || S.view !== "item") return;
  if (!d) { painted = null; root.replaceChildren(h("div", { class: "itemview" }, backBar(), msg("장비 정보를 불러오지 못했습니다. 주소의 장비 번호를 확인하거나 잠시 후 다시 시도하세요.", "err"))); return; }
  const y = fresh ? 0 : window.scrollY;
  root.replaceChildren(h("div", { class: "itemview", dataset: { tt: String(d.tt || 0), it: String(d.it) } },
    backBar(), head(d, d.owned.length > 0), layout(mid, d)));
  painted = hash;
  document.title = `${d.n} · 도감 · 분대 현황`;
  if (!fresh) window.scrollTo(0, y);
  else { headIn(root.querySelector(".ix-head")); reveal(root); }
}

export function initItem(container) {
  root = container;
  on("view", () => { entering = true; render(); });
  addEventListener("scroll", () => { if (S.view === "item" && painted && painted === S.item.hash) mem = { hash: painted, y: window.scrollY }; }, { passive: true });
  on("player", (e) => { if (S.view === "item" && (!e || !S.item.mid || e.mid === S.item.mid || e.mid === S.me.mid)) render(); });
}
