// 무기 파밍 가이드: 무기 칸마다 "무엇을, 어떤 조합으로, 어디서, 못 얻으면 무엇을" 한 장. 계산은 서버(d2/farmcard.py)가 하고 여기서는 그리기만 한다.
// 출처 구분: 공략 지정(무기 자체) / 위시리스트 추천 메모(목표 조합·총열·탄창) / 앱 규칙(기원 특성·개조 부품·비슷한 무기) / 실사용 통계.
import { h, icon, vLabel, vKey, perkBtn, tipData, fold, flag } from "./util.js";
import { S, selChar, loadItem, openItem } from "./store.js";
import { makeTile } from "./tile.js";
import { poolEl, supText, POOL_NOTE } from "./pool.js";

const AMMO = { 1: "주 무기 탄약", 2: "특수 탄약", 3: "중화기 탄약" };
const ALT_SHOW = 3;          // 대체 무기는 그룹마다 이만큼 먼저 보여 주고 나머지는 "더 보기"
const dmgName = (hash) => ((S.defs.damage || {})[hash] || {}).n || "";
const kindLine = (w) => [w.exo ? "경이" : null, w.t, dmgName(w.dm), AMMO[w.a]].filter(Boolean).join(" · ");

function nameLink(w, mid, b) {
  if (!w.h) return w.n;
  return h("button", { type: "button", class: "ilink", title: "도감에서 보기 (획득처·종결 롤)", onclick: () => openItem(w.h, mid, { id: b.id, name: b.name }) }, w.n);
}

// 보유한 사본이 있으면 내 장비 타일, 없으면 회색 아이콘
function thumb(mid, w) {
  const p = S.players.get(mid);
  const it = p && w.own && (w.own.ids || []).map((id) => p.snap.items[id]).find(Boolean);
  return it ? makeTile(mid, it) : h("span", { class: "gicon" + (w.own && !w.own.n ? " off" : "") }, w.i ? icon(w.i) : null);
}

// "보유 3개 · 최고 준갓롤 · 목표 조합 있음". 캐릭터가 없는 응답에는 own 이 없다.
// 판정이 없는 무기(경이·위시리스트에 없는 무기, best "na")에는 '최고 정보 없음'을 붙이지 않는다: 롤이 고정이거나 견줄 근거가 없을 뿐이다
function ownLine(w) {
  const o = w.own;
  if (!o) return null;
  if (!o.n) return h("div", { class: "lack" }, "미보유");
  const best = o.best && o.best !== "na" ? vLabel({ g: o.best, est: o.est }) : "";
  return h("div", { class: "have" }, `보유 ${o.n}개`, best ? [" · 최고 ", h("span", { class: "vlabel", dataset: { v: vKey({ g: o.best }) } }, best)] : null,
    w.exo ? " · 고정 롤" : null,
    o.has_target === true ? (o.target === "tied" ? " · 목표 조합 있음 (아래에 실리지 않은 같은 순위 조합)" : " · 목표 조합 있음") : o.has_target === false ? " · 목표 조합 없음" : null);
}

const lockOf = (b, w) => { for (const s of b.slots || []) for (const t of s.top || []) if (t.n === w.n && t.lock) return t.lock; return null; };

// 사실 꼬리표 (레이드 전리품, 제작 가능 …). 누르면 근거
const tagEl = (t) => h("button", { type: "button", class: "wg-tag", dataset: { k: t.k || "", ...(tipData(t.t, t.why ? `근거: ${t.why}` : "") || {}) } }, t.t);
export const tagRow = (tags) => ((tags || []).length ? h("div", { class: "wg-tags" }, tags.map(tagEl)) : null);
const verText = (v) => (v && (v.season || v.snum) ? [v.season, v.snum ? `시즌 ${v.snum}` : null].filter(Boolean).join(" · ") : "");

