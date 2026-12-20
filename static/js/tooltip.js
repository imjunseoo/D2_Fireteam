// 타일 위에 뜨는 아이템 카드. 위치는 transform 으로만 옮긴다.
// 특성·부품 설명 버튼([data-tipn], util.js 의 perkBtn)에는 이름·설명 글 카드를 띄운다: 마우스, 초점, 누르기 모두.
import { S } from "./store.js";
import { buildCard } from "./card.js";
import { h } from "./util.js";

const tip = document.getElementById("tip");
let current = null, timer = 0;

function place(el) {
  const r = el.getBoundingClientRect();
  const w = tip.offsetWidth, hh = tip.offsetHeight, pad = 10;
  let x = r.right + pad;
  if (x + w > innerWidth - 8) x = r.left - w - pad;
  if (x < 8) x = Math.max(8, Math.min(innerWidth - w - 8, r.left));
  let y = Math.min(r.top, innerHeight - hh - 8);
  if (y < 8) y = 8;
  tip.style.transform = `translate3d(${Math.round(x)}px, ${Math.round(y)}px, 0)`;
}

const SEL = ".it[data-id], [data-tipn]";
const isText = (el) => el.dataset.tipn != null;

function show(el) {
  if (!el.isConnected) return;
  if (current && current !== el) current.removeAttribute("aria-describedby");
  if (isText(el)) {
    current = el;
    tip.replaceChildren(h("div", { class: "tipx" }, h("b", null, el.dataset.tipn),
      el.dataset.tips ? h("small", null, el.dataset.tips) : null, el.dataset.tipd ? h("p", null, el.dataset.tipd) : null));
    el.setAttribute("aria-describedby", "tip");
  } else {
    const p = S.players.get(el.dataset.mid);
    const item = p && p.snap.items[el.dataset.id];
    if (!item) return;
    current = el;
    tip.replaceChildren(...buildCard(el.dataset.mid, item));
  }
  tip.hidden = false;
  tip.classList.remove("show");
  place(el);
  void tip.offsetWidth;        // 등장 애니메이션 다시 시작
  tip.classList.add("show");
}

export function hideTip() {
  clearTimeout(timer);
  if (current && isText(current)) current.removeAttribute("aria-describedby");
  current = null;
  tip.hidden = true;
}

export function initTooltip() {
  const over = (e, delay) => {
    if (current && !current.isConnected) hideTip();          // 화면을 다시 그려 사라진 요소의 카드
    const el = e.target.closest && e.target.closest(SEL);
    if (!el || el.closest("dialog, .lo-fly")) return;      // 장비 검사의 펼침 목록은 옆 칸에 카드를 따로 보여 준다
    if (el === current) return;
    clearTimeout(timer);
    timer = setTimeout(() => show(el), delay);
  };
  document.addEventListener("mouseover", (e) => over(e, 70));
  document.addEventListener("focusin", (e) => over(e, 0));
  document.addEventListener("mouseout", (e) => {
    const el = e.target.closest && e.target.closest(SEL);
    if (el && !el.contains(e.relatedTarget)) hideTip();
  });
  // 터치: 설명 버튼을 누르면 바로 띄우고, 다른 곳을 누르면 닫는다
  document.addEventListener("click", (e) => {
    const el = e.target.closest && e.target.closest("[data-tipn]");
    if (el && !el.closest("dialog, .lo-fly")) { clearTimeout(timer); if (el !== current) show(el); }
    else if (current && isText(current)) hideTip();
  });
  document.addEventListener("focusout", hideTip);
  document.addEventListener("scroll", hideTip, { passive: true, capture: true });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideTip(); });
}
