'use strict';
// BLOCKOUT 스튜디오 화면. 노드 그래프(g)를 고치면 저절로 저장되고, 뒤편(server.py)이 작품 폴더의 파일로 바꾼다.
const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), rad = d => d * Math.PI / 180, r2 = v => Math.round(v * 100) / 100;
const mins = t => { const s = Math.round(t), k = s % 60; return s < 60 ? `${s}초` : `${Math.floor(s / 60)}분${k ? ` ${k}초` : ''}`; };
const S = {me: {host: true, name: ''}, pid: null, g: null, st: null, results: [], jobs: [], srv: null, sel: [], wire: null, view: {x: 0, y: 0, k: 1}, undo: [], pick: null, asking: {}, drawn: {}, press: null, held: false, rev: 0, base: null, live: {on: false}, claude: false};

const KO = {motion: '동작', face: '표정', camera: '카메라 구도', place: '배경'};
const TYPES = {cut: ['화면 수와 초', 'shot'], scenario: ['시나리오', 'story'], people: ['인물', 'cast'], plan: ['연출 화면', 'shot'], look: ['기준 이미지', 'look'], block: ['BLOCKOUT', 'block'], real: ['실사', 'clip'], review: ['최종 검수', 'clip']};
const STEPS = ['시나리오', '연출 화면', '레퍼런스', '기준 이미지', 'BLOCKOUT', '실사', '최종 검수'];
const FIVE = [['direction', '연출', '이야기가 전해지나요? 화면의 차례와 카메라가 맞나요?'], ['motion', '동작', '움직임이 사람다운가요? 빠르기와 힘이 맞나요?'], ['detail', '디테일', '손, 얼굴, 옷, 소품에 이상한 곳이 있나요?'], ['place', '배경', '장소가 맞나요? 바뀌거나 흔들리는 곳이 있나요?'], ['mood', '분위기', '빛, 색, 소리가 이야기의 느낌과 맞나요?']];
const SIZE = {close: ['얼굴만', 2.0, 85], chest: ['가슴 위', 2.6, 65], medium: ['허리 위', 4.0, 50], full: ['온몸', 1.18, 35], wide: ['넓게', 2.2, 28]};
const DO = {auto: '레퍼런스 동작대로', stand: '서 있기', sit: '앉아 있기', talk: '말하기', walk: '걷기', turn: '고개 돌려 보기', hit: '맞고 밀려나기', keys: 'Claude 가 정한 동작'};
const ASKS = {motion: '예: 오른손을 크게 휘둘러 얼굴을 때린다', face: '예: 울음을 참으며 억지로 웃는 얼굴', camera: '예: 낮은 데서 올려다보며 천천히 다가간다', place: '예: 비 갠 새벽 골목, 네온이 젖은 바닥에 비친다'};
const THINGS = {box: ['상자', 1, 1, 1], wall: ['벽', 6, 0.2, 2.6], chair: ['의자', 0.5, 0.5, 0.9], table: ['탁자', 1.2, 0.8, 0.75], car: ['자동차', 1.8, 4.5, 1.5], tree: ['나무', 3, 3, 5], lamp: ['가로등', 0.6, 0.6, 5], cyl: ['기둥', 0.5, 0.5, 2.5], stairs: ['계단', 1.6, 2.4, 1.4], ball: ['공', 0.5, 0.5, 0.5]};
const nameOf = n => n.type === 'ref' ? KO[n.data.kind] : TYPES[n.type][0] + (n.data.sid ? ' ' + n.data.sid : '');
const colorOf = n => `var(--${n.type === 'ref' ? n.data.kind : TYPES[n.type][1]})`;

// ── 서버와 주고받기 ──
async function api(path, body, raw) {
  const o = body === undefined && !raw ? {} : {method: 'POST', headers: {'X-Blockout': '1', ...(raw ? {} : {'Content-Type': 'application/json'})}, body: raw || JSON.stringify(body)};
  let r;
  try { r = await fetch(path, o); } catch { throw Error(S.me.host ? '웹앱 프로그램이 꺼져 있습니다. 실행.cmd 를 다시 켜 주세요.' : '스튜디오를 켜 둔 컴퓨터에 닿지 않습니다. 네트워크와 Tailscale 을 봐 주세요.'); }
  if (r.status === 401) { location.reload(); throw null; }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.error || '알 수 없는 오류 (' + r.status + ')');
  return d;
}
const P = (what, body, raw) => api(`/api/p/${S.pid}/${what}`, body, raw);
const url = (f, more = '') => f ? `/f/${S.pid}/${f.split('/').map(encodeURIComponent).join('/')}?${more}v=${S.st?.v?.[f] || S.drawn[f] || 0}` : '';
function toast(text, kind = '') {
  const t = document.createElement('div');
  t.className = 'toast ' + kind; t.textContent = text;
  $('#toasts').append(t);
  setTimeout(() => t.remove(), kind === 'bad' ? 9000 : 4200);
}
const tell = fn => async (...a) => { try { return await fn(...a); } catch (e) { if (e) toast(clean(e.message), 'bad'); } };
const nap = ms => new Promise(f => setTimeout(f, ms));
// 도구가 멈춘 까닭은 AI 작업자에게 하는 말이라, 화면에는 사람이 할 일만 보인다
function clean(t) {
  const m = /\[(.+?)\] (.*)/.exec(t);
  if (/^멈춤/.test(t) && m) return `먼저 할 일이 있습니다: ${m[1]} (${m[2].split('\n')[0]})`;
  return t.replace(/python tools\/\S+[^\n]*/g, '').slice(0, 700);
}

// ── 그래프 ──
const node = id => S.g.nodes.find(n => n.id === id);
const ofType = t => S.g.nodes.filter(n => n.type === t);
const plan = () => (ofType('plan')[0] || {data: {shots: []}}).data;
const people = () => ofType('people').flatMap(n => n.data.list || []);
const shot = sid => plan().shots.find(s => s.id === sid);
const forShot = (t, sid) => S.g.nodes.find(n => n.type === t && n.data.sid === sid);
const refsOf = sid => { const l = forShot('look', sid), o = {motion: [], face: [], camera: [], place: []}; if (l) for (const k of S.g.links) if (k.to === l.id && o[k.in]) { const n = node(k.from); if (n) o[k.in].push(n); } return o; };
const shotsUsing = n => S.g.links.filter(l => l.from === n.id).map(l => node(l.to)).filter(x => x && x.type === 'look').map(x => x.data.sid);
const st = sid => (S.st && S.st.shots[sid]) || {};
const job = (kind, sid) => S.jobs.find(j => j.kind === kind && (j.sid === sid || kind === 'block' && !j.sid) && j.state === 'run');
const failed = (kind, sid) => { const j = S.jobs.filter(j => j.kind === kind && j.sid === sid).pop(); return j && j.state === 'error' ? j : null; };
const clips = sid => S.results.filter(r => r.kind === 'clip' && r.sid === sid);
const newId = () => 'n' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);      // 여럿이 함께 만들어도 겹치지 않게
const total = () => plan().shots.reduce((a, s) => a + (+s.sec || 0), 0);
// 총 재생 시간. 사용자가 정한 것이 있으면 그것(plan.total), 없으면 화면 길이의 합
const goal = () => +plan().total || total();
const split = (t, n) => Array.from({length: n}, (_, i) => Math.floor(t / n) + (i < t % n ? 1 : 0));      // 고르게 나누고, 남는 초는 앞 화면부터 하나씩
const evenOut = L => L.length > 8 ? L[0] === L.at(-1) ? `${L[0]}초씩` : `${L.at(-1)}~${L[0]}초씩` : L.every(v => v === L[0]) ? `${L[0]}초씩` : `${L.join(' · ')}초`;
const timeIn = (act, sec) => `<div class="time" data-time="${act}"><input type="number" min="0" max="24000" value="${Math.floor(sec / 60)}" aria-label="총 재생 시간의 분"><i>분</i><input type="number" min="0" max="3600" value="${sec % 60}" aria-label="총 재생 시간의 초"><i>초</i></div>`;
const timeOf = box => { const [m, s] = $$('input', box).map(i => Math.max(0, Math.round(+i.value) || 0)); return Math.min(1440000, m * 60 + s); };
function setTotal(v) {                                               // 총 재생 시간에 맞춰 화면 길이를 지금 비율대로 나눈다. 실제 Blender 파일을 이은 화면은 그 파일이 길이를 정하므로 그대로 둔다
  const d = plan(), F = d.shots.filter(s => !st(s.id).real), held = total() - F.reduce((a, s) => a + s.sec, 0), left = v - held;
  if (!F.length) return toast('이 작품의 화면은 모두 Blender 파일의 길이를 따릅니다. 길이는 Blender 에서 바꿔 주세요.');
  if (left < F.length) return toast(held ? `Blender 파일을 이은 화면이 ${mins(held)}라, 총 ${mins(held + F.length)}보다 짧게 할 수 없습니다.` : `화면이 ${F.length}개라 총 ${F.length}초보다 짧게 할 수 없습니다. 화면 수를 먼저 줄여 주세요.`, 'bad');
  if (left > F.length * 3600) return toast(`화면 하나는 1시간까지입니다. 화면 수를 먼저 늘려 주세요.`, 'bad');
  const sum = F.reduce((a, s) => a + s.sec, 0), want = F.map(s => left * s.sec / sum), got = want.map(x => clamp(Math.floor(x), 1, 3600));
  for (let k = left - got.reduce((a, b) => a + b, 0); k; k -= Math.sign(k)) { const up = k > 0, i = got.map((g, j) => [up ? want[j] - g : g - want[j], j]).filter(([, j]) => up ? got[j] < 3600 : got[j] > 1).sort((a, b) => b[0] - a[0] || a[1] - b[1])[0][1]; got[i] += Math.sign(k); }
  mark(); F.forEach((s, i) => { s.sec = got[i]; }); d.total = v;
  return true;
}
const offBy = () => { const g = +plan().total, k = total() - g; return !g || !k ? '' : `<div class="warn">정하신 ${mins(g)}보다 ${mins(Math.abs(k))} ${k > 0 ? '깁니다' : '짧습니다'}. <button class="say" data-act="fit-total">${mins(g)}에 맞추기</button> · <button class="say" data-act="keep-total">지금 길이로 두기</button></div>`; };
const ratio = () => ({'9:16': '9/16', '1:1': '1/1'}[plan().ratio] || '16/9');

function mark() { S.undo.push(JSON.stringify({nodes: S.g.nodes, links: S.g.links, skip: S.g.skip})); if (S.undo.length > 60) S.undo.shift(); }
let saver, checker;
function touch(draw = true) { clearTimeout(saver); saver = setTimeout(save, 500); S.dirty = true; if (draw) drawAll(); }
const TOP = ['title', 'engine', 'quality', 'skip', 'laid', 'hand', 'view'];
const shape = g => ({nodes: Object.fromEntries(g.nodes.map(n => [n.id, JSON.stringify(n)])), links: g.links.map(l => JSON.stringify(l)), top: Object.fromEntries(TOP.map(k => [k, JSON.stringify(g[k])]))});
function save() { clearTimeout(saver); return S.saving = (S.saving || Promise.resolve()).then(saveNow); }
async function saveNow() {
  if (!S.dirty || !S.pid) return;
  S.dirty = false;
  const id = S.pid, B = S.base, N = shape(S.g), p = {rev: S.rev, nodes: S.g.nodes.filter(n => B.nodes[n.id] !== N.nodes[n.id]), gone: Object.keys(B.nodes).filter(i => !N.nodes[i]), tie: N.links.filter(l => !B.links.includes(l)).map(JSON.parse), cut: B.links.filter(l => !N.links.includes(l)).map(JSON.parse), top: Object.fromEntries(TOP.filter(k => N.top[k] !== undefined && N.top[k] !== B.top[k]).map(k => [k, S.g[k]]))};
  if (!p.nodes.length && !p.gone.length && !p.tie.length && !p.cut.length && !Object.keys(p.top).length) return;
  try { const r = await P('patch', p); if (id !== S.pid) return; S.base = N; S.rev = r.rev; if (r.graph) { merge(r.graph); drawAll(); } if (r.changed) later(); } catch (e) { if (id === S.pid) S.dirty = true; if (e) toast('저장하지 못했습니다: ' + e.message, 'bad'); }
}
function merge(g) {                                                  // 다른 사람이나 Claude 가 고친 것을 받아 합친다. 내가 아직 저장하지 않은 것은 그대로 둔다
  const B = S.base, mine = Object.fromEntries(S.g.nodes.map(n => [n.id, n])), theirs = new Set(g.nodes.map(n => n.id)), L = S.g.links.map(l => JSON.stringify(l)), G = g.links.map(l => JSON.stringify(l));
  const nodes = g.nodes.filter(n => mine[n.id] || !(n.id in B.nodes)).map(n => { const m = mine[n.id]; return !m ? n : B.nodes[n.id] !== JSON.stringify(m) ? m : Object.assign(m, n); }).concat(S.g.nodes.filter(n => !theirs.has(n.id) && !(n.id in B.nodes)));
  const links = G.filter(l => L.includes(l) || !B.links.includes(l)).concat(L.filter(l => !G.includes(l) && !B.links.includes(l))).map(JSON.parse);
  Object.assign(S.g, {nodes, links}, Object.fromEntries(TOP.filter(k => k !== 'view' && JSON.stringify(S.g[k]) === B.top[k]).map(k => [k, g[k]])));
  S.base = shape(g); S.rev = g.rev || 0; S.sel = S.sel.filter(node); S.g.by = g.by;
}
async function pull() {
  const id = S.pid, was = S.g.by?.t, d = await P('graph'); if (id !== S.pid) return;
  merge(d.graph); drawAll(); if (!typing($('#panel'))) drawPanel(true);
  if (S.g.by && S.g.by.t !== was) { toast(`${S.g.by.who || 'AI'} 의 연출안이 노드에 들어왔습니다. 읽어 보고 고쳐 주세요.${(S.g.by.notes || []).map(x => '\n· ' + x).join('')}`, 'ok'); S.waiting = false; tidySoon(); }
  await refresh();
}
function later(ms = 700) { clearTimeout(checker); checker = setTimeout(refresh, ms); }
async function refresh() {
  const id = S.pid; if (!id) return;
  try { const d = await P('status'); if (id !== S.pid) return; Object.assign(S, {st: d.status, results: d.results, jobs: d.jobs}); drawAll(); } catch (e) { if (e) toast(clean(e.message), 'bad'); }
}
let beat = 0;
setInterval(async () => {                                            // 도는 일이 있으면 자주, 없으면 3.6초마다 남이 고친 것이 있는지만 본다
  if (!S.pid || document.hidden || beat < 0 || !S.jobs.some(j => j.state === 'run') && ++beat % 3) return;
  const id = S.pid; beat = -1;
  try {
    const d = await P('live'), was = S.jobs; if (id !== S.pid) return;
    S.jobs = d.jobs; const on = S.live.on, heard = S.claude; S.live = d.blender; S.claude = d.claude; if (S.live.on && !on) watchLive();
    const over = d.jobs.filter(j => j.state !== 'run' && was.some(w => w.id === j.id && w.state === 'run')), fresh = d.jobs.some(j => !was.some(w => w.id === j.id));
    for (const j of over) { toast(j.state === 'done' ? `${j.title} 끝났습니다 (${mins(j.sec)})` : `${j.title}: ${clean(j.error)}`, j.state === 'done' ? 'ok' : 'bad'); if (j.kind === 'block' && j.state === 'done') tell(showLive)(j.sid || S.live.sid || plan().shots[0]?.id, true); }
    if (d.rev > S.rev && !S.dirty) await pull(); else if (over.length) await refresh(); else if (fresh || d.jobs.some(j => j.state === 'run') || on !== S.live.on || heard !== S.claude) drawAll();
  } catch { /* 다음에 다시 */ } finally { beat = 0; }
}, 1200);
async function server() { loadDesk(); try { S.srv = await api('/api/server'); drawTop(); if (!typing($('#panel'))) drawPanel(); drawAll(); } catch { S.srv = null; drawTop(); } }
setInterval(() => document.hidden || !S.pid || server(), 9000);

// ── 화면 수가 바뀌면 노드를 맞춘다 ──
function setShots(n) {                                               // 화면을 더하거나 뺀다. 더한 화면은 마지막 화면과 같은 초
  const p = ofType('plan')[0]; if (!p) return;
  const d = p.data, was = d.shots.length; n = clamp(Math.round(n) || 1, 1, 400);
  d.shots = Array.from({length: n}, (_, i) => ({...(d.shots[i] || {see: '', know: '', feel: '', why: '', act: '', sound: '', place: '', light: '', who: [], pose: '', camera: {}, sec: d.shots[was - 1]?.sec || 4}), id: 's' + String(i + 1).padStart(2, '0')}));
  const keep = new Set(d.shots.map(s => s.id)), gone = new Set(S.g.nodes.filter(x => ['look', 'block', 'real'].includes(x.type) && !keep.has(x.data.sid)).map(x => x.id));
  for (const l of S.g.links) if (gone.has(l.to) && node(l.from)?.type === 'ref' && !S.g.links.some(k => k.from === l.from && !gone.has(k.to))) gone.add(l.from);
  S.g.nodes = S.g.nodes.filter(x => !gone.has(x.id));
  S.g.links = S.g.links.filter(l => !gone.has(l.from) && !gone.has(l.to) && !(l.from === p.id && !keep.has(l.out)));
  d.shots.forEach((s, i) => fillRow(s.id, i));
  if (was !== n) { drawNodes(); tidy(); }
}
function add(type, x, y, data) { const n = {id: newId(), type, x, y, data}; S.g.nodes.push(n); return n; }
function link(a, out, b, inn) { if (!S.g.links.some(l => l.from === a.id && l.out === out && l.to === b.id && l.in === inn)) S.g.links.push({from: a.id, out, to: b.id, in: inn}); }
function fillRow(sid, i) {
  const p = ofType('plan')[0], y = 60 + i * 560, fresh = !forShot('look', sid);
  const look = forShot('look', sid) || add('look', 1240, y, {sid}), block = forShot('block', sid) || add('block', 1620, y, {sid}), real = forShot('real', sid) || add('real', 2040, y, {sid});
  const rev = ofType('review')[0] || add('review', 2480, 60, {});
  link(p, sid, look, 'shot'); link(look, 'look', block, 'look'); link(block, 'block', real, 'block'); link(real, 'clip', rev, 'clips');
  if (!fresh) return;
  ['motion', 'face', 'camera'].forEach((k, j) => link(add('ref', 880, y + j * 130, {kind: k, items: [], text: ''}), 'ref', look, k));
  const place = S.g.nodes.find(n => n.type === 'ref' && n.data.kind === 'place') || add('ref', 880, y + 390, {kind: 'place', items: [], text: ''});
  link(place, 'ref', look, 'place');
}
function tidy() {
  const h = id => { const e = $(`.node[data-id="${id}"]`); return e ? e.offsetHeight : 200; }, put = (n, x, y) => { n.x = x; n.y = y; };
  let y = 60, left = 60;
  for (const t of ['cut', 'scenario', 'people']) for (const n of ofType(t)) { put(n, 40, left); left += h(n.id) + 26; }
  const p = ofType('plan')[0]; if (p) put(p, 440, 60);
  const placed = new Set();
  for (const s of plan().shots) {
    let ry = y; const R = refsOf(s.id);
    for (const k of ['place', 'motion', 'face', 'camera']) for (const n of R[k]) if (!placed.has(n.id)) { placed.add(n.id); put(n, 880, ry); ry += h(n.id) + 16; }
    let x = 1230, low = ry;
    for (const t of ['look', 'block', 'real']) { const n = forShot(t, s.id); if (n) { put(n, x, y); low = Math.max(low, y + h(n.id)); } x += {look: 380, block: 430, real: 430}[t]; }
    y = low + 44;
  }
  for (const n of ofType('ref')) if (!placed.has(n.id)) { put(n, 880, y); y += h(n.id) + 16; }
  const r = ofType('review')[0]; if (r) put(r, 2480, 60);
}
function tidySoon() { if (!S.g.hand) requestAnimationFrame(() => { if (S.g) { drawNodes(); tidy(); drawAll(); touch(false); } }); }

// ── 노드 그리기 ──
const port = (io, name, color, more = '') => `<i class="port ${io}" data-port="${io}:${name}" style="--c:var(--${color});${more}"></i>`;
const pill = (t, k) => `<span class="pill ${k}">${t}</span>`;
const jobBox = j => `<div class="job"><div class="line"><b>${esc((j.steps.find(s => s.state === 'run') || {name: '준비'}).name)}${j.now ? ` <span class="hint">${esc(j.now)}</span>` : ''}</b><span>${mins(j.sec)}${j.wait ? ' · ' + esc(j.wait) : ''}</span></div><div class="bar"><i></i></div><div class="line"><span>${esc((j.steps.find(s => s.state === 'run') || {}).about || '')}</span><button data-act="cancel" data-job="${j.id}">멈추기</button></div></div>`;
const btn = (act, label, kind = '', data = {}, off = false) => `<button class="btn ${kind}" data-act="${act}" ${Object.entries(data).map(([k, v]) => `data-${k}="${esc(v)}"`).join(' ')} ${off ? 'disabled' : ''}>${label}</button>`;
const thumbOf = i => i.kind === 'pic' ? url(i.file) : i.kind === 'clip' ? url(i.file, 'thumb=1&') : i.pic ? url(i.pic) : '';
const file = (label, attrs, kind = 'sm', accept = 'image/*') => `<label class="btn ${kind}" tabindex="0">${label}<input type="file" hidden ${attrs} accept="${accept}"></label>`;
const step = (label, act, v, unit = '', data = {}) => `<div class="stepper"><button data-act="${act}" data-d="-1" ${Object.entries(data).map(([k, x]) => `data-${k}="${x}"`).join(' ')} aria-label="${label} 줄이기">−</button><input type="number" min="1" max="${act === 'shots-n' ? 400 : 3600}" value="${v}" data-${act} ${Object.entries(data).map(([k, x]) => `data-${k}="${x}"`).join(' ')} aria-label="${label}"><i>${unit}</i><button data-act="${act}" data-d="1" ${Object.entries(data).map(([k, x]) => `data-${k}="${x}"`).join(' ')} aria-label="${label} 늘리기">+</button></div>`;
// 모델: ComfyUI(BLOCKOUT 을 정확히 따라가는 기본 길)와, 서버에 받아 둔 로컬 모델들
const MODELS = () => S.srv?.models || [], modelOf = id => MODELS().find(m => m.id === (id === 'comfy' ? 'vace' : id));
const engName = id => id === 'comfy' || id === 'vace' ? 'ComfyUI' : modelOf(id)?.name || (id === 'h3' ? 'MiniMax H3' : id);
const isLocal = id => id !== 'comfy' && id !== 'vace';
const travels = sid => { const b = forShot('block', sid)?.data || {}; return !!b.camera?.follow && Math.max(0, ...(b.stage?.people || []).filter(p => p.do === 'walk').map(p => +p.go || 2)) > 1.5; };      // 걷는 사람을 따라 카메라가 함께 이동하는가(engine.py 의 travels 와 같다)
const tooLong = (m, sid) => !!(m?.most && (shot(sid)?.sec || 0) > m.most) || !!(m && !m.follow && travels(sid));      // 이 화면에 쓸 수 없는 모델
const whyNot = (m, sid) => m?.most && (shot(sid)?.sec || 0) > m.most ? `${m.most}초까지` : '따라가는 카메라에는 안 맞음';
const firstLocal = () => S.g.local && modelOf(S.g.local) ? S.g.local : (MODELS().find(m => m.ok && isLocal(m.id) && !m.permit) || {id: 'ltx25'}).id;
const engineOf = n => n?.data.engine || S.g.engine || 'comfy';
const qualityOf = n => n?.data.quality || S.g.quality || 'final';
const ways = (e, id) => `<div class="seg small full"><button class="${isLocal(e) ? '' : 'on'}" data-act="engine" data-id="${id}" data-e="comfy">ComfyUI</button><button class="${isLocal(e) ? 'on' : ''}" data-act="engine" data-id="${id}" data-e="local">로컬 모델</button></div>`;
const picker = (e, n) => `<select data-model="${n.id}" aria-label="로컬 모델 고르기">${MODELS().filter(m => isLocal(m.id)).map(m => `<option value="${m.id}" ${m.id === e ? 'selected' : ''} ${m.ok && !tooLong(m, n.data.sid) ? '' : 'disabled'}>${esc(m.name)}${!m.ok ? ' (서버에 파일 없음)' : tooLong(m, n.data.sid) ? ` (${whyNot(m, n.data.sid)})` : `${m.follow ? ' · BLOCKOUT 따라감' : ''}${m.sound ? ' · 소리' : ''}`}</option>`).join('')}</select>`;
const portraitOf = p => p.front ? esc(`/f/${S.pid}/${p.front}?v=${p.at || 0}`) : p.pic ? url(p.pic) : '';
const from = u => { const m = /[?&](?:t|start)=(\d+)/.exec(u || ''); return m && +m[1] ? `?start=${m[1]}` : ''; };      // 주소에 적힌 시각부터
const tube = u => /(?:youtu\.be\/|[?&]v=|\/shorts\/|\/embed\/)([\w-]{11})/.exec(u || '')?.[1];