// 목표 조합 한 줄. rank 0 = 출처가 이 무기에 적은 조합(위시리스트 순위 없음, 추천 메모 0개) — 순위를 붙이지 않는다.
// top: 위시리스트 최상위 순위와 같은 줄 전부(공동 1위는 함께 강조한다. 한 줄을 임의로 고르지 않는다)
function comboLine(c, i, tied, top) {
  const src = c.rank === 0;
  const rank = c.rank == null ? i + 1 : c.rank;
  const sup = c.sup ? supText(c.sup, c.of) : src ? "출처가 이 무기에 적은 조합 · 추천 메모 없음" : "추천 메모 없음";
  const guide = c.by !== "guide_trait" ? null
    : c.gsrc === "build" ? h("em", { class: "wg-flag", dataset: { k: "guide" }, title: "공략이 빌드 전체에 적은 무기 특성입니다. 어느 무기용인지는 출처에 기록이 없습니다." }, "공략의 빌드 특성 포함")
      : src ? null : h("em", { class: "wg-flag", dataset: { k: "guide" } }, "출처가 이 무기에 적은 특성 포함");
  return h("li", { class: "wg-combo" + (top ? " top" : "") + (src ? " src" : "") },
    h("span", { class: "wg-rank" }, src ? "출처 조합" : `${tied ? "공동 " : ""}${rank}순위`),
    h("span", { class: "wg-pair" }, (c.perks || []).map((p) => [h("small", { class: "wg-col" }, p.col ? `${p.col}열` : ""), perkBtn(p, { sub: p.col ? `${p.col}열 특성` : "" })])),
    h("span", { class: "wg-meta" }, [sup, c.god ? "갓롤 표기" : null, (c.tags || []).join("·") || null].filter(Boolean).join(" · "),
      guide, c.weak && !src ? h("em", { class: "wg-flag", dataset: { k: "weak" } }, "근거 약함") : null,
      c.pop != null ? h("em", { class: "wg-flag", dataset: { k: "pop" }, title: "light.gg 에서 이 무기 사본 중 이 조합을 낀 비율" }, `light.gg 사용 ${c.pop}%`) : null));
}

// light.gg 인기 조합: 실제 사본에서 많이 쓰인 3·4열 조합. 목표 조합 순위와는 별개의 참고 자료다
export function popBlock(p) {
  if (!p || !(p.combos || []).length) return null;
  const head = ["light.gg", p.copies ? `사본 ${p.copies} 기준` : null, p.date ? `${p.date} 수집` : null].filter(Boolean).join(" · ");
  return h("div", { class: "wg-pop" },
    h("div", { class: "wg-k" }, "많이 쓰는 조합", h("span", null, head)),
    h("ol", { class: "wg-poplist" }, p.combos.map((c) => h("li", { class: c.target ? "hit" : "" },
      h("span", { class: "wg-pct" }, `${c.pct}%`),
      h("span", { class: "wg-pair" }, (c.perks || []).map((x) => (x.en ? h("span", { class: "pk tag" }, x.n) : perkBtn(x, { sub: x.col ? `${x.col}열 특성` : "" })))),
      c.target ? h("em", { class: "wg-flag", dataset: { k: "guide" } }, "목표 조합과 같음") : null))),
    h("p", { class: "note" }, "많이 쓴다는 뜻이지 최고 롤이라는 뜻은 아닙니다. 목표 조합 순위에는 반영하지 않았습니다." +
      (p.other_ver ? " (표시 판본 자료가 없어 같은 무기의 다른 판본 기준)" : "") + " ",
      p.url ? h("a", { href: p.url, target: "_blank", rel: "noopener" }, "light.gg에서 보기") : null));
}

