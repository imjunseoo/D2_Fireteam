// 장비검사의 "1위와 비교": 내 장비를 1위 롤(무기)·같은 부위 1위(방어구)와 나란히 놓는다. 계산은 서버(d2/best.py)가 한다.
import { h, icon } from "./util.js";
import { S, def, selChar, verdictOf, loadBest, weightsFor } from "./store.js";
import { makeTile } from "./tile.js";
import { adviceLines, qualityBlock } from "./advice.js";
import { upgradeBlock } from "./upgrade.js";

const last = new Map();          // 아이템 id -> 마지막으로 받은 결과 (다시 그릴 때 깜빡이지 않게)
const picked = new Map();        // 아이템 id -> 고른 용도 (전체 / PvE / PvP)
const ST = { match: "✓ 일치", avail: "선택 가능", diff: "✗ 다름", none: "지정 없음" };

const sum = (a) => a.reduce((x, y) => x + y, 0);
const signed = (n) => (n > 0 ? "+" + n : String(n));
const para = (text) => h("p", { class: "best-note" }, text);

function wrap(title, call, state, kids) {
  return h("section", { class: "best", dataset: { s: state }, "aria-label": title },
    h("div", { class: "cmp-head" }, h("span", { class: "ins-h" }, title), call ? h("strong", { class: "cmp-call" }, call) : null), kids);
}

// 특성 하나 (아이콘 + 이름). kind: on 끼운 것, want 1위 롤, pick 바꿔 끼우면 되는 선택지, opt 다른 선택지(아이콘만)
function perk(x, kind) {
  return h("span", { class: "bp " + kind, title: kind === "opt" ? x.n : x.d || x.n },
    h("span", { class: "perk" }, x.i ? icon(x.i, null, kind === "opt" ? x.n : "") : null), kind === "opt" ? null : x.n);
}

function weaponPanel(mid, item, data, repaint) {
  const title = "1위 롤과 비교";
  const v = verdictOf(mid, item);
  if (!data.tops.length) {
    if (data.why === "exotic") return wrap(title, "1위 롤 없음", "none", [para("경이 무기는 특성이 고정이라 따로 견줄 1위 롤이 없습니다.")]);
    if (data.why !== "est") return wrap(title, "1위 롤 자료 없음", "none", [para("위시리스트에 이 무기의 추천 롤이 없습니다.")]);
    const hit = ((v && v.hit) || []).map((x) => def(x)).filter(Boolean);
    return wrap(title, "1위 롤 자료 없음", "none", [
      para("위시리스트에 없는 무기라 견줄 1위 롤이 없습니다. 대신 이 판정의 추정 근거를 보여 줍니다."),
      h("div", { class: "best-basis" }, h("div", { class: "ins-h" }, "추정 근거"),
        h("ul", { class: "cmp-notes" }, ((v && v.r) || []).map((r) => h("li", null, r))),
        hit.length ? h("div", { class: "best-opts" }, h("span", { class: "best-optk" }, "근거가 된 특성"), hit.map((x) => perk(x, "pick"))) : null)]);
  }
  const t = data.tops.find((x) => x.label === picked.get(item.id)) || data.tops[0];
  const state = t.n && t.match === t.n ? "match" : t.match + t.avail === t.n ? "avail" : "diff";
  const meta = [`추천 메모 ${t.sup}/${t.of}개`, t.god ? "갓롤 표기" : null, t.tags.join("·") || null].filter(Boolean).join(" · ");
  const tabs = data.tops.length > 1 ? h("div", { class: "best-tabs", role: "group", "aria-label": "용도별 1위 롤" }, data.tops.map((x) =>
    h("button", { type: "button", class: "chip", "aria-pressed": String(x === t), onclick: () => { picked.set(item.id, x.label); repaint(); } }, `${x.label} 1위`))) : null;
  const same = t.mine && [...t.mine.pair].sort().join() === [...t.pair].sort().join();
  const notes = [];
  if (t.mine && !same) notes.push(`지금 끼운 특성 조합도 추천 조합입니다: ${t.mine.of}개 중 ${t.mine.rank}위, 추천 메모 ${t.mine.sup}/${t.of}개. 1위는 추천 메모가 가장 많은 조합입니다.`);
  else if (!t.mine && state !== "match") notes.push("지금 끼운 특성 조합은 추천 조합 목록에 없습니다.");
  if (t.avail) notes.push("선택 가능: 게임에서 그 칸을 바꿔 끼우면 1위 롤과 같아집니다.");
  notes.push(t.spec ? "총열·탄창은 이 조합의 추천 롤 가운데 내 장비와 가장 가까운 것을 기준으로 삼았습니다." : "이 조합의 추천 롤에는 총열·탄창 지정이 없습니다.");
  return wrap(title, t.text, state, [tabs,
    h("table", { class: "best-table" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "칸"), h("th", { scope: "col" }, "내 장비"), h("th", { scope: "col" }, "비교"),
        h("th", { scope: "col" }, "1위 롤", h("span", { class: "best-meta" }, meta)))),
      h("tbody", null, t.cols.map((c) => h("tr", { dataset: { st: c.st } },
        h("th", { scope: "row" }, c.k),
        h("td", null, c.mine ? perk(c.mine, "on") : null,
          c.opts.length ? h("div", { class: "best-opts" }, h("span", { class: "best-optk" }, "다른 선택지"),
            c.opts.map((o) => perk(o, c.st === "avail" && c.want && o.h === c.want.h ? "pick" : "opt"))) : null),
        h("td", { class: "best-st" }, h("b", null, ST[c.st]), c.st === "avail" ? h("small", null, "바꿔 끼우세요") : null),
        h("td", null, c.want ? perk(c.want, "want") : h("span", { class: "best-nil" }, "지정 없음")))))),
    h("ul", { class: "cmp-notes" }, notes.map((n) => h("li", null, n)))]);
}