function pillOf(n) {
  const d = n.data, s = st(d.sid);
  if (n.type === 'scenario') return (d.text || '').trim() ? pill('받음', 'ok') : pill('써 주세요', 'ask');
  if (n.type === 'cut') return pill(`${plan().shots.length}개 · ${mins(total())}`, '');
  if (n.type === 'people') return !(d.list || []).length ? '' : d.list.some(p => job('face', p.id)) ? pill('그리는 중', 'run') : d.list.every(p => p.front) ? pill('얼굴 정함', 'ok') : pill(d.list.length + '명', '');
  if (n.type === 'plan') { const A = plan().shots.map(x => st(x.id).shots); return !S.st ? '' : A.every(x => x === '') ? pill('승인됨', 'ok') : A.some(x => x === '바뀜') ? pill('바뀜', 'ask') : pill('승인 전', 'ask'); }
  if (n.type === 'ref') return d.items.length ? pill(d.items.length + '개', 'ok') : (d.say || d.text || '').trim() ? pill('글로', 'ok') : d.ai ? pill('AI 에게 맡김', 'ok') : '';
  if (n.type === 'look') return job('look', d.sid) ? pill('그리는 중', 'run') : s.look === '' && s.looked ? pill('승인됨', 'ok') : s.look === '' ? pill('건너뜀', '') : s.looked ? pill(s.look === '바뀜' ? '바뀜' : '확인 전', 'ask') : S.results.some(r => r.kind === 'look' && r.sid === d.sid) ? pill('골라 주세요', 'ask') : '';
  if (n.type === 'block' && s.real) return job('block', d.sid) ? pill('가져오는 중', 'run') : s.real.gone ? pill('파일 없음', 'bad') : s.real.ask ? pill('골라 주세요', 'ask') : !s.built || s.stale ? pill('가져와야 함', 'ask') : s.block === '' ? pill('승인됨', 'ok') : pill('검수해 주세요', 'ask');
  if (n.type === 'block') return job('block', d.sid) ? pill('짓는 중', 'run') : !s.built ? '' : s.stale ? pill('다시 지어야 함', 'ask') : s.block === '' ? pill('승인됨', 'ok') : pill('검수해 주세요', 'ask');
  if (n.type === 'real') return job('photo', d.sid) || job('video', d.sid) ? pill('만드는 중', 'run') : s.clip ? s.clip_old ? pill('BLOCKOUT 이 바뀜', 'ask') : pill('완성', 'ok') : '';
  if (n.type === 'review') return !S.st ? '' : S.st.fresh && Object.keys(FIVE).every(i => (S.st.review[FIVE[i][1]] || []).length) ? pill('검수 끝', 'ok') : S.st.fresh ? pill('검수해 주세요', 'ask') : '';
  return '';
}

