// 신뢰도 표시: 제목 아래 요약 줄과 맨 아래 상세. 점수 하나로 합치지 않고 "출처가 정한 것 / 앱이 고른 것 / 다른 자료"를 항목별로 보여 준다.
// 재료는 서버(d2/builds.py 의 trust). 없으면(옛 응답) 요약 줄을 그리지 않는다.
import { h } from "./util.js";

export const SOURCE_KIND = { mobalytics: "mobalytics", guide: "가이드", "builders.gg": "builders.gg", secondary: "보조 출처", official: "공식", video: "영상", usage: "사용 통계", DIM: "DIM 로드아웃" };
export const TRUST_ID = "b-trust-detail";

function jump() {
  const el = document.getElementById(TRUST_ID);
  if (!el) return;
  el.scrollIntoView({ block: "start" });
  if (el.focus) el.focus({ preventScroll: true });
}

const cell = (k, label, ...kids) => h("div", { class: "trust-c", dataset: { k } }, h("span", { class: "trust-k" }, label), h("span", { class: "trust-v" }, kids));

// 제목 아래 한 줄 요약. 누르면 맨 아래 출처 상세로
export function trustBar(b) {
  const t = b.trust;
  if (!t) return null;
  const srcs = t.sources || [];
  const kinds = [...new Set(srcs.map((s) => SOURCE_KIND[s.kind] || s.kind).filter(Boolean))];
  const authors = [...new Set(srcs.map((s) => s.author).filter(Boolean))];
  const latest = srcs.map((s) => s.date).filter(Boolean).sort().pop();
  const issues = t.issues || [];
  const dim = t.dim;
  return h("section", { class: "trust", "aria-label": "신뢰도 요약" },
    h("h4", { class: "vh" }, "신뢰도 요약"),
    issues.length ? h("button", { type: "button", class: "trust-warn", onclick: jump }, `구성 확인 필요 ${issues.length}건`, h("span", null, issues[0].msg), h("i", { "aria-hidden": "true" }, "↓")) : null,
    h("div", { class: "trust-row" },
      cell("src", "출처", srcs.length ? [kinds.join(" + ") || "출처", authors.length ? ` · ${authors.join(", ")}` : "", latest ? ` · ${latest}` : ""].join("") : "출처 기록 없음"),
      cell("ver", "카탈로그 확인", t.verified || "미기록",
        t.old ? h("span", { class: "past-mark", title: "3시즌 이상 지난 출처입니다 (가장 최근 갱신 기준). 지금 버전과 다를 수 있으니 출처 날짜를 확인하세요." }, "지난 시즌") : null, t.partial ? h("em", { class: "trust-f" }, "부분 검증") : null),
      (t.by_guide || []).length ? cell("guide", "공략 지정", t.by_guide.join(", ")) : null,
      (t.by_app || []).length ? cell("app", "앱이 고름", t.by_app.join(", ")) : null,
      (t.by_data || []).length ? cell("data", "다른 자료", t.by_data.join(", ")) : null,
      (t.by_unknown || []).length ? cell("unk", "출처 미상", t.by_unknown.join(", ")) : null,
      dim ? cell("dim", "DIM 대조", `일치 ${(dim.ok || []).length}항목`, (dim.diff || []).length ? h("em", { class: "trust-f" }, `차이 ${dim.diff.length}항목`) : " · 차이 없음",
        (dim.na || []).length ? ` · 견주지 못함 ${dim.na.length}항목` : "") : null),
    h("button", { type: "button", class: "linkbtn", onclick: jump }, "출처·검증 상세 보기 ↓"));
}

// 확인 필요 항목에 앱이 무엇을 했는지: 종류마다 다르다 (표시만 한 것 / 칸을 옮긴 것 / 바꾼 것). 한 문구로 뭉뚱그리지 않는다
const TOUCHED = { ability_kind: "moved", artifact_edited: "edited" };
function issueNotes(issues) {
  const kinds = new Set(issues.map((x) => TOUCHED[x.k] || "flagged"));
  return [
    kinds.has("flagged") ? h("p", { class: "note" }, "조각 수나 글의 언급처럼 출처와 어긋나 보이는 점은 앱이 고치지 않고 표시만 했습니다. 출처 링크에서 확인하세요.") : null,
    kinds.has("moved") ? h("p", { class: "note" }, "능력 칸에 다른 종류가 적혀 있던 것은 앱이 게임 데이터의 종류에 맞는 칸으로 옮겼습니다(출처 재확인 전). 옮긴 항목은 위 하위 직업 구성에 '앱이 칸을 옮김'으로 표시됩니다.") : null,
    kinds.has("edited") ? h("p", { class: "note" }, "유물 구성의 일부 칸은 출처 그대로가 아니라 앱이 바꾼 것입니다.") : null];
}

// 맨 아래 상세: 구성 확인 필요 목록, 항목별 구분, 카탈로그에 기록된 DIM 대조 결과
export function trustDetail(b) {
  const t = b.trust;
  if (!t) return null;
  const issues = t.issues || [];
  const dim = t.dim;
  const list = (label, k, arr) => ((arr || []).length ? h("li", { dataset: { k } }, h("b", null, label), arr.join(", ")) : null);
  return h("div", { class: "trust-d" },
    issues.length ? h("div", { class: "trust-issues", role: "note" }, h("div", { class: "ins-h" }, `구성 확인 필요 ${issues.length}건`),
      h("ul", null, issues.map((x) => h("li", null, x.msg))),
      issueNotes(issues)) : null,
    h("div", null, h("div", { class: "ins-h" }, "누가 정한 것인지"),
      h("ul", { class: "trust-by" },
        list("공략 지정", "guide", t.by_guide), list("앱이 고름", "app", t.by_app), list("다른 자료", "data", t.by_data), list("출처 미상", "unk", t.by_unknown)),
      h("p", { class: "note" }, "'앱이 고름'은 공략 제작자의 선택이 아니라 앱 규칙의 결과입니다. '출처 미상'은 출처가 적었는지 기록이 없는 항목입니다.")),
    dim ? h("div", { class: "trust-dim" }, h("div", { class: "ins-h" }, "DIM 로드아웃 대조 기록", h("span", { class: "ins-sub" }, `${dim.date || ""} 카탈로그와 출처 작성자의 DIM 로드아웃을 해시로 대조`)),
      (dim.ok || []).length ? h("p", { class: "trust-ok" }, h("b", null, `일치 ${dim.ok.length}항목`), ` ${dim.ok.join(", ")}`) : null,
      (dim.diff || []).length ? h("ul", { class: "trust-diff" }, dim.diff.map((x) => h("li", null, h("b", null, `차이: ${x.label || x.k}`),
        h("span", null, `카탈로그: ${(x.catalog || []).join(", ") || "없음"}`), h("span", null, `DIM 로드아웃: ${(x.dim || []).join(", ") || "없음"}`))))
        : h("p", { class: "note" }, "견준 항목에서 차이가 없습니다."),
      (dim.na || []).length ? h("p", { class: "note" }, `견주지 못한 항목: ${dim.na.join(", ")}`) : null,
      (dim.notes || []).map((n) => h("p", { class: "note" }, n)),
      (dim.more || []).map((m) => h("p", { class: "note" }, "다른 로드아웃 ", h("a", { href: m.url, target: "_blank", rel: "noopener noreferrer" }, m.url),
        `: 일치 ${m.ok}항목` + ((m.diff || []).length ? `, 차이 ${m.diff.join(", ")}` : ""))),
      h("p", { class: "note" }, "차이가 있어도 카탈로그 구성을 자동으로 바꾸지 않습니다.")) : null);
}