function side(mid, it, label, line) {
  const d = def(it.h) || {};
  return h("div", { class: "cmp-side" }, makeTile(mid, it),
    h("div", null, h("div", { class: "cmp-k" }, label), h("div", { class: "nm" }, d.n || ""), h("div", { class: "ty" }, line)));
}

function armorPanel(mid, item, data, onOpen) {
  const title = "같은 부위 1위와 비교";
  const p = S.players.get(mid), top = p.snap.items[data.best.id];
  const slot = S.defs.buckets[data.b] || "부위";
  const basis = data.of > 1 ? `기준 ${data.of}개(내 설정 + 빌드 ${data.of - 1}개)` : "내 설정";
  const wins = (x) => (data.of > 1 ? `${basis} 중 ${x.wins}개에서 1위` : `내 설정 ${x.rank}위`);
  if (data.exo && data.n === 1) return wrap(title, "하나뿐인 경이", "none", [para("같은 경이의 다른 사본이 없어 견줄 대상이 없습니다. 경이는 같은 이름의 사본끼리만 비교합니다.")]);
  if (data.same) {
    return wrap(title, "이 장비가 1위", "match", [para(`${data.exo ? "같은 경이" : slot} ${data.n}개 가운데 가장 많은 기준에서 1위입니다. ${wins(data.me)}${data.me.names.length ? ` (${data.me.names.join(", ")}${data.me.wins > data.me.names.length ? " 외" : ""})` : ""}.`)]);
  }
  if (!top || !top.ab || !item.ab) return null;
  const w = data.weights, need = (ab) => sum(ab.filter((_, i) => w[i]));
  const max = Math.max(35, ...item.ab, ...top.ab);
  const dn = need(item.ab) - need(top.ab);
  const row = (label, a, b, cls, bars) => h("tr", { class: cls },
    h("td", { class: "bf-n" }, String(a)),
    h("td", { class: "bf-bar l" }, bars ? h("i", { style: { "--f": String(a / max) } }) : null),
    h("th", { scope: "row" }, label),
    h("td", { class: "bf-bar r" }, bars ? h("i", { style: { "--f": String(b / max) } }) : null),
    h("td", { class: "bf-n" }, String(b)),
    h("td", { class: "bf-d " + (a > b ? "up" : a < b ? "down" : "") }, a === b ? "=" : signed(a - b)));
  const where = top.loc === "vault" ? "보관함" : (S.defs.classes[(p.snap.chars[top.loc] || {}).cls] || "") + (top.eq ? " 장착 중" : " 소지품");
  return wrap(title, dn === 0 ? "필요 능력치 합 같음" : `필요 능력치 합 ${signed(dn)}`, dn > 0 ? "match" : dn < 0 ? "diff" : "none", [
    h("div", { class: "cmp-pair" },
      side(mid, item, "내 장비", `내 설정 ${data.me.rank}위 · ${wins(data.me)}`),
      side(mid, top, `1위 · ${where}`, `${wins(data.best)}${data.best.names.length ? ` (${data.best.names.slice(0, 2).join(", ")}${data.best.wins > 2 ? " 외" : ""})` : ""}`)),
    h("table", { class: "best-bf" },
      h("colgroup", null, ["c-n", "c-bar", "c-k", "c-bar", "c-n", "c-d"].map((c) => h("col", { class: c }))),
      h("thead", null, h("tr", null, h("th", { scope: "col", colspan: "2" }, "내 장비"), h("th"), h("th", { scope: "col", colspan: "2" }, "1위"), h("th", { scope: "col" }, "차이"))),
      h("tbody", null,
        S.defs.armorStats.map((sh, i) => row(S.defs.stats[sh].n, item.ab[i], top.ab[i], w[i] ? "need" : null, true)),
        row("필요 능력치 합", need(item.ab), need(top.ab), "need tot"), row("총합", sum(item.ab), sum(top.ab), "tot"))),
    h("ul", { class: "cmp-notes" },
      h("li", null, data.of > 1 ? `1위: ${data.exo ? "같은 경이" : slot} ${data.n}개를 ${basis}마다 줄 세워, 가장 많은 기준에서 1위인 장비 (동률이면 내 설정 점수).`
        : `1위: ${data.exo ? "같은 경이" : slot} ${data.n}개를 내 설정으로 줄 세웠을 때 1위인 장비.`),
      h("li", null, "차이는 내 장비에서 1위를 뺀 값. 노란 이름은 내 설정의 필요 능력치, 개조 부품 증감은 뺀 값입니다.")),
    onOpen ? h("div", { class: "acts" }, h("button", { type: "button", class: "btn", onclick: () => onOpen(top.id) }, "1위 장비 보기")) : null]);
}