const BODY = {
  cut: () => {
    const d = plan(), T = d.shots;
    return `${port('out', 'cut', 'shot', 'top:21px')}<div class="body"><div class="line2"><span>총 재생 시간</span>${timeIn('total', goal())}</div><div class="line2"><span>BLOCKOUT 화면</span>${step('화면 수', 'shots-n', T.length, '개')}</div>
    <div class="secs">${T.map((s, i) => `<div class="line2"><b>${s.id}</b>${secOf(s, i)}</div>`).join('')}</div>
    <div class="line2 sum"><span>화면을 모두 더하면</span><b>${mins(total())}</b></div>${offBy()}
    <div class="seg small full">${['16:9', '9:16', '1:1'].map(r => `<button class="${d.ratio === r ? 'on' : ''}" data-act="set-plan" data-path="ratio" data-v="${r}">${r}</button>`).join('')}</div>
    <div class="seg small full">${[['real', '실사'], ['semi', '반실사'], ['anime', '손그림']].map(([k, t]) => `<button class="${d.look === k ? 'on' : ''}" data-act="set-plan" data-path="look" data-v="${k}">${t}</button>`).join('')}</div></div>`;
  },
  scenario: n => `${port('out', 'story', 'story', 'top:21px')}<div class="body"><textarea class="innode tall" data-in="text" data-id="${n.id}" placeholder="이야기를 써 주세요. 한두 줄이어도 됩니다.\n예: 비 오는 밤, 막차를 놓친 사람이 낯선 사람에게 우산을 건네받는다." aria-label="시나리오">${esc(n.data.text)}</textarea>
    ${S.asking.plan ? '<div class="job"><b>AI 가 연출안을 쓰는 중</b><div class="bar"><i></i></div></div>' : S.waiting ? `<div class="job"><b>Claude 의 연출안을 기다리는 중</b><div class="line"><span>들어오면 노드가 저절로 채워집니다</span><span><button data-act="claude">다시 보기</button> · <button data-act="no-wait">그만</button></span></div></div>` : `<div class="row">${btn('claude', 'Claude 에게 맡기기', 'sm main')}${btn('ai-plan', '로컬 AI 초안', 'sm')}</div>`}</div>`,
  people: n => `${port('out', 'cast', 'cast', 'top:21px')}<div class="body">${(n.data.list || []).map(p => { const f = portraitOf(p), j = job('face', p.id), C = S.results.filter(r => r.kind === 'face' && r.sid === p.id).slice(-3), e = failed('face', p.id);
    return `<div class="who"><button class="mug" data-act="open" data-id="${n.id}" title="인물 고치기">${f ? `<img src="${f}" alt="">` : '<i></i>'}</button><div><b>${esc(p.name || p.id)}</b><span class="hint">${esc(p.word || '')} · ${Math.round((+p.height || 1.7) * 100)}cm</span><div class="row tight">${file('사진 첨부', `data-face="${p.id}"`)}${j ? '' : btn('run-face', C.length ? '다시 만들기' : '얼굴 만들기', 'sm', {who: p.id})}</div></div></div>${j ? jobBox(j) : ''}${e && !j ? `<div class="err">${esc(clean(e.error))}</div>` : ''}${C.length && !j && !C.some(r => r.file === p.pic) ? `<div class="three">${C.map(r => `<button class="cand faces" data-act="pick-face" data-who="${p.id}" data-file="${esc(r.file)}" title="이 얼굴로"><img src="${url(r.file)}" alt="얼굴 후보"></button>`).join('')}</div><span class="hint">누르면 이 얼굴로 정합니다. 모든 화면에 같은 얼굴이 나옵니다.</span>` : ''}`; }).join('') || '<span class="hint">비워 두면 연출안이 이야기에서 뽑습니다</span>'}<div class="row">${btn('add-person', '인물 더하기', 'sm', {id: n.id})}</div></div>`,
  plan: n => {
    const d = n.data, ok = S.st && d.shots.every(s => st(s.id).shots === ''), a = S.asking.plan;
    return `<div class="body"><div class="slot">${port('in', 'cut', 'shot')}<small>화면</small><span>${d.shots.length}개 · 모두 ${mins(total())} · ${esc(d.ratio)}</span></div><div class="slot">${port('in', 'story', 'story')}<small>시나리오</small><span>${ofType('scenario').some(x => (x.data.text || '').trim()) ? '받음' : '비어 있음'}</span></div>
    <div class="slot">${port('in', 'cast', 'cast')}<small>인물</small><span>${esc(people().map(p => p.name).join(', ') || '비어 있음')}</span></div>
    ${d.shots.map((s, i) => `<div class="slot"><button class="shotline" data-act="shot" data-i="${i}"><b>${s.id}</b><span class="${s.see ? '' : 'hint'}" style="flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(s.see || '무엇이 보이는지')}</span><em>${s.sec}초</em></button>${port('out', s.id, 'shot')}</div>`).join('')}
    ${a ? '<div class="job"><b>AI 가 연출안을 쓰는 중</b><div class="bar"><i></i></div></div>' : ok ? '' : `<div class="row"><span class="grow"></span>${btn('approve-plan', '샷 표 승인', 'main sm')}</div>`}</div>`;
  },
  ref: n => {
    const d = n.data, i = d.items[0], t = i && thumbOf(i), used = shotsUsing(n), k = d.kind, ask = S.asking[n.id];
    return `${port('out', 'ref', k, 'top:21px')}<div class="body">${i?.clip ? `<video src="${url(i.clip)}" poster="${url(i.pic)}" muted loop playsinline preload="metadata" data-hover></video>` : t ? `<img class="pic" src="${t}" alt="">` : ''}${i ? `<div class="slot"><span title="${esc(i.name || i.link)}">${esc(i.name || i.link)}</span>${i.sec ? `<em class="hint">${i.sec}초</em>` : ''}${d.items.slice(1, 4).map(x => thumbOf(x) ? `<img src="${thumbOf(x)}" alt="">` : '').join('')}</div>` : ''}
    <textarea class="innode" data-in="say" data-tell data-id="${n.id}" placeholder="글로 부탁하기\n${ASKS[k]}" aria-label="${KO[k]}을 글로 부탁하기">${esc(d.say || '')}</textarea>
    ${ask ? `<div class="job"><b>${ask === 'move' ? 'Blender 로 그려 보는 중' : ask === 'say' ? '부탁을 읽는 중' : 'AI 가 보는 중'}</b><div class="bar"><i></i></div></div>` : (d.say || '').trim() && d.said !== d.say.trim() ? btn('tell', '이대로 부탁하기', 'sm main', {id: n.id}) : d.ko ? `<span class="hint">이렇게 이해했습니다: ${esc(d.ko)}</span>` : !i && d.ai && !(d.say || '').trim() ? '<span class="hint">비워 두면 연출안대로 합니다</span>' : ''}
    <div class="row tight">${file('파일 첨부', `data-up data-id="${n.id}" multiple`, 'sm', `image/*,video/*${k === 'motion' ? ',.fbx,.bvh' : ''}`)}${k === 'motion' && S.me.host ? btn('mixamo', d.search ? `Mixamo: ${esc(d.search)}` : 'Mixamo', 'sm', {id: n.id}) : ''}</div>${used.length ? '' : '<span class="warn">아직 이어진 화면이 없습니다</span>'}</div>`;
  },
  look: n => {
    const sid = n.data.sid, s = st(sid), R = refsOf(sid), j = job('look', sid), C = S.results.filter(r => r.kind === 'look' && r.sid === sid).slice(-2), f = failed('look', sid), skip = (S.g.skip || {})[sid] || [];
    const set = s.looked && s.look === '', mine = S.claude && !set ? `<textarea class="innode" data-in="say" data-id="${n.id}" placeholder="글로 부탁하기\n예: 선글라스는 빼고, 더 어둡게" aria-label="기준 이미지를 글로 부탁하기">${esc(n.data.say || '')}</textarea>` : '';
    const slots = Object.keys(KO).map(k => { const m = R[k], it = m.flatMap(x => x.data.items)[0], tx = m.map(x => (x.data.say || x.data.text || '').trim()).filter(Boolean)[0], ai = m.some(x => x.data.ai);
      return `<div class="slot ${it || tx || ai ? '' : 'none'}">${port('in', k, k)}<small>${KO[k]}</small>${it && thumbOf(it) ? `<img src="${thumbOf(it)}" alt="">` : ''}<span>${esc(it ? it.name || it.link : tx || (ai ? '연출안대로' : skip.includes(k) ? '없이' : '비어 있음'))}</span></div>`; }).join('');
    const mid = s.looked ? `<img class="pic" src="${url(`out/look/${sid}-look.png`)}" alt="${sid} 기준 이미지">` : C.length && !j ? `<div class="two">${C.map((r, i) => `<button class="cand" data-act="see-look" data-sid="${sid}" title="${esc(r.say || '크게 보고 고르기')}"><u>${i + 1}번</u><img src="${url(r.file)}" alt="후보 ${i + 1}"></button>`).join('')}</div>` : j ? '' : '<div class="empty">이 화면이 어떤 모습일지<br>먼저 한 장으로 정합니다</div>';
    return `${port('out', 'look', 'look', 'top:21px')}<div class="body"><div class="slot">${port('in', 'shot', 'shot')}<small>화면</small><span>${esc(shot(sid)?.see || sid)}</span></div>${slots}${mid}${j ? jobBox(j) : ''}${f && !j ? `<div class="err">${esc(clean(f.error))}</div>` : ''}
    ${j ? '' : `${mine}<div class="row">${file('파일 첨부', `data-own data-sid="${sid}"`)}${btn('run-look', s.looked || C.length ? '다시 그리기' : '기준 이미지 만들기', s.looked || C.length ? 'sm' : 'main sm', {sid})}<span class="grow"></span>${s.looked && s.look ? btn('approve-look', '이 그림으로', 'main sm', {sid}) : ''}</div>${set ? '' : drawer(sid)}`}</div>`;
  },
  block: n => {
    const sid = n.data.sid, s = st(sid), j = job('block', sid), f = failed('block', sid), ready = s.look === '', live = S.live.on && !S.live.real && S.live.pid === S.pid && S.live.sid === sid;
    if (s.real || !s.built && !(j && !s.real)) return `${port('in', 'look', 'look', 'top:21px')}${port('out', 'block', 'block', 'top:21px')}<div class="body">${s.real ? realBody(sid, s, j, f) : pickBody(sid, j, f)}</div>`;
    return `${port('in', 'look', 'look', 'top:21px')}${port('out', 'block', 'block', 'top:21px')}<div class="body">${s.preview ? `<video src="${url(s.preview)}" muted loop playsinline preload="metadata" data-hover poster="${s.blocks[0] ? url(s.blocks[0]) : ''}"></video>` : '<div class="empty">Blender 로 구도와 움직임을<br>단순하게 지어 봅니다</div>'}
    ${live ? `<div class="livebox"><img data-live alt="Blender 화면" draggable="false"><span class="tag">Blender 화면</span></div>${liveBar()}` : s.built ? `<div class="row">${btn('live', 'Blender 화면 함께 보기', 'sm', {sid})}</div>` : ''}
    ${s.bad && s.bad.filter(b => !/^알림/.test(b)).length ? `<div class="warn">${esc(s.bad.filter(b => !/^알림/.test(b)).join('\n'))}</div>` : ''}${j ? jobBox(j) : ''}${f && !j ? `<div class="err">${esc(clean(f.error))}</div>` : ''}
    ${j ? '' : `<div class="row">${S.me.host ? btn('real-choose', '실제 Blender 로', 'main sm', {sid}) : ''}${btn('run-block', '인형 다시 짓기', 'sm', {sid}, !ready)}<span class="grow"></span>${s.built && !s.stale && s.block !== '' ? btn('approve-block', '승인', 'ok sm', {sid}) : ''}</div>`}${ready ? '' : '<span class="hint">기준 이미지를 먼저 정해 주세요</span>'}</div>`;
  },
  real: n => {
    const sid = n.data.sid, s = st(sid), e = engineOf(n), jp = job('photo', sid), jv = job('video', sid), ph = Object.values(s.photos || {}), have = ph.length && ph.every(Boolean) && !s.photos_old, ok = s.block === '' && s.built && !s.stale, f = failed('video', sid) || failed('photo', sid), C = clips(sid), q = qualityOf(n), m = modelOf(e);
    return `${port('in', 'block', 'block', 'top:21px')}${port('out', 'clip', 'clip', 'top:21px')}<div class="body">${ways(e, n.id)}${isLocal(e) ? picker(e, n) : ''}
    <div class="seg small full">${[['final', '본편'], ['draft', '빠른 초안']].map(([k, t]) => `<button class="${k === q ? 'on' : ''}" data-act="quality" data-id="${n.id}" data-v="${k}">${t}</button>`).join('')}</div>
    ${s.clip ? `<video src="${url(s.clip)}" controls loop playsinline preload="metadata"></video><span class="hint">${esc(madeBy(sid))}${C.length > 1 ? ` · 만든 것 ${C.length}개` : ''}</span>` : have ? `<div class="two">${ph.map(p => `<img class="pic" src="${url(p)}" alt="">`).join('')}</div>${seenOf(sid)}` : jp || jv ? '' : `<div class="empty">승인한 BLOCKOUT 그대로<br>실사로 만듭니다</div>`}
    ${s.clip && s.clip_old ? '<span class="warn">BLOCKOUT 이 바뀌기 전에 만든 영상입니다</span>' : ''}${jp || jv ? jobBox(jp || jv) : ''}${f && !jp && !jv ? `<div class="err">${esc(clean(f.error))}</div>` : ''}
    ${jp || jv ? '' : `<div class="row">${!have ? btn('run-photo', '사진 만들기', 'main sm', {sid}, !ok) : s.pics !== '' ? btn('run-photo', '다시 그리기', 'sm', {sid}, !ok) + '<span class="grow"></span>' + btn('approve-pics', '이 사진으로', 'main sm', {sid}) : btn('run-video', s.clip ? '한 번 더' : '영상 만들기', s.clip ? 'sm' : 'main sm', {sid}, !ok || m && !m.ok || tooLong(m, sid)) + (C.length > 1 ? btn('compare', '견주기', 'sm', {sid}) : '')}</div>`}${ok ? '' : `<span class="hint">BLOCKOUT 을 승인하면 만들 수 있습니다</span>`}</div>`;
  },
  review: () => {
    const all = plan().shots, left = all.filter(s => !st(s.id).clip), j = job('join', ''), v = S.st?.review || {};
    return `${port('in', 'clips', 'clip', 'top:21px')}<div class="body">${S.st?.film ? `<video src="${url(S.st.film)}" controls playsinline preload="metadata"></video>` : `<div class="empty">모든 화면이 완성되면<br>이어 붙여 보여 드립니다</div>`}${j ? jobBox(j) : ''}
    ${S.st?.fresh ? `<div class="hint">${FIVE.map(([, k]) => `${k} ${(v[k] || []).length ? '✓' : '·'}`).join('　')}</div>` : left.length ? `<span class="hint">남은 화면: ${left.map(s => s.id).join(', ')}</span>` : ''}
    ${j ? '' : `${many()}<div class="row">${btn('run-join', S.st?.film ? '다시 잇기' : '이어 붙이기', S.st?.fresh ? 'sm' : 'main sm', {}, !!left.length)}</div>`}</div>`;
  },
};
const secOf = (s, i) => st(s.id).real ? `<span class="hint" title="이은 Blender 파일이 정한 길이">${s.sec}초 · Blender 파일</span>` : step(s.id + ' 길이', 'shot-sec', s.sec, '초', {i});
// 기준 이미지를 누가 그리는가. 기다리는 Claude 대화가 있으면 거기로 가고, 없으면 정해진 틀로 바로 그린다
const drawer = sid => !S.me.host ? '' : `<div class="hint who-draws">${S.claude ? `Claude 가 보고 그립니다 · <button data-act="run-look" data-sid="${sid}" data-quick="1" title="Claude 를 거치지 않고 정해진 틀로 두 장. 확인하지 않습니다">바로 그리기(1분 안)</button>` : `정해진 틀로 그립니다 · <button data-act="call-claude">Claude 에게 맡기기</button>`}</div>`;
function madeBy(sid) { const r = clips(sid).find(c => c.file === st(sid).chosen); return r ? `${r.name || engName(r.engine)} · ${r.quality === 'final' ? '본편' : '초안'} · ${mins(r.took)}` : ''; }
const shotsOf = sid => { const o = {}; for (const r of S.results) if (r.kind === 'photo' && r.sid === sid) o[r.key] = r; return o; };      // 화면마다 지금 쓰는 사진
function seenOf(sid) { const L = Object.values(shotsOf(sid)).filter(r => r.seen), low = L.filter(r => r.seen.score < 7); return !L.length ? '' : low.length ? `<span class="warn">AI 가 본 잘못: ${esc([...new Set(low.flatMap(r => r.seen.problems))].slice(0, 3).join(', ') || '어색한 곳이 있습니다')}</span>` : `<span class="hint">AI 확인: ${Math.min(...L.map(r => r.seen.score))}점 이상, 큰 잘못 없음</span>`; }
function many() {                                                    // 여러 화면을 한 번에
  const T = plan().shots, ready = T.filter(s => st(s.id).block === '' && st(s.id).built && !st(s.id).stale), pic = s => Object.values(st(s.id).photos || {}), P1 = ready.filter(s => !st(s.id).clip && !job('photo', s.id) && !(pic(s).length && pic(s).every(Boolean) && !st(s.id).photos_old)), V = ready.filter(s => !st(s.id).clip && !job('video', s.id) && !job('photo', s.id) && pic(s).length && pic(s).every(Boolean) && !st(s.id).photos_old);
  return T.length < 2 || !P1.length && !V.length ? '' : `<div class="row">${P1.length ? btn('many', `남은 사진 ${P1.length}개 만들기`, 'sm', {what: 'photo'}) : ''}${V.length ? btn('many', `영상 ${V.length}개 만들기`, 'sm', {what: 'video'}) : ''}</div>`;
}
// ── 실제 Blender ── BLOCKOUT 은 Blender 에서 만들고, 여기에는 그 창과 그 파일의 결과를 그대로 보여 준다
const liveOf = sid => S.live.on && S.live.real && S.live.pid === S.pid && S.live.sid === sid;
const openFiles = () => (S.desk?.open || []).filter(w => w.file);
const fileLine = r => `${esc(r.name)}${r.read ? ` · ${r.sec}초 · ${esc(r.size)}` : ''}`;
const realBar = () => S.live.min ? '<span class="warn">Blender 창을 내려 두어 비출 수 없습니다. 창을 다시 올려 주세요.</span>' : S.live.mcp ? `<div class="row tight">${btn('real-do', S.live.playing ? '멈춤' : '재생', 'sm', {do: S.live.playing ? 'stop' : 'play'})}<input class="grow" type="range" min="0" max="1" step="0.004" value="0" data-real-at aria-label="그때로"></div>` : '<span class="hint">재생은 Blender 창에서 직접 합니다.</span>';
const liveNote = (sid, j) => S.live.other ? '<span class="warn">지금 Blender 에는 다른 파일이 열려 있습니다</span>' : S.live.dirty && !j ? `<span class="hint">Blender 에 저장하지 않은 것이 있습니다. 저장(Ctrl+S)하면 결과가 저절로 바뀝니다.</span>` : '';
const resultBox = (s, more) => s.preview ? `<div class="livebox"><video src="${url(s.preview)}" muted loop playsinline preload="metadata" ${more} poster="${s.blocks[0] ? url(s.blocks[0]) : ''}"></video><span class="tag">Blender 결과 그대로</span></div>` : '';
function realBody(sid, s, j, f) {
  const r = s.real, live = liveOf(sid);
  if (r.ask && !j) return `<div class="empty">카메라가 ${r.cuts.length}번 바뀌는<br>${mins(r.sec)}짜리 파일입니다</div><span class="hint">${fileLine(r)}</span>${askCuts(sid, r)}`;
  return `${resultBox(s, plan().shots.length > 4 ? 'data-hover' : 'autoplay') || (j ? '' : '<div class="empty">Blender 파일의 결과를 가져오면<br>여기에 그대로 나옵니다</div>')}${j ? jobBox(j) : ''}${f && !j ? `<div class="err">${esc(clean(f.error))}</div>` : ''}
    ${live ? `<div class="livebox"><img data-live alt="실제 Blender 화면" draggable="false"><span class="tag on">실제 Blender 화면</span></div>${realBar()}${liveNote(sid, j)}` : ''}
    <span class="hint">${fileLine(r)}</span>${r.gone ? '<span class="err">Blender 파일이 있던 자리에 없습니다. 옮겼으면 다시 이어 주세요.</span>' : ''}
    <div class="row">${S.me.host ? (live ? btn('real-front', 'Blender 창 앞으로', 'sm', {sid}) : btn('real-show', 'Blender 화면 함께 보기', 'sm', {sid})) : ''}<span class="grow"></span>${j ? '' : !s.built || s.stale ? S.me.host ? btn('real-again', '결과 가져오기', 'main sm', {sid}) : '' : s.block !== '' ? btn('approve-block', '승인', 'ok sm', {sid}) : ''}</div>`;
}
const askCuts = (sid, r) => !S.me.host ? '<span class="hint">스튜디오를 켜 둔 컴퓨터에서 나눌지 정하면 결과가 나옵니다.</span>' : `<div class="stack">${btn('real-split', `컷마다 나눠 화면 ${r.cuts.length}개로`, 'main sm', {sid})}${btn('real-whole', '나누지 않고 한 화면으로', 'sm', {sid})}</div><span class="hint">모두 ${r.frames}장, 그리는 데 ${mins(Math.round(r.frames * .7 / 60 + .5) * 60)}쯤 걸립니다.</span>`;
function pickBody(sid, j, f) {
  const W = openFiles();
  return `<div class="empty">BLOCKOUT 은 실제 Blender 에서 만들고<br>여기에는 그 결과가 그대로 나옵니다</div>${j ? jobBox(j) : ''}${f && !j ? `<div class="err">${esc(clean(f.error))}</div>` : ''}
    ${!S.me.host ? '<span class="hint">스튜디오를 켜 둔 컴퓨터에서 Blender 파일을 이으면 여기에 나옵니다.</span>' : j ? '' : `<div class="stack">${W.slice(0, 2).map(w => `<button class="btn main cut1" data-act="real-link" data-sid="${sid}" data-file="${esc(w.file)}">지금 열린 ${esc(w.name)} 잇기</button>`).join('')}<div class="row">${btn('real-pick', 'Blender 파일 고르기', W.length ? 'sm' : 'main sm', {sid})}${btn('real-ask', 'Claude 에게 부탁하기', 'sm', {sid})}</div></div>`}`;
}
const ago = s => s < 3600 ? `${Math.max(1, Math.round(s / 60))}분 전` : s < 86400 ? `${Math.round(s / 3600)}시간 전` : `${Math.round(s / 86400)}일 전`;
async function loadDesk(recent) { if (!S.me.host) return; try { const d = await api('/api/blender' + (recent || S.desk?.recent?.length ? '?recent=1' : '')), was = JSON.stringify(S.desk); S.desk = d; if (JSON.stringify(d) !== was && S.g) { drawAll(); if (!typing($('#panel'))) drawPanel(); } } catch { /* 다음에 다시 */ } }
function pickPanel(sid, s) {                                          // 어느 Blender 파일을 이을지 고르는 자리
  const W = openFiles(), R = (S.desk?.recent || []).filter(x => !W.some(w => w.file.toLowerCase() === x.path.toLowerCase())).slice(0, 8);
  const line = (f, name, more) => `<button class="fileline" data-act="real-link" data-sid="${sid}" data-file="${esc(f)}"><b>${esc(name)}</b><span class="hint">${esc(more)}</span></button>`;
  return `<div class="box amber"><b>실제 Blender 에서 만든 것을 그대로 가져옵니다</b><p class="hint">Blender 에서 작업한 파일을 이으면, 그 파일의 빛과 카메라와 움직임 그대로 결과가 나옵니다. Blender 에서 고쳐 저장하면 결과도 저절로 바뀝니다.</p>
    ${W.length ? `<label class="f">지금 열려 있는 Blender</label>${W.map(w => line(w.file, w.name, w.dirty ? '저장하지 않은 것이 있음' : '열려 있음')).join('')}` : ''}${R.length ? `<label class="f">최근 파일</label>${R.map(x => line(x.path, x.name, `${ago(x.ago)} · ${x.where}`)).join('')}` : ''}
    <div class="row" style="margin-top:10px">${btn('real-pick', '다른 파일 고르기', '', {sid})}${btn('real-ask', 'Claude 에게 만들어 달라고 하기', '', {sid})}</div></div>`;
}
function realPanel(n, s, j) {
  const sid = n.data.sid, r = s.real, live = liveOf(sid), P1 = people();
  if (r.ask && !j) return `<div class="box amber"><b>카메라가 ${r.cuts.length}번 바뀌는 파일입니다</b><p class="hint">${fileLine(r)}. 컷마다 화면 하나로 나누면 따로 승인하고 따로 실사로 만들 수 있습니다.</p>${askCuts(sid, r)}</div><div class="row">${S.me.host ? btn('real-drop', '연결 끊기', 'sm bad', {sid}) : ''}</div>`;
  return `${resultBox(s, 'controls')}${j ? `<div style="height:8px"></div>${jobBox(j)}` : ''}
    <p class="hint" style="margin:8px 0 12px">${fileLine(r)}${r.read ? ` · ${r.frames}장 · 초당 ${r.fps}장` : ''}. Blender 에서 저장하면 결과가 저절로 바뀝니다.</p>
    ${live ? `<div class="livebox"><img data-live alt="실제 Blender 화면" draggable="false"><span class="tag on">실제 Blender 화면${S.live.dirty ? ' · 저장 안 한 것 있음' : ''}</span></div>${realBar()}<div class="row tight" style="margin:6px 0 4px">${btn('real-big', '크게 보기', 'sm')}${S.live.box ? btn('real-only', S.only ? '창 전체 보기' : '카메라 화면만 보기', 'sm') : ''}${S.me.host ? btn('real-front', 'Blender 창 앞으로', 'sm', {sid}) + btn('real-hide', '닫기', 'sm') : ''}</div>${liveNote(sid, j)}` : S.me.host ? `<div class="row">${btn('real-show', 'Blender 화면 함께 보기', '', {sid})}${btn('real-open', 'Blender 로 열기', '', {sid})}</div>` : ''}
    <div style="height:10px"></div>${r.gone ? '<p class="err">Blender 파일이 있던 자리에 없습니다. 옮겼으면 아래에서 연결을 끊고 다시 이어 주세요.</p>' : ''}${(r.lost || []).length ? `<div class="box"><b class="warn">파일이 부르는 그림이 없습니다</b><p class="hint">${r.lost.map(x => esc(x.split(/[\\/]/).pop())).join(', ')}</p></div>` : ''}
    ${S.me.host && !j ? `<div class="row">${btn('real-again', '결과 다시 가져오기', 'sm', {sid})}${live && S.live.mcp && S.live.dirty ? btn('real-now', '저장 안 한 것까지 가져오기', 'sm', {sid}) : ''}${btn('real-folder', '파일 자리 열기', 'sm', {sid})}${btn('real-drop', '연결 끊기', 'sm bad', {sid})}</div>` : ''}
    ${(r.cuts || []).length > 1 && r.whole ? `<div class="box"><b>카메라가 ${r.cuts.length}번 바뀌는 파일입니다</b><p class="hint">컷마다 화면 하나로 나누면 실사로 만들 때 또렷합니다.</p>${S.me.host && !j ? btn('real-split', `화면 ${r.cuts.length}개로 나누기`, 'sm', {sid}) : ''}</div>` : ''}
    ${r.people?.length && P1.length ? `<div class="box"><b>파일 속의 누가 누구인가</b><p class="hint">실사로 만들 때 얼굴과 옷을 맞추는 데 씁니다.</p>${P1.map(p => `<label class="f">${esc(p.name || p.id)}<select data-real-who="${p.id}" ${S.me.host && !j ? '' : 'disabled'}><option value="">이 화면에 안 나옴</option>${r.people.map(q => `<option value="${esc(q.name)}" ${r.who?.[p.id] === q.name ? 'selected' : ''}>${esc(q.name)} (${Math.round(q.height * 100)}cm)</option>`).join('')}</select></label>`).join('')}</div>` : r.read && !r.people?.length ? '<p class="hint">이 파일에서는 뼈대가 있는 사람을 찾지 못했습니다. 결과는 그대로 나오고, 실사로 만들 때는 모양(깊이)만 따라갑니다.</p>' : ''}`;
}
const liveBar = () => `<div class="row tight">${btn('live-do', '재생', 'sm', {do: 'play'})}${btn('live-do', '멈춤', 'sm', {do: 'stop'})}<input class="grow" type="range" min="0" max="1" step="0.01" value="0" data-live-at aria-label="그때로">${S.me.host ? btn('live-off', '닫기', 'sm') : ''}</div>`;
// 진짜 Blender 창의 화면을 이어서 받는다
let liveRun = 0;
function paintLive() { for (const i of $$('[data-live]')) if (S.liveUrl && i.src !== S.liveUrl) i.src = S.liveUrl; }
let liveN = -1;
async function watchLive() {
  const me = ++liveRun; let bad = 0; liveN = -1;
  while (me === liveRun && S.live.on && S.pid) {
    if (document.hidden || !$('[data-live]')) { await nap(700); continue; }
    try {
      const r = await fetch(`/window/view?after=${liveN}&w=${$('#modal').hidden ? 1280 : 1920}${S.only && S.live.box ? '&only=1' : ''}`); if (!r.ok) throw 0;
      liveN = +r.headers.get('X-N'); const u = URL.createObjectURL(await r.blob()), old = S.liveUrl; S.liveUrl = u; paintLive(); bad = 0;
      if (old) setTimeout(() => URL.revokeObjectURL(old), 1500);
    } catch { if (++bad > 6) { S.live = {on: false}; drawAll(); return; } await nap(900); }
  }
}
async function showLive(sid, quiet) {                                // quiet = BLOCKOUT 을 지은 뒤 저절로
  if (!sid || !S.me.host || quiet && S.me.live === false) return;
  if (st(sid).real) { const r = await P('real', {do: 'show', sid}); if (!r.on && quiet) return; S.live = r; drawAll(); if (!typing($('#panel'))) drawPanel(true); if (r.on) watchLive(); return r; }
  if (quiet && S.live.real) return;
  const r = await P('blender', {do: 'show', sid}); S.live = r; drawAll(); if (!typing($('#panel'))) drawPanel(true); watchLive();
}

const typing = box => { const a = document.activeElement; return !!a && box.contains(a) && (/TEXTAREA|SELECT/.test(a.tagName) || a.tagName === 'INPUT' && !/range|checkbox|file/.test(a.type)); };
function drawNodes() {
  const world = $('#world'), seen = new Set();
  document.documentElement.style.setProperty('--ar', ratio());
  for (const n of S.g.nodes) {
    seen.add(n.id);
    let e = $(`.node[data-id="${n.id}"]`, world);
    if (!e) { e = document.createElement('div'); e.dataset.id = n.id; world.append(e); }
    const p = pillOf(n), html = `<header style="--c:${colorOf(n)}"><i></i><b>${esc(nameOf(n))}</b>${p}</header>${BODY[n.type](n)}`;
    e.className = `node ${n.type} ${S.sel.includes(n.id) ? 'sel' : ''} ${/pill ask/.test(p) ? 'ask' : ''}`;
    if (e._html !== html) { if (S.press && e.contains(S.press)) S.held = true; else if (!typing(e)) { const t = $('.secs', e)?.scrollTop; e.innerHTML = html; e._html = html; if (t) $('.secs', e).scrollTop = t; } }      // 적는 동안에는 바꾸지 않는다(다 적고 나가면 다시 그린다)
    e.style.transform = `translate(${n.x}px,${n.y}px)`;
  }
  for (const e of $$('.node', world)) if (!seen.has(e.dataset.id)) e.remove();
  settle(); paintLive();
  const on = new Set(S.g.links.flatMap(l => [l.from + '|out:' + l.out, l.to + '|in:' + l.in]));
  for (const p of $$('.port', world)) p.classList.toggle('on', on.has(p.closest('.node').dataset.id + '|' + p.dataset.port));
}
function settle() {                                                  // 노드가 커지면 겹치지 않게. 사람이 옮긴 적이 없으면 줄을 다시 맞추고, 옮겼으면 아래로 밀기만 한다
  const E = S.g.nodes.map(n => { const e = $(`.node[data-id="${n.id}"]`); return {n, e, w: e.offsetWidth, h: e.offsetHeight}; }), was = S.tall || {};
  S.tall = Object.fromEntries(E.map(x => [x.n.id, x.h]));
  if (!S.g.laid || !E.some(x => Math.abs(x.h - (was[x.n.id] ?? x.h)) > 2)) return;
  const at = E.map(x => [x.n.x, x.n.y]), keep = node(S.sel[S.sel.length - 1]), [kx, ky] = keep ? [keep.x, keep.y] : [0, 0];
  if (!S.g.hand) tidy();
  else for (let i = 0; i < 6; i++) { E.sort((a, b) => a.n.y - b.n.y); let moved = false; E.forEach((a, j) => E.slice(j + 1).forEach(b => { if (a.n.x < b.n.x + b.w && b.n.x < a.n.x + a.w && b.n.y < a.n.y + a.h + 10) { b.n.y = a.n.y + a.h + 16; moved = true; } })); if (!moved) break; }
  if (keep) { S.view.x += (kx - keep.x) * S.view.k; S.view.y += (ky - keep.y) * S.view.k; drawView(); }      // 보고 있던 노드는 화면에서 그 자리에
  for (const x of E) x.e.style.transform = `translate(${x.n.x}px,${x.n.y}px)`;
  if (E.some((x, i) => S.g.nodes[i].x !== at[i][0] || S.g.nodes[i].y !== at[i][1])) { S.dirty = true; clearTimeout(saver); saver = setTimeout(save, 900); }
}
function spot(id, name) {
  const p = $(`.node[data-id="${id}"] .port[data-port="${name}"]`); if (!p) return null;
  const a = p.getBoundingClientRect(), b = $('#space').getBoundingClientRect(), v = S.view;
  return [(a.left + a.width / 2 - b.left - v.x) / v.k, (a.top + a.height / 2 - b.top - v.y) / v.k];
}
const curve = ([a, b], [c, d]) => { const w = Math.max(40, Math.abs(c - a) * .45); return `M${a} ${b}C${a + w} ${b} ${c - w} ${d} ${c} ${d}`; };
function linkColor(l) { const n = node(l.from); return n ? n.type === 'ref' ? n.data.kind : n.type === 'plan' ? 'shot' : TYPES[n.type][1] : 'line2'; }
function drawWires() {
  let h = '';
  S.g.links.forEach((l, i) => {
    const a = spot(l.from, 'out:' + l.out), b = spot(l.to, 'in:' + l.in); if (!a || !b) return;
    const d = curve(a, b);
    h += `<path class="hit" data-wire="${i}" d="${d}"/><path class="${S.pick === i ? 'sel' : ''}" d="${d}" stroke="var(--${linkColor(l)})"/>`;
  });
  if (S.wire) h += `<path class="ghost" d="${S.wire.io === 'out' ? curve(S.wire.a, S.wire.b) : curve(S.wire.b, S.wire.a)}" stroke="var(--${S.wire.color})"/>`;
  $('#wires').innerHTML = h;
}
function drawView() {
  const v = S.view, t = `translate(${v.x}px,${v.y}px) scale(${v.k})`;
  $('#world').style.transform = $('#wires').style.transform = t;
  $('#space').style.backgroundSize = `${24 * v.k}px ${24 * v.k}px`; $('#space').style.backgroundPosition = `${v.x}px ${v.y}px`;
  $('#scale').textContent = Math.round(v.k * 100) + '%';
}
let queued = false;
function drawAll() { if (queued || !S.g) return; queued = true; requestAnimationFrame(() => { queued = false; if (!S.g) return; drawNodes(); drawWires(); drawTop(); drawNow(); drawPanel(); }); }

// ── 위쪽 순서 · 지금 할 일 ──
function progress() {
  const T = plan().shots, all = f => S.st && T.length && T.every(s => f(st(s.id)));
  const five = S.st?.fresh && FIVE.every(([, k]) => (S.st.review[k] || []).length);
  return [ofType('scenario').some(n => (n.data.text || '').trim()), all(s => s.shots === ''), all(s => s.refs === ''), all(s => s.look === ''), all(s => s.block === '' && s.built && !s.stale), all(s => s.clip), five];
}
function drawTop() {
  if (!S.g) return;
  const done = progress(), here = done.findIndex(x => !x);
  $('#steps').innerHTML = STEPS.map((t, i) => `<button class="${done[i] ? 'done' : i === here ? 'here' : ''}" data-act="step" data-i="${i}" title="${t}"><em>${done[i] ? '✓' : i + 1}</em><span>${t}</span></button>`).join('');
  const e = S.g.engine || 'comfy';
  $('#engine').innerHTML = `<button class="${isLocal(e) ? '' : 'on'}" data-act="engine" data-e="comfy">ComfyUI</button><button class="${isLocal(e) ? 'on' : ''}" data-act="engine" data-e="local">${isLocal(e) ? esc(engName(e)) : '로컬 모델'}</button>`;
  $('#share').hidden = !S.me.host; $('#share').className = 'chip ' + (S.share?.on ? 'on' : 'off'); $('#share').textContent = S.share?.on ? `함께 쓰는 중${S.share.guests.length ? ` · ${S.share.guests.length}명` : ''}` : '함께 쓰기'; $('#folder').hidden = !S.me.host;
  const q = S.srv, c = $('#server');
  c.className = 'chip ' + (q?.comfy ? q.running ? 'busy' : 'on' : '');
  c.textContent = !q ? '확인 중' : !q.comfy ? 'ComfyUI 끊김 · 눌러서 잇기' : q.running ? `ComfyUI 사용 중${q.queue ? ` · 대기 ${q.queue}` : ''}` : 'ComfyUI 비어 있음';
  c.title = !q ? '' : `ComfyUI${q.llm ? `\n글: ${q.llm['글']}\n그림 보기: ${q.llm['그림']}` : ''}`;
  if (document.activeElement !== $('#title')) $('#title').value = S.g.title || '';
}
function todo() {
  const T = plan().shots, has = ofType('scenario').some(n => (n.data.text || '').trim()), P0 = ofType('plan')[0];
  for (const s of T) { const x = st(s.id), n = forShot('block', s.id); if (!x.real) continue;      // 실제 Blender 파일을 이은 화면은 그 결과부터 본다
    if (job('block', s.id)) return [5, `${s.id} 의 결과를 Blender 파일에서 그대로 가져오고 있습니다.`];
    if (x.real.ask) return [5, `${s.id} 에 이은 파일은 카메라가 ${x.real.cuts.length}번 바뀝니다. 화면을 나눌지 정해 주세요.`, '정하기', 'open', {id: n?.id}];
    if (x.built && !x.stale && x.block !== '') return [5, `${s.id} 의 Blender 결과를 검수해 주세요. 승인하셔야 실사로 넘어갑니다.`, '검수하기', 'open', {id: n?.id}]; }
  if (!has) return [1, '이야기를 써 주세요. 한두 줄이어도 됩니다.', '시나리오 쓰기', 'open', {id: ofType('scenario')[0]?.id}];
  if (!S.st) return null;
  if (T.some(s => !s.see.trim())) return S.asking.plan ? [2, 'AI 가 연출안을 쓰고 있습니다.'] : S.waiting ? [2, 'Claude 의 연출안을 기다리고 있습니다. 들어오면 노드가 저절로 채워집니다.', '부탁할 글 다시 보기', 'claude', {}] : [2, `화면 ${T.length}개, 모두 ${mins(total())}입니다. 연출안을 Claude 에게 맡기거나, 로컬 AI 의 초안을 받거나, 직접 적어 주세요.`, 'Claude 에게 맡기기', 'claude', {}, ['로컬 AI 초안', 'ai-plan', {}]];
  if (T.some(s => st(s.id).shots !== '')) return [2, '샷 표가 맞는지 보고 승인해 주세요.', '샷 표 보기', 'open', {id: P0.id}];
  const bare = people().filter(p => !p.front), pn = ofType('people')[0];
  if (bare.length && !S.noface && T.every(s => st(s.id).look !== '')) { const jf = bare.find(p => job('face', p.id)); return jf ? [3, `${jf.name || jf.id}의 얼굴을 그리고 있습니다.`] : S.results.some(r => r.kind === 'face' && bare.some(p => p.id === r.sid)) ? [3, `${bare.map(p => p.name || p.id).join(', ')} 의 얼굴을 골라 주세요. 모든 화면에 같은 얼굴이 나옵니다.`, '고르기', 'open', {id: pn?.id}, ['건너뛰기', 'no-face', {}]] : [3, '인물의 얼굴을 정하면 모든 화면에 같은 얼굴이 나옵니다. 사진을 첨부하거나 AI 가 그리게 하세요.', '얼굴 만들기', 'all-faces', {}, ['건너뛰기', 'no-face', {}]]; }
  for (const s of T) { const x = st(s.id), n = forShot('look', s.id); if (x.look === '' && x.refs === '') continue;
    { const jl = job('look', s.id); if (jl) return [4, `${jl.steps[0]?.name.startsWith('Claude') ? 'Claude 가 ' : ''}${s.id} 의 기준 이미지를 그리고 있습니다.`]; }
    if (x.look === '') return [4, `${s.id} 의 레퍼런스가 바뀌었습니다. 지금 기준 이미지를 그대로 쓸지, 바뀐 레퍼런스로 다시 그릴지 정해 주세요.`, '그대로 쓰기', 'keep-refs', {sid: s.id}, ['다시 그리기', 'run-look', {sid: s.id}]];
    if (x.looked || S.results.some(r => r.kind === 'look' && r.sid === s.id)) return [4, `${s.id} 의 기준 이미지를 골라 주세요. 마음에 안 들면 직접 찾은 그림으로 바꿀 수 있습니다.`, '고르기', 'open', {id: n?.id}];
    const empty = Object.keys(KO).filter(k => !refsOf(s.id)[k].some(r => r.data.items.length || (r.data.say || r.data.text || '').trim() || r.data.ai));
    return [3, empty.length ? `${s.id} 의 레퍼런스를 파일이나 글로 넣어 주세요. 빈 칸: ${empty.map(k => KO[k]).join(', ')}` : `${s.id} 의 레퍼런스가 준비됐습니다. 바꾸고 싶은 칸에는 파일이나 글을 넣고, 기준 이미지를 만드세요.`, empty.length < 4 ? '기준 이미지 만들기' : '레퍼런스 넣기', empty.length < 4 ? 'run-look' : 'open', {sid: s.id, id: refsOf(s.id).motion[0]?.id || n?.id}]; }
  for (const s of T) { const x = st(s.id), n = forShot('block', s.id); if (x.block === '' && x.built && !x.stale) continue;
    if (job('block', s.id)) return [5, `${s.id} 의 BLOCKOUT 을 짓고 있습니다.`];
    return x.built && !x.stale ? [5, `${s.id} 의 BLOCKOUT 을 검수해 주세요. 승인하셔야 실사로 넘어갑니다.`, '검수하기', 'open', {id: n?.id}] : [5, `${s.id} 의 BLOCKOUT 을 실제 Blender 에서 만들어 이어 주세요. 직접 만든 파일이 없으면 Claude 에게 부탁할 수 있습니다.`, 'Blender 파일 잇기', 'open', {id: n?.id}, ['Claude 에게 부탁', 'real-ask', {sid: s.id}]]; }
  for (const s of T) { const x = st(s.id), n = forShot('real', s.id); if (x.clip) continue;
    if (job('photo', s.id) || job('video', s.id)) return [6, `${s.id} 를 만들고 있습니다.`];
    const have = Object.values(x.photos).every(Boolean) && !x.photos_old;
    return [6, have ? x.pics === '' ? `${s.id} 의 영상을 만들 차례입니다.` : `${s.id} 의 사진을 봐 주세요. 이 사진이 영상의 모습이 됩니다.` : `${s.id} 를 실사로 만들 차례입니다. ComfyUI 와 로컬 모델 가운데 골라 주세요.`, '열기', 'open', {id: n?.id}]; }
  if (!S.st.fresh) return job('join', '') ? [7, '이어 붙이고 있습니다.'] : [7, '모든 화면이 완성됐습니다. 이어 붙여 볼까요?', '이어 붙이기', 'run-join', {}];
  if (FIVE.some(([, k]) => !(S.st.review[k] || []).length)) return [7, '완성본을 보고 연출, 동작, 디테일, 배경, 분위기를 검수해 주세요.', '최종 검수', 'open', {id: ofType('review')[0]?.id}];
  return [7, '최종 검수까지 끝났습니다.', '기록 보기', 'history', {}];
}
function drawNow() {
  const t = todo(), e = $('#now'); e.hidden = !t; if (!t) return;
  const h = `<div><small>${t[0]}단계 · ${STEPS[t[0] - 1]}</small><p>${esc(t[1])}</p></div>${t[5] ? btn(t[5][1], esc(t[5][0]), '', t[5][2]) : ''}${t[2] ? btn(t[3], esc(t[2]), 'main', t[4]) : ''}`;
  if (e._html !== h) { if (S.press && e.contains(S.press)) S.held = true; else { e.innerHTML = h; e._html = h; } }
}
// 누르고 있는 단추가 있는 곳은 뗄 때까지 다시 그리지 않는다(누르는 사이에 바뀌면 헛눌린다)
document.addEventListener('pointerdown', e => { S.press = e.target.closest?.('button,input,select,textarea,summary,label') || null; }, true);
for (const k of ['pointerup', 'pointercancel']) document.addEventListener(k, () => setTimeout(() => { S.press = null; if (S.held) { S.held = false; drawAll(); } }), true);

// ── 오른쪽 칸 ──
const field = (label, bind, v, more = '') => `<label class="f">${label}<input type="text" data-bind="${bind}" value="${esc(v)}" ${more}></label>`;
const area = (label, bind, v, more = '') => `<label class="f">${label}<textarea data-bind="${bind}" ${more}>${esc(v)}</textarea></label>`;
const rng = (label, bind, v, a, b, s, unit = '') => `<div class="rng"><span>${label}</span><input type="range" data-bind="${bind}" data-num data-unit="${unit}" min="${a}" max="${b}" step="${s}" value="${v}" aria-label="${label}"><output>${v}${unit}</output></div>`;
const head = (n, lead) => `<h2><i style="width:11px;height:11px;border-radius:3px;background:${colorOf(n)}"></i>${esc(nameOf(n))}${pillOf(n)}</h2><p class="lead">${lead}</p>`;

const PANEL = {
  cut: n => { const d = plan(); return head(n, '영상이 모두 몇 초인지, 화면이 몇 개인지, 화면마다 몇 초인지 정합니다. 길이 제한은 없습니다.') + `<div class="line2"><b>총 재생 시간</b>${timeIn('total', goal())}</div><p class="hint" style="margin:0 0 10px">바꾸면 화면 길이를 지금 비율대로 다시 나눕니다.</p><div class="line2" style="margin-bottom:10px"><b>화면 수</b>${step('화면 수', 'shots-n', d.shots.length, '개')}</div>
    <div class="line2" style="margin-bottom:12px"><span class="hint">모든 화면을 같은 길이로</span><div class="row"><input type="number" id="evenly" min="1" max="3600" value="${d.shots[0]?.sec || 4}" style="width:80px" aria-label="모든 화면의 초">${btn('evenly', '맞추기', 'sm')}</div></div>
    <div class="secs big">${d.shots.map((s, i) => `<div class="line2"><b>${s.id}</b><span class="hint cutoff">${esc(s.see)}</span>${secOf(s, i)}</div>`).join('')}</div><div class="line2 sum"><span>화면을 모두 더하면</span><b>${mins(total())}</b></div>${offBy()}
    <p class="hint">한 화면이 5초를 넘으면 사이사이 사진을 더 묶고, 영상을 조각으로 나눠 이어서 만듭니다. 그만큼 오래 걸립니다(본편은 5초마다 10분쯤).</p>
    <h3>화면 비율</h3><div class="seg full">${['16:9', '9:16', '1:1'].map(r => `<button class="${d.ratio === r ? 'on' : ''}" data-act="set-plan" data-path="ratio" data-v="${r}">${r}</button>`).join('')}</div>
    <h3>화풍</h3><div class="seg full">${[['real', '실사'], ['semi', '반실사'], ['anime', '손그림']].map(([k, t]) => `<button class="${d.look === k ? 'on' : ''}" data-act="set-plan" data-path="look" data-v="${k}">${t}</button>`).join('')}</div>`; },
  scenario: n => head(n, '이야기는 직접 씁니다. 고쳐 쓰지 않고 그대로 남깁니다.') + `<textarea class="big" data-bind="text" placeholder="예: 비 오는 밤, 막차를 놓친 사람이 정류장에서 낯선 사람에게 우산을 건네받는다. 쓸쓸하다가 따뜻해진다." aria-label="시나리오">${esc(n.data.text)}</textarea>
    <h3>연출안 받기</h3><p class="hint">화면마다 무엇이 보이고, 누가 어디에 서고, 카메라가 어떻게 움직이는지를 정하는 일입니다. 결과의 품질이 여기에서 가장 크게 갈립니다. 받은 뒤에는 노드에서 직접 고치면 됩니다.</p>
    <div class="row">${btn('claude', 'Claude 에게 맡기기', 'main')}${S.asking.plan ? pill('쓰는 중', 'run') : btn('ai-plan', '로컬 AI 초안')}</div><p class="hint" style="margin-top:8px">Claude 가 가장 낫습니다. 로컬 AI 는 Ollama 나 ComfyUI 의 ${esc(S.srv?.llm?.['글'] || 'Qwen3.8 27B')} 이고, 1~2분 걸립니다.</p>`,
  people: n => head(n, '나오는 사람입니다. 얼굴을 정하면 모든 화면에 같은 얼굴이 나옵니다.') + (n.data.list || []).map((p, i) => { const f = portraitOf(p), j = job('face', p.id), C = S.results.filter(r => r.kind === 'face' && r.sid === p.id).slice(-6).reverse(); return `<div class="box"><div class="who" style="margin-bottom:10px"><div class="mug big">${f ? `<img src="${f}" alt="">` : '<i></i>'}</div><div><b>${esc(p.name || p.id)}</b><span class="hint">${p.front ? '정한 얼굴' : '아직 얼굴을 정하지 않았습니다'}</span><div class="row tight">${file('사진 첨부', `data-face="${p.id}"`)}${j ? '' : btn('run-face', C.length ? '다시 만들기' : '얼굴 만들기', 'sm', {who: p.id})}</div></div></div>${j ? jobBox(j) : ''}
    ${C.length && !j ? `<div class="three" style="margin-bottom:10px">${C.map(r => `<button class="cand faces ${r.file === p.pic ? 'on' : ''}" data-act="pick-face" data-who="${p.id}" data-file="${esc(r.file)}">${r.file === p.pic ? '<u>정함</u>' : ''}<img src="${url(r.file)}" alt="얼굴 후보"></button>`).join('')}</div>` : ''}
    <div class="two">${field('이름', `list.${i}.name`, p.name)}<label class="f">키 (m)<input type="number" step="0.01" min="0.3" max="12" data-num data-bind="list.${i}.height" value="${p.height || 1.7}"></label></div>
    <div class="row" style="margin-bottom:10px"><div class="seg small">${[['f', '여'], ['m', '남']].map(([k, t]) => `<button class="${p.sex === k ? 'on' : ''}" data-act="set" data-path="list.${i}.sex" data-v="${k}">${t}</button>`).join('')}</div><div class="seg small">${[['adult', '어른'], ['child', '아이']].map(([k, t]) => `<button class="${(p.body || 'adult') === k ? 'on' : ''}" data-act="set" data-path="list.${i}.body" data-v="${k}">${t}</button>`).join('')}</div><span class="grow"></span><button class="ghost" data-act="del-person" data-i="${i}">빼기</button></div>
    ${area('겉모습 (영어로 쓰면 그림이 더 정확합니다)', `list.${i}.look`, p.look, 'placeholder="예: a Korean woman of about thirty, short black hair, mustard-yellow coat, blue jeans, brown boots"')}${field('부르는 말 (영어)', `list.${i}.word`, p.word, 'placeholder="woman"')}</div>`; }).join('') + btn('add-person', '인물 더하기', 'wide'),
  plan: n => {
    const d = n.data, ids = people(), ok = S.st && d.shots.every(s => st(s.id).shots === '');
    return head(n, '화면마다 무엇이 보이고 왜 그렇게 찍는지입니다. 승인하면 이대로 만듭니다.') + `<div class="row">${S.asking.plan ? pill('쓰는 중', 'run') : btn('claude', 'Claude 에게 맡기기', 'sm') + btn('ai-plan', '로컬 AI 초안', 'sm')}</div>${S.g.by?.who ? `<p class="hint">지금 연출안: ${esc(S.g.by.who)}</p>` : ''}${(S.g.by?.notes || []).length ? `<div class="box">${S.g.by.notes.map(x => `<div class="hint">${esc(x)}</div>`).join('')}</div>` : ''}
    <h3>샷 표<span class="r hint">모두 ${mins(total())}</span></h3>
    ${d.shots.map((s, i) => `<details class="shotcard" ${S.openShot === i ? 'open' : ''} data-shot="${i}"><summary><b>${s.id}</b><span>${esc(s.see || '무엇이 보이는지 적어 주세요')}</span><em class="hint">${s.sec}초</em></summary><div>
      <div class="line2" style="margin-bottom:10px"><span class="hint">길이</span>${secOf(s, i)}</div>
      <label class="f">나오는 사람</label><div class="picks" style="margin:-6px 0 10px">${ids.map(p => `<button class="${s.who.includes(p.id) ? 'on' : ''}" data-act="who" data-i="${i}" data-w="${p.id}">${esc(p.name || p.id)}</button>`).join('') || '<span class="hint">인물 노드에 사람을 더하면 고를 수 있습니다</span>'}</div>
      ${area('관객이 보는 것', `shots.${i}.see`, s.see)}${field('그래서 알게 되는 것', `shots.${i}.know`, s.know)}${field('느낌', `shots.${i}.feel`, s.feel)}${field('왜 이 구도인가', `shots.${i}.why`, s.why)}
      ${area('이 화면에서 일어나는 일 (영어)', `shots.${i}.act`, s.act)}${field('자세와 표정 (영어)', `shots.${i}.pose`, s.pose, 'placeholder="예: a: jaw tight; b: head down -> glaring up" title="사람마다 a: … ; b: … 로 적습니다. 화면이 끝날 때 달라지면 화살표(->) 뒤에 적습니다"')}${field('장소 (영어)', `shots.${i}.place`, typeof s.place === 'string' ? s.place : Object.values(s.place || {}).join('; '))}${field('빛 (영어)', `shots.${i}.light`, typeof s.light === 'string' ? s.light : Object.values(s.light || {}).join('; '))}${field('나는 소리 (영어)', `shots.${i}.sound`, s.sound)}</div></details>`).join('')}
    ${ok ? '<div class="box green">샷 표를 승인했습니다. 길이나 내용을 바꾸면 다시 승인합니다.</div>' : `<div class="box amber"><p style="margin-top:0">이 샷 표로 레퍼런스와 BLOCKOUT 을 만듭니다. 이야기의 차례와 길이가 맞나요?</p>${btn('approve-plan', '샷 표 승인', 'main wide')}</div>`}`;
  },
  ref: n => {
    const d = n.data, k = d.kind, one = shotsUsing(n)[0], q = d.search || '', ask = S.asking[n.id];
    const lead = {motion: '따라 할 움직임입니다. 글로 부탁하면 동작 보관함에서 찾아 넣고, 없으면 Mixamo 에서 찾을 말을 알려 드립니다.', face: '따라 할 표정입니다. 글로 적거나 얼굴이 크게 나온 캡처를 넣어 주세요.', camera: '따라 할 구도와 카메라 움직임입니다. 글로 적거나 영화, 광고, 사진의 한 장면을 캡처해 주세요.', place: '장소의 모습입니다. 글로 적거나 사진을 넣어 주세요.'}[k];
    return head(n, lead) + `${area('글로 부탁하기', 'say', d.say, `data-tell placeholder="${ASKS[k]}"`)}<div class="row" style="margin-bottom:12px">${ask === 'say' ? pill('읽는 중', 'run') : btn('tell', '이대로 부탁하기', (d.say || '').trim() && d.said !== d.say.trim() ? 'main' : '', {id: n.id}, !(d.say || '').trim())}${d.ko ? `<span class="hint grow">이렇게 이해했습니다: ${esc(d.ko)}</span>` : ''}</div>` +
      d.items.map((i, x) => `${i.clip ? `<video src="${url(i.clip)}" poster="${url(i.pic)}" muted loop autoplay playsinline style="aspect-ratio:1;max-height:250px;margin-bottom:6px"></video>` : tube(i.link) ? `<iframe src="https://www.youtube-nocookie.com/embed/${tube(i.link)}${from(i.link)}" title="참고 영상" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe><p class="hint">원하는 장면에서 멈추고 Win+Shift+S 로 캡처한 뒤, 여기에 Ctrl+V 로 붙여 주세요.</p>` : ''}<div class="item">${thumbOf(i) ? `<img src="${thumbOf(i)}" alt="">` : ''}<div class="grow"><b title="${esc(i.name || i.link)}">${esc(i.name || i.link)}</b>${i.kind === 'clip' ? `<div class="row hint">볼 순간 <input type="number" step="0.1" min="0" data-num data-bind="items.${x}.at" value="${i.at ?? ''}" style="width:74px;padding:3px 6px" aria-label="볼 순간(초)">초</div>` : i.kind === 'move' ? `<div class="row hint">기준 이미지에 쓸 순간 <input type="number" step="0.1" min="0" max="${i.sec || 60}" data-num data-pose="${x}" data-bind="items.${x}.at" value="${i.at ?? ''}" style="width:70px;padding:3px 6px" aria-label="기준 이미지에 쓸 순간(초)">초${i.sec ? ` / ${i.sec}초` : ''}</div><span class="hint">BLOCKOUT 의 사람이 이대로 움직입니다</span>` : i.kind === 'link' ? `<a class="hint" href="${esc(i.link)}" target="_blank" rel="noreferrer" style="color:var(--amber)">새 창에서 열기</a>` : ''}</div><button class="ghost" data-act="del-item" data-i="${x}">빼기</button></div>`).join('') +
      `<label class="drop" tabindex="0"><b>파일 첨부</b><span>누르거나, 여기에 놓거나, 붙여 넣기(Ctrl+V) · ${k === 'motion' ? '그림, 영상, fbx' : '그림, 영상'}</span><input type="file" hidden data-up accept="image/*,video/*${k === 'motion' ? ',.fbx,.bvh' : ''}" multiple></label>
      <div class="row" style="margin-bottom:12px"><input class="grow" type="text" id="linkin" placeholder="영상 주소 붙여 넣기" aria-label="영상 주소"><button class="btn sm" data-act="add-link">더하기</button></div>
      ${d.items.some(i => i.kind === 'pic' || i.kind === 'clip') ? `<div class="row" style="margin-bottom:10px">${ask ? pill('AI 가 보는 중', 'run') : btn('read', {motion: '동작을 글로 옮기기', face: '표정을 글로 옮기기', camera: '구도 읽어서 카메라에 넣기', place: '장소와 빛을 글로 옮기기'}[k], 'sm')}</div>` : ''}` +
      (k === 'motion' ? `<div class="box"><b>동작 보관함</b><p class="hint">한 번 받은 동작은 여기에 모여 모든 작품에서 씁니다.</p><div class="chips">${(S.srv?.shelf || []).map(x => `<button data-act="shelf" data-name="${esc(x)}">${esc(x)}</button>`).join('') || '<span class="hint">아직 비어 있습니다</span>'}</div>
        ${S.me.host ? `<b>Mixamo 에서 찾기</b><p class="hint">영어 낱말로 찾습니다. 받을 때 인물은 X Bot, 설정은 그대로 두면 됩니다.</p><div class="row"><input class="grow" type="text" data-bind="search" value="${esc(q)}" placeholder="cross punch" aria-label="찾을 동작"><button class="btn" data-act="mixamo" data-id="${n.id}">찾기</button></div>
      <div class="row" style="margin-top:8px">${btn('downloads', '받아 둔 파일 가져오기', 'sm')}</div>${S.watch?.id === n.id ? '<p class="hint" style="color:var(--amber)">내려받기를 기다리는 중입니다. 받으면 저절로 이 노드에 들어옵니다.</p>' : '<p class="hint">찾기를 누르고 거기서 내려받으면, 파일이 저절로 이 노드에 들어옵니다.</p>'}<div id="dl"></div>` : ''}</div>` : '') +
      (k === 'camera' ? '' : `<details class="more"><summary>모델에 넘기는 글 (영어)</summary>${area({motion: '동작', face: '표정', place: '장소'}[k], 'text', d.text)}${k === 'place' ? field('빛', 'light', d.light) : ''}</details>`) +
      `<label class="check"><input type="checkbox" data-bind="ai" ${d.ai ? 'checked' : ''}><span>비어 있으면 연출안대로 하기</span></label>
      <h3>쓰는 화면</h3><div class="picks">${plan().shots.map(s => `<button class="${shotsUsing(n).includes(s.id) ? 'on' : ''}" data-act="use" data-sid="${s.id}">${s.id}</button>`).join('')}</div>
      <p class="hint" style="margin-top:14px">동작, 표정, 구도, 분위기만 가져옵니다. 배우의 얼굴, 캐릭터, 상표는 옮기지 않습니다.</p>`;
  },
  look: n => {
    const sid = n.data.sid, s = st(sid), C = S.results.filter(r => r.kind === 'look' && r.sid === sid).reverse(), j = job('look', sid);
    return head(n, '이 화면이 어떤 모습이 될지 정하는 한 장입니다. 실사 사진의 빛과 색을 이 그림에 맞춥니다.') +
      (s.looked ? `<img class="pic" src="${url(`out/look/${sid}-look.png`)}" alt="정한 기준 이미지"><p class="hint">지금 정한 기준 이미지</p>` : '') + (j ? jobBox(j) : `${S.claude ? area('글로 부탁하기', 'say', n.data.say, 'placeholder="예: 선글라스는 빼고, 더 어둡게"') : ''}<div class="row">${btn('run-look', C.length ? '두 장 더 그리기' : '기준 이미지 만들기', C.length ? '' : 'main', {sid})}${s.look === '' && !s.looked ? '' : s.looked ? '' : btn('skip-look', '없이 진행', 'sm')}</div>${drawer(sid)}`) +
      (C.length ? `<h3>후보</h3><div class="two">${C.map((r, i) => `<div><button class="cand" data-act="see-look" data-sid="${sid}" title="크게 보고 고르기"><u>${C.length - i}번</u><img src="${url(r.file)}" alt="후보"></button>${r.say ? `<span class="hint">${esc(r.say)}</span>` : ''}</div>`).join('')}</div>` : '') +
      `<h3>직접 찾은 그림으로</h3><label class="drop" tabindex="0"><b>파일 첨부</b><span>누르거나, 여기에 놓거나, 붙여 넣기(Ctrl+V). 이 그림을 기준으로 삼습니다</span><input type="file" hidden data-own accept="image/*"></label>`;
  },
  block: n => {
    const sid = n.data.sid, s = st(sid), j = job('block', sid), bad = (s.bad || []), live = S.live.on && !S.live.real && S.live.pid === S.pid && S.live.sid === sid;
    const say = `<div class="box amber"><b>검수해 주세요</b>${['동작: 움직임과 힘이 맞는지', '구도와 크기: 보여야 할 것이 다 보이는지', '카메라: 움직임과 빠르기가 맞는지', '길이: ' + (shot(sid)?.sec || '') + '초가 알맞은지'].map(t => `<label class="check"><input type="checkbox" data-look4><span>${t}</span></label>`).join('')}
        <label class="f">남길 말 (안 적어도 됩니다)<input type="text" id="said" placeholder="예: 좋아요. 이대로 실사로 만들어 주세요"></label>${btn('approve-block', '승인하고 실사로', 'ok wide', {sid})}<p class="hint" style="margin-top:8px">고칠 곳이 있으면 ${s.real ? 'Blender 에서 고치고 저장하세요. 결과가 저절로 바뀝니다.' : '아래 무대를 고치고 다시 지으세요.'}</p></div>`;
    if (s.real) return head(n, '실제 Blender 에서 만든 결과를 그대로 보여 줍니다.') + realPanel(n, s, j) + (s.built && !s.stale && !j ? s.block === '' ? '<div class="box green">승인했습니다. Blender 에서 동작이나 카메라를 바꿔 저장하면 다시 검수합니다.</div>' : say : '');
    if (S.me.host && !S.desk?.recent?.length) loadDesk(true);
    const doll = s.built || S.doll;
    if (!s.built && !j) return head(n, 'BLOCKOUT 은 실제 Blender 에서 만들고, 여기에는 그 결과가 그대로 나옵니다.') + (S.me.host ? pickPanel(sid, s) : '<p class="hint">스튜디오를 켜 둔 컴퓨터에서 Blender 파일을 이으면 여기에 나옵니다.</p>') +
      `<details class="fold" ${doll ? 'open' : ''} data-doll><summary>인형으로 자리만 잡아 보기</summary><p class="hint">Blender 파일이 없을 때, 단순한 인형으로 자리와 카메라만 빠르게 봅니다. 움직임의 완성도는 실제 Blender 에서 만든 것보다 낮습니다.</p>${stageBox(n)}${s.look === '' ? '' : '<p class="warn">기준 이미지를 정하면 지을 수 있습니다.</p>'}<div class="row" style="margin-top:12px">${btn('run-block', '인형으로 짓기', '', {sid}, s.look !== '')}</div></details>`;
    return head(n, '인형으로 자리와 카메라만 잡아 본 것입니다.') + (S.me.host && !j ? `<details class="fold" data-choose ${S.choose === sid ? 'open' : ''}><summary>실제 Blender 에서 만든 것으로 바꾸기</summary>${pickPanel(sid, s)}</details>` : '') + (live ? `<div class="livebox wide"><img data-live data-orbit alt="Blender 화면" draggable="false"><span class="tag">Blender 화면</span></div>${liveBar()}${S.me.host ? `<div class="row tight" style="margin:6px 0 12px">${btn('live-here', '오른쪽에서 보는 각도로 카메라 놓기', 'sm')}${btn('live-do', '밖에서 본 자리로', 'sm', {do: 'outside'})}</div><p class="hint">오른쪽 반을 끌면 돌려 보고, 휠로 가까이 봅니다. 이 컴퓨터에 열린 진짜 Blender 창의 화면입니다.</p>` : ''}` : s.built ? `<div class="row" style="margin-bottom:10px">${btn('live', 'Blender 화면 함께 보기', '', {sid})}</div>` : '') +
      (s.preview ? `<video src="${url(s.preview)}" controls loop muted playsinline preload="metadata"></video><div class="two" style="margin:8px 0">${s.looked ? `<div><img class="pic" src="${url(`out/look/${sid}-look.png`)}" alt=""><span class="hint">기준 이미지</span></div>` : ''}${s.blocks[0] ? `<div><img class="pic" src="${url(s.blocks[0])}" alt=""><span class="hint">BLOCKOUT 첫 장면</span></div>` : ''}</div>` : '') +
      (bad.length ? `<div class="box">${bad.map(b => `<div class="${/^알림/.test(b) ? 'hint' : 'warn'}">${esc(b)}</div>`).join('')}</div>` : '') + (j ? jobBox(j) : '') +
      (s.built && !s.stale && !j ? s.block === '' ? '<div class="box green">승인했습니다. 자리나 카메라를 바꾸면 다시 검수합니다.</div>' : say : '') +
      `<h3>무대 (위에서 본 모습, 한 칸 1 m)<span class="r">${plan().shots[0]?.id !== sid ? btn('copy-stage', '앞 화면에서 가져오기', 'sm') : ''}</span></h3>${stageBox(n)}${s.looked ? S.asking[n.id] ? pill('AI 가 구도를 보는 중', 'run') : btn('read-look', '기준 이미지의 구도를 카메라에 넣기', 'sm', {sid}) : ''}
      ${s.look === '' ? '' : '<p class="warn">기준 이미지를 정하면 지을 수 있습니다.</p>'}<div class="row" style="margin-top:12px">${btn('run-block', '인형 다시 짓기', s.built && !s.stale ? '' : 'main', {sid}, !!j || s.look !== '')}${s.built && S.me.host ? btn('blender', '파일을 Blender 로 열기') : ''}</div>`;
  },
  real: n => {
    const sid = n.data.sid, s = st(sid), e = engineOf(n), C = clips(sid).reverse(), ok = s.block === '' && s.built && !s.stale, j = job('photo', sid) || job('video', sid), q = qualityOf(n), ph = Object.entries(s.photos || {}), have = ph.length && ph.every(p => p[1]) && !s.photos_old, m = modelOf(e), long = tooLong(m, sid), now = shotsOf(sid);
    const past = k => S.results.filter(r => r.kind === 'photo' && r.sid === sid && r.key === k && r.file !== now[k]?.file).slice(-3);
    return head(n, '승인한 BLOCKOUT 의 구도와 움직임을 따라 실사로 만듭니다.') +
      `<h3>무엇으로 만들까요</h3>${ways(e, n.id)}${isLocal(e) ? `<div style="margin-top:8px">${picker(e, n)}</div>` : ''}
      <div class="box" style="margin-top:10px"><b>${esc(m?.name || engName(e))}</b><p class="hint" style="margin:4px 0">${esc(m?.about || '')}</p><div class="tags">${m ? [m.follow ? 'BLOCKOUT 을 따라감' : '사이의 움직임은 모델이 만듦', m.sound ? '소리까지 한 번에' : '소리는 따로 만들어 붙임', m.most ? `한 화면 ${m.most}초까지` : '길이 제한 없음'].map(t => `<span>${t}</span>`).join('') : ''}</div><p class="hint" style="margin:6px 0 0">이용 조건: ${esc(m?.terms || '')}</p>${m && !m.ok ? `<p class="warn">서버에 없는 파일: ${esc(m.lost.join(', '))}</p>` : ''}${long ? `<p class="warn">이 화면에는 쓸 수 없습니다(${whyNot(m, sid)}). ComfyUI 를 고르거나 화면을 바꿔 주세요.</p>` : ''}</div>` +
      (m?.permit ? `<div class="box ${S.srv?.h3_ok ? '' : 'amber'}"><b>사용 허가가 필요한 모델입니다</b><p>MiniMax H3 의 라이선스는 한국을 제외합니다. 상업용이 아닌 성능 시험도 해당합니다. <a href="${esc(S.srv?.form || '#')}" target="_blank" rel="noreferrer" style="color:var(--amber)">MiniMax 신청 양식</a>에서 허가를 받은 뒤 표시해 주세요.</p>${S.me.host ? `<label class="check"><input type="checkbox" data-h3 ${S.srv?.h3_ok ? 'checked' : ''}><span>MiniMax 의 사용 허가를 받았습니다</span></label>` : ''}</div>` : '') + (isLocal(e) && S.me.host ? `<div class="row">${file('내 워크플로우 더하기', 'data-flow', 'sm', '.json')}<span class="hint">ComfyUI 에서 '내보내기(API)' 로 저장한 파일</span></div>` : '') +
      `<h3>화질</h3><div class="seg full">${[['final', '본편'], ['draft', '빠른 초안']].map(([k, t]) => `<button class="${k === q ? 'on' : ''}" data-act="quality" data-id="${n.id}" data-v="${k}">${t}</button>`).join('')}</div><p class="hint" style="margin-top:6px">${q === 'draft' ? '움직임과 분위기를 빨리 봅니다. 화질이 낮아 완성본으로는 쓰지 않습니다.' : '크고 또렷하게 만듭니다. 3초 화면에 사진 5분, 영상 10분쯤.'}</p>
      <h3>1. 사진</h3>${ph.some(p => p[1]) ? `<div class="two">${ph.map(([k, p]) => !p ? `<div class="box" style="margin:0"><span class="hint">끝 장면은 아직 없습니다. ${m && !m.follow ? '이 모델은 BLOCKOUT 을 따라가지 않아 끝 사진도 씁니다.' : ''}</span></div>` : `<div><img class="pic" src="${url(p)}" alt=""><span class="hint">${{first: '첫', last: '끝'}[k] || '가운데'} 장면${now[sid + '_' + k]?.seen ? ` · AI ${now[sid + '_' + k].seen.score}점` : ''}</span>${past(sid + '_' + k).length ? `<div class="row tight">${past(sid + '_' + k).map(r => `<button class="tiny" data-act="old-photo" data-sid="${sid}" data-key="${r.key}" data-file="${esc(r.file)}" title="이 사진으로 되돌리기"><img src="${url(r.file)}" alt="앞서 그린 사진"></button>`).join('')}</div>` : ''}</div>`).join('')}</div>${s.photos_old ? '<p class="warn">글이나 BLOCKOUT 이 바뀌었습니다. 사진을 다시 만들어 주세요.</p>' : ''}${ph.length === 1 ? '<p class="hint">카메라가 움직이는 화면이라 첫 사진만 씁니다. 끝 사진을 따로 그리면 배경이 달라져서, 영상이 첫 사진에서 이어 그립니다.</p>' : ''}${seenOf(sid)}` : '<p class="hint">BLOCKOUT 의 자리 그대로 그리고, 기준 이미지의 빛을 입히고, 인물의 얼굴을 맞춘 뒤, AI 가 잘못을 살펴봅니다. 잘못이 크면 다시 그립니다.</p>'}
      <div class="row" style="margin-top:8px">${btn('run-photo', have ? '다시 그리기' : ph.some(p => p[1]) && !s.photos_old ? '빠진 사진 만들기' : '사진 만들기', have ? '' : 'main', {sid}, !ok || !!j)}${have && s.pics !== '' ? btn('approve-pics', '이 사진으로', 'ok', {sid}, !!j) : have ? pill('사진 승인됨', 'ok') : ''}</div>
      <h3>2. 영상</h3><div class="row">${btn('run-video', '영상 만들기', s.clip ? '' : 'main', {sid}, !ok || !have || s.pics !== '' || !!j || m && !m.ok || long || m?.permit && !S.srv?.h3_ok)}</div>${j ? '<div style="margin-top:10px">' + jobBox(j) + '</div>' : ''}${ok ? '' : '<p class="warn">BLOCKOUT 을 승인하면 만들 수 있습니다.</p>'}
      ${C.length ? `<h3>만든 것<span class="r">${C.length > 1 ? btn('compare', '나란히 견주기', 'sm', {sid}) : ''}</span></h3>${C.map(r => `<div class="box"><video src="${url(r.file)}" controls loop playsinline preload="metadata"></video><div class="row" style="margin-top:8px"><b>${esc(r.name || engName(r.engine))}</b><span class="hint grow">${r.quality === 'final' ? '본편' : '초안'} · ${mins(r.took)}</span>${btn('choose', '이것으로', 'sm', {sid, file: r.file})}</div>${(r.notes || []).map(x => `<div class="hint">${esc(x)}</div>`).join('')}</div>`).join('')}` : ''}`;
  },
  review: n => {
    const v = S.st?.review || {}, F = S.st?.fresh, left = plan().shots.filter(s => !st(s.id).clip);
    return head(n, '이어 붙인 완성본을 보고 다섯 가지를 하나씩 봅니다. 적은 말이 그대로 기록에 남습니다.') + (S.st?.film ? `<video src="${url(S.st.film)}" controls playsinline preload="metadata"></video>` : '') +
      (F ? `<h3>최종 검수${S.st.round ? ` (${S.st.round}판)` : ''}</h3><div class="five">${FIVE.map(([k, t, q]) => `<div><b>${t}</b><div>${(v[t] || []).length ? `<div class="box green" style="margin:0;padding:7px 10px">${esc(v[t].join(' / '))}</div>` : `<small>${q}</small><div class="row"><input class="grow" type="text" data-five="${k}" aria-label="${t}"><button class="btn sm" data-act="good" data-k="${k}">좋아요</button></div>`}</div></div>`).join('')}</div>
        ${FIVE.some(([, t]) => !(v[t] || []).length) ? `<div style="margin-top:12px">${btn('review', '검수 남기기', 'main wide')}</div>` : (S.st.next || []).length ? `<div class="box green" style="margin-top:12px">다음에 바꿀 것: ${esc(S.st.next.join(' / '))}</div>` : `<h3>다음에 바꿀 것</h3><label class="f">무엇을 어떻게 고칠지. 없으면 비워 두세요<input type="text" id="next" placeholder="예: s02 는 카메라를 멈춘다"></label>${btn('next', '남기기', 'main wide')}`}`
        : `<p class="hint">${left.length ? '남은 화면: ' + left.map(s => s.id).join(', ') : '모든 화면이 완성됐습니다.'}</p>${field('처음부터 끝까지 이어 깔 바탕 소리 (영어)', 'bed', n.data.bed ?? S.st?.air ?? '', 'placeholder="비워 두면 깔지 않습니다" title="비나 바람처럼 계속 나는 소리입니다. 화면마다 따로 만든 소리만 이으면 바뀔 때마다 비가 그친 것처럼 들립니다"')}${many()}${btn('run-join', '이어 붙이기', 'main wide', {}, !!left.length || !!job('join', ''))}`);
  },
};
let waiting = false;
function drawPanel(force) {
  const e = $('#panel'), n = S.g && node(S.sel[S.sel.length - 1]);
  if (!S.g) return;
  if (!force && S.press && e.contains(S.press)) { S.held = true; return; }
  if (!force && typing(e)) { waiting = true; return; }      // 적는 동안에는 바꾸지 않는다
  waiting = false;
  const h = n ? PANEL[n.type](n) : `<h2>${esc(S.g.title)}</h2><p class="lead">노드를 누르면 여기에서 고칩니다.</p><div class="box"><b>하는 법</b><p class="hint" style="margin-bottom:0">선을 이으려면 오른쪽 점에서 끌어 왼쪽 점에 놓습니다. 선을 누르고 Delete 를 누르면 끊어집니다.<br>빈 곳을 끌면 화면이 움직이고, 휠로 키웁니다.<br>캡처(Win+Shift+S)한 뒤 레퍼런스 노드를 누르고 Ctrl+V 하면 바로 들어갑니다.</p></div>`;
  if (e._html === h && !force) return;
  const top = e._id === n?.id ? e.scrollTop : 0;
  e.innerHTML = h; e._html = h; e._id = n?.id; e.scrollTop = top; paintLive();
}
$('#panel').addEventListener('focusout', () => setTimeout(() => waiting && drawPanel(), 60));

// ── 위에서 본 무대 ──
const VIEW = 11, HV = VIEW * .86;                                    // 가로로 담는 길이(m)
const stage = n => { const d = n.data, who = shot(d.sid)?.who || []; d.stage ||= {people: [], things: []};
  who.forEach((w, i) => { if (!d.stage.people.some(p => p.who === w)) d.stage.people.push({who: w, x: r2((i - (who.length - 1) / 2) * 1.2), y: 0, yaw: 0, do: 'auto'}); });
  return {people: d.stage.people.filter(p => who.includes(p.who)), things: d.stage.things, camera: d.camera ||= {...(shot(d.sid)?.camera || {})}}; };
function lensSpot(n) {                                               // 샷 표의 카메라 값 → 카메라가 설 자리(stage.py 의 계산과 같다)
  const {people: M, camera: c} = stage(n), [W, H] = {'9:16': [9, 16], '1:1': [1, 1]}[plan().ratio] || [1920, 1056];
  if (c.mode === 'free' && c.eye) return {x: c.eye[0], y: c.eye[1], to: c.look, lens: c.lens || 35, z: c.eye[2]};
  if (!M.length) return {x: 0, y: -7, to: [0, 0], lens: c.lens || 28, z: 1.6};
  const on = c.on === 'all' ? M : [M.find(p => p.who === c.on) || M[0]], P0 = people().find(p => p.id === on[0].who) || {}, tall = +P0.height || 1.7, hd = tall / (P0.body === 'child' ? 6 : 7.5);
  const [, k, base] = SIZE[c.size || 'medium'], lens = +c.lens || base, sen = 36 * H / W;
  let span = k * (['close', 'chest', 'medium'].includes(c.size || 'medium') ? hd : tall);
  if (on.length > 1) { let far = 0; for (const a of on) for (const b of on) far = Math.max(far, Math.hypot(a.x - b.x, a.y - b.y)); span = Math.max(span, (far + 3 * hd) / .8 * H / W); }
  const dist = lens * span / sen, mx = on.reduce((a, p) => a + p.x, 0) / on.length, my = on.reduce((a, p) => a + p.y, 0) / on.length, t = rad(on[0].yaw + (c.side ?? -30));
  return {x: mx + Math.sin(t) * dist, y: my - Math.cos(t) * dist, to: [mx, my], lens, z: tall * .93 + (+c.up || 0)};
}
function stageSvg(n) {
  const {people: M, things: T} = stage(n), v = n.data.eyeing ||= {x: 0, y: -0.6, k: 1}, u = 400 / VIEW * v.k, X = x => 200 + (x - v.x) * u, Y = y => 172 - (y - v.y) * u, sel = S.obj, L = lensSpot(n);
  let h = '';
  const g = 200 / u + 1;
  for (let i = Math.floor(v.x - g); i <= v.x + g; i++) h += `<line class="${i ? 'g' : 'g0'}" x1="${X(i)}" x2="${X(i)}" y1="0" y2="344"/>`;
  for (let i = Math.floor(v.y - g); i <= v.y + g; i++) h += `<line class="${i ? 'g' : 'g0'}" y1="${Y(i)}" y2="${Y(i)}" x1="0" x2="400"/>`;
  for (const t of T) { const w = Math.max(5, t.w * u), d = Math.max(5, t.d * u); h += `<g class="thing ${sel === t.id ? 'sel' : ''}" data-obj="${t.id}" transform="translate(${X(t.x)} ${Y(t.y)}) rotate(${-t.yaw || 0})">${['cyl', 'ball', 'tree', 'lamp'].includes(t.kind) ? `<ellipse rx="${w / 2}" ry="${d / 2}"/>` : `<rect x="${-w / 2}" y="${-d / 2}" width="${w}" height="${d}" rx="2"/>`}</g><text x="${X(t.x)}" y="${Y(t.y) + 4}">${esc(THINGS[t.kind][0])}</text>`; }
  const a = Math.atan2(-(L.to[1] - L.y), L.to[0] - L.x), W = plan().ratio === '9:16' ? .36 : .5, f = Math.atan(36 * W / L.lens * (W === .5 ? 1 : 1.39)), R = 2000, cx = X(L.x), cy = Y(L.y);
  h += `<path class="cone" d="M${cx} ${cy}L${cx + Math.cos(a - f) * R} ${cy + Math.sin(a - f) * R}L${cx + Math.cos(a + f) * R} ${cy + Math.sin(a + f) * R}Z"/>`;
  for (const p of M) { const q = people().find(x => x.id === p.who) || {}, r = Math.max(8, .24 * u), dx = Math.sin(rad(p.yaw)), dy = Math.cos(rad(p.yaw));
    if (p.do === 'walk') { const go = +p.go || 2; h += `<path class="way" d="M${X(p.x)} ${Y(p.y)}L${X(p.x + dx * go)} ${Y(p.y - dy * go)}"/>`; }
    h += `<g class="who ${sel === p.who ? 'sel' : ''}" data-obj="${p.who}"><circle cx="${X(p.x)}" cy="${Y(p.y)}" r="${r}"/><path d="M${X(p.x) + dx * r * 1.7} ${Y(p.y) + dy * r * 1.7}l${-dx * r * .9 - dy * r * .55} ${-dy * r * .9 + dx * r * .55}l${dy * r * 1.1} ${-dx * r * 1.1}z"/></g><text x="${X(p.x)}" y="${M.indexOf(p) % 2 ? Y(p.y) + r * 1.7 + 14 : Y(p.y) - r * 1.7 - 5}">${esc(q.name || p.who)}</text>`;
    if (sel === p.who) h += `<circle class="turn" data-turn="${p.who}" cx="${X(p.x) + dx * (r + 22)}" cy="${Y(p.y) + dy * (r + 22)}" r="7"/>`; }
  const ex = clamp(cx, 14, 386), ey = clamp(cy, 14, 330);
  h += `<g class="cam ${sel === 'cam' ? 'sel' : ''}" data-obj="cam" transform="translate(${ex} ${ey}) rotate(${a * 180 / Math.PI})"><circle r="17" fill="transparent"/><path class="b" d="M-11-8h15v16h-15zM5-4l8-5v18l-8-5z"/></g>`;
  return h;
}
function stageBox(n) {
  const {people: M, things: T, camera: c} = stage(n), sel = S.obj, p = M.find(x => x.who === sel), t = T.find(x => x.id === sel), ip = p && n.data.stage.people.indexOf(p), it = t && T.indexOf(t);
  const fbx = [...new Set(ofType('ref').filter(x => x.data.kind === 'motion').flatMap(x => x.data.items).filter(i => i.kind === 'move').map(i => i.file))];
  let h = `${M.length > 1 ? `<div class="chips">${[['face', '마주 보기'], ['side', '나란히'], ['line', '앞뒤로']].map(([k, v]) => `<button data-act="arrange" data-v="${k}">${v}</button>`).join('')}</div>` : ''}<div class="stage"><svg viewBox="0 0 400 344" data-stage="${n.id}">${stageSvg(n)}</svg><span class="tip">끌어서 옮기기 · 휠로 크게 · 노란 점으로 돌리기</span></div>
  <div class="chips" style="margin-top:8px"><button class="${sel === 'cam' ? 'on' : ''}" data-act="obj" data-o="cam">카메라</button>${M.map(q => `<button class="${sel === q.who ? 'on' : ''}" data-act="obj" data-o="${q.who}">${esc(people().find(x => x.id === q.who)?.name || q.who)}</button>`).join('')}${T.map(q => `<button class="${sel === q.id ? 'on' : ''}" data-act="obj" data-o="${q.id}">${THINGS[q.kind][0]}</button>`).join('')}</div>`;
  if (p) h += `<div class="box"><label class="f">하는 일<select data-bind="stage.people.${ip}.do" data-redraw>${Object.entries(DO).map(([k, v]) => `<option value="${k}" ${(p.do || 'auto') === k ? 'selected' : ''}>${v}</option>`).join('')}${fbx.map(f => `<option value="mocap:${esc(f)}" ${p.do === 'mocap' && p.file === f ? 'selected' : ''}>동작 파일: ${esc(f.replace(/^refs\/|\.\w+$/g, ''))}</option>`).join('')}</select></label>
    ${p.do === 'walk' ? rng('걷는 거리', `stage.people.${ip}.go`, p.go ?? 2, .5, 8, .1, ' m') : ''}${p.do === 'sit' ? rng('앉는 높이', `stage.people.${ip}.seat`, p.seat ?? .45, .2, .9, .05, ' m') : ''}
    ${p.do === 'mocap' || (p.do || 'auto') === 'auto' ? rng('시작', `stage.people.${ip}.start`, p.start ?? 0, 0, 5, .1, '초') + rng('빠르기', `stage.people.${ip}.speed`, p.speed ?? 1, .3, 2, .05, '배') + `<label class="check"><input type="checkbox" data-bind="stage.people.${ip}.mirror" ${p.mirror ? 'checked' : ''}><span>좌우 바꾸기</span></label><label class="check"><input type="checkbox" data-bind="stage.people.${ip}.loop" ${p.loop ? 'checked' : ''}><span>되풀이하기</span></label>` : ''}
    ${rng('보는 쪽', `stage.people.${ip}.yaw`, p.yaw || 0, -180, 180, 5, '°')}
    ${M.length > 1 ? `<label class="f">쳐다보는 사람<select data-bind="stage.people.${ip}.lookat"><option value="">없음</option>${M.filter(q => q.who !== p.who).map(q => `<option value="${q.who}" ${p.lookat === q.who ? 'selected' : ''}>${esc(people().find(x => x.id === q.who)?.name || q.who)}</option>`).join('')}</select></label>` : ''}</div>`;
  if (t) h += `<div class="box">${rng('가로', `stage.things.${it}.w`, t.w, .1, 20, .1, ' m')}${rng('깊이', `stage.things.${it}.d`, t.d, .1, 20, .1, ' m')}${rng('높이', `stage.things.${it}.h`, t.h, .1, 12, .1, ' m')}${rng('바닥에서', `stage.things.${it}.z`, t.z || 0, 0, 6, .1, ' m')}${rng('돌리기', `stage.things.${it}.yaw`, t.yaw || 0, -180, 180, 5, '°')}<button class="btn sm bad" data-act="del-thing" data-o="${t.id}">빼기</button></div>`;
  if (!p && !t) h += `<div class="box"><b>카메라</b><div class="chips" style="margin-top:8px">${Object.entries(SIZE).map(([k, v]) => `<button class="${c.mode !== 'free' && (c.size || 'medium') === k ? 'on' : ''}" data-act="cam-size" data-v="${k}">${v[0]}</button>`).join('')}${c.mode === 'free' ? '<button class="on" data-act="cam-size" data-v="">직접 놓음</button>' : ''}</div>
    ${M.length > 1 && c.mode !== 'free' ? `<div class="chips">${[...M.map(q => [q.who, people().find(x => x.id === q.who)?.name || q.who]), ['all', '모두']].map(([k, v]) => `<button class="${(c.on || M[0].who) === k ? 'on' : ''}" data-act="cam-on" data-v="${k}">${esc(v)}</button>`).join('')}</div>` : ''}
    ${c.mode === 'free' ? rng('카메라 높이', 'camera.eye.2', r2(c.eye[2]), .1, 12, .1, ' m') + rng('보는 높이', 'camera.look.2', r2(c.look[2]), 0, 6, .1, ' m') : rng('도는 각도', 'camera.side', c.side ?? -30, -180, 180, 5, '°') + rng('높낮이', 'camera.up', c.up ?? 0, -1.5, 4, .1, ' m')}
    ${rng('렌즈', 'camera.lens', c.lens || (c.mode === 'free' ? 35 : SIZE[c.size || 'medium'][2]), 14, 135, 1, ' mm')}
    <b style="display:block;margin:12px 0 6px">움직임</b>${rng('다가가기', 'camera.push', c.push ?? 0, -4, 4, .1, ' m')}${rng('옆으로', 'camera.slide', c.slide ?? 0, -4, 4, .1, ' m')}${rng('위로', 'camera.rise', c.rise ?? 0, -3, 4, .1, ' m')}${rng('둘레 돌기', 'camera.orbit', c.orbit ?? 0, -120, 120, 5, '°')}${rng('손떨림', 'camera.shake', c.shake ?? 0, 0, 2, .1)}</div>`;
  const walker = M.find(q => q.do === 'walk');
  return h + (walker ? `<div class="row" style="margin-bottom:8px">${btn('row', '걷는 길을 따라 줄지어 세우기', 'sm')}<select id="rowkind" style="width:auto">${['lamp', 'tree', 'cyl', 'box'].map(k => `<option value="${k}">${THINGS[k][0]}</option>`).join('')}</select></div>` : '') + `<div class="chips">${Object.entries(THINGS).map(([k, v]) => `<button data-act="add-thing" data-v="${k}">+ ${v[0]}</button>`).join('')}</div>`;
}

// ── 단추 ──
const need = (ok, text, id) => { if (!ok) { toast(text); if (id) select(id); throw null; } };
const current = () => node(S.sel[S.sel.length - 1]);
async function run(what, body) { await save(); const r = await P('run', {what, ...body}), at = what === 'face' ? ofType('people')[0] : what === 'join' ? ofType('review')[0] : forShot({look: 'look', block: 'block'}[what] || 'real', body.sid); if (at) { select(at.id); center(at.id); } S.jobs.push({id: r.job, kind: what, sid: body.sid || body.who || '', state: 'run', sec: 0, steps: [], title: ''}); drawAll(); }
async function approve(what, on, said) { await save(); await P('approve', {what, on, said}); await refresh(); }
const ACT = {
  home: () => home(), step: d => { const i = +d.i, T = plan().shots, pick = f => T.find(s => !f(st(s.id)))?.id || T[0]?.id; const id = [() => ofType('scenario')[0], () => ofType('plan')[0], () => refsOf(pick(s => s.refs === '')).motion[0], () => forShot('look', pick(s => s.look === '')), () => forShot('block', pick(s => s.block === '')), () => forShot('real', pick(s => s.clip)), () => ofType('review')[0]][i]()?.id; if (id) { select(id); center(id); } },
  open: d => { if (node(d.id)) { select(d.id); center(d.id); } }, shot: d => { S.openShot = +d.i; select(ofType('plan')[0].id); drawPanel(true); $(`[data-shot="${d.i}"]`)?.scrollIntoView({block: 'nearest'}); },
  fit: () => fit(), tidy: () => { mark(); delete S.g.hand; tidy(); drawNodes(); touch(); fit(); }, undo: () => { const u = S.undo.pop(); if (!u) return toast('되돌릴 것이 없습니다.'); Object.assign(S.g, JSON.parse(u)); S.sel = S.sel.filter(node); touch(); drawPanel(true); },
  set: d => { const n = current(); mark(); put(n.data, d.path, d.v); touch(); drawPanel(true); },
  'set-plan': d => { mark(); plan()[d.path] = d.v; touch(); drawPanel(true); }, 'shots-n': d => { mark(); setShots(plan().shots.length + +d.d); touch(); drawPanel(true); },
  'shot-sec': d => { const x = plan().shots[+d.i]; mark(); x.sec = clamp((+x.sec || 1) + +d.d, 1, 3600); touch(); drawPanel(true); }, evenly: () => { const v = clamp(Math.round(+$('#evenly').value) || 4, 1, 3600); mark(); for (const x of plan().shots) if (!st(x.id).real) x.sec = v; touch(); drawPanel(true); },
  'fit-total': () => { if (setTotal(+plan().total)) touch(); drawPanel(true); }, 'keep-total': () => { mark(); plan().total = total(); touch(); drawPanel(true); },
  quality: d => { node(d.id).data.quality = d.v; touch(); drawPanel(true); },
  engine: async d => {
    const e = d.e === 'local' ? (isLocal(engineOf(node(d.id))) ? engineOf(node(d.id)) : firstLocal()) : 'comfy';
    if (d.id) node(d.id).data.engine = e; else { S.g.engine = e; for (const n of ofType('real')) delete n.data.engine; }
    touch(); if (d.id) select(d.id); drawPanel(true);
  },
  claude: () => askClaude(), 'no-wait': () => { S.waiting = false; drawAll(); },
  copy: async (d, b) => { const t = $(d.from).value ?? $(d.from).textContent; await copyText(t); b.textContent = '복사했습니다'; if (d.wait) { S.waiting = true; drawAll(); } },
  'put-plan': async () => { const t = $('#answer').value.trim(); need(t, '받은 답을 붙여 넣어 주세요.'); mark(); await save(); const r = await P('plan', {text: t, by: 'Claude'}); $('#modal').hidden = true; await pull(); if (!r.notes.length) toast('연출안을 노드에 넣었습니다.', 'ok'); select(ofType('plan')[0].id); },
  'run-face': async d => { need(S.srv?.comfy, 'ComfyUI에 닿지 않아 그릴 수 없습니다. 사진을 첨부할 수는 있습니다.'); need(st(plan().shots[0].id).shots === '', '샷 표를 먼저 승인해 주세요.', ofType('plan')[0].id); need((people().find(p => p.id === d.who)?.look || '').trim(), '인물의 겉모습을 먼저 적어 주세요.', ofType('people')[0].id); await run('face', {who: d.who}); },
  'all-faces': async () => { for (const p of people().filter(p => !p.front && !job('face', p.id))) await ACT['run-face']({who: p.id}); }, 'no-face': () => { S.noface = true; drawAll(); },
  'pick-face': async d => { await save(); await P('face', {who: d.who, file: d.file}); toast('이 얼굴로 정했습니다.', 'ok'); await pull(); },
  tell: d => tellRef(node(d.id)),
  live: async d => { need(st(d.sid).built, 'BLOCKOUT 을 먼저 만들어 주세요.'); need(S.me.host, '스튜디오를 켜 둔 컴퓨터에서만 Blender 를 열 수 있습니다.'); toast('Blender 를 여는 중입니다. 5초쯤 걸립니다.'); if (S.me.live === false) { S.me.live = true; await api('/api/settings', {live: true}); } await showLive(d.sid); },
  'real-link': async d => { toast('Blender 파일을 읽고 결과를 그대로 가져옵니다. 5초 장면이면 1분쯤 걸립니다.'); await save(); const r = await P('real', {do: 'link', sid: d.sid, file: d.file}); S.live = r.live; if (r.live.on) watchLive(); await pull(); const n = forShot('block', d.sid); if (n) select(n.id); },
  'real-pick': async d => { toast('이 컴퓨터에 파일 고르는 창을 띄웠습니다.'); const r = await P('real', {do: 'pick', sid: d.sid}); if (r.file) await ACT['real-link']({sid: d.sid, file: r.file}); },
  'real-ask': async d => { await save(); const r = await P('claude?sid=' + d.sid); try { await navigator.clipboard.writeText(r.block); toast('부탁할 말을 복사했습니다. Claude 에게 붙여 넣어 보내면, 실제 Blender 에서 만들어 이 노드에 이어 줍니다.', 'ok'); } catch { $('#modal').innerHTML = `<div class="sheet" style="width:min(640px,94vw)"><h2>Claude 에게 부탁할 말<button class="ghost" data-act="close-modal">닫기</button></h2><textarea id="code" readonly rows="3">${esc(r.block)}</textarea><div class="row">${btn('copy', '복사', 'main', {from: '#code'})}</div></div>`; $('#modal').hidden = false; } },
  'real-choose': d => { S.choose = d.sid; const n = forShot('block', d.sid); select(n.id); center(n.id); drawPanel(true); },
  'real-show': async d => { S.me.live = true; const r = await showLive(d.sid); if (r && !r.on) { toast('이 파일이 Blender 에 열려 있지 않아 새로 엽니다. 10초쯤 걸립니다.'); await ACT['real-open'](d); } },
  'real-open': async d => { S.live = await P('real', {do: 'open', sid: d.sid}); if (S.live.on) watchLive(); drawAll(); drawPanel(true); }, 'real-front': d => ACT['real-open'](d),
  'real-do': async d => { S.live = await P('real', {do: d.do, sid: S.live.sid}); drawAll(); drawPanel(true); }, 'real-hide': async () => { S.live = await P('real', {do: 'hide'}); S.me.live = false; drawAll(); drawPanel(true); },
  'real-again': async d => { await P('real', {do: 'again', sid: d.sid}); await refresh(); }, 'real-now': async d => { toast('지금 Blender 에 있는 그대로 가져옵니다. 파일은 저장하지 않습니다.'); await P('real', {do: 'now', sid: d.sid}); await refresh(); }, 'real-folder': d => P('real', {do: 'folder', sid: d.sid}),
  'real-drop': async d => { if (!await ask('Blender 파일과의 연결을 끊을까요?', 'Blender 파일은 그대로 있습니다. 이 노드에서만 빠집니다.', '끊기')) return; await P('real', {do: 'drop', sid: d.sid}); S.live = {on: false}; await pull(); drawPanel(true); },
  'real-whole': async d => { await P('real', {do: 'whole', sid: d.sid}); await refresh(); },
  'real-split': async d => { await P('real', {do: 'split', sid: d.sid}); await pull(); tidySoon(); }, 'real-only': () => { S.only = !S.only; liveN = -1; drawPanel(true); },
  'real-big': () => { $('#modal').innerHTML = `<div class="sheet" style="width:min(1500px,96vw);max-width:96vw"><h2>실제 Blender 화면<button class="ghost" data-act="close-modal">닫기</button></h2><div class="livebox"><img data-live alt="실제 Blender 화면"></div><div style="height:8px"></div>${realBar()}</div>`; $('#modal').hidden = false; liveN = -1; paintLive(); },
  'start-real': async d => { const name = d.file.split(/[\\/]/).pop().replace(/\.blend$/i, ''), r = await api('/api/projects', {title: name, secs: [5]}); await open(r.id); await ACT['real-link']({sid: 's01', file: d.file}); },
  'live-do': d => P('blender', {do: d.do}), 'live-off': async () => { S.live = await P('blender', {do: 'close'}); S.me.live = false; await api('/api/settings', {live: false}); drawAll(); drawPanel(true); toast('Blender 화면을 닫았습니다. 다시 보려면 "Blender 화면 함께 보기"를 누르세요.'); },
  'live-here': async () => { const n = current(), c = await P('blender', {do: 'here'}); mark(); const s = stage(n).camera; for (const k of ['size', 'side', 'up', 'push', 'orbit', 'slide', 'rise', 'follow', 'aim']) delete s[k]; Object.assign(s, {mode: 'free', ...c}); touch(); drawPanel(true); toast('지금 보는 각도로 카메라를 놓았습니다. 다시 지으면 반영됩니다.', 'ok'); },
  many: async d => { const T = plan().shots.map(s => s.id).filter(id => { const x = st(id), ph = Object.values(x.photos || {}), have = ph.length && ph.every(Boolean) && !x.photos_old; return x.block === '' && x.built && !x.stale && !x.clip && !job('photo', id) && !job('video', id) && (d.what === 'photo' ? !have : have); }), late = d.what === 'video' ? T.filter(id => st(id).pics !== '') : [];
    if (late.length && !await ask('이 사진들로 영상을 만들까요?', `${late.join(', ')} 의 사진을 아직 승인하지 않으셨습니다. 이대로 승인하고 만듭니다.`, '승인하고 만들기')) return;
    if (late.length) await approve(['pics'], late, '이 사진들로 (웹앱에서 한 번에 승인)');
    await save(); const models = Object.fromEntries(T.map(id => [id, toModel(engineOf(forShot('real', id)))])); await P('run', {what: d.what, sids: T, models, quality: S.g.quality || 'final'}); toast(`${T.length}개를 차례로 만듭니다. 한 번에 둘씩 줄을 섭니다.`, 'ok'); await refresh(); },
  'old-photo': async d => { await P('photo', {sid: d.sid, key: d.key, file: d.file}); toast('이 사진으로 되돌렸습니다.', 'ok'); await refresh(); drawPanel(true); },
  shelf: async d => { const n = current(); addItem(n, await P('shelf', {name: d.name})); },
  share: () => shareBox(), 'share-new': async () => { const role = S.share?.role || 'edit'; if (await ask('새 링크로 바꿀까요?', '지금 링크와 들어가는 파일은 못 쓰게 되고, 들어와 있는 사람은 모두 나갑니다. GitHub 나 메신저에 적어 둔 링크도 새것으로 바꿔야 합니다.', '바꾸기')) S.share = await api('/api/share', {on: true, role, fresh: true}); shareBox(); drawTop(); }, 'share-turn': async d => { S.share = await api('/api/share', {on: d.on === '1', role: $('#role')?.value || 'edit'}); shareBox(); drawTop(); },
  'add-person': d => { const n = d.id ? node(d.id) : current(); if (d.id) select(d.id); mark(); const id = 'abcdefghijklmnop'.split('').find(x => !people().some(p => p.id === x)); n.data.list = [...(n.data.list || []), {id, name: '', word: '', sex: 'f', height: 1.65, body: 'adult', look: ''}]; touch(); drawPanel(true); },
  'del-person': d => { const n = current(); mark(); const [p] = n.data.list.splice(+d.i, 1); for (const s of plan().shots) s.who = s.who.filter(w => w !== p.id); touch(); drawPanel(true); },
  who: d => { const s = plan().shots[+d.i]; mark(); s.who = s.who.includes(d.w) ? s.who.filter(w => w !== d.w) : [...s.who, d.w]; S.openShot = +d.i; touch(); drawPanel(true); },
  use: d => { const n = current(), l = forShot('look', d.sid); if (!l) return; mark(); const i = S.g.links.findIndex(k => k.from === n.id && k.to === l.id); i >= 0 ? S.g.links.splice(i, 1) : link(n, 'ref', l, n.data.kind); touch(); },
  'approve-plan': async () => { const lack = plan().shots.filter(s => !s.see.trim() || !s.why.trim()); need(!lack.length, `${lack.map(s => s.id).join(', ')} 의 '보는 것'과 '왜 이 구도인가'를 채워 주세요.`, ofType('plan')[0].id); await approve(['shots'], [], '이 샷 표로 (웹앱에서 승인)'); toast('샷 표를 승인했습니다. 이제 레퍼런스를 넣어 주세요.', 'ok'); },
  'ai-plan': async () => { if (S.asking.plan) return; need(ofType('scenario').some(n => (n.data.text || '').trim()), '이야기를 먼저 써 주세요.', ofType('scenario')[0]?.id); const busy = plan().shots.some(s => s.see.trim()); if (busy && !await ask('연출안을 AI 초안으로 바꿀까요?', '지금 적혀 있는 샷 표와 무대가 바뀝니다. 되돌리기(Ctrl+Z)로 돌아올 수 있습니다.', '바꾸기')) return; S.asking.plan = true; drawAll(); drawPanel();
    try { await save(); mark(); await wait(await P('ai', {what: 'plan'})); await pull(); S.openShot = 0; select(ofType('plan')[0].id); } finally { delete S.asking.plan; drawAll(); drawPanel(true); } },
  mixamo: d => { const n = node(d.id), box = current()?.id === n.id && $('#panel [data-bind="search"]'), q = (box?.value || n.data.search || 'idle').trim(); n.data.search = q; touch(false); window.open('https://www.mixamo.com/#/?page=1&query=' + encodeURIComponent(q) + '&type=Motion%2CMotionPack', '_blank', 'noreferrer'); watchDown(n.id); },
  downloads: async () => { const r = await api('/api/downloads'); $('#dl').innerHTML = r.files.length ? '<div style="margin-top:8px">' + r.files.map(f => `<button class="shotline" style="padding:6px 4px" data-act="bring" data-name="${esc(f.name)}"><span style="flex:1">${esc(f.name)}</span><em>${f.ago < 3600 ? Math.round(f.ago / 60) + '분 전' : f.ago < 86400 ? Math.round(f.ago / 3600) + '시간 전' : Math.round(f.ago / 86400) + '일 전'}</em></button>`).join('') + '</div>' : '<p class="hint">다운로드 폴더에 동작 파일이 없습니다.</p>'; },
  bring: async d => { const n = current(), i = await P('bring', {name: d.name}); addItem(n, i); },
  'read-look': async d => { const n = forShot('block', d.sid); S.asking[n.id] = true; drawPanel(true); try { const r = await wait(await P('ai', {what: 'camera', file: `out/look/${d.sid}-look.png`})); mark(); n.data.camera = {...r.camera, on: n.data.camera?.on}; touch(); toast(`기준 이미지의 구도를 카메라에 넣었습니다: ${SIZE[r.camera.size][0]}, ${r.camera.side}°. 맞지 않으면 무대에서 고쳐 주세요.`, 'ok'); } finally { delete S.asking[n.id]; drawPanel(true); } },
  'add-link': () => { const n = current(), v = $('#linkin').value.trim(); if (!/^https?:\/\//.test(v)) return toast('http 로 시작하는 주소를 넣어 주세요.'); addItem(n, {link: v, name: v, kind: 'link'}); toast('주소는 기록으로 남습니다. 그림에 쓰려면 그 장면을 캡처해 함께 붙여 주세요.'); },
  'del-item': d => { mark(); current().data.items.splice(+d.i, 1); touch(); drawPanel(true); },
  read: async () => { const n = current(), d = n.data, i = d.items.find(x => x.kind === 'pic' || x.kind === 'clip'); S.asking[n.id] = true; drawAll(); drawPanel(true);
    try { const r = await wait(await P('ai', {what: d.kind, file: i.file, at: i.at})); mark(); if (r.ko || r.text) d.ko = r.ko || (d.kind === 'camera' ? r.text : ''); if (d.kind !== 'camera' && r.text) d.text = r.text; if (r.light) d.light = r.light; if (r.search && !d.search) d.search = r.search;
      if (r.camera) { const who = shotsUsing(n); for (const sid of who) { const b = forShot('block', sid); if (b) b.data.camera = {...r.camera, on: b.data.camera?.on}; } toast(`${who.join(', ')} 의 카메라에 넣었습니다: ${SIZE[r.camera.size][0]}, ${r.camera.side}°`, 'ok'); } touch(); } finally { delete S.asking[n.id]; drawAll(); drawPanel(true); } },
  'run-look': async d => { const sid = d.sid; need(st(sid).shots === '', '샷 표를 먼저 승인해 주세요.', ofType('plan')[0].id); need(S.srv?.comfy, 'ComfyUI에 닿지 않아 그릴 수 없습니다. 직접 찾은 그림을 넣을 수는 있습니다.'); await save(); await refresh();
    const lack = st(sid).lack || []; if (lack.length) { if (!await ask('비어 있는 칸이 있습니다', `${lack.join(', ')} 레퍼런스가 없습니다. 이 칸 없이 그릴까요?`, '없이 그리기')) return; const by = Object.fromEntries(Object.entries(KO).map(([k, v]) => [v, k])); (S.g.skip ||= {})[sid] = [...new Set([...(S.g.skip[sid] || []), ...lack.map(x => by[x])])]; S.dirty = true; await save(); }
    if (st(sid).refs !== '' || lack.length) await P('approve', {what: ['refs'], on: [sid], said: '이 레퍼런스로 기준 이미지 만들기를 누름 (웹앱)'}); await run('look', {sid, quick: !!d.quick}); },
  'call-claude': () => callClaude(),
  'keep-refs': async d => { const by = Object.fromEntries(Object.entries(KO).map(([k, v]) => [v, k])), lack = st(d.sid).lack || []; if (lack.length) { (S.g.skip ||= {})[d.sid] = [...new Set([...(S.g.skip[d.sid] || []), ...lack.map(x => by[x])])]; S.dirty = true; } await save(); await approve(['refs'], [d.sid], '레퍼런스를 바꿨지만 기준 이미지는 그대로 (웹앱에서 승인)'); },
  'see-look': d => { const C = S.results.filter(r => r.kind === 'look' && r.sid === d.sid), A = C.slice(-4); $('#modal').innerHTML = `<div class="sheet" role="dialog" aria-modal="true"><h2>${d.sid} 기준 이미지 고르기<button class="ghost" data-act="close-modal">닫기</button></h2><p class="hint">${esc(shot(d.sid)?.see || '')}</p><div class="cmp">${A.map(r => `<figure><img src="${url(r.file)}" alt="후보 ${C.indexOf(r) + 1}"><figcaption class="row"><b>${C.indexOf(r) + 1}번</b><span class="grow hint">${esc(r.say || '')}</span>${btn('pick-look', '이 그림으로', 'main sm', {sid: d.sid, file: r.file})}</figcaption></figure>`).join('')}</div></div>`; $('#modal').hidden = false; },
  'pick-look': async d => { $('#modal').hidden = true; await P('look', {sid: d.sid, file: d.file}); toast(`${d.sid} 의 기준 이미지를 정했습니다.`, 'ok'); await refresh(); },
  'approve-look': d => approve(['look'], [d.sid], '이 그림을 기준으로 (웹앱에서 승인)'),
  'skip-look': async () => { if (await ask('기준 이미지 없이 진행할까요?', '모든 화면에서 기준 이미지를 건너뜁니다. 실사의 재질과 빛은 글로만 정해집니다.', '없이 진행')) await approve(['look'], ['any'], '기준 이미지는 건너뜀 (웹앱)'); },
  'run-block': async d => { stage(forShot('block', d.sid)); S.dirty = true; await save(); await refresh(); if (st(d.sid).refs !== '') { const by = Object.fromEntries(Object.entries(KO).map(([k, v]) => [v, k])); const lack = st(d.sid).lack || []; if (lack.length) { (S.g.skip ||= {})[d.sid] = [...new Set([...(S.g.skip[d.sid] || []), ...lack.map(x => by[x])])]; S.dirty = true; await save(); } await P('approve', {what: ['refs'], on: [d.sid], said: '이 레퍼런스로 BLOCKOUT 만들기를 누름 (웹앱)'}); } await run('block', {sid: d.sid}); },
  'approve-block': async d => { const box = $$('[data-look4]'); need(!box.length || box.every(b => b.checked), '네 가지를 모두 보고 표시해 주세요.'); if (!box.length) { select(forShot('block', d.sid).id); center(forShot('block', d.sid).id); return toast('오른쪽에서 네 가지를 보고 승인해 주세요.'); } await approve(['block'], [d.sid], $('#said')?.value.trim() || '승인 (웹앱에서 네 가지를 보고 누름)'); toast(`${d.sid} 의 BLOCKOUT 을 승인했습니다. 이제 실사로 만들 수 있습니다.`, 'ok'); const n = forShot('real', d.sid); if (n) { select(n.id); center(n.id); } },
  'copy-stage': () => { const n = current(), T = plan().shots, b = forShot('block', T[T.findIndex(s => s.id === n.data.sid) - 1]?.id); if (!b) return; mark(); const f = stage(b); n.data.stage = {people: JSON.parse(JSON.stringify(b.data.stage.people)), things: JSON.parse(JSON.stringify(f.things))}; touch(); drawPanel(true); toast('사람 자리와 물건을 가져왔습니다. 카메라는 그대로입니다.'); },
  obj: d => { S.obj = d.o === 'cam' ? 'cam' : d.o; drawPanel(true); },
  arrange: d => { const {people: M, camera: c} = stage(current()), mid = f => r2(M.reduce((a, p) => a + p[f], 0) / M.length), x = mid('x'), y = mid('y'); mark();
    M.forEach((p, i) => Object.assign(p, {face: {x: r2(x + (i % 2 ? .5 : -.5)), y: r2(y + Math.floor(i / 2) * .9), yaw: i % 2 ? -90 : 90}, side: {x: r2(x + (i - (M.length - 1) / 2) * 1.1), y, yaw: 0}, line: {x: r2(x + i * .35), y: r2(y + (i - (M.length - 1) / 2) * 1.2), yaw: 0}}[d.v]));
    if (c.mode !== 'free') Object.assign(c, {on: 'all', side: d.v === 'face' ? -90 : -25}); touch(); drawPanel(true); },
  'add-thing': d => { const n = current(), [, w, dd, h] = THINGS[d.v]; mark(); const T = stage(n).things, id = 't' + (Math.max(0, ...T.map(t => +t.id.slice(1) || 0)) + 1); T.push({id, kind: d.v, x: r2((n.data.eyeing?.x || 0) + 1.5), y: r2((n.data.eyeing?.y || 0) + 2), z: 0, w, d: dd, h, yaw: 0}); S.obj = id; touch(); drawPanel(true); },
  row: () => { const n = current(), {people: M, things: T} = stage(n), p = M.find(q => q.do === 'walk'), kind = $('#rowkind').value, [, w, dd, h] = THINGS[kind], a = rad(p.yaw), go = +p.go || 2, big = ['lamp', 'tree'].includes(kind); mark(); let id = Math.max(0, ...T.map(t => +t.id.slice(1) || 0));
    for (let i = -3; i <= Math.floor(go / 3.2) + 3; i++) for (const k of [-1, 1]) { if (big && Math.abs((i + (k > 0)) % 2)) continue; T.push({id: 't' + ++id, kind, x: r2(p.x + Math.sin(a) * i * 3.2 + Math.cos(a) * k * 2.5), y: r2(p.y - Math.cos(a) * i * 3.2 + Math.sin(a) * k * 2.5), z: 0, w, d: dd, h, yaw: 0}); } touch(); drawPanel(true); },
  'del-thing': d => { const n = current(); mark(); n.data.stage.things = n.data.stage.things.filter(t => t.id !== d.o); S.obj = 'cam'; touch(); drawPanel(true); },
  'cam-size': d => { const c = stage(current()).camera; mark(); if (d.v) { c.size = d.v; delete c.mode; delete c.lens; } touch(); drawPanel(true); },
  'cam-on': d => { mark(); stage(current()).camera.on = d.v; touch(); drawPanel(true); },
  blender: async () => { await P('open', {what: 'blender'}); toast('Blender 로 엽니다. 보기용 사본이라 여기에서 고친 것은 웹앱에 들어가지 않습니다.'); }, folder: () => P('open', {what: 'folder'}),
  'run-photo': async d => { const n = forShot('real', d.sid); need(st(d.sid).block === '', 'BLOCKOUT 을 먼저 승인해 주세요.', forShot('block', d.sid)?.id); await run('photo', {sid: d.sid, quality: qualityOf(n)}); },
  'approve-pics': async d => { await approve(['pics'], [d.sid], '이 사진으로 (웹앱에서 승인)'); toast('이 사진으로 영상을 만듭니다.', 'ok'); },
  'run-video': async d => { const n = forShot('real', d.sid), e = engineOf(n), m = modelOf(e); if (m?.permit && !S.srv?.h3_ok) select(n.id); need(!m?.permit || S.srv?.h3_ok, `${m?.name} 는 사용 허가를 받은 뒤 표시해야 만들 수 있습니다. 오른쪽에서 확인해 주세요.`); await run('video', {sid: d.sid, model: toModel(e), quality: qualityOf(n)}); },
  choose: async d => { await P('choose', {sid: d.sid, file: d.file}); toast('이 영상으로 정했습니다.', 'ok'); await refresh(); },
  compare: d => compare(d.sid), 'run-join': () => run('join', {}),
  good: d => { const i = $(`[data-five="${d.k}"]`); i.value = i.value ? '' : '좋아요'; },
  review: async () => { const v = Object.fromEntries($$('[data-five]').map(i => [i.dataset.five, i.value.trim()])); need(Object.values(v).some(Boolean), '하나라도 적거나 좋아요를 눌러 주세요.'); await P('review', v); toast('하신 말씀을 그대로 기록했습니다.', 'ok'); document.activeElement.blur(); await refresh(); },
  next: async () => { await P('review', {next: $('#next').value.trim() || '없음'}); document.activeElement.blur(); toast('기록했습니다.', 'ok'); await refresh(); },
  cancel: async d => { await P('cancel', {job: d.job}); toast('멈추는 중입니다.'); }, history: () => history_(), server: async () => { if (!S.srv?.comfy) { toast('ComfyUI에 잇는 중입니다.'); await api('/api/relay', {}); } await server(); toast(S.srv?.comfy ? `ComfyUI에 연결됐습니다. 기다리는 작업 ${S.srv.queue}개` : 'ComfyUI에 닿지 않습니다. 같은 네트워크나 Tailscale 이 켜져 있는지 봐 주세요.', S.srv?.comfy ? 'ok' : 'bad'); },
  add: d => { mark(); const r = $('#space').getBoundingClientRect(), v = S.view, x = (r.width / 2 - v.x) / v.k - 120, y = (r.height / 2 - v.y) / v.k - 60, n = KO[d.v] ? add('ref', x, y, {kind: d.v, items: [], text: ''}) : add(d.v, x, y, d.v === 'people' ? {list: []} : {text: ''}); const p = ofType('plan')[0]; if (d.v === 'people') link(n, 'cast', p, 'cast'); if (d.v === 'scenario') link(n, 'story', p, 'story'); touch(); select(n.id); },
  'close-modal': () => { $('#modal').hidden = true; S.answer?.(false); }, yes: () => { $('#modal').hidden = true; S.answer?.(true); },
  'open-work': d => open(d.id), create: async () => { const L = newSum(); need(L, $('#nsum').textContent); const r = await api('/api/projects', {title: $('#nt').value.trim() || '새 작품', secs: L, ...(S.fresh.total ? {total: L.reduce((a, b) => a + b, 0)} : {})}); open(r.id); },
};
document.addEventListener('click', tell(async e => { const b = e.target.closest('[data-act]'); if (!b || b.disabled) return; e.preventDefault(); try { await ACT[b.dataset.act](b.dataset, b); } catch (x) { if (x) throw x; } }));
document.addEventListener('click', e => {                            // 그림을 누르면 크게
  const i = e.target.closest('img.pic,.item img'); if (!i || i.closest('[data-act]')) return;
  $('#modal').innerHTML = `<div class="sheet big" role="dialog" aria-modal="true" data-act="close-modal"><img src="${esc(i.getAttribute('src').replace('thumb=1&', ''))}" alt=""></div>`; $('#modal').hidden = false;
});
$('#modal').addEventListener('click', e => { if (e.target.id === 'modal' && !$('#modal').onclick) ACT['close-modal'](); });
async function wait(r) { for (;;) { await new Promise(f => setTimeout(f, 900)); const a = await api('/api/ai/' + r.ask); if (a.state === 'done') return a.out; if (a.state === 'error') throw Error(a.error); } }
function ask(title, text, yes) { $('#modal').innerHTML = `<div class="sheet" role="dialog" aria-modal="true"><h2>${esc(title)}</h2><p>${esc(text)}</p><div class="row" style="justify-content:flex-end;margin-top:16px">${btn('close-modal', '그만두기')}${btn('yes', esc(yes), 'main')}</div></div>`; $('#modal').hidden = false; $('#modal .main').focus(); return new Promise(f => { S.answer = v => { S.answer = null; f(v); }; }); }
const toModel = e => e === 'comfy' ? 'vace' : e;
async function copyText(t) { try { await navigator.clipboard.writeText(t); } catch { const a = document.createElement('textarea'); a.value = t; document.body.append(a); a.select(); document.execCommand('copy'); a.remove(); } }
async function tellRef(n) {                                          // 레퍼런스 노드에 우리말로 적은 부탁을 읽어 칸을 채운다
  const t = (n.data.say || '').trim(), k = n.data.kind; if (S.asking[n.id]) return;
  if (!t) { for (const x of ['said', 'ko', 'text', 'light']) delete n.data[x]; n.data.text = ''; touch(); return drawPanel(true); }
  S.asking[n.id] = 'say'; document.activeElement?.blur?.(); drawAll(); drawPanel(true);
  let give;
  try {
    await save(); const r = await wait(await P('ai', {what: 'say', kind: k, text: t})), d = n.data; mark();
    d.said = t; d.ko = r.ko || ''; if (r.text) d.text = r.text; if (r.light) d.light = r.light; if (r.search) d.search = r.search;
    if (r.camera) { const who = shotsUsing(n); for (const sid of who) { const b = forShot('block', sid); if (!b) continue; const c = b.data.camera ||= {}; if (r.camera.size || r.camera.side !== undefined) for (const x of ['mode', 'eye', 'look', 'eye2', 'look2', 'path']) delete c[x]; Object.assign(c, r.camera); } toast(`${who.join(', ')} 의 카메라에 넣었습니다. BLOCKOUT 노드의 무대에서 더 고칠 수 있습니다.`, 'ok'); }
    if (k === 'motion' && r.shelf && !d.items.some(i => i.name === r.shelf + '.fbx')) give = r.shelf;
    else if (k === 'motion' && !d.items.length) toast(`동작 보관함에 맞는 동작이 없습니다. ${S.me.host ? `Mixamo 단추를 누르면 "${d.search || ''}" 로 찾아 드립니다.` : '스튜디오를 켜 둔 컴퓨터에서 Mixamo 로 받을 수 있습니다.'} 그대로 두면 서 있는 자세에 글만 반영됩니다.`);
    touch();
  } finally { delete S.asking[n.id]; drawAll(); drawPanel(true); }
  if (give) { addItem(n, await P('shelf', {name: give})); toast(`동작 보관함의 "${give}" 를 넣었습니다.`, 'ok'); }
}
async function askClaude() {
  need(ofType('scenario').some(n => (n.data.text || '').trim()), '이야기를 먼저 써 주세요.', ofType('scenario')[0]?.id);
  await save(); const r = await P('claude');
  $('#modal').innerHTML = `<div class="sheet" role="dialog" aria-modal="true" style="width:min(860px,94vw)"><h2>Claude 에게 연출안 맡기기<button class="ghost" data-act="close-modal">닫기</button></h2><p class="hint">Claude 는 이야기를 화면으로 나누고, 사람의 자리와 동작과 카메라를 정합니다. 그 뒤의 일은 모두 노드에서 직접 하시면 됩니다.</p>
    ${S.me.host ? `<div class="box"><b>이 컴퓨터의 Claude Code 에게</b><p class="hint">아래 말을 복사해 Claude 에게 보내면, Claude 가 노드에 바로 넣습니다. 직접 움직임을 짜 넣을 수도 있어 가장 정확합니다.</p><textarea id="code" readonly rows="2">${esc(r.code)}</textarea><div class="row">${btn('copy', '복사', 'main', {from: '#code', wait: 1})}</div></div>` : ''}
    <div class="box"><b>claude.ai 나 휴대전화의 Claude 에게</b><p class="hint">1. 부탁할 글을 복사해 Claude 에게 붙여 넣고 보냅니다.</p><textarea id="chat" readonly rows="4">${esc(r.chat)}</textarea><div class="row">${btn('copy', '부탁할 글 복사', '', {from: '#chat'})}</div>
      <p class="hint" style="margin-top:12px">2. 받은 답을 통째로 복사해 여기에 붙여 넣습니다.</p><textarea id="answer" rows="4" placeholder='{"people": [...], "shots": [...]}'></textarea><div class="row">${btn('put-plan', '노드에 넣기', 'main')}</div></div></div>`;
  $('#modal').hidden = false;
}
async function callClaude() {
  const r = await P('claude');
  $('#modal').innerHTML = `<div class="sheet" role="dialog" aria-modal="true" style="width:min(720px,94vw)"><h2>Claude 에게 기준 이미지 맡기기<button class="ghost" data-act="close-modal">닫기</button></h2><p>이 컴퓨터의 Claude Code 에 아래 말을 보내면, 그 대화가 켜져 있는 동안 '기준 이미지 만들기'를 Claude 가 받습니다. 레퍼런스를 보고 그릴 글을 쓰고, 나온 그림을 확인해 틀린 곳이 있으면 다시 그린 뒤 두 장을 노드에 넣습니다. 고르는 것은 직접 하시면 됩니다.</p>
    <textarea id="look-ask" readonly rows="2">${esc(r.look)}</textarea><div class="row" style="margin-top:8px">${btn('copy', '복사', 'main', {from: '#look-ask'})}</div><p class="hint">대화를 닫으면 단추는 전처럼 정해진 틀로 바로 두 장을 그립니다. 그림은 어느 쪽이든 ComfyUI 가 그립니다.</p></div>`;
  $('#modal').hidden = false;
}
async function shareBox() {
  const s = S.share = await api('/api/share');
  if (s.on) api('/api/share?wall=1').then(w => { const e = $('#wall'); if (!e) return; e.innerHTML = w.blocked === true ? `<b>Windows 방화벽이 막고 있습니다</b><p>지금은 다른 컴퓨터에서 이 링크를 열 수 없습니다. 이 컴퓨터에서 한 번만 풀어 주세요. 시작 단추를 오른쪽 클릭해 '터미널(관리자)'을 열고, 아래 글을 붙여 넣고 Enter 를 누르면 됩니다. 같은 네트워크과 Tailscale 에서 오는 것만, 이 포트만 열립니다.</p><textarea id="fw" readonly rows="4">${esc(s.rule)}</textarea><div class="row">${btn('copy', '복사', 'main', {from: '#fw'})}${btn('share', '풀었습니다, 다시 확인', 'sm')}</div>` : w.blocked === false ? '<b>방화벽이 열려 있습니다</b><p>같은 네트워크과 Tailscale 에서 이 링크로 들어올 수 있습니다.</p>' : '<p class="hint">방화벽 상태를 확인하지 못했습니다. 다른 컴퓨터에서 링크를 열어 확인해 주세요.</p>'; e.className = 'box ' + (w.blocked === true ? 'amber' : w.blocked === false ? 'green' : ''); }).catch(() => {});
  $('#modal').innerHTML = `<div class="sheet" role="dialog" aria-modal="true" style="width:min(760px,94vw)"><h2>함께 쓰기<button class="ghost" data-act="close-modal">닫기</button></h2><p>링크를 받은 사람이 자기 컴퓨터의 브라우저에서 이 스튜디오로 들어옵니다. 아무것도 설치하지 않아도 됩니다. 이 컴퓨터와 이 프로그램이 켜져 있는 동안 쓸 수 있습니다.</p>
    ${s.on ? `<div class="box green"><b>켜져 있습니다</b><p class="hint">들어온 사람: ${s.guests.map(g => esc(g.name)).join(', ') || '아직 없음'}. 링크는 껐다 켜도, 웹앱을 다시 켜도 그대로입니다.</p></div>${s.links.length ? s.links.map((l, i) => `<label class="f">${esc(l.name)}<div class="row"><input class="grow" type="text" readonly id="lk${i}" value="${esc(l.url)}">${btn('copy', '복사', 'sm', {from: '#lk' + i})}</div></label>`).join('') : '<p class="warn">나눠 줄 수 있는 주소가 없습니다. 같은 네트워크나 Tailscale 에 연결해 주세요.</p>'}
      <div class="row"><a class="btn" href="/api/share/ticket" download>들어가는 파일 받기</a><span class="hint grow">메신저로 보내 주세요. 두 번 누르면 어디서든 닿는 주소를 찾아 열립니다.</span></div>
      <div class="box" id="wall" style="margin-top:14px"><p class="hint">Windows 방화벽을 확인하는 중입니다.</p></div>
      <p class="hint" style="margin-top:12px">밖에서 들어오려면 그 사람의 기기에도 같은 Tailscale 이 켜져 있어야 합니다. 들어온 사람은 이 컴퓨터의 폴더, 설정, 원본 동작 파일에는 닿지 못합니다. GPU 작업은 이 컴퓨터의 이름으로 들어갑니다.</p><div class="row" style="justify-content:flex-end">${btn('share-new', '새 링크로 바꾸기')}${btn('share-turn', '끄기', 'bad', {on: 0})}</div>`
    : `<label class="f">들어온 사람이 할 수 있는 일<select id="role"><option value="edit">함께 만들기 (고치고, 승인하고, 만들기)</option><option value="view">보기만</option></select></label><div class="row">${btn('share-turn', '켜기', 'main', {on: 1})}</div>`}</div>`;
  $('#modal').hidden = false;
}
async function history_() { const r = await P('history'); $('#modal').innerHTML = `<div class="sheet" role="dialog" aria-modal="true"><h2>기록<button class="ghost" data-act="close-modal">닫기</button></h2><p class="hint">언제 무엇을 보고 승인했는지, 무엇을 만들고 골랐는지가 그대로 남습니다.</p><table><thead><tr><th>때</th><th>한 일</th><th>어디</th><th>내용</th></tr></thead><tbody>${r.rows.reverse().map(x => `<tr>${x.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('') || '<tr><td colspan="4">아직 없습니다</td></tr>'}</tbody></table></div>`; $('#modal').hidden = false; }
function compare(sid) {
  const C = clips(sid), kinds = [...new Set(C.map(r => r.name || engName(r.engine)))], two = kinds.length > 1 ? kinds.slice(-3).map(k => C.filter(r => (r.name || engName(r.engine)) === k).pop()) : C.slice(-2);      // 모델이 여럿이면 모델마다 마지막 것
  $('#modal').innerHTML = `<div class="sheet" role="dialog" aria-modal="true"><h2>${sid} 나란히 견주기<button class="btn sm" id="again">처음부터 함께 재생</button><button class="ghost" style="margin-left:0" data-act="close-modal">닫기</button></h2><div class="cmp" style="--n:${two.length + 1}"><figure><video src="${url(st(sid).preview)}" muted loop playsinline></video><figcaption><b>BLOCKOUT</b></figcaption></figure>${two.map(r => `<figure><video src="${url(r.file)}" muted loop playsinline controls></video><figcaption><b>${esc(r.name || engName(r.engine))}</b> · ${r.quality === 'final' ? '본편' : '초안'} · 만드는 데 ${mins(r.took)}<br>${esc((r.notes || []).join(' / ') || '걸린 검사 없음')}</figcaption></figure>`).join('')}</div></div>`;
  $('#modal').hidden = false; const go = () => $$('#modal video').forEach(v => { v.currentTime = 0; v.play().catch(() => {}); }); $('#again').onclick = go; go();
}
function addItem(n, i) { mark(); n.data.items.push(i); if (i.kind === 'clip' && i.at == null) i.at = .5; touch(); select(n.id); drawPanel(true); if (i.kind === 'move') tell(drawMove)(n, i); }
async function drawMove(n, i) {                                      // 동작 파일은 이름만으로는 알 수 없어 대역으로 그려 본다
  S.asking[n.id] = 'move'; drawAll(); drawPanel();
  try { const r = await wait(await P('ai', {what: 'move', file: i.file, at: i.at || undefined})); Object.assign(i, {pic: r.pic, clip: r.clip, sec: r.sec, at: r.at}); S.drawn[r.pic] = S.drawn[r.clip] = Date.now(); touch(); } finally { delete S.asking[n.id]; drawAll(); drawPanel(); }
}
async function watchDown(id) {                                       // Mixamo 에서 받는 파일을 기다렸다가 넣는다(10분)
  const w = S.watch = {id, had: new Set((await api('/api/downloads')).files.map(f => f.name)), end: Date.now() + 6e5}; drawPanel(true);
  while (S.watch === w && Date.now() < w.end && node(id)) {
    await new Promise(f => setTimeout(f, 2500));
    const f = S.watch === w && (await api('/api/downloads').catch(() => ({files: []}))).files.find(f => !w.had.has(f.name));
    if (f) { S.watch = null; addItem(node(id), await P('bring', {name: f.name})); return toast(`${f.name} 을 동작 노드에 넣었습니다.`, 'ok'); }
  }
  if (S.watch === w) { S.watch = null; if (S.g) drawPanel(); }
}

// ── 적기 ──
function put(o, path, v) { const k = path.split('.'), last = k.pop(); let t = o; for (const x of k) t = t[x] ??= {}; if (v === '' && last === 'at') delete t[last]; else t[last] = v; }
$('#panel').addEventListener('focusin', e => { if (e.target.dataset.bind) mark(); });
$('#panel').addEventListener('input', e => {
  const i = e.target, n = current(), b = i.dataset.bind; if (!b || !n) return;
  let v = i.type === 'checkbox' ? i.checked : i.dataset.num !== undefined ? i.value === '' ? '' : +i.value : i.value;
  if (b.endsWith('.do') && String(v).startsWith('mocap:')) { put(n.data, b.replace(/do$/, 'file'), v.slice(6)); v = 'mocap'; }
  put(n.data, b, v);
  if (i.type === 'range') { i.parentNode.querySelector('output').textContent = v + (i.dataset.unit || ''); if (n.type === 'block') $('.stage svg').innerHTML = stageSvg(n); }
  touch(i.type !== 'range'); if (i.tagName === 'SELECT' || i.type === 'checkbox') drawPanel(true);
});
// 노드 안에서 바로 적기, 첨부하기, 고르기(패널에도 같은 칸이 있다)
$('#world').addEventListener('focusin', e => { if (e.target.dataset.in) mark(); });
$('#world').addEventListener('input', e => { const i = e.target, n = node(i.dataset.id); if (!i.dataset.in || !n) return; put(n.data, i.dataset.in, i.value); touch(false); clearTimeout(S.echo); S.echo = setTimeout(() => { drawPanel(); drawNow(); drawTop(); }, 300); });
$('#world').addEventListener('focusout', () => setTimeout(() => S.g && drawAll(), 60));
document.addEventListener('keydown', e => { if (e.target.dataset?.tell !== undefined && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); const n = node(e.target.dataset.id) || current(); if (n) tell(tellRef)(n); } });
document.addEventListener('input', e => { if (e.target.dataset?.liveAt !== undefined) { clearTimeout(S.seek); const u = +e.target.value; S.seek = setTimeout(() => tell(P)('blender', {do: 'at', u}), 60); } });
document.addEventListener('input', e => { if (e.target.dataset?.realAt !== undefined) { clearTimeout(S.seek); const u = +e.target.value; S.seek = setTimeout(() => tell(P)('real', {do: 'at', sid: S.live.sid, u}), 90); } });
document.addEventListener('toggle', e => { if (e.target.dataset?.doll !== undefined) S.doll = e.target.open; if (e.target.dataset?.choose !== undefined) S.choose = e.target.open ? current()?.data.sid : null; }, true);
document.addEventListener('change', tell(async e => {
  const i = e.target, d = i.dataset || {};
  if (d.realWho !== undefined) { const who = {}, was = st(current().data.sid).real?.who?.[d.realWho] || ''; for (const q of $$('[data-real-who]')) { const v = q !== i && q.value === i.value ? was : q.value; if (v) who[q.dataset.realWho] = v; }      // 다른 사람이 쓰던 이름을 고르면 서로 바꾼다
    i.blur(); await P('real', {do: 'who', sid: current().data.sid, who}); await pull(); toast('사람을 다시 이었습니다. 자리와 뼈대를 다시 잽니다.', 'ok'); }
  if (d.shotsN !== undefined) { mark(); setShots(+i.value); touch(); i.blur(); drawPanel(true); }
  if (d.shotSec !== undefined) { mark(); plan().shots[+d.i].sec = clamp(Math.round(+i.value) || 1, 1, 3600); touch(); i.blur(); drawPanel(true); }
  if (d.model) { const n = node(d.model); n.data.engine = i.value; S.g.local = i.value; touch(); i.blur(); drawPanel(true); }
  if (d.face && i.files[0]) { const f = i.files[0]; toast('넣는 중: ' + f.name); await save(); const x = await P('upload?name=' + encodeURIComponent(nameIt(f)), undefined, f); if (x.kind !== 'pic') return toast('그림 파일을 넣어 주세요.', 'bad'); await P('face', {who: d.face, file: x.file, own: true, said: '이 사진의 얼굴로 (웹앱에서 첨부)'}); toast('이 얼굴로 정했습니다. 모든 화면에 같은 얼굴이 나옵니다.', 'ok'); await pull(); }
  if (d.flow !== undefined && i.files[0]) { const name = i.files[0].name.replace(/\.json$/i, ''), r = await api('/api/model?name=' + encodeURIComponent(name), undefined, i.files[0]); const n = current(); n.data.engine = r.id; touch(); await server(); drawPanel(true); toast(`"${name}" 을 모델로 더했습니다. 찾은 자리: ${Object.values(r.set).join(', ')}`, 'ok'); }
  if (d.up !== undefined && d.id) for (const f of i.files) await upload(f, node(d.id));
  if (d.own !== undefined && d.sid && i.files[0]) await own(i.files[0], d.sid);
}));
// Blender 화면을 끌어 돌려 보기(오른쪽 반)
let spin = null;
document.addEventListener('pointerdown', e => { if (e.target.dataset?.orbit === undefined || !S.me.host) return; spin = {x: e.clientX, y: e.clientY, t: 0}; e.target.setPointerCapture(e.pointerId); e.preventDefault(); });
document.addEventListener('pointermove', e => { if (!spin || Date.now() - spin.t < 70) return; const dx = e.clientX - spin.x, dy = e.clientY - spin.y; if (!dx && !dy) return; spin = {x: e.clientX, y: e.clientY, t: Date.now()}; tell(P)('blender', {do: 'orbit', dx: dx * 2, dy: dy * 2}); });
document.addEventListener('pointerup', () => { spin = null; });
$('#panel').addEventListener('wheel', e => { if (e.target.dataset?.orbit === undefined || !S.me.host) return; e.preventDefault(); tell(P)('blender', {do: 'zoom', d: clamp(e.deltaY, -240, 240)}); }, {passive: false});
$('#panel').addEventListener('change', tell(async e => {
  const i = e.target;
  if (i.type === 'range') return drawAll();
  if (i.dataset.pose !== undefined) { const n = current(); return drawMove(n, n.data.items[+i.dataset.pose]); }
  if (i.dataset.up !== undefined && !i.dataset.id) for (const f of i.files) await upload(f, current());
  if (i.dataset.own !== undefined && !i.dataset.sid && i.files[0]) await own(i.files[0], current().data.sid);
  if (i.dataset.h3 !== undefined) { const r = await api('/api/settings', {h3_ok: i.checked}); S.srv.h3_ok = !!r.h3_ok; drawPanel(true); }
}));
$('#panel').addEventListener('toggle', e => { if (e.target.dataset.shot !== undefined && e.target.open) S.openShot = +e.target.dataset.shot; }, true);
$('#title').addEventListener('input', e => { S.g.title = e.target.value; touch(false); });
const nameIt = f => f.name && f.name !== 'image.png' ? f.name : `캡처_${new Date().toTimeString().slice(0, 8).replace(/:/g, '')}.png`;      // 붙여 넣은 캡처는 이름이 모두 image.png 다
async function upload(f, n) { if (!f || !n) return; const name = nameIt(f); toast('넣는 중: ' + name); const i = await P('upload?name=' + encodeURIComponent(name), undefined, f); addItem(n, i); return i; }
async function own(f, sid) { const i = await P('upload?name=' + encodeURIComponent(nameIt(f)), undefined, f); if (i.kind !== 'pic') return toast('그림 파일을 넣어 주세요.', 'bad'); if (st(sid).shots !== '') return toast('샷 표를 먼저 승인해 주세요.'); if (st(sid).refs !== '') { const by = Object.fromEntries(Object.entries(KO).map(([k, v]) => [v, k])); (S.g.skip ||= {})[sid] = [...new Set([...(S.g.skip[sid] || []), ...(st(sid).lack || []).map(x => by[x])])]; S.dirty = true; await save(); await P('approve', {what: ['refs'], on: [sid], said: '직접 찾은 그림을 기준으로 삼음 (웹앱)'}); } await P('look', {sid, file: i.file, own: true, said: '직접 찾은 이 그림을 기준으로 (웹앱)'}); toast(`${sid} 의 기준 이미지를 직접 찾으신 그림으로 바꿨습니다.`, 'ok'); await refresh(); }
const accept = async (files, n) => { if (n?.type === 'ref') for (const f of files) await upload(f, n); else if (n?.type === 'look') await own(files[0], n.data.sid); else { const k = await kindOf(); if (k) { const m = add('ref', 860, 60, {kind: k, items: [], text: ''}); touch(); for (const f of files) await upload(f, m); } } };
function kindOf() { $('#modal').innerHTML = `<div class="sheet"><h2>어디에 쓸 레퍼런스인가요?</h2><div class="row" style="margin-top:12px">${Object.entries(KO).map(([k, v]) => `<button class="btn" data-k="${k}">${v}</button>`).join('')}</div></div>`; $('#modal').hidden = false; return new Promise(f => { $('#modal').onclick = e => { const k = e.target.dataset.k; if (k || e.target.id === 'modal') { $('#modal').hidden = true; $('#modal').onclick = null; f(k); } }; }); }
document.addEventListener('paste', tell(async e => { if (!S.g) return; const F = [...(e.clipboardData?.files || [])]; if (!F.length) return; e.preventDefault(); await accept(F, current()); }));
document.addEventListener('dragover', e => { if ([...e.dataTransfer.types].includes('Files')) { e.preventDefault(); $$('.node.over').forEach(x => x.classList.remove('over')); const n = e.target.closest?.('.node.ref,.node.look'); n?.classList.add('over'); } });
document.addEventListener('drop', tell(async e => { const F = [...e.dataTransfer.files]; if (!F.length || !S.g) return; e.preventDefault(); $$('.node.over').forEach(x => x.classList.remove('over')); const n = e.target.closest('.node'); await accept(F, n ? node(n.dataset.id) : e.target.closest('#panel') ? current() : null); }));

// ── 작업판 조작 ──
function select(id, more) { S.pick = null; S.sel = more ? S.sel.includes(id) ? S.sel.filter(x => x !== id) : [...S.sel, id] : [id]; if (node(id)?.type !== 'block' || S.objOf !== id) { S.obj = 'cam'; S.objOf = id; } drawAll(); drawPanel(true); }
function center(id) { const n = node(id), e = $(`.node[data-id="${id}"]`), r = $('#space').getBoundingClientRect(); if (!n || !e) return; const v = S.view, k = clamp(v.k, .6, 1.1); S.view = {k, x: r.width / 2 - (n.x + e.offsetWidth / 2) * k, y: Math.max(20, r.height * .42 - Math.min(e.offsetHeight / 2, 260) * k) - n.y * k}; drawView(); drawWires(); }
function fit() { const E = $$('.node'); if (!E.length) return; const r = $('#space').getBoundingClientRect(); let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const e of E) { const n = node(e.dataset.id); a = Math.min(a, n.x); b = Math.min(b, n.y); c = Math.max(c, n.x + e.offsetWidth); d = Math.max(d, n.y + e.offsetHeight); } const L = 160, k = clamp(Math.min((r.width - L - 40) / (c - a), (r.height - 110) / (d - b)), .18, 1); S.view = {k, x: L + (r.width - L - (c - a) * k) / 2 - a * k, y: 24 + Math.max(0, (r.height - 110 - (d - b) * k) / 2) - b * k}; drawView(); drawWires(); }
function zoom(k, x, y) { const v = S.view, n = clamp(k, .15, 2); v.x = x - (x - v.x) * n / v.k; v.y = y - (y - v.y) * n / v.k; v.k = n; drawView(); drawWires(); S.g.view = {...v}; }
$('#space').addEventListener('wheel', e => { const box = e.target.closest('textarea,.secs'); if (box && box.scrollHeight > box.clientHeight + 2 && !e.ctrlKey) return; e.preventDefault(); const r = $('#space').getBoundingClientRect(); if (e.ctrlKey || !e.deltaX && Math.abs(e.deltaY) >= 40) zoom(S.view.k * Math.exp(-clamp(e.deltaY, -120, 120) * .0016), e.clientX - r.left, e.clientY - r.top); else { S.view.x -= e.deltaX; S.view.y -= e.deltaY; drawView(); } }, {passive: false});
function fits(from, out, to, inn) { if (!from || !to || from === to) return false; if (from.type === 'ref') return to.type === 'look' && inn === from.data.kind; return {cut: to.type === 'plan' && inn === 'cut', scenario: to.type === 'plan' && inn === 'story', people: to.type === 'plan' && inn === 'cast', plan: to.type === 'look' && inn === 'shot', look: to.type === 'block', block: to.type === 'real', real: to.type === 'review'}[from.type]; }
function connect(from, out, to, inn) {
  mark();
  const one = inn !== 'clips' && !KO[inn] && to.type !== 'plan';
  if (one) S.g.links = S.g.links.filter(l => !(l.to === to.id && l.in === inn));
  link(from, out, to, inn);
  if (from.type === 'plan') carry(to, out); if (one && from.data.sid && from.type !== 'plan') carry(to, from.data.sid);
  touch();
}
function carry(n, sid) { const other = forShot(n.type, sid); if (other && other !== n) other.data.sid = n.data.sid; n.data.sid = sid; for (const l of S.g.links) if (l.from === n.id) { const t = node(l.to); if (t && ['block', 'real'].includes(t.type) && t.data.sid !== sid) carry(t, sid); } }
let drag = null;
$('#space').addEventListener('pointerdown', e => {
  if (e.button === 2) return;
  const pt = e.target.closest('.port'), nd = e.target.closest('.node'), w = e.target.dataset?.wire, v = S.view;
  $('#space').focus({preventScroll: true});
  if (pt) { const n = node(nd.dataset.id), [io, name] = pt.dataset.port.split(':'), a = spot(n.id, pt.dataset.port); S.wire = {io, name, n, a, b: a, color: getComputedStyle(pt).getPropertyValue('--c').match(/--(\w+)/)?.[1] || 'line2'}; S.wire.color = pt.getAttribute('style').match(/--c:var\(--(\w+)\)/)?.[1] || 'line2'; drag = {kind: 'wire'}; for (const p of $$('.port')) { const [io2, n2] = p.dataset.port.split(':'), m = node(p.closest('.node').dataset.id); p.classList.toggle('may', io !== io2 && !!(io === 'out' ? fits(n, name, m, n2) : fits(m, n2, n, name))); } }
  else if (w !== undefined) { S.pick = +w; S.sel = []; drawAll(); drawPanel(true); return; }
  else if (nd) { const id = nd.dataset.id; if (!S.sel.includes(id) || e.shiftKey) select(id, e.shiftKey); if (!e.target.closest('header')) return; drag = {kind: 'node', x: e.clientX, y: e.clientY, at: S.sel.map(i => [node(i), node(i).x, node(i).y]), was: JSON.stringify({nodes: S.g.nodes, links: S.g.links, skip: S.g.skip})}; }
  else if (e.shiftKey) drag = {kind: 'lasso', x: e.clientX, y: e.clientY};
  else { drag = {kind: 'pan', x: e.clientX, y: e.clientY, vx: v.x, vy: v.y}; $('#space').classList.add('pan'); }
  $('#space').setPointerCapture(e.pointerId);
});
$('#space').addEventListener('pointermove', e => {
  if (!drag) return; const v = S.view, r = $('#space').getBoundingClientRect(), dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (drag.kind === 'pan') { v.x = drag.vx + dx; v.y = drag.vy + dy; drawView(); }
  if (drag.kind === 'node') { drag.moved ||= Math.hypot(dx, dy) > 3; for (const [n, x, y] of drag.at) { n.x = Math.round(x + dx / v.k); n.y = Math.round(y + dy / v.k); $(`.node[data-id="${n.id}"]`).style.transform = `translate(${n.x}px,${n.y}px)`; } drawWires(); }
  if (drag.kind === 'wire') { S.wire.b = [(e.clientX - r.left - v.x) / v.k, (e.clientY - r.top - v.y) / v.k]; drawWires(); }
  if (drag.kind === 'lasso') { const l = $('#lasso').style; l.display = 'block'; l.left = Math.min(e.clientX, drag.x) - r.left + 'px'; l.top = Math.min(e.clientY, drag.y) - r.top + 'px'; l.width = Math.abs(dx) + 'px'; l.height = Math.abs(dy) + 'px'; }
});
$('#space').addEventListener('pointerup', e => {
  const d = drag; drag = null; $('#space').classList.remove('pan'); if (!d) return;
  if (d.kind === 'pan') { if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) { S.sel = []; S.pick = null; drawAll(); drawPanel(true); } S.g.view = {...S.view}; }
  if (d.kind === 'node' && d.moved) { S.undo.push(d.was); S.g.hand = true; touch(); }
  if (d.kind === 'wire') { const w = S.wire; S.wire = null; $$('.port.may').forEach(p => p.classList.remove('may')); const t = document.elementFromPoint(e.clientX, e.clientY), p = t?.closest('.port'), nd = t?.closest('.node'), m = nd && node(nd.dataset.id);
    if (m && m !== w.n) { const cand = p ? [p] : $$('.port', nd), ok = cand.find(q => { const [io, n] = q.dataset.port.split(':'); return io !== w.io && (w.io === 'out' ? fits(w.n, w.name, m, n) : fits(m, n, w.n, w.name)); }); if (ok) { const n = ok.dataset.port.split(':')[1]; w.io === 'out' ? connect(w.n, w.name, m, n) : connect(m, n, w.n, w.name); } else toast('이을 수 없는 자리입니다. 같은 색 점끼리 이어 주세요.'); } drawAll(); }
  if (d.kind === 'lasso') { const a = $('#lasso').getBoundingClientRect(); $('#lasso').style.display = 'none'; S.sel = $$('.node').filter(n => { const b = n.getBoundingClientRect(); return b.left < a.right && b.right > a.left && b.top < a.bottom && b.bottom > a.top; }).map(n => n.dataset.id); drawAll(); drawPanel(true); }
});
document.addEventListener('mouseover', e => { const v = e.target.closest?.('video[data-hover]'); if (v) v.play().catch(() => {}); }); document.addEventListener('mouseout', e => { const v = e.target.closest?.('video[data-hover]'); if (v) v.pause(); });
document.addEventListener('keydown', tell(async e => {
  if (!$('#modal').hidden) { if (e.key === 'Escape') ACT['close-modal'](); return; }
  if (!S.g || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
  const k = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); ACT.undo(); }
  else if ((e.ctrlKey || e.metaKey) && k === 'd') { e.preventDefault(); const R = S.sel.map(node).filter(n => n?.type === 'ref'); if (!R.length) return toast('복사할 수 있는 것은 레퍼런스 노드입니다.'); mark(); S.sel = R.map(n => add('ref', n.x + 30, n.y + 40, JSON.parse(JSON.stringify(n.data))).id); touch(); }
  else if (k === 'delete' || k === 'backspace') { if (S.pick !== null) { mark(); S.g.links.splice(S.pick, 1); S.pick = null; return touch(); } const D = S.sel.map(node).filter(n => n && (n.type === 'ref' || (n.type === 'scenario' || n.type === 'people') && ofType(n.type).length > 1)); if (!D.length) return S.sel.length && toast('이 노드는 작업 순서에 꼭 필요해 지울 수 없습니다. 화면을 줄이려면 연출 화면에서 화면 수를 바꾸세요.'); mark(); const X = new Set(D.map(n => n.id)); S.g.nodes = S.g.nodes.filter(n => !X.has(n.id)); S.g.links = S.g.links.filter(l => !X.has(l.from) && !X.has(l.to)); S.sel = []; touch(); drawPanel(true); }
  else if (k === 'f') fit(); else if (k === 'l') ACT.tidy(); else if (k === 'escape') { S.sel = []; S.pick = null; drawAll(); drawPanel(true); }
}));

