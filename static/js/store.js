// 상태 보관: 서버에서 받은 스냅샷 + SSE 변경분 적용
import { api } from "./util.js";

export const S = {
  me: null, local: null, defs: null, poll: 20,
  roster: [], players: new Map(), items: new Map(),   // items: 아이템/특성 정의 (hash -> def)
  sel: new Set(), view: "party", char: {},            // char: mid -> 선택한 캐릭터 id
  armor: new Map(),                                   // `${mid}|${cid}` -> /api/armor 응답
  filter: { q: "", v: null }, live: "connecting", lastTick: 0,
  item: { hash: null, mid: null, from: null, via: null },   // 도감 상세: 보고 있는 장비, 누구 기준인지, 돌아갈 빌드, openItem 으로 여는 중인 해시
  build: { id: null },                                // 빌드 상세 화면(#build/<id>): 보고 있는 빌드 id ("user" = 내 설정)
};

const subs = {};
export const on = (ev, fn) => ((subs[ev] ||= []).push(fn), fn);
export const emit = (ev, data) => (subs[ev] || []).forEach((fn) => { try { fn(data); } catch (e) { console.error(e); } });

export const def = (hash) => S.items.get(String(hash));
export const player = (mid) => S.players.get(mid);
export const selChar = (mid) => {
  const p = S.players.get(mid);
  if (!p) return null;
  const c = S.char[mid];
  return c && p.snap.chars[c] ? c : p.snap.order[0];
};

function mergeDefs(defs) { for (const [hsh, d] of Object.entries(defs || {})) S.items.set(hsh, d); }

const loading = new Set();
export async function loadPlayer(mid) {
  if (loading.has(mid)) return;
  loading.add(mid);
  try {
    const d = await api(`/api/player/${mid}`);
    mergeDefs(d.defs);
    S.players.set(mid, { version: d.version, snap: d.snap, isNew: d.new || {}, fetched: d.fetched });
    emit("player", { mid, full: true });
  } catch (e) {
    if (e.status !== 404) emit("player-error", { mid, error: e.message });
  } finally {
    loading.delete(mid);
  }
}

export function applyPatch(p) {
  const cur = S.players.get(p.mid);
  if (!cur || cur.version !== p.from) return loadPlayer(p.mid);
  mergeDefs(p.defs);
  const changed = new Set(), buckets = new Set(), arrived = [];
  for (const [id, row] of Object.entries(p.items || {})) {
    const old = cur.snap.items[id];
    if (old) buckets.add(`${old.loc}|${old.b}`);
    if (row) { cur.snap.items[id] = row; buckets.add(`${row.loc}|${row.b}`); }
    else { delete cur.snap.items[id]; delete cur.isNew[id]; S.sel.delete(id); }
    changed.add(id);
  }
  for (const [id, at] of Object.entries(p.new || {})) { cur.isNew[id] = at; arrived.push(id); }
  if (p.chars) { cur.snap.chars = p.chars; cur.snap.order = p.order; }
  if (p.meta) Object.assign(cur.snap, p.meta);
  cur.version = p.to;
  cur.fetched = Date.now() / 1000;
  emit("player", { mid: p.mid, changed, buckets, arrived, chars: !!p.chars, meta: !!p.meta });
}

export function setRoster(r) {
  S.roster = r;
  for (const mid of [...S.players.keys()]) if (!r.some((x) => x.mid === mid)) S.players.delete(mid);
  for (const x of r) {
    const cur = S.players.get(x.mid);
    if (x.loaded && (!cur || cur.version !== x.version)) loadPlayer(x.mid);
  }
  emit("roster");
}

// 방어구 판정·추천 (빌드 가중치는 직업별로 브라우저에 저장)
export function weightsFor(mid, cid) {
  try { return localStorage.getItem(`d2w:${mid}:${cid}`) || ""; } catch { return ""; }
}
export function setWeights(mid, cid, w) {
  try { w ? localStorage.setItem(`d2w:${mid}:${cid}`, w) : localStorage.removeItem(`d2w:${mid}:${cid}`); } catch { /* 저장 불가 */ }
  S.armor.delete(`${mid}|${cid}`);
}
const armorBusy = new Map();
export function loadArmor(mid, cid, force = false) {
  const key = `${mid}|${cid}`;
  const p = S.players.get(mid);
  if (!p || p.snap.public) return Promise.resolve(null);
  const have = S.armor.get(key);
  if (have && have.version === p.version && !force) return Promise.resolve(have);
  if (armorBusy.has(key)) return armorBusy.get(key);
  const w = weightsFor(mid, cid);
  const job = api(`/api/armor?mid=${mid}&cid=${cid}&w=${encodeURIComponent(w)}`)
    .then((d) => { S.armor.set(key, d); emit("armor", { mid, cid }); return d; })
    .catch(() => null)
    .finally(() => armorBusy.delete(key));
  armorBusy.set(key, job);
  return job;
}
export function armorVerdict(mid, item) {
  const p = S.players.get(mid);
  if (!p) return null;
  for (const [key, d] of S.armor) {
    if (key.startsWith(mid + "|") && d.verdicts[item.id]) return d.verdicts[item.id];
  }
  return null;
}
export const verdictOf = (mid, item) => item.v || armorVerdict(mid, item);
export const isMine = (mid) => !!S.me && mid === S.me.mid;

