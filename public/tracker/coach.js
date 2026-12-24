/* Curio Tracker › Coach (10.95) — the coach lives in the Tracker now: it watches the Tracker, Calendar, goals and journal and talks to you
   here and on WhatsApp. Five parts: Today · Goals · Mistakes · About me · Settings. One server: POST /api/coach {op, args}.
   Nothing is deleted here — goals, notes and mistakes are archived. The desktop's Tracker shows this same page (?only=coach). */
(function () {
  'use strict';
  let X = null;                                   // helpers from tracker.js: h, toast, sheet, field, inp, chk, desk, goTab
  let D = null, sub = 'today', TALK = null, busy = false;
  try { sub = localStorage.getItem('curio-coach-sub') || 'today'; } catch (e) { /* no storage */ }
  const SUBS = [['today', 'Today'], ['goals', 'Goals'], ['mistakes', 'Mistakes'], ['me', 'About me'], ['settings', 'Settings']];
  const KIND = { morning: 'Morning plan', midday: 'Midday nudge', evening: 'Evening check', night: 'Night review', followup: 'Follow-up', weekend: 'Weekend plan', weekly: 'Week planning', test: 'Sent now' };
  const esc = (t) => String(t == null ? '' : t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const inl = (b) => b.replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/\*([^*\n]+)\*/g, '<b>$1</b>').replace(/(^|\s)_([^_\n]+)_(?=\s|$)/g, '$1<i>$2</i>');
  function tables(b) {                                     // | a | b | rows (with a |---| line) → a small table; everything else as lines
    const L = b.split('\n'), out = []; let i = 0;
    const cells = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
    while (i < L.length) {
      if (/^\s*\|.*\|\s*$/.test(L[i]) && i + 1 < L.length && /^\s*\|?\s*:?-{2,}/.test(L[i + 1])) {
        const head = cells(L[i]); i += 2; const rows = [];
        while (i < L.length && /^\s*\|.*\|\s*$/.test(L[i])) rows.push(cells(L[i++]));
        out.push('<table class="co-tbl"><tr>' + head.map(c => `<th>${inl(c)}</th>`).join('') + '</tr>' + rows.map(r => '<tr>' + r.map(c => `<td>${inl(c)}</td>`).join('') + '</tr>').join('') + '</table>');
      } else out.push(inl(L[i++]) + '<br>');
    }
    return out.join('').replace(/(<br>)+$/, '');
  }
  function block(b) {                                      // ```text … ``` — the WhatsApp "scoreboard" sends a | table in a code block; show it as a table here
    b = b.replace(/^(text|txt|plain|markdown|md)?\n/i, '').replace(/\n+$/, '');
    const cells = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
    const L = b.split('\n').filter(l => l.trim() && !/^\s*\|?\s*:?-{2,}[-:|\s]*$/.test(l));
    if (L.length >= 2 && L.every(l => l.includes('|'))) {
      const [head, ...rows] = L.map(cells);
      return '<table class="co-tbl"><tr>' + head.map(c => `<th>${inl(c)}</th>`).join('') + '</tr>' + rows.map(r => '<tr>' + r.map(c => `<td>${inl(c)}</td>`).join('') + '</tr>').join('') + '</table>';
    }
    return `<pre>${b}</pre>`;
  }
  const fmt = (t) => esc(String(t || '').replace(/\s*\[(?:S|N|F|T)\d+\]/g, '')).split('```').map((b, i) => i % 2 ? block(b) : tables(b.replace(/^\n/, ''))).join('');
  const when = (ts) => ts ? new Date(ts * 1000).toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '';
  const day = (s) => s ? new Date(String(s).slice(0, 10) + 'T12:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) : '';
  const YEAR = new Date().getFullYear();

  async function call(url, body) {
    const r = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Curio': '1' }, body: JSON.stringify(body) });
    if (r.status === 401) { (window.top || window).location.href = '/api/auth/login?next=/%23/tracker'; throw new Error('Signing you in…'); }
    const j = await r.json(); if (j.error) throw new Error(j.error); return j.data;
  }
  const api = (op, args = {}) => call('/api/coach', { op, args });
  const ai = (op, args = {}) => call('/api/ai', { op, args });
  async function load() { D = await api('panel'); return D; }
  const again = async () => { await load(); paint(); };
  function btn(label, fn, cls = '') {
    return X.h('button', { class: 'btn ' + cls, onclick: async (e) => { const b = e.currentTarget; b.disabled = true; try { await fn(); } catch (err) { X.toast(err.message); } b.disabled = false; } }, label);
  }
  const card = (title, ...kids) => X.h('div', { class: 'card' }, title ? X.h('h3', {}, ...[].concat(title)) : null, ...kids);
  const ta = (v, ph, rows = 3) => { const t = X.h('textarea', { class: 'inp', rows, placeholder: ph || '' }); t.value = v || ''; return t; };
  const sel = (opts, v) => X.h('select', { class: 'inp' }, opts.map(([k, t]) => X.h('option', { value: k, selected: String(k) === String(v) }, t)));
  const bar = (p) => X.h('div', { class: 'co-bar' }, X.h('i', { style: { width: Math.max(0, Math.min(100, +p || 0)) + '%' } }));

  // where links go: inside Curio Web (the parent page) or, in the desktop app, through Curio itself
  function openAsk(chatId) {
    try { if (chatId) localStorage.setItem('curio-ai-open', 'chat:' + chatId); } catch (e) { /* no storage */ }
    if (X.desk) { console.log('CURIO:' + JSON.stringify({ to: 'ask', chat: chatId || '' })); return; }
    if (window.parent !== window) window.parent.postMessage({ curio: 'go', to: 'ask' }, location.origin); else location.href = '/#/ask';
  }

  let root = null;
  function paint() {
    const h = X.h;
    if (!root) return;
    const segs = h('div', { class: 'seg' }, SUBS.map(([k, t]) => h('button', { class: k === sub ? 'on' : '', onclick: () => { sub = k; try { localStorage.setItem('curio-coach-sub', k); } catch (e) { /* */ } paint(); } }, t)));
    const body = h('div', { class: 'co' });
    root.replaceChildren(h('div', { class: 'row wrapr', style: { marginBottom: '12px' } }, segs, h('span', { class: 'grow' }),
      h('span', { class: 'faint' }, D.cfg.on ? 'Your coach watches the Tracker, Calendar, goals and journal, and checks in on WhatsApp.' : 'The coach is off — Settings.')), body);
    try { (VIEWS[sub] || today)(body); } catch (e) { body.append(card('Could not show this part', h('div', { class: 'faint' }, e.message))); }
  }

  // ───────────────────────── Today ─────────────────────────
  function today(el) {
    const h = X.h, w = D.whatsapp, G = D.goals, last = (D.log || [])[0], nx = D.next;
    // 1 · the coach's last message + the next check-in
    const prev = h('div', {});
    const waLine = !w.connected ? 'WhatsApp not connected — check-ins show here'
      : w.open ? 'WhatsApp open ✓' : 'WhatsApp closed — send Curio any message there to open it (Meta’s 24-hour rule)';
    const hero = h('div', { class: 'card dark co-hero' },
      h('div', { class: 'row' }, h('div', { class: 'sec', style: { margin: 0 } }, 'YOUR COACH'), h('span', { class: 'grow' }),
        h('span', { class: 'pill', style: { '--c': w.open ? '#3ddc97' : '#ffb38f' } }, waLine.split(' — ')[0])),
      last ? h('div', { class: 'co-msg', html: fmt(last.text) }) : h('div', { class: 'co-msg muted' }, 'No check-in yet. The first one comes at the next time below — or press “Check in now”.'),
      last ? h('div', { class: 'muted', style: { fontSize: '12.5px' } }, (KIND[last.kind] || last.kind) + ' · ' + when(last.ts) + (String(last.status || '').startsWith('sent') ? (last.channel === 'whatsapp' ? ' · sent on WhatsApp' : '') : String(last.status || '').startsWith('waiting') ? ' · waiting here (WhatsApp was closed)' : last.status ? ' · ' + String(last.status).split(' (')[0] : '')) : null,
      h('div', { class: 'co-next' }, nx ? h('span', {}, 'Next: ', h('b', {}, nx.label), ` · ${nx.at}${nx.day === 'tomorrow' ? ' tomorrow' : ''}`) : h('span', {}, 'The coach is off.'),
        h('span', { class: 'grow' }),
        btn('Preview', async () => { prev.innerHTML = '<div class="muted">Writing…</div>'; const r = await api('preview', {}); prev.innerHTML = `<div class="co-prev"><small>${esc(r.style)}${r.image ? ' · with a picture' : ''} — not sent</small><br>${fmt(r.text)}</div>`; }, 'sm'),
        btn('Check in now', async () => { const r = await api('send_now', {}); X.toast(String(r.status).startsWith('sent') ? 'Sent on WhatsApp ✓' : 'Saved here: ' + r.status); await again(); }, 'sm')),
      prev, w.connected && !w.open ? h('div', { class: 'muted', style: { fontSize: '12px', marginTop: '6px' } }, waLine) : null);

    // 2 · talk to the coach, right here
    const log = h('div', { class: 'co-talk' });
    const box = ta('', 'Tell your coach how it is going — or ask “what should I do now?”', 2);
    const send = async () => {
      const text = box.value.trim(); if (!text || busy) return;
      busy = true; box.value = ''; TALK.msgs.push({ role: 'user', content: text }); TALK.msgs.push({ role: 'assistant', content: '…', wait: true }); drawTalk();
      try { const r = await ai('ask', { id: TALK.id, text, src: 'coach' }); TALK.id = r.id || TALK.id; TALK.msgs.pop(); TALK.msgs.push({ role: 'assistant', content: (r.msg && r.msg.content) || '', noted: r.msg && r.msg.noted }); }
      catch (e) { TALK.msgs.pop(); TALK.msgs.push({ role: 'assistant', content: 'Could not answer: ' + e.message }); }
      busy = false; drawTalk(); if ((TALK.msgs[TALK.msgs.length - 1].noted || []).length) load().catch(() => {});
    };
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } });
    function drawTalk() {
      const ms = (TALK && TALK.msgs) || [];
      log.replaceChildren(...(ms.length ? ms.slice(-8).map(m => h('div', { class: 'bub ' + (m.role === 'user' ? 'me' : 'ai') + (m.wait ? ' muted' : ''), html: fmt(m.content) },
        (m.noted || []).length ? h('div', { class: 'faint', style: { marginTop: '4px' } }, '🧱 Noted in Mistakes: ' + m.noted.map(n => n.title).join(', ')) : null))
        : [h('div', { class: 'empty' }, 'Say anything — how your day went, what is stuck, how you feel. It knows your plans, goals and mistakes.')]));
      log.scrollTop = log.scrollHeight;
    }
    const talk = card(['Talk to your coach', h('span', { class: 'sp' }), TALK && TALK.id ? h('button', { class: 'btn sm soft', onclick: () => openAsk(TALK.id) }, 'Full chat ↗') : null,
      h('button', { class: 'btn sm soft', title: 'Start a new talk', onclick: () => { TALK = { id: null, msgs: [] }; drawTalk(); box.focus(); } }, 'New')],
      log, h('div', { class: 'row', style: { alignItems: 'flex-end', marginTop: '8px' } }, box, h('button', { class: 'btn primary', onclick: send }, 'Send')));
    if (TALK) drawTalk(); else { log.replaceChildren(h('div', { class: 'empty' }, 'Loading…')); api('talk', {}).then(t => { TALK = t; drawTalk(); }).catch(() => { TALK = { id: null, msgs: [] }; drawTalk(); }); }
    el.append(h('div', { class: 'grid2 stack co-top' }, hero, talk));

    // 3 · what the coach sees in the plans
    const warn = (D.checks || []).filter(c => c.level === 'warn');
    if (warn.length) el.append(card(['⚠️ The coach sees this in your plans', h('span', { class: 'sp' }), h('button', { class: 'btn sm soft', onclick: () => { sub = 'mistakes'; paint(); } }, 'Mistakes →')],
      ...warn.map(c => h('div', { class: 'co-warn' }, h('b', {}, c.title), h('span', {}, c.detail)))));

    // 4 · this week + the weekend
    const t = D.today, wk = G.this_week || {};
    const strip = t && (t.strip || []).length ? h('div', { class: 'co-strip', title: 'Last 7 days: done / planned' }, t.strip.map(s => h('div', { class: 'co-sday' },
      h('i', { style: { height: (s.total ? Math.max(6, Math.round(s.done / s.total * 100)) : 4) + '%' } }), h('small', {}, new Date(s.day + 'T12:00').toLocaleDateString('en-GB', { weekday: 'narrow' }))))) : null;
    const items = G.week_items.filter(x => x.status === 'active' || x.status === 'done');
    const weekCard = card(['This week', h('span', { class: 'sp' }), t ? h('span', { class: 'faint' }, `today ${t.done || 0}/${t.total || 0} done`) : null],
      strip,
      ...(items.length ? items.map(x => h('div', { class: 'item' + (x.status === 'done' ? ' done' : '') }, X.chk(x.status === 'done', null, async (on) => {
        try { await api('goal_save', { level: 'week', id: x.id, title: x.title, status: on ? 'done' : 'active' }); await again(); } catch (e) { X.toast(e.message); } }),
        h('div', { class: 't' }, h('b', {}, x.title), x.parent ? h('small', {}, parentName(x.parent)) : null)))
        : [h('div', { class: 'empty' }, 'No focus for this week yet. Pick 1 to 3 things.')]),
      h('div', { class: 'row', style: { marginTop: '8px' } }, btn('+ Focus', async () => goalForm('week')), btn('Goals →', async () => { sub = 'goals'; paint(); }, 'soft')));
    const wkt = ta(wk.weekend, 'Weekend plan — 1–2 goal tasks, rest, family…', 3);
    const weekend = card('Weekend plan', wkt, h('div', { class: 'row', style: { marginTop: '8px' } }, btn('Save', async () => { await api('week_save', { weekend: wkt.value }); X.toast('Saved ✓'); }, 'primary')));
    el.append(h('div', { class: 'grid2 stack' }, weekCard, weekend));

    // 5 · remember — the mistakes being watched
    const watch = (D.mistakes || []).filter(m => m.status === 'active').slice(0, 3);
    if (watch.length) el.append(card(['Remember', h('span', { class: 'sp' }), h('button', { class: 'btn sm soft', onclick: () => { sub = 'mistakes'; paint(); } }, 'All mistakes →')],
      ...watch.map(m => h('div', { class: 'item' }, h('div', { class: 't' }, h('b', {}, m.title), m.lesson ? h('small', {}, '→ ' + m.lesson) : null),
        m.times > 1 ? h('span', { class: 'pill', style: { '--c': 'var(--bad)' } }, m.times + '×') : null))));
  }

  // ───────────────────────── Goals ─────────────────────────
  function parentName(p) {
    const G = D.goals;
    if (!p) return '';
    if (String(p).startsWith('g:')) { const x = G.goals.concat(G.dreams).find(z => 'g:' + z.id === p); return x ? '↑ ' + x.title : ''; }
    const m = G.milestones.find(z => z.id === p); return m ? '↑ ' + m.title : '';
  }
  function goalForm(lvl, g = {}) {
    const h = X.h, G = D.goals;
    const title = X.inp(g.title, { dream: 'A dream (no date)', goal: 'A goal for this year', milestone: 'A milestone for this month', week: 'One focus for this week' }[lvl]);
    const why = ta(g.why, 'Why it matters to you', 2);
    const prog = h('input', { type: 'range', min: 0, max: 100, step: 5, value: g.progress || 0, style: { width: '100%' } });
    const target = X.inp((g.target || g.due || '').slice(0, 10), '', 'date');
    const metric = X.inp(g.metric, 'How you will know it is done (e.g. 3 client projects)');
    const parents = lvl === 'milestone' ? G.goals.filter(x => !x.done).map(x => ['g:' + x.id, x.title])
      : lvl === 'week' ? [...G.milestones.filter(m => m.status === 'active').map(m => [m.id, 'Milestone: ' + m.title]), ...G.goals.filter(x => !x.done).map(x => ['g:' + x.id, 'Goal: ' + x.title])] : [];
    const par = parents.length ? sel([['', '— not part of one —'], ...parents], g.parent || '') : null;
    const status = (lvl === 'milestone' || lvl === 'week') ? sel([['active', 'Active'], ['done', 'Done'], ['paused', 'Paused'], ['dropped', 'Dropped']], g.status || 'active') : null;
    const name = { dream: 'dream', goal: YEAR + ' goal', milestone: 'milestone', week: 'focus for this week' }[lvl];
    X.sheet((g.id ? 'Edit ' : 'New ') + name, h('div', {},
      X.field('Name', title), X.field('Why', why),
      lvl !== 'dream' ? X.field('Progress', prog) : null,
      (lvl === 'goal' || lvl === 'milestone') ? X.field('By', target) : null,
      (lvl === 'milestone' || lvl === 'week') ? X.field('Done when', metric) : null,
      par ? X.field('Part of', par) : null, status ? X.field('Status', status) : null,
      (lvl === 'dream' || lvl === 'goal') ? h('div', { class: 'faint', style: { marginTop: '8px' } }, 'Dreams and goals are one list with Tracker › Inspo — a change here shows there too.') : null),
      [...((g.id && (lvl === 'milestone' || lvl === 'week')) ? [['Archive', 'danger', async () => { await api('goal_archive', { id: g.id }); X.toast('Archived'); await again(); }]] : []),
        ['Save', 'primary', async () => {
          const a = { level: lvl, id: g.id, title: title.value, why: why.value };
          if (!a.title.trim()) { X.toast('Give it a name first'); return false; }
          if (lvl !== 'dream') a.progress = +prog.value;
          if (lvl === 'goal') a.due = target.value || null; if (lvl === 'milestone') a.target = target.value || null;
          if (lvl === 'milestone' || lvl === 'week') { a.metric = metric.value; a.status = status.value; if (par) a.parent = par.value || null; }
          try { await api('goal_save', a); X.toast('Saved ✓'); await again(); } catch (e) { X.toast(e.message); return false; }
        }]]);
    setTimeout(() => title.focus(), 250);
  }
  function goals(el) {
    const h = X.h, G = D.goals;
    el.append(h('div', { class: 'faint', style: { margin: '-2px 0 10px' } }, `Dream → ${YEAR} goal → this month’s milestone → 1–3 things this week → today’s tasks. Dreams and goals are the same list as Inspo; milestones and the week are the plan under them.`));
    const it = (lvl, g, subt) => h('div', { class: 'co-gi' + ((g.done || g.status === 'done') ? ' done' : '') + (g.status === 'paused' || g.status === 'dropped' ? ' off' : ''), onclick: () => goalForm(lvl, g) },
      h('b', {}, g.title), subt ? h('small', {}, subt) : null, (lvl !== 'dream' && (g.progress || 0) > 0) ? bar(g.progress) : null);
    const col = (title, hint, lvl, list, subt) => h('div', { class: 'co-col' },
      h('div', { class: 'row' }, h('b', { class: 'grow' }, title), h('button', { class: 'btn sm', title: 'Add', onclick: () => goalForm(lvl) }, '+')),
      h('div', { class: 'faint' }, hint), ...(list.length ? list.map(g => it(lvl, g, subt && subt(g))) : [h('div', { class: 'empty' }, 'Nothing yet')]));
    el.append(h('div', { class: 'co-pipe' },
      col('Dreams', 'No dates. Why it matters.', 'dream', G.dreams.filter(x => !x.done)),
      col(`${YEAR} goals`, 'Measurable, this year.', 'goal', G.goals, g => [g.due ? 'by ' + day(g.due) : '', g.done ? 'achieved' : ''].filter(Boolean).join(' · ')),
      col('This month', 'Milestones — steps to a goal.', 'milestone', G.milestones.filter(m => m.status !== 'dropped'), m => [parentName(m.parent), m.target ? 'by ' + day(m.target) : '', m.status !== 'active' ? m.status : ''].filter(Boolean).join(' · ')),
      col('This week', '1–3 things, then plan them as tasks.', 'week', G.week_items.filter(w => w.status !== 'dropped'), w => [parentName(w.parent), w.status !== 'active' ? w.status : ''].filter(Boolean).join(' · '))));
    if (G.old_week_items.length) el.append(card('Still open from earlier weeks', ...G.old_week_items.map(w => h('div', { class: 'item' }, h('div', { class: 't' }, h('b', {}, w.title), h('small', {}, 'week of ' + day(w.week))),
      btn('This week', async () => { await api('move_week_item', { id: w.id, to: 'this_week' }); await again(); }, 'sm'),
      btn('Done', async () => { await api('move_week_item', { id: w.id, to: 'done' }); await again(); }, 'sm'),
      btn('Drop', async () => { await api('move_week_item', { id: w.id, to: 'drop' }); await again(); }, 'sm soft')))));
    const wk = G.this_week || {};
    const wkt = ta(wk.weekend, 'Weekend plan', 2), rv = ta(wk.review, 'How did this week go? What worked, what did not, what to change', 3);
    el.append(card('Week of ' + day(G.week), X.field('Weekend plan', wkt), X.field('Week review', rv),
      (G.last_week || {}).review ? h('div', { class: 'faint', style: { marginTop: '6px' } }, 'Last week: ' + G.last_week.review) : null,
      h('div', { class: 'row', style: { marginTop: '10px' } }, btn('Save', async () => { await api('week_save', { weekend: wkt.value, review: rv.value }); X.toast('Saved ✓'); }, 'primary'))));
  }

  // ───────────────────────── Mistakes ─────────────────────────
  const NAMES = { today_many: 'Too many tasks in one day', doing_many: 'Starting many things at once', overdue: 'Letting old tasks pile up', overplan: 'Planning more than I can do',
    goals_many: 'Too many goals at once', milestones_many: 'Too many milestones open', week_many: 'Too many focus items in one week' };
  function mistakeForm(m = {}) {
    const h = X.h;
    const title = X.inp(m.title, 'Short name — e.g. “Too many things at once”');
    const what = ta(m.what, 'What happened, in your words. Each time it happens again, add a line.', 4);
    const lesson = ta(m.lesson, 'The lesson — what to do instead next time', 2);
    const area = sel(D.areas || [['other', 'Other']], m.area || 'other');
    const status = sel([['active', 'Still working on it'], ['better', 'Getting better — not happening now']], m.status || 'active');
    X.sheet(m.id ? 'Mistake' : 'New mistake to watch', h('div', {}, X.field('Name', title), h('div', { class: 'grid2' }, X.field('Area', area), X.field('Status', status)),
      X.field('What happened', what), X.field('Lesson', lesson),
      m.id ? h('div', { class: 'faint', style: { marginTop: '8px' } }, [`noted ${m.times || 1}×`, m.recalls ? `the coach reminded you ${m.recalls}×` : '', m.last_seen ? 'last ' + when(m.last_seen) : ''].filter(Boolean).join(' · ')) : null),
      [...(m.id ? [['Archive', 'danger', async () => { await api('mistake_archive', { id: m.id }); await again(); }],
        ['It happened again', '', async () => { await api('mistake_save', { id: m.id, again: true }); X.toast('Counted — the coach will watch it closer'); await again(); }]] : []),
        ['Save', 'primary', async () => {
          if (!title.value.trim()) { X.toast('Give it a short name first'); return false; }
          try { await api('mistake_save', { id: m.id, title: title.value, what: what.value, lesson: lesson.value, area: area.value, status: status.value }); X.toast('Saved ✓'); await again(); }
          catch (e) { X.toast(e.message); return false; }
        }]]);
  }
  function mistakes(el) {
    const h = X.h, A = Object.fromEntries(D.areas || []);
    const cks = D.checks || [];
    el.append(card('What the coach sees in your plans', h('div', { class: 'faint', style: { marginBottom: '6px' } }, 'From your Tracker and goals — checked again every time the coach writes to you.'),
      ...(cks.length ? cks.map(c => h('div', { class: 'co-warn' + (c.level === 'warn' ? '' : ' info') }, h('b', {}, c.title), h('span', {}, c.detail),
        c.level === 'warn' ? h('button', { class: 'btn sm', onclick: () => mistakeForm({ title: NAMES[c.id] || c.title, area: c.area, what: day(new Date().toISOString()) + ': ' + c.title, lesson: c.detail }) }, 'Save as a mistake to watch') : null))
        : [h('div', { class: 'empty' }, 'Nothing worrying in your plans right now ✓')])));
    const src = { me: 'you wrote it', 'coach chat': 'from a coach talk', whatsapp: 'from WhatsApp', 'ask ai': 'from Ask AI', coach: 'the coach saw it' };
    const row = (m) => h('div', { class: 'item' + (m.status === 'better' ? ' done' : ''), style: { cursor: 'pointer' }, onclick: () => mistakeForm(m) },
      h('div', { class: 't' }, h('b', {}, m.title), m.lesson ? h('small', { style: { display: 'block', color: 'var(--ink)' } }, '→ ' + m.lesson) : null,
        h('small', {}, [A[m.area] ? A[m.area].split(' — ')[0] : 'Other', src[m.source] || m.source, m.recalls ? `reminded ${m.recalls}×` : ''].filter(Boolean).join(' · '))),
      m.times > 1 ? h('span', { class: 'pill', style: { '--c': 'var(--bad)' } }, m.times + '× so far') : null);
    const act = D.mistakes.filter(m => m.status === 'active'), better = D.mistakes.filter(m => m.status !== 'active');
    el.append(card(['Mistakes to watch', h('span', { class: 'sp' }), h('button', { class: 'btn sm primary', onclick: () => mistakeForm() }, '+ Mistake')],
      h('div', { class: 'faint', style: { marginBottom: '4px' } }, 'Write them here, or just say it on WhatsApp or to your coach (“ye meri galti thi…”) — it lands here. The coach checks your plans against them and reminds you before a repeat.'),
      ...(act.length ? act.map(row) : [h('div', { class: 'empty' }, 'Nothing here yet.')])));
    if (better.length) el.append(card('Getting better', ...better.map(row)));
  }

  // ───────────────────────── About me ─────────────────────────
  function me(el) {
    const h = X.h, inputs = {};
    const hints = { name: 'Your name', city: 'Karachi', routine: 'e.g. office 9–5, home 6:30, client work 7–12', work: 'Brands, projects, stores, clients', past: 'Where you come from, what you studied, turning points',
      type: 'e.g. introvert…', tone: 'e.g. like a friend, straight, Roman Urdu, no lectures', never: 'e.g. never shame me' };
    const short = new Set(['name', 'age', 'city']);
    const rows = D.fields.map(([k, label]) => { const t = ta(D.profile[k], hints[k] || '', short.has(k) ? 1 : 3); inputs[k] = t; return h('div', { class: short.has(k) ? '' : 'co-wide' }, h('label', { class: 'l' }, label), t); });
    el.append(card(['About me', h('span', { class: 'sp' }), btn('Save', async () => { const a = {}; for (const k in inputs) a[k] = inputs[k].value; await api('save_profile', a); X.toast('Saved ✓'); }, 'sm primary')],
      h('div', { class: 'faint' }, 'Your own words — the coach and Ask AI read this. Change anything any time.'), h('div', { class: 'co-form' }, rows),
      h('div', { class: 'row', style: { marginTop: '12px' } }, btn('Save', async () => { const a = {}; for (const k in inputs) a[k] = inputs[k].value; await api('save_profile', a); X.toast('Saved ✓'); }, 'primary'))));
    const G = D.goals;
    el.append(card(['My dreams and ' + YEAR + ' goals', h('span', { class: 'sp' }), h('button', { class: 'btn sm soft', onclick: () => { sub = 'goals'; paint(); } }, 'Goals →')],
      h('div', { class: 'faint' }, 'From your one goals list (Goals here = Inspo), so they are never written twice.'),
      G.goals.length ? h('div', { class: 'sec' }, YEAR + ' GOALS') : null, h('div', { class: 'co-chips' }, G.goals.map(x => h('span', { class: 'co-chip' + (x.done ? ' done' : '') }, x.title))),
      G.dreams.length ? h('div', { class: 'sec' }, 'DREAMS') : null, h('div', { class: 'co-chips' }, G.dreams.filter(x => !x.done).map(x => h('span', { class: 'co-chip' }, x.title)))));
    const list = h('div', { class: 'co-notes' });
    const noteRow = (n) => {
      const t = X.inp(n.title, 'Title'), b = ta(n.body, 'Anything the coach should know — a rule for yourself, something that happened…', 4);
      return h('div', { class: 'co-note' }, t, b, h('div', { class: 'row', style: { marginTop: '6px' } },
        btn('Save', async () => { const r = await api('note_save', { id: n.id, title: t.value, body: b.value }); n.id = r.id; X.toast('Saved ✓'); }, 'sm primary'),
        n.id ? btn('Archive', async () => { await api('note_archive', { id: n.id }); await again(); }, 'sm soft') : null));
    };
    list.append(...D.notes.map(noteRow));
    el.append(card(['Notes for my coach', h('span', { class: 'sp' }), h('button', { class: 'btn sm', onclick: () => list.prepend(noteRow({})) }, '+ Note')], list));
  }

  // ───────────────────────── Settings ─────────────────────────
  function settings(el) {
    const h = X.h, c = JSON.parse(JSON.stringify(D.cfg));
    const on = h('input', { type: 'checkbox' }); on.checked = !!c.on;
    const chan = sel([['whatsapp', 'WhatsApp (and here)'], ['panel', 'Only here in Curio']], c.channel);
    const inten = sel([['light', 'Light — morning + night'], ['normal', 'Normal — morning, evening, night'], ['strict', 'Strict — 4 a day, faster follow-ups']], c.intensity);
    const times = {}; const trow = D.slots.map(s => { const t = X.inp(c.times[s.id], '', 'time'); times[s.id] = t; return X.field(s.label, t); });
    const qf = X.inp(c.quiet_from, '', 'time'), qt = X.inp(c.quiet_to, '', 'time');
    const fu = h('input', { class: 'inp', type: 'number', min: 0.5, max: 12, step: 0.5, value: c.followup_h }), mx = h('input', { class: 'inp', type: 'number', min: 1, max: 12, value: c.max_day });
    const days = [[0, 'Monday'], [1, 'Tuesday'], [2, 'Wednesday'], [3, 'Thursday'], [4, 'Friday'], [5, 'Saturday'], [6, 'Sunday']];
    const wd = sel(days, c.weekend_day), wat = X.inp(c.weekend_at, '', 'time'), kd = sel(days, c.weekly_day), kat = X.inp(c.weekly_at, '', 'time');
    el.append(card('Check-ins', h('label', { class: 'row', style: { gap: '8px', cursor: 'pointer' } }, on, h('b', {}, 'The coach is on'), h('span', { class: 'faint' }, 'it writes at the times below')),
      h('div', { class: 'co-g2' }, X.field('Where', chan), X.field('How often', inten)), h('div', { class: 'co-g4' }, trow),
      h('div', { class: 'co-g4' }, X.field('Quiet from', qf), X.field('Quiet until', qt), X.field('Follow up after (hours)', fu), X.field('At most per day', mx)),
      h('div', { class: 'co-g4' }, X.field('Weekend plan on', wd), X.field('at', wat), X.field('Week planning on', kd), X.field('at', kat)),
      h('div', { class: 'faint', style: { marginTop: '8px' } }, 'WhatsApp lets Curio write freely for 24 hours after your last message there. When it is closed, check-ins wait here in Today.'),
      h('div', { class: 'row', style: { marginTop: '10px' } }, btn('Save', async () => {
        const t = {}; for (const k in times) t[k] = times[k].value;
        await api('set_config', { on: on.checked, channel: chan.value, intensity: inten.value, times: t, quiet_from: qf.value, quiet_to: qt.value, followup_h: +fu.value, max_day: +mx.value,
          weekend_day: +wd.value, weekend_at: wat.value, weekly_day: +kd.value, weekly_at: kat.value });
        X.toast('Saved ✓'); await again();
      }, 'primary'))));
    // what the coach may read
    const A = Object.assign({}, D.access);
    const tog = D.access_list.map(([k, name, what]) => { const cb = h('input', { type: 'checkbox' }); cb.checked = !!A[k]; cb.onchange = () => { A[k] = cb.checked; };
      return h('label', { class: 'co-tog' }, cb, h('div', {}, h('b', {}, name), h('div', { class: 'faint' }, what))); });
    const off = new Set(A.off_dbs || []);
    const dbs = D.dbs.filter(d => !d.copy).map(d => { const cb = h('input', { type: 'checkbox' }); cb.checked = !off.has(d.id); cb.onchange = () => { cb.checked ? off.delete(d.id) : off.add(d.id); };
      return h('label', { class: 'co-tog sm' }, cb, h('span', {}, d.title), h('span', { class: 'faint' }, d.n + '')); });
    el.append(card('What the coach can see', h('div', { class: 'faint', style: { marginBottom: '6px' } }, 'Only for the coach (check-ins and talks). Ask AI itself still answers from all of Curio.'),
      h('div', { class: 'co-togs' }, tog), dbs.length ? h('div', { class: 'sec' }, 'DOCS DATABASES') : null, dbs.length ? h('div', { class: 'co-togs cols' }, dbs) : null,
      h('div', { class: 'row', style: { marginTop: '10px' } }, btn('Save', async () => { A.off_dbs = [...off]; await api('set_access', A); X.toast('Saved ✓'); await again(); }, 'primary'))));
    // every check-in so far
    const logs = D.log || [];
    el.append(card('Check-ins so far', ...(logs.length ? logs.slice(0, 30).map(r => h('div', { class: 'co-log' },
      h('div', { class: 'row', style: { gap: '6px', flexWrap: 'wrap' } }, h('b', {}, KIND[r.kind] || r.kind), r.style ? h('span', { class: 'pill' }, r.style) : null, r.image ? h('span', { class: 'pill' }, '🖼 picture') : null,
        h('span', { class: 'grow' }), h('span', { class: 'faint' }, when(r.ts) + ' · ' + (r.status || ''))), h('div', { class: 'co-msg sm', html: fmt(r.text) })))
      : [h('div', { class: 'empty' }, 'Nothing yet.')])));
  }

  const VIEWS = { today, goals, mistakes, me, settings };
  window.TrackerCoach = {
    async render(p, ctx, section) {
      X = ctx; if (section) { sub = section; try { localStorage.setItem('curio-coach-sub', section); } catch (e) { /* */ } }
      if (!SUBS.some(s => s[0] === sub)) sub = 'today';
      root = X.h('div', {}); p.replaceChildren(D ? root : X.h('div', { class: 'empty' }, 'Loading your coach…'));
      await load(); p.replaceChildren(root); paint();
    },
    open(section) { if (SUBS.some(s => s[0] === section)) { sub = section; try { localStorage.setItem('curio-coach-sub', section); } catch (e) { /* */ } } },
    // Tracker › Home: one line from the coach
    async brief() { return call('/api/coach', { op: 'brief', args: {} }); },
  };
})();
