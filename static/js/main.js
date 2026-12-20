// 시작점: 로그인 화면 또는 앱 껍데기(상단 바 + 화면 전환 + 단축키)
import { h, api, enterView, reveal, noteEnter, pop, unfold } from "./util.js";
import { S, on, emit, connect, setRoster } from "./store.js";
import { initSky } from "./bg.js";
import { initTooltip, hideTip } from "./tooltip.js";
import { initParty } from "./party.js";
import { initInspect, openInspect, inspectOpen } from "./inspect.js";
import { initLoadout } from "./loadout.js";
import { initRecommend, recommendKey, focusBuildSearch } from "./recommend.js";
import { initTidy } from "./tidy.js";
import { initItem } from "./item.js";
import { initCodex, focusCodexSearch } from "./codex.js";
import { initActions } from "./actions.js";
import { applyFilter } from "./tile.js";
import { initInventory, toggleInventory, inventoryOpen, pullNow } from "./inventory.js";

const app = document.getElementById("app");
const ERR = { state: "로그인 확인에 실패했습니다. 다시 시도해 주세요.", denied: "번지 로그인이 취소되었습니다.",
  bungie: "번지 서버 연결 실패, 다시 시도", nodestiny: "데스티니 가디언즈 계정을 찾지 못했습니다.",
  invite: "초대 링크가 올바르지 않습니다. 받은 링크를 다시 확인해 주세요." };
// build(빌드 상세)는 recommend(빌드 목록)와, item(도감 상세)은 codex(도감 목록)와 같은 칸을 쓴다
const VIEWS = { party: "v-party", inspect: "v-inspect", recommend: "v-rec", build: "v-rec", tidy: "v-tidy", codex: "v-item", item: "v-item" };

function gate(me) {
  const err = new URLSearchParams(location.search).get("err");
  if (err) history.replaceState(null, "", "/");
  const errBox = h("p", { class: "gate-err", role: "alert", hidden: !err }, err ? ERR[err] || ERR.bungie : "");
  const fail = (m) => { errBox.textContent = m; errBox.hidden = false; };
  const panel = (...kids) => app.replaceChildren(h("main", { class: "gate" }, h("div", { class: "gate-panel" }, h("h1", null, "분대 현황"), ...kids)));
  if (me.hosted && !me.invited) {
    // 초대받지 않은 방문자에게는 안내만 보인다 (로그인 버튼 없음)
    return panel(h("p", { class: "gate-lead" }, "초대 링크로만 들어올 수 있습니다. 받은 초대 링크를 다시 열어 주세요."), errBox);
  }
  const lead = h("p", { class: "gate-lead" }, "분대원 셋의 캐릭터와 장비를 나란히 보고, 방금 얻은 장비가 갓롤인지 바로 확인합니다.");
  const login = h("a", { class: "btn btn-primary", href: "/auth/login" }, "번지 계정으로 로그인");
  if (me.hosted) {
    return panel(lead, h("div", { class: "gate-actions" }, login), errBox,
      h("p", { class: "gate-note" }, "번지 토큰은 서버에만 두고 브라우저로 내보내지 않습니다. 로그아웃하면 서버에서 지웁니다. 인벤토리 전체는 같은 분대에 있는 로그인 사용자끼리만 보입니다."));
  }
  const cb = `${location.origin}/callback?code=...`;
  const pasteInput = h("input", { type: "text", "aria-label": "콜백 주소", placeholder: cb });
  panel(lead,
    h("div", { class: "gate-actions" }, login,
      me.local ? h("button", { type: "button", class: "btn btn-wide", onclick: async () => {
        try { await api("/auth/local", { body: {} }); location.reload(); } catch (e) { fail(e.message); }
      } }, `이 PC의 기존 로그인 사용 (${me.local.name})`) : null),
    errBox,
    h("details", { class: "paste" }, h("summary", null, "로그인 뒤 페이지가 열리지 않을 때"),
      h("p", { class: "gate-note" }, `번지 로그인 후 주소창에 남은 ${cb} 주소를 통째로 붙여 넣으세요. 로그인은 이 브라우저에서 시작한 것이어야 합니다.`),
      h("div", { class: "paste-row" }, pasteInput, h("button", { type: "button", class: "btn", onclick: async () => {
        try { await api("/auth/paste", { body: { url: pasteInput.value } }); location.reload(); } catch (e) { fail(ERR[e.message] || e.message); }
      } }, "확인"))),
    h("p", { class: "gate-note" }, "번지 토큰은 이 PC의 서버에만 저장되고 브라우저로 나가지 않습니다. 아이템 이미지는 bungie.net에서 불러옵니다."));
}

