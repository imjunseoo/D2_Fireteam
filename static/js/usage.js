// 무기 사용 기록 화면 조각: 번지 활동 결과 보고서(PGCR)와 공개 장착 상태를 표본으로 모은 집계. 계산은 서버(d2/usage.py).
import { h, icon } from "./util.js";
import { S } from "./store.js";
import { makeTile } from "./tile.js";

const num = (n) => Number(n || 0).toLocaleString("ko-KR");
const period = (m) => (m.from === m.to ? m.from : `${m.from} ~ ${m.to}`);
const sample = (m) => `표본: 경기 ${num(m.matches)}개 · 무기 처치가 기록된 참가 ${num(m.entries)}건 · ${period(m)} 경기`;
const low = () => h("span", { class: "bstate", dataset: { s: "part" } }, "표본 부족");
export const USAGE_NOTE = "활동 결과 보고서에 처치가 기록된 무기입니다. 장착률이 아니고(처치가 없으면 빠짐), 이 자료에는 특성(롤)이 없습니다. 재출시·숙련자 판본은 합쳤습니다.";

// 공략 추천 무기가 통계 목록에도 있을 때의 작은 표시
export const inUsageMark = (t) => (t.inUsage ? h("span", { class: "both", title: "아래 '실사용 통계 무기' 목록에도 있는 무기" }, "통계에도 있음") : null);

// 통계 무기 한 줄: 보유하면 강조하고 내 장비 타일을 보여 준다
function row(x, mid, open, sub) {
  const p = S.players.get(mid), own = (x.owned || []).map((id) => p.snap.items[id]).filter(Boolean);
  return h("li", { class: own.length ? "own" : null }, own.length ? makeTile(mid, own[0]) : h("span", { class: "gicon" }, x.i ? icon(x.i) : null),
    h("div", null, h("div", { class: "nm" }, h("button", { type: "button", class: "ilink", title: "무기 정보 보기", onclick: () => open(x.h) }, x.name),
      own.length ? h("span", { class: "own-k" }, `보유 ${own.length}개`) : null, x.guide ? h("span", { class: "both" }, "공략에도 있음") : null),
      h("div", { class: "ty" }, sub)));
}

function slots(data, mid, open, sub) {
  return h("div", { class: "wgrid" }, S.defs.weaponBuckets.map((b) => h("div", { class: "wcol" }, h("div", { class: "ins-h" }, S.defs.buckets[b]),
    (data[b] || []).length ? h("ol", { class: "use-top" }, data[b].map((x) => row(x, mid, open, sub(x)))) : h("p", { class: "note" }, "기록이 충분한 무기 없음"))));
}

// 95% 표본 오차(%p). 이 인원보다 적으면 비율은 보여 주되 "표본 적음"을 붙인다
const THIN = 200;
const margin = (p, n) => Math.max(1, Math.round(196 * Math.sqrt((p / 100) * (1 - p / 100) / n)));

// 빌드: 같은 조합(직업 x 하위 직업 x 경이 방어구) 사용자들이 장착한 무기
function comboBlock(c, title, u, mid, open) {
  if (!c) return null;
  return h("div", { class: "use-combo" },
    h("div", { class: "slot-k" }, title, h("span", null, `${c.low && !c.n ? `${u.few}명 미만` : `${num(c.n)}명`} · ${period(u)}`), c.low ? [" ", low()] : c.n < THIN ? [" ", h("span", { class: "bstate", dataset: { s: "part" } }, "표본 적음 · 참고만")] : null),
    c.low ? h("p", { class: "note" }, `${u.min}명이 안 되어 비율을 보여 주지 않습니다.`)
      : slots(c.slots, mid, open, (x) => `${x.p}% ±${margin(x.p, c.n)} (${num(x.n)}명)` + (x.perks.length ? ` · 특성: ${x.perks.map((p) => `${p.n} ${p.p}%`).join(", ")}` : "")));
}

export function buildUsage(b, mid, open) {
  const u = b.usage;
  const head = [h("div", { class: "wsrc-h" }, h("span", { class: "wsrc-badge" }, "실사용 통계"), h("h4", null, "실사용 통계 무기")),
    h("p", { class: "note" }, "번지 활동 결과 보고서와 공개 장착 상태를 표본으로 모은 집계입니다. 참고용이며 공략 추천 순위, 롤 판정, 장착 선택에는 쓰지 않습니다.")];
  if (!u || (!u.mode && !u.build)) return h("section", { class: "wsrc by-use" }, head, h("p", { class: "note" }, "표본 부족 — 아직 모은 자료가 없습니다."));
  const { mode: m, build: c } = u;
  return h("section", { class: "wsrc by-use" }, head,
    c ? [h("div", { class: "ins-h" }, "이 조합 사용자들이 많이 쓴 무기", h("span", { class: "ins-sub" }, `${c.name} · 최근 경기 참가자의 공개 장착 상태`)),
      comboBlock(c.combo, `${b.elementName} + ${c.exotics.join(" / ")}`, c, mid, open),
      comboBlock(c.subclass, `${S.defs.classes[b.cls]} ${b.elementName} 전체`, c, mid, open),
      h("p", { class: "note" }, "경기가 끝난 뒤 조회한 시점의 장착 상태라 그 경기에서 쓴 장비와 다를 수 있습니다. 장착 무기 중 하나라도 그 경기에 처치 기록이 있는 캐릭터만 셌습니다. 비공개·조회 실패는 뺐습니다.")] : null,
    m ? [h("div", { class: "ins-h b-gap" }, `${m.name} 전체에서 많이 쓰인 무기`, h("span", { class: "ins-sub" }, sample(m)), m.low ? low() : null),
      m.low ? h("p", { class: "note" }, "표본이 적어 순위와 비율을 보여 주지 않습니다.")
        : slots(m.top, mid, open, (x) => `참가의 ${x.p}% · 같은 칸 처치의 ${x.k}% (${num(x.n)}건)`),
      h("p", { class: "note" }, USAGE_NOTE)] : null);
}

// 무기 정보 화면: 모드별 표
export function weaponUsage(list) {
  if (!list) return null;
  return h("section", { class: "item-sec" }, h("div", { class: "ins-h" }, "사용 기록", h("span", { class: "ins-sub" }, "번지 활동 결과 보고서 표본")),
    h("ul", { class: "use-modes" }, list.map((m) => h("li", null, h("b", null, m.name), " ",
      m.use.low ? [low(), ` 이 무기 기록 ${num(m.use.n)}건`] : `참가의 ${m.use.p}%` + (m.use.k == null ? "" : ` · 같은 칸 처치의 ${m.use.k}%`) + ` (${num(m.use.n)}건)`,
      h("div", { class: "ty" }, sample(m))))),
    h("p", { class: "note" }, USAGE_NOTE));
}