// 무대에서 끌기
let hand = null;
$('#panel').addEventListener('pointerdown', e => { const v = e.target.closest('svg[data-stage]'); if (!v) return; const n = node(v.dataset.stage), o = e.target.closest('[data-obj]')?.dataset.obj, t = e.target.dataset.turn; e.preventDefault(); mark(); const s = stage(n); if (o && !t) S.obj = o; hand = {v, n, o, t, x: e.clientX, y: e.clientY, eye: {...n.data.eyeing}}; const obj = s.people.find(p => p.who === (t || o)) || s.things.find(p => p.id === o); if (obj) Object.assign(hand, {obj, ox: obj.x, oy: obj.y}); if (o === 'cam') { const L = lensSpot(n), c = s.camera; Object.assign(hand, {cam: c, ox: L.x, oy: L.y, L}); } v.setPointerCapture(e.pointerId); v.innerHTML = stageSvg(n); });
$('#panel').addEventListener('pointermove', e => { if (!hand) return; const {v, n} = hand, u = v.getBoundingClientRect().width / VIEW * n.data.eyeing.k, dx = (e.clientX - hand.x) / u, dy = -(e.clientY - hand.y) / u; hand.moved ||= Math.hypot(e.clientX - hand.x, e.clientY - hand.y) > 2; if (!hand.moved) return; const snap = q => Math.round(q * 20) / 20;
  if (hand.t) { const r = v.getBoundingClientRect(), k = 400 / r.width, uu = 400 / VIEW * n.data.eyeing.k, px = 200 + (hand.obj.x - n.data.eyeing.x) * uu, py = 172 - (hand.obj.y - n.data.eyeing.y) * uu; hand.obj.yaw = Math.round(Math.atan2((e.clientX - r.left) * k - px, (e.clientY - r.top) * k - py) * 180 / Math.PI / 5) * 5; }
  else if (hand.cam) { const c = hand.cam, look = c.mode === 'free' ? c.look : [hand.L.to[0], hand.L.to[1], 1.2]; Object.assign(c, {mode: 'free', eye: [snap(hand.ox + dx), snap(hand.oy + dy), r2(hand.L.z ?? 1.5)], look, lens: c.lens || hand.L.lens}); }
  else if (hand.obj) { hand.obj.x = snap(hand.ox + dx); hand.obj.y = snap(hand.oy + dy); } else { n.data.eyeing.x = hand.eye.x - dx; n.data.eyeing.y = hand.eye.y - dy; }
  v.innerHTML = stageSvg(n); });