// 주소: #inspect (장비 검사), #recommend (빌드 목록), #build/<빌드 id> (빌드 상세, "내 설정"은 #build/user), #tidy,
// #codex (도감 목록), #item/<아이템 해시> (도감 상세. #codex/<해시> 도 같은 상세로 열고 주소는 #item/<해시> 로 맞춘다)
// 상단 탭 밑의 표시: 고른 탭 아래로 미끄러진다 (너비 100px 막대를 옮기고 늘린다 — transform 만)
const tabOf = (v) => (v === "build" ? "recommend" : v === "item" ? "codex" : v);
function moveInk() {
  const ink = document.querySelector(".tab-ink");
  const t = document.querySelector(`.tab[data-view="${tabOf(S.view)}"]`);
  if (!ink || !t) return;
  ink.style.setProperty("--x", t.offsetLeft + "px");
  ink.style.setProperty("--s", String(t.offsetWidth / 100));
}

function setView(v, arg) {
  const prev = S.view;
  const isHash = /^\d{1,12}$/.test(arg || "");
  if (v === "codex" && isHash) v = "item";
  if (v === "item") {
    if (isHash) {
      // 빌드 화면 등에서 openItem 으로 연 것이 아니면(도감 카드·주소창·새 탭) 돌아갈 빌드와 기준 수호자를 비운다
      if (S.item.via !== arg) { S.item.from = null; S.item.mid = null; }
      S.item.hash = arg;
    } else v = "codex";
    S.item.via = null;
  }
  if (v === "build") {
    if (/^[\w.-]{1,80}$/.test(arg || "")) S.build.id = arg;
    else v = "recommend";                 // 빌드 id 가 없거나 이상하면 목록으로
  }
  S.view = v;
  const tab = v === "build" ? "recommend" : v === "item" ? "codex" : v;
  document.querySelectorAll(".tab[data-view]").forEach((t) => (tab === t.dataset.view ? t.setAttribute("aria-current", "page") : t.removeAttribute("aria-current")));
  for (const id of new Set(Object.values(VIEWS))) document.getElementById(id).hidden = VIEWS[v] !== id;
  const want = v === "party" ? "" : v === "item" ? "item/" + S.item.hash : v === "build" ? "build/" + S.build.id : v;
  if (location.hash.slice(1) !== want) history.replaceState(null, "", want ? "/#" + want : "/");
  hideTip();
  // 화면 색과 탭 표시, 화면이 바뀌었으면 페이드 + 카드 떠오르기 (늦게 그려지는 화면은 각자 entering() 을 보고 건다)
  document.body.dataset.view = tab;
  moveInk();
  const box = prev !== v ? document.getElementById(VIEWS[v]) : null;
  if (box) { noteEnter(); enterView(box); }
  emit("view");
  if (box) requestAnimationFrame(() => reveal(box));
}