// 목표 조합·총열·탄창·걸작·기원 특성·개조 부품 (무기 파밍 카드와 도감의 종결 롤이 함께 쓴다). w.roll 만 본다
export function rollBlock(w) {
  const r = w.roll;
  if (!r) return null;
  const combos = r.combos || [];
  const gt = r.guide_traits || [];
  const row = (label, by, ...kids) => [h("dt", null, label, by ? h("small", null, by) : null), h("dd", null, kids)];
  const col = (list) => list.map((x) => perkBtn(x, { sq: true, small: x.sup && r.of ? `${x.sup}/${r.of}` : null }));
  const o = r.origin, m = r.mod, mw = r.mw;
  const ranks = combos.map((c) => c.rank).filter((x) => x > 0);
  const best = ranks.length ? Math.min(...ranks) : null;             // 위시리스트 최상위 순위 (출처 조합 rank 0 은 순위가 아니다)
  const hasSrc = combos.some((c) => c.rank === 0);
  // 공략이 적은 특성: 무기 전용(src weapon)이면 이 판본에 없는 것도 알린다. 빌드 전체 목록(src build)은 어느 무기용인지 기록이 없으므로
  // 이 무기에 나오는 것만 보여 준다 (다른 무기용 특성에 '이 판본에 없음'을 붙이지 않는다)
  const own = gt.some((x) => x.src === "weapon");
  const gtShown = own ? gt : gt.filter((x) => x.in_pool !== false);
  return [
    h("div", { class: "wg-k" }, "목표 조합", h("span", null, `${r.mode ? r.mode + " · " : ""}위시리스트 추천 메모 기준` +
      (hasSrc ? " · '출처 조합'은 출처(제작자 로드아웃)가 이 무기에 적은 것" : " (순위는 공략 제작자가 정한 것이 아님)"))),
    r.mode_note ? h("p", { class: "note" }, r.mode_note) : null,
    r.wl_none ? h("p", { class: "note" }, "위시리스트에는 이 무기의 추천 조합이 없습니다.") : null,
    combos.length ? h("ol", { class: "wg-combos" }, combos.map((c, i) => comboLine(c, i,
      c.rank > 0 && (combos.filter((x) => x.rank === c.rank).length > 1 || (r.tied_more > 0 && c.rank === combos[combos.length - 1].rank)),
      best != null && c.rank === best)))
      : h("p", { class: "note" }, r.none_why || "위시리스트에 이 무기의 추천 조합이 없습니다."),
    r.tied_more ? h("p", { class: "note" }, `같은 순위의 조합이 ${r.tied_more}개 더 있습니다. 아래 '특성 전체 보기'에서 금색 특성을 확인하세요.`) : null,
    popBlock(r.pop),
    gtShown.length ? h("div", { class: "wg-gt" }, h("b", null, own ? "출처가 이 무기에 적은 특성" : "공략의 빌드 특성 중 이 무기에 나오는 것"),
      gtShown.map((x) => perkBtn(x, { small: x.in_pool === false ? "이 판본에 없음" : null, cls: x.in_pool === false ? "gone" : "" })),
      own ? null : h("small", null, "어느 무기용인지는 출처에 기록이 없습니다")) : null,
    h("dl", { class: "wg-x" },
      (r.barrel || []).length ? row("총열", "추천 메모 상위", col(r.barrel)) : null,
      (r.magazine || []).length ? row("탄창", "추천 메모 상위", col(r.magazine)) : null,
      mw ? row("걸작", mw.src === "큐레이터 추천" ? (mw.c && mw.of ? supText(mw.c, mw.of) : "추천 메모") : "앱 규칙", h("span", { class: "wg-v" }, mw.n)) : null,
      o && o.best ? row("기원 특성", "앱 규칙", perkBtn(o.best, { small: o.only ? "후보가 하나뿐" : o.best.score != null ? `${o.best.score}점` : null }),
        o.why && !o.only ? h("small", { class: "wg-why" }, o.why) : null) : null,
      m ? row("개조 부품", "앱 규칙", m.none ? h("span", { class: "wg-v" }, m.none)
        : [perkBtn(m, { sq: true, small: m.enh ? "강화판 있음" : null }), h("small", { class: "wg-why" }, (m.why || "") + (m.alt ? ` · 다음 후보: ${m.alt.n}` : ""))]) : null)];
}