$('#panel').addEventListener('pointerup', () => { if (!hand) return; const m = hand.moved, o = hand.o || hand.t; hand = null; if (m) touch(); if (o || m) drawPanel(true); });
$('#panel').addEventListener('wheel', e => { const v = e.target.closest('svg[data-stage]'); if (!v) return; e.preventDefault(); const n = node(v.dataset.stage); n.data.eyeing.k = clamp(n.data.eyeing.k * Math.exp(-e.deltaY * .0012), .25, 4); v.innerHTML = stageSvg(n); }, {passive: false});

// ── 작품 열기 ──
async function open(id) {
  const d = await api('/api/p/' + id);
  Object.assign(S, {pid: id, g: d.graph, st: d.status, results: d.results, jobs: d.jobs, sel: [], pick: null, undo: [], view: {...d.graph.view}, openShot: 0, obj: 'cam', rev: d.graph.rev || 0, base: shape(d.graph), dirty: false, asking: {}, waiting: false, noface: false});
  location.hash = id; $('#home').hidden = true; $('#board').hidden = $('#panel').hidden = false; for (const q of ['#title', '#steps', '.side']) $(q).style.visibility = '';
  $('#world').innerHTML = ''; S.tall = null; drawNodes(); if (!S.g.hand) { const was = JSON.stringify(S.g.nodes.map(n => [n.x, n.y])); tidy(); if (!S.g.laid || was !== JSON.stringify(S.g.nodes.map(n => [n.x, n.y]))) { S.g.laid = true; S.dirty = true; save(); drawNodes(); } } fit(); drawAll(); drawPanel(true); server(); P('live').then(l => { S.claude = l.claude; drawAll(); if (l.blender?.on) { S.live = l.blender; drawAll(); watchLive(); } else { const s = plan().shots.find(s => st(s.id).real); if (s) return showLive(s.id, true); } }).catch(() => {});
  const t = todo(), at = t?.[4]?.id || ofType('scenario')[0]?.id; if (at) { select(at); S.view.k = .8; center(at); }
}
async function home() {
  await save(); S.pid = null; S.g = null; S.live = {on: false}; location.hash = '';
  $('#board').hidden = $('#panel').hidden = true; $('#home').hidden = false; for (const q of ['#title', '#steps', '.side']) $(q).style.visibility = 'hidden';
  const d = await api('/api/projects'); await loadDesk();
  $('#home').innerHTML = `<div class="in"><h1>이야기에서 실사까지, 노드로 잇습니다</h1><p class="lead">시나리오를 쓰고, 참고할 장면을 글이나 파일로 넣고, Blender 로 구도를 확인한 뒤 실사로 만듭니다. BLOCKOUT 을 승인하기 전에는 실사로 넘어가지 않습니다.</p>${S.me.host ? '' : `<p class="hint">${esc(S.me.name)} 님으로 들어와 있습니다.</p>`}
  <div class="new"><label class="f">작품 이름<input type="text" id="nt" placeholder="예: 막차"></label><div class="f">총 재생 시간${timeIn('new', 15)}</div><label class="f">화면 수<input type="number" id="nc" min="1" max="400" value="3"></label><label class="f">한 화면 길이 (초)<input type="number" id="ns" min="1" max="3600" value="5"></label>${btn('create', '새 작품 시작', 'main')}<p class="hint" id="nsum" aria-live="polite"></p></div>
  ${openFiles().length ? `<div class="new real"><div><b>지금 열려 있는 Blender 로 시작</b><p class="hint" style="margin:2px 0 0">Blender 에서 작업한 결과가 BLOCKOUT 노드에 그대로 들어옵니다.</p></div>${openFiles().slice(0, 3).map(w => `<button class="btn main" data-act="start-real" data-file="${esc(w.file)}">${esc(w.name)}</button>`).join('')}</div>` : ''}
  ${d.projects.length ? `<h2 style="font-size:15px">작품</h2><div class="grid">${d.projects.map(p => `<button class="work" data-act="open-work" data-id="${p.id}">${p.pic ? `<img src="/f/${p.id}/${p.pic}?v=${p.saved}" alt="">` : '<div class="no">아직 그림이 없습니다</div>'}<div class="t"><b>${esc(p.title)}</b><span class="hint">화면 ${p.shots}개${p.sec ? ` · ${mins(p.sec)}` : ''} · ${new Date(p.saved * 1000).toLocaleDateString('ko-KR', {month: 'long', day: 'numeric'})}${p.film ? ' · 완성본 있음' : ''}</span></div></button>`).join('')}</div>` : ''}</div>`;
  S.fresh = {}; newSum();
}
// 새 작품의 총 재생 시간 · 화면 수 · 한 화면 길이. 하나를 고치면 나머지를 맞춘다. 화면 수를 직접 적기 전에는 5초쯤에 하나로 잡는다
function newSum(from) {
  const box = $('[data-time="new"]'), F = S.fresh, c = $('#nc'), one = $('#ns'); if (!box) return;
  const whole = v => { const [m, s] = $$('input', box); m.value = Math.floor(v / 60); s.value = v % 60; };
  if (from === 'time') { F.total = true; if (!F.count && timeOf(box)) c.value = clamp(Math.round(timeOf(box) / 5), 1, 400); }
  if (from === 'count') F.count = true;
  if (from === 'one' && +one.value >= 1) { F.total = true; whole(clamp(Math.round(+c.value) || 1, 1, 400) * clamp(Math.round(+one.value), 1, 3600)); }
  const t = timeOf(box), n = clamp(Math.round(+c.value) || 1, 1, 400), L = n <= t ? split(t, n) : [];
  if (from !== 'one') { const flat = L.length && L[0] === L.at(-1); one.value = flat ? L[0] : ''; one.placeholder = L.length && !flat ? `${L.at(-1)}~${L[0]}` : ''; }
  const bad = !t ? '총 재생 시간을 적어 주세요.' : !L.length ? `화면 하나는 1초부터입니다. 화면 수를 ${t}개까지 줄이거나 시간을 늘려 주세요.` : L[0] > 3600 ? '화면 하나는 1시간까지입니다. 화면 수를 늘려 주세요.' : '';
  $('#nsum').textContent = bad || `화면 ${n}개${n > 1 ? `, ${evenOut(L)}` : ''}, 모두 ${mins(t)}입니다. 화면마다의 길이는 만든 뒤에 따로 바꿀 수 있습니다.`; $('#nsum').className = bad ? 'warn' : 'hint';
  return bad ? null : L;
}
$('#home').addEventListener('input', e => { const i = e.target; if (i.closest('[data-time]')) newSum('time'); else if (i.id === 'nc') newSum('count'); else if (i.id === 'ns') newSum('one'); });
$('#home').addEventListener('focusout', e => { const b = e.target.closest?.('[data-time]'); if (b && !b.contains(e.relatedTarget)) { const v = timeOf(b), [m, s] = $$('input', b); m.value = Math.floor(v / 60); s.value = v % 60; } });      // 90초라고 적으면 1분 30초로
// 노드와 오른쪽에서 고친 총 재생 시간. 분과 초를 다 적고 칸을 떠날 때(또는 Enter) 한 번에 바꾼다
const takeTotal = b => { const v = S.g ? timeOf(b) : 0; if (v && v !== goal() && setTotal(v)) touch(); if (S.g) drawPanel(true); };
document.addEventListener('focusout', e => { const b = e.target.closest?.('[data-time="total"]'); if (b && !b.contains(e.relatedTarget)) takeTotal(b); });
document.addEventListener('keydown', e => { if (e.key !== 'Enter' || e.isComposing) return; const b = e.target.closest?.('[data-time="total"]'); if (b) { takeTotal(b); e.target.blur(); } else if (e.target.closest?.('#home .new') && e.target.tagName === 'INPUT') $('[data-act="create"]').click(); });
$('#rail').innerHTML = '<small>레퍼런스 더하기</small>' + Object.entries(KO).map(([k, v]) => `<button data-act="add" data-v="${k}" style="--c:var(--${k})"><i></i>${v}</button>`).join('') + '<small>이야기</small>' + [['scenario', '시나리오', 'story'], ['people', '인물', 'cast']].map(([k, v, c]) => `<button data-act="add" data-v="${k}" style="--c:var(--${c})"><i></i>${v}</button>`).join('');
addEventListener('beforeunload', e => { if (S.dirty) { save(); e.preventDefault(); } });
addEventListener('resize', () => S.g && drawWires());
addEventListener('hashchange', tell(async () => { const id = location.hash.slice(1); if (id && id !== S.pid) await open(id); else if (!id && S.pid) await home(); }));
tell(async () => { S.me = await api('/api/me'); S.share = S.me.share; const id = location.hash.slice(1); if (id) { try { return await open(id); } catch { /* 없는 작품이면 처음 화면으로 */ } } await home(); })();