function shell() {
  const sync = h("span", { class: "sync", role: "status" }, "연결 중");
  const search = h("input", { class: "search", type: "search", placeholder: "이름, 특성 검색  /", "aria-label": "장비 검색",
    oninput: (e) => { S.filter.q = e.target.value.trim().toLowerCase(); applyFilter(); } });
  const vchips = [["god", "갓롤"], ["great", "준갓롤"], ["ok", "쓸만함"], ["meh", "애매"], ["trash", "분해"]].map(([k, label]) =>
    h("button", { type: "button", class: "chip", "aria-pressed": "false", dataset: { v: k }, onclick: (e) => {
      S.filter.v = S.filter.v === k ? null : k;
      vchips.forEach((c) => c.setAttribute("aria-pressed", String(c.dataset.v === S.filter.v)));
      applyFilter();
    } }, label));
  const party = h("div", { id: "v-party", class: "view" });
  const insp = h("div", { id: "v-inspect", class: "view", hidden: true });
  const rec = h("div", { id: "v-rec", class: "view", hidden: true });
  const tidy = h("div", { id: "v-tidy", class: "view", hidden: true });
  const item = h("div", { id: "v-item", class: "view", hidden: true });
  const inv = initInventory();
  app.replaceChildren(
    h("header", { class: "bar" },
      h("div", { class: "bar-title" }, "분대 현황"),
      h("nav", { class: "tabs", "aria-label": "화면" },
        h("button", { type: "button", class: "tab", dataset: { view: "party" }, onclick: () => setView("party") }, "분대 현황", h("kbd", null, "1")),
        h("button", { type: "button", class: "tab", dataset: { view: "inspect" }, onclick: () => setView("inspect") }, "장비검사", h("kbd", null, "G")),
        h("button", { type: "button", class: "tab", dataset: { view: "recommend" }, onclick: () => setView("recommend") }, "빌드", h("kbd", null, "R")),
        h("button", { type: "button", class: "tab", dataset: { view: "tidy" }, onclick: () => setView("tidy") }, "정리", h("kbd", null, "T")),
        h("button", { type: "button", class: "tab", dataset: { view: "codex" }, onclick: () => setView("codex") }, "도감", h("kbd", null, "F")),
        h("span", { class: "tab-ink", "aria-hidden": "true" })),
      h("div", { class: "bar-tools" },
        h("div", { class: "chips", role: "group", "aria-label": "판정 필터" }, vchips), search, sync,
        h("span", { class: "who" }, S.me.name),
        h("button", { type: "button", class: "btn", title: S.hosted ? "서버에 저장된 번지 토큰도 함께 지웁니다" : null,
          onclick: async () => { await api("/auth/logout", { body: {} }).catch(() => {}); location.reload(); } }, "로그아웃"), inv.quick, inv.btn)),
    party, insp, rec, tidy, item, inv.panel);

  const paintSync = () => {
    if (S.live === "error") { sync.dataset.state = "error"; sync.textContent = "연결 끊김, 다시 연결 중"; return; }
    const mine = S.players.get(S.me.mid);
    if (!mine) { sync.dataset.state = "wait"; sync.textContent = "인벤토리 불러오는 중"; return; }
    const s = Math.max(0, Math.round(Date.now() / 1000 - mine.fetched));
    sync.dataset.state = "live";
    sync.textContent = `실시간, ${s < 3 ? "방금" : s + "초 전"} 확인`;
  };
  on("live", paintSync); on("player", paintSync);
  setInterval(paintSync, 1000);

  // 탭 표시 자리 잡기: 처음에는 미끄러지지 않고 바로, 글꼴이 늦게 오거나 창 크기가 바뀌면 다시
  document.body.dataset.view = tabOf(S.view);
  moveInk();
  requestAnimationFrame(() => { const ink = document.querySelector(".tab-ink"); if (ink) ink.classList.add("ready"); });
  if (document.fonts) document.fonts.ready.then(moveInk);
  addEventListener("resize", moveInk);
  // 처음 불러온 분대 현황: 수호자 장비가 도착하는 대로 칸이 떠오른다 (처음 몇 초만, 칸마다 한 번)
  const bootAt = performance.now();
  on("player", () => { if (S.view === "party" && performance.now() - bootAt < 8000) requestAnimationFrame(() => reveal(party)); });
  // 칩·즐겨찾기를 누르면 작은 반응 (다시 그려졌으면 초점이 옮겨 간 새 버튼에), 사용자가 연 접기 칸은 내용이 살짝 내려오며 나타난다
  const PRESS = ".chip, .bc-fav, .favbtn, .fx";
  let userFold = null;
  document.addEventListener("click", (e) => {
    const t = e.target.closest && e.target.closest(PRESS + ", summary");
    if (!t) return;
    if (t.tagName === "SUMMARY") { userFold = t.parentElement; return; }
    requestAnimationFrame(() => { const a = document.activeElement; pop(a && a.matches && a.matches(PRESS) ? a : t.isConnected ? t : null); });
  });
  document.addEventListener("toggle", (e) => {
    const d = e.target;
    if (d !== userFold) return;
    userFold = null;
    if (d.open) for (const k of d.children) if (k.tagName !== "SUMMARY") unfold(k);
  }, true);

  initTooltip();
  initParty(party);
  initInspect();
  initLoadout(insp);
  initRecommend(rec);
  initTidy(tidy);
  initItem(item);
  initCodex(item);
  initActions();

  // 타일 클릭: 장비검사 열기, Shift/Ctrl+클릭: 선택
  document.addEventListener("click", (e) => {
    const el = e.target.closest(".it[data-id]");
    if (!el || el.closest("dialog")) return;
    const { id, mid } = el.dataset;
    if (e.shiftKey || e.ctrlKey || e.metaKey) {
      S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id);
      emit("selection");
      return;
    }
    const p = S.players.get(mid);
    const it = p && p.snap.items[id];
    if (!it) return;
    const box = el.closest(".vgrid, .gear, .recview, .itemview");
    const ids = box ? [...box.querySelectorAll(".it[data-id]")].map((x) => ({ mid: x.dataset.mid, id: x.dataset.id })) : [{ mid, id }];
    const seen = new Set();
    const queue = ids.filter((q) => !seen.has(q.id) && seen.add(q.id) && (S.players.get(q.mid).snap.items[q.id] || {}).b !== S.defs.subclassBucket);
    if (!queue.some((q) => q.id === id)) return;
    openInspect({ queue, focus: id, title: `${p.snap.name}, ${it.loc === "vault" ? "보관함" : "캐릭터 장비"}` });
  });

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const typing = /^(INPUT|TEXTAREA)$/.test(e.target.tagName);
    if (e.key === "Escape" && typing) { e.target.value = ""; e.target.dispatchEvent(new Event("input")); e.target.blur(); return; }
    if (typing || inspectOpen()) return;
    const k = e.key.toLowerCase();
    // 빌드 목록: ↑↓·J/K 로 행 이동, → ← 로 묶음 펼치기/접기 (Enter 는 초점이 있는 링크·버튼이 처리)
    if (S.view === "recommend" && !e.shiftKey && !inventoryOpen() && recommendKey(e.key)) { e.preventDefault(); return; }
    if (k === "g" || k === "ㅎ") {
      // 선택한 장비가 있으면 그 상세, 장비 검사 화면에서 한 번 더 누르면 최근 획득 목록
      e.preventDefault();
      if (S.sel.size) openInspect(); else if (S.view === "inspect") openInspect({ recent: true }); else setView("inspect");
    }
    else if (k === "r" || k === "ㄱ") { e.preventDefault(); setView("recommend"); }
    else if (k === "t" || k === "ㅅ") { e.preventDefault(); setView("tidy"); }
    else if (k === "f" || k === "ㄹ") { e.preventDefault(); setView("codex"); }
    else if (k === "i" || k === "ㅑ") { e.preventDefault(); toggleInventory(); }
    else if (k === "u" || k === "ㅕ") { e.preventDefault(); pullNow(); }
    else if (k === "1") setView("party");
    else if (k === "escape" && inventoryOpen()) toggleInventory(false);
    else if (k === "/") { e.preventDefault(); if (!(S.view === "recommend" && focusBuildSearch()) && !focusCodexSearch()) search.focus(); }
    else if (k === "escape" && S.sel.size) { S.sel.clear(); emit("selection"); }
    else if (k === "escape" && S.view === "build") location.hash = "recommend";      // 빌드 상세 → 목록
  });
  const fromHash = () => {
    const [v, arg] = location.hash.slice(1).split("/");
    let a = arg;
    try { a = arg && decodeURIComponent(arg); } catch { /* 잘못된 % 표기: 그대로 두면 검사에서 걸러진다 */ }
    return VIEWS[v] ? [v, a] : ["party"];
  };
  addEventListener("hashchange", () => setView(...fromHash()));
  if (fromHash()[0] !== "party") setView(...fromHash());
}

async function boot() {
  initSky();
  let me;
  try { me = await api("/api/me"); }
  catch { app.replaceChildren(h("p", { class: "state-msg err", role: "alert" }, "서버에 연결할 수 없습니다. server.py 가 실행 중인지 확인해 주세요.")); return; }
  S.local = me.local; S.poll = me.poll; S.hosted = !!me.hosted;
  if (!me.user) return gate(me);
  S.me = me.user;
  app.replaceChildren(h("p", { class: "state-msg", role: "status" }, me.bootError || "인벤토리 불러오는 중"));
  for (let i = 0; i < 90; i++) {
    try { S.defs = await api("/api/defs"); break; }
    catch (e) { if (e.status === 401) return location.reload(); await new Promise((r) => setTimeout(r, 2000)); }
  }
  if (!S.defs) { app.replaceChildren(h("p", { class: "state-msg err", role: "alert" }, "번지 서버 연결 실패, 다시 시도")); return; }
  shell();
  try { const r = await api("/api/roster"); setRoster(r.roster); } catch { /* SSE 가 곧 보내 준다 */ }
  connect();
}
boot();