// 빌드 카탈로그·빌드 분석 (플레이어 스냅샷 버전이 바뀌면 다시 받는다)
const buildCache = new Map();
function cached(key, mid, url) {
  const p = S.players.get(mid);
  if (!p || p.snap.public) return Promise.resolve(null);
  const have = buildCache.get(key);
  if (have && have.version === p.version) return Promise.resolve(have.data);
  if (have && have.job) return have.job;
  const job = api(url).then((d) => { buildCache.set(key, { version: d.version, data: d }); return d; })
    .catch(() => { buildCache.delete(key); return null; });
  buildCache.set(key, { job });
  return job;
}
export const loadBuilds = (mid, cid) => cached(`list|${mid}|${cid}`, mid, `/api/builds?mid=${mid}&cid=${cid}`);
// guard: 게임 내 로드아웃에 저장된 방어구를 추천에서 뺀다
export const loadBuild = (mid, cid, id, guard = true) => cached(`one|${mid}|${cid}|${id}|${guard ? 1 : 0}`, mid, `/api/build?mid=${mid}&cid=${cid}&id=${encodeURIComponent(id)}&lo=${guard ? 1 : 0}`);
// mode: 빌드 화면에서 열 때 그 빌드의 모드(pve/crucible/ironbanner/gambit). 특성 풀의 추천 표시가 그 용도(PvE/PvP)를 앞에 둔다
export const loadItem = (mid, cid, hash, mode = "") => cached(`item|${mid}|${cid}|${hash}|${mode}`, mid, `/api/item?mid=${mid}&cid=${cid}&h=${encodeURIComponent(hash)}` + (mode ? `&mode=${encodeURIComponent(mode)}` : ""));
// 장비검사의 "1위와 비교": 보유한 장비 하나(인스턴스)를 1위 롤·같은 부위 1위 방어구와 견준 결과. w 는 방어구 기준(내 설정)
export const loadBest = (mid, cid, id, w = "") => cached(`best|${mid}|${cid}|${id}|${w}`, mid, `/api/item?mid=${mid}&cid=${cid}&id=${id}&w=${encodeURIComponent(w)}`);
// 도감 상세로 이동 (주소는 #item/<아이템 해시>). from: 돌아갈 빌드 { id, name }
// via: 주소 변화(hashchange)로 열리는 상세가 이 호출에서 온 것인지 main.js 의 setView 가 알아보게 한다 (도감 카드·주소창으로 열면 from 을 비운다)
export function openItem(hash, mid, from) {
  S.item.mid = mid || null;
  S.item.from = from || null;
  const want = "item/" + hash;
  if (location.hash.slice(1) === want) { emit("view"); return; }      // 이미 그 상세: 주소가 그대로라 hashchange 가 오지 않는다
  S.item.via = String(hash);
  location.hash = want;
}

export function connect() {
  const es = new EventSource("/api/events");
  es.addEventListener("open", () => { S.live = "live"; emit("live"); });
  let probing = false;
  es.addEventListener("error", () => {
    S.live = "error"; emit("live");
    if (probing) return;
    probing = true;                 // 세션이 끝났으면 로그인 화면으로
    setTimeout(() => api("/api/me").then((me) => { if (!me.user) location.reload(); }).catch(() => {}).finally(() => { probing = false; }), 4000);
  });
  es.addEventListener("roster", (e) => setRoster(JSON.parse(e.data)));
  es.addEventListener("patch", (e) => { S.lastTick = Date.now(); applyPatch(JSON.parse(e.data)); emit("live"); });
  es.addEventListener("tick", (e) => {
    const d = JSON.parse(e.data); const p = S.players.get(d.mid);
    if (p) p.fetched = d.at;
    S.lastTick = Date.now(); emit("live");
  });
  es.addEventListener("reload", () => location.reload());
  return es;
}