// 획득처: 판본별 줄 + 사실 꼬리표
function whereBlock(w) {
  const ws = w.where || [];
  return [h("div", { class: "wg-k" }, "획득처", h("span", null, "번지 데이터의 문구와 사실 꼬리표 (누르면 근거)")),
    ws.length ? h("ul", { class: "wg-where" }, ws.map((x) => h("li", null, x.text,
      h("small", null, x.cur === false ? ` 시즌 ${x.snum || "?"} 판본의 획득처 (표시 판본과 다름)` : verText(x) ? ` ${verText(x)} 판본` : ""))))
      : (w.tags || []).some((t) => t.k === "unknown") ? null : h("p", { class: "note" }, "획득처 문구 없음 — 아래 꼬리표와 도감 상세를 참고하세요."),
    tagRow(w.tags)];
}

// "특성 전체 보기": 누를 때 /api/item 으로 그 판본의 특성 풀을 받아 온다 (빌드 응답에는 싣지 않는다)
function poolToggle(mid, b, w) {
  const hash = (w.ver && w.ver.h) || w.h;
  if (!hash || (w.exo && !(w.choices || []).length)) return null;     // 경이는 고를 수 있는 특성 열이 있을 때만 (전부 고정이면 볼 것이 없다)
  const key = `pool|${b.id}|${hash}`;
  const box = h("div", { class: "wg-pool", hidden: !flag.has(key) });
  let filled = false;
  const fill = async () => {
    if (filled) return;
    filled = true;
    box.replaceChildren(h("p", { class: "note", role: "status" }, "특성 풀 불러오는 중"));
    const d = await loadItem(mid, b.cid || selChar(mid), hash, b.mode || "");
    const pools = (d && d.pools) || [];
    const pool = pools.find((x) => x.h === hash) || pools[0];
    if (!pool) { filled = false; box.replaceChildren(h("p", { class: "note err" }, "특성 풀을 불러오지 못했습니다. 무기 이름을 눌러 도감 상세에서 확인하세요.")); return; }
    box.replaceChildren(poolEl(pool), h("p", { class: "note" }, POOL_NOTE));
  };
  const btn = h("button", { type: "button", class: "linkbtn wg-more", "aria-expanded": String(flag.has(key)), onclick: () => {
    const open = !flag.has(key);
    flag.set(key, open);
    btn.setAttribute("aria-expanded", String(open));
    btn.textContent = open ? "특성 전체 접기" : "특성 전체 보기";
    box.hidden = !open;
    if (open) fill();
  } }, flag.has(key) ? "특성 전체 접기" : "특성 전체 보기");
  if (flag.has(key)) fill();
  return [btn, box];
}

// 공략 지정 무기 하나
function pickEl(mid, b, w, i, n) {
  const v = w.ver || {};
  const lock = lockOf(b, w);
  const oneOf = w.exo && (b.exoticOneOf || []).length > 1 && b.exoticOneOf.includes(w.n);
  return h("div", { class: "wg-pick" },
    h("div", { class: "wg-w" }, thumb(mid, w),
      h("div", null,
        h("div", { class: "wg-n" }, nameLink(w, mid, b),
          n > 1 ? h("em", { class: "wg-flag" }, i ? `대안 ${i}` : "1순위") : null,
          oneOf ? h("em", { class: "wg-flag", dataset: { k: "guide" }, title: "공략이 경이 무기를 여러 개 적었습니다. 경이 무기는 하나만 장착할 수 있습니다." }, "택1") : null),
        h("div", { class: "wg-t" }, kindLine(w)),
        ownLine(w),
        lock ? h("div", { class: "lack locked" }, `잠김 — ${lock}`) : null)),
    verText(v) ? h("p", { class: "wg-ver" }, `표시 판본: ${verText(v)}`,
      v.old ? h("span", null, ` · ${v.note || "위시리스트가 옛 판본에만 있어 그 판본 기준"}`) : null,
      v.newer ? [" · ", h("button", { type: "button", class: "linkbtn", onclick: () => openItem(v.newer.h, mid, { id: b.id, name: b.name }) }, `더 최근 판본(${verText(v.newer)}) 보기`)] : null) : null,
    w.frame ? h("div", { class: "wg-frame" }, h("small", null, "프레임"), perkBtn(w.frame, { sq: true })) : null,
    (w.fixed || []).length ? [h("div", { class: "wg-k" }, "고정 특성", h("span", null, "경이·고정 롤 · 게임 속 설명")),
      h("div", { class: "wg-fixed" }, w.fixed.map((x) => perkBtn(x)))] : null,
    // 선택지가 여럿인 열은 고정이 아니다: 둘이면 둘 다(택1), 그보다 많으면 수만 알리고 '특성 전체 보기'로
    (w.choices || []).length ? [h("div", { class: "wg-k" }, "고를 수 있는 특성", h("span", null, "고정이 아님 · 열마다 하나")),
      w.choices.map((c) => h("div", { class: "wg-fixed" }, h("small", { class: "wg-col" }, c.col ? `${c.col}열` : ""),
        (c.perks || []).length ? [c.perks.map((x) => perkBtn(x)), h("small", null, `${c.n}개 중 하나${c.random ? " (무작위 롤)" : " (골라 끼움)"}`)]
          : h("span", { class: "note" }, `특성 ${c.n}개 중 하나${c.random ? " (무작위 롤)" : " (골라 끼움)"} — 아래 '특성 전체 보기'에서 확인`)))] : null,
    rollBlock(w), whereBlock(w), poolToggle(mid, b, w));
}