// onOpen(id): 1위 방어구를 장비검사에서 열 때 부른다
export function bestPanel(mid, item, onOpen) {
  const p = S.players.get(mid), d = def(item.h) || {};
  if (!p || p.snap.public || !(d.it === 2 || d.it === 3)) return null;
  let cid = selChar(mid), w = "";
  if (d.it === 2) {                 // 방어구는 그 직업 캐릭터의 기준으로
    cid = p.snap.order.find((c) => p.snap.chars[c].cls === d.c);
    if (!cid || !item.ab) return null;
    w = weightsFor(mid, cid);
  }
  const box = h("div", { class: "best-box" });
  const paint = (data) => {
    const cur = S.players.get(mid), it = cur && cur.snap.items[item.id];
    const el = !it ? null : data.kind === "weapon" ? weaponPanel(mid, it, data, () => paint(data)) : armorPanel(mid, it, data, onOpen);
    const extra = it && data.kind === "weapon" ? [qualityBlock(data.quality),
      data.advice ? wrap("개조 부품·기원 특성", "앱 규칙", "none", [adviceLines(data.advice, { inline: true })]) : null] : [];
    box.replaceChildren(...[el, it ? upgradeBlock(data.upgrade) : null, ...extra].filter(Boolean));
  };
  if (last.has(item.id)) paint(last.get(item.id));
  else box.replaceChildren(wrap(d.it === 3 ? "1위 롤과 비교" : "같은 부위 1위와 비교", null, "none", [para("불러오는 중")]));
  loadBest(mid, cid, item.id, w).then((data) => {
    if (!data) { if (!last.has(item.id)) box.replaceChildren(); return; }
    last.set(item.id, data);
    paint(data);
  });
  return box;
}
