// 특성 풀·목표 조합 조각: 도감 상세(item.js)과 무기 파밍 가이드(farm.js)가 함께 쓴다. 자료는 /api/item 의 pools.
// "추천 메모 n/m개": 위시리스트의 추천 롤 메모 단위다(사람 수가 아니다).
import { h, icon, perkBtn, tipData } from "./util.js";

export const supText = (sup, of) => `추천 메모 ${sup}/${of}개`;

// 특성 풀의 특성 하나. 위시리스트 상위 조합에 든 특성은 금색, 추천 롤에 나온 특성은 청록
function poolPerk(x, of) {
  const cls = "pool-perk" + (x.top ? " top" : x.sup ? " rec" : "") + (x.gone ? " gone" : "");
  const sub = [x.top ? `위시리스트 ${x.top}위 조합의 특성` : null, x.sup ? `${supText(x.sup, of)}가 추천 롤에 넣음` : null, x.gone ? "지금은 나오지 않는 특성" : null].filter(Boolean).join(" · ");
  const data = tipData(x.n, x.d, sub);
  return h("li", { class: cls, tabindex: data ? "0" : null, dataset: data }, h("span", { class: "perk" }, x.i ? icon(x.i) : null), h("span", { class: "pool-n" }, x.n),
    x.top ? h("small", null, `${x.top}위`) : x.sup ? h("small", null, `${x.sup}/${of}`) : null);
}

// 판본 하나의 특성 풀 (열별)
export function poolEl(p) {
  return h("div", { class: "pool-cols" }, (p.cols || []).map((c) => h("div", { class: "pool-col", dataset: { k: c.k } },
    h("div", { class: "pool-col-h" }, c.label, h("span", null, c.random ? `무작위 ${c.perks.length}` : "고정")),
    h("ul", null, c.perks.map((x) => poolPerk(x, p.of))))));
}

export const POOL_NOTE = "금색 = 위시리스트 상위 4개 조합에 든 특성(순위), 청록 = 추천 롤에 나온 특성(추천 메모 수/전체). 강화 특성은 기본 특성과 같은 것으로 합쳤습니다. "
  + "총열·탄창 목록은 여러 무기 종류가 함께 쓰는 번지 데이터 그대로라, 이 무기 종류에는 실제로 나오지 않는 부품이 섞여 있을 수 있습니다.";

// 특성 하나 (아이콘 + 이름, 누르면 설명)
export const perkEl = (x) => perkBtn(x, { cls: "part" });