// 대체 무기 한 줄
function altEl(mid, b, a, g) {
  const p = S.players.get(mid);
  const own = (a.own && a.own.n) || 0;
  const it = p && own ? (a.own.ids || []).map((id) => p.snap.items[id]).find(Boolean) : null;
  const wh = (a.where || [])[0];
  const v = a.ver || {};
  return h("li", { class: "wg-alt" + (own ? " own" : "") },
    it ? makeTile(mid, it) : h("span", { class: "gicon" }, a.i ? icon(a.i) : null),
    h("div", null,
      h("div", { class: "nm" }, nameLink(a, mid, b), own ? h("span", { class: "own-k" }, `보유 ${own}개`) : null),
      h("div", { class: "ty" }, [a.t, dmgName(a.dm), AMMO[a.a], a.slot === false ? `다른 칸(${(S.defs.buckets || {})[a.b] || "다른 무기 칸"})` : null].filter(Boolean).join(" · ")),
      g.by === "other_builds" && a.from ? h("div", { class: "ty" }, `쓰는 공략: ${a.from}` + (a.nb > 1 ? ` 외 ${a.nb - 1}개` : "")) : null,
      g.by === "usage" && a.share ? h("div", { class: "ty" }, `사용: ${a.share}` + ((a.used || []).length ? ` · 실사용 특성 ${a.used.map((u) => `${u.n} ${u.p}%`).join(", ")}` : "")) : null,
      a.match ? h("div", { class: "ty" }, a.match) : null,
      a.roll1 ? h("div", { class: "ty" }, `이 무기의 1위 조합: ${a.roll1.join(" + ")}`) : null,
      h("div", { class: "ty" }, wh ? `획득처: ${wh.text}` + (wh.cur === false ? ` (시즌 ${wh.snum || "?"} 판본의 획득처)` : "") : "획득처 문구 없음",
        verText(v) ? ` · ${verText(v)}` : "", v.old ? " (옛 판본 기준)" : ""),
      tagRow(a.tags)));
}

function altGroup(mid, b, card, g) {
  const items = g.items || [];
  const key = `more|${b.id}|${card.b}|${g.by}`;
  const rest = items.slice(ALT_SHOW);
  return h("div", { class: "wg-g", dataset: { by: g.by } },
    h("div", { class: "wg-gh" }, g.label, g.by === "similar" && g.for && (card.picks || []).length > 1 ? h("small", null, ` ${g.for} 기준`) : null, g.by === "similar" ? null : h("em", { class: "wg-flag", dataset: { k: g.by === "usage" ? "use" : "" } }, g.by === "usage" ? "실사용 통계" : "다른 공략")),
    g.note ? h("p", { class: "note" }, g.note) : null,
    items.length ? h("ul", { class: "wg-alts" }, items.slice(0, ALT_SHOW).map((a) => altEl(mid, b, a, g))) : h("p", { class: "note" }, "후보 없음"),
    rest.length ? fold(key, false, { class: "wg-rest" }, h("summary", null, `더 보기 ${rest.length}개`), h("ul", { class: "wg-alts" }, rest.map((a) => altEl(mid, b, a, g)))) : null,
    g.more ? h("p", { class: "note" }, `조건에 맞는 무기가 ${g.more}개 더 있습니다(생략).`) : null);
}

function altsBlock(mid, b, card) {
  const al = card.alts || {};
  const groups = al.groups || [];
  const title = card.src === "none" ? "이 칸에 쓸 만한 무기" : "못 얻을 때";
  return h("div", { class: "wg-alt-box" },
    h("div", { class: "wg-k" }, title, h("span", null, al.kind === "exotic" ? "경이 무기의 대체 후보" : al.kind === "legendary" ? "대체 무기" : "공략 지정 아님")),
    al.note && card.src !== "none" ? h("p", { class: "note" }, al.note) : null,
    groups.length ? groups.map((g) => altGroup(mid, b, card, g)) : h("p", { class: "note" }, "대체 후보 없음"));
}

function cardEl(mid, b, card) {
  const picks = card.picks || [];
  const none = card.src === "none" || !picks.length;
  const agg = byUsage(b);
  return h("article", { class: "wg-card", dataset: { src: none ? "none" : "guide" }, "aria-label": `${card.slot || ""} 무기` },
    h("header", { class: "wg-slot" }, h("b", null, (S.defs.buckets || {})[card.b] || card.slot || ""),
      h("span", { class: "art-badge", dataset: { k: none ? "unk" : agg ? "auto" : "src" } }, none ? "공략이 정하지 않은 칸" : agg ? "실사용 집계 · 앱이 고름" : "공략 지정")),
    none ? h("p", { class: "wg-none" }, (card.alts && card.alts.note) || "공략이 이 칸을 정하지 않았습니다", ". 아래는 공략 제작자가 고른 무기가 아닙니다.")
      : picks.map((w, i) => pickEl(mid, b, w, i, picks.length)),
    altsBlock(mid, b, card));
}

// 주 출처가 공략이 아니라 실사용 집계인 빌드(trust.prov.weapons === "app"): 무기는 앱이 집계에서 고른 것이라 '공략 지정'이라고 쓰지 않는다
const byUsage = (b) => !!(b.trust && (b.trust.prov || {}).weapons === "app");

// 빌드 응답의 cards 가 없으면(옛 응답) null: 부르는 쪽이 예전 파밍 목록을 그린다
export function farmGuide(mid, b) {
  const cards = b.cards;
  if (!Array.isArray(cards) || !cards.length) return null;
  return h("section", { class: "wguide", "aria-label": "무기 파밍 가이드" },
    h("div", { class: "wguide-h" }, h("h4", null, "무기 파밍 가이드"),
      h("span", { class: "ins-sub" }, "칸마다 무엇을, 어떤 조합으로, 어디서, 못 얻으면 무엇을. 무기 이름을 누르면 도감(획득처·종결 롤), 특성을 누르면 설명")),
    h("div", { class: "wg-grid" }, cards.map((c) => cardEl(mid, b, c))),
    h("p", { class: "note" }, (byUsage(b) ? "이 빌드의 무기는 공략이 아니라 실사용 집계에서 앱이 고른 것이고, " : "무기는 공략이 지정한 것이고, ") + "목표 조합·총열·탄창은 위시리스트의 추천 메모(추천 롤 메모 수, 사람 수 아님) 기준입니다. 기원 특성·개조 부품·비슷한 무기는 앱 규칙으로 고른 것이라 공략 제작자의 선택이 아닙니다. 꼬리표는 번지 데이터에 있는 사실만 적으며, 지금 얻을 수 있는지는 확인되지 않습니다."));
}
