/* Curio · Coach (10.93) — the Coach tab of Ask AI (same on the web and in the desktop app).
   Today · Goals pipeline · Mistakes & lessons · About me · Access · Check-ins · Settings. Nothing is deleted here: notes and goals are archived. */
(function () {
  'use strict';
  let C = null;                       // helpers from ai.js: h, ic, toast, api, newChat, go
  let D = null;                       // the last panel data
  const SECTIONS = [['today', 'Today', '☀️'], ['goals', 'Goals pipeline', '🎯'], ['mistakes', 'Mistakes & lessons', '🧱'], ['me', 'About me', '🙂'], ['access', 'What the coach can see', '🔑'], ['log', 'Check-ins sent', '💬'], ['settings', 'Coach settings', '⚙️']];
  const esc = (t) => String(t == null ? '' : t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const wa = (t) => esc(t).split('```').map((b, i) => i % 2 ? `<pre>${b.replace(/^\n/, '')}</pre>` : b.replace(/\*([^*\n]+)\*/g, '<b>$1</b>').replace(/(^|\s)_([^_\n]+)_(?=\s|$)/g, '$1<i>$2</i>').replace(/\n/g, '<br>')).join('');
  const when = (ts) => ts ? new Date(ts * 1000).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '';
  const day = (s) => s ? new Date(String(s).slice(0, 10) + 'T12:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';

  async function load() { D = await C.api('panel'); return D; }
  function card(title, ...kids) { const h = C.h; return h('div', { class: 'ccard' }, title ? h('h3', {}, title) : null, ...kids); }
  function btn(label, fn, cls = '') { return C.h('button', { class: 'btn ' + cls, onclick: async (e) => { const b = e.currentTarget; b.disabled = true; try { await fn(); } catch (err) { C.toast(err.message); } b.disabled = false; } }, label); }
  const bar = (p) => C.h('div', { class: 'cprog' }, C.h('i', { style: `width:${Math.max(0, Math.min(100, +p || 0))}%` }));

  // ── Today ──
  function today(el) {
    const h = C.h, w = D.whatsapp, t = D.today;
    const status = w.connected ? (w.open ? `WhatsApp is open — check-ins go there (until ${new Date(w.open_until * 1000).toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' })}).`
      : 'WhatsApp is closed for free messages (24 hours after your last message there). Send Curio any message on WhatsApp to open it — until then check-ins wait here.') : 'WhatsApp is not connected — check-ins show here.';
    const sched = D.cfg.on ? D.schedule.map(s => `${s.label} ${s.at}`).join(' · ') + ` · Friday weekend plan ${D.cfg.weekend_at} · Sunday week planning ${D.cfg.weekly_at}` : 'The coach is off (Coach settings).';
    const preview = h('div', { class: 'cprev' });
    el.append(card('Your coach', h('p', { class: 'cmuted' }, status), h('p', { class: 'cmuted' }, 'Check-ins: ' + sched),
      h('div', { class: 'row' }, btn('Send me a check-in now', async () => { const r = await C.api('send_now', {}); C.toast(r.status.startsWith('sent') ? 'Sent on WhatsApp ✓' : 'Saved here: ' + r.status); preview.innerHTML = wa(r.text); }, 'primary'),
        btn('Preview one', async () => { preview.textContent = 'Writing…'; const r = await C.api('preview', {}); preview.innerHTML = `<small>${esc(r.style)}${r.image ? ' · with a picture' : ''}</small><br>` + wa(r.text); }),
        btn('Talk to your coach', async () => C.newChat())), preview));
    const warn = (D.checks || []).filter(c => c.level === 'warn');
    if (warn.length) el.append(h('div', { class: 'ccard cwarnbox' }, h('h3', {}, '⚠️ The coach sees this in your plans'), ...warn.map(c => h('div', { class: 'cwarn' }, h('b', {}, c.title), h('span', {}, c.detail))),
      h('div', { class: 'row' }, btn('Open Mistakes & lessons', async () => C.open('mistakes')))));
    if (t) {
      const tl = (t.timeline || []).map(x => h('div', { class: 'crow st-' + x.state }, h('span', { class: 'ctime' }, x.time || '—'), h('span', { class: 'cgrow' }, x.title), h('span', { class: 'cstate' }, { done: '✅', missed: '❌', late: '⏳', upcoming: '·', skipped: '⤼' }[x.state] || '')));
      el.append(card(`Today — ${t.done || 0} of ${t.total || 0} done`, bar(t.total ? (t.done / t.total) * 100 : 0), tl.length ? h('div', { class: 'clist2' }, tl) : h('p', { class: 'cmuted' }, 'Nothing planned in the Tracker today.'),
        (t.strip || []).length ? h('div', { class: 'cstrip' }, t.strip.map(s => h('div', { class: 'cday', title: `${s.day}: ${s.done}/${s.total}` }, h('i', { style: `height:${s.total ? Math.round(s.done / s.total * 100) : 0}%` }), h('small', {}, day(s.day).split(' ')[0])))) : null));
    } else el.append(card('Today', h('p', { class: 'cmuted' }, 'The coach cannot see the Tracker (What the coach can see).')));
    const G = D.goals;
    el.append(card("This week's focus", ...(G.week_items.length ? G.week_items.map(wi => h('div', { class: 'crow' }, h('span', { class: 'cgrow' }, wi.title), h('span', { class: 'cstate' }, wi.status === 'done' ? '✅' : ''))) : [h('p', { class: 'cmuted' }, 'Not set yet — pick 1 to 3 things for this week in Goals pipeline.')]),
      h('div', { class: 'row' }, btn('Open Goals pipeline', async () => C.open('goals')))));
    const wk = h('textarea', { class: 'inp ctext', rows: 3, placeholder: 'What do you want this weekend to bring? 1–2 goal tasks, rest, family…' }); wk.value = (G.this_week || {}).weekend || '';
    el.append(card('Weekend plan', wk, h('div', { class: 'row' }, btn('Save', async () => { await C.api('week_save', { weekend: wk.value }); C.toast('Weekend plan saved ✓'); }, 'primary'))));
  }

  // ── Goals pipeline ──
  function goalsView(el) {
    const h = C.h, G = D.goals;
    const editor = h('div', { class: 'ceditor' });
    const form = (lvl, g = {}) => {
      const title = h('input', { class: 'inp', value: g.title || '', placeholder: { dream: 'A dream (no date)', goal: "A goal for this year", milestone: 'A milestone for this month', week: 'One focus for this week' }[lvl] });
      const why = h('textarea', { class: 'inp ctext', rows: 2, placeholder: 'Why it matters to you' }); why.value = g.why || '';
      const prog = h('input', { type: 'range', min: 0, max: 100, step: 5, value: g.progress || 0 });
      const target = h('input', { class: 'inp', type: 'date', value: (g.target || g.due || '').slice(0, 10) });
      const metric = h('input', { class: 'inp', value: g.metric || '', placeholder: 'How you will know it is done (e.g. 3 client projects)' });
      const parents = lvl === 'milestone' ? G.goals.filter(x => !x.done).map(x => ['g:' + x.id, x.title]) : lvl === 'week' ? [...G.milestones.filter(m => m.status === 'active').map(m => [m.id, 'Milestone: ' + m.title]), ...G.goals.filter(x => !x.done).map(x => ['g:' + x.id, 'Goal: ' + x.title])] : [];
      const par = parents.length ? h('select', { class: 'inp' }, h('option', { value: '' }, 'Part of… (optional)'), parents.map(([v, t]) => h('option', { value: v, selected: v === g.parent }, t))) : null;
      const status = (lvl === 'milestone' || lvl === 'week') ? h('select', { class: 'inp' }, ['active', 'done', 'paused', 'dropped'].map(s => h('option', { value: s, selected: s === (g.status || 'active') }, s))) : null;
      editor.replaceChildren(card((g.id ? 'Edit ' : 'New ') + { dream: 'dream', goal: 'goal', milestone: 'milestone', week: 'focus for this week' }[lvl],
        title, why, (lvl !== 'dream') ? h('label', { class: 'clabel' }, 'Progress ', prog) : null, (lvl === 'goal' || lvl === 'milestone') ? h('label', { class: 'clabel' }, 'By ', target) : null,
        (lvl === 'milestone' || lvl === 'week') ? metric : null, par, status,
        h('div', { class: 'row' }, btn('Save', async () => {
          const a = { level: lvl, id: g.id, title: title.value, why: why.value };
          if (lvl !== 'dream') a.progress = +prog.value;
          if (lvl === 'goal') a.due = target.value || null; if (lvl === 'milestone') a.target = target.value || null;
          if (lvl === 'milestone' || lvl === 'week') { a.metric = metric.value; a.status = status.value; if (par) a.parent = par.value || null; }
          await C.api('goal_save', a); C.toast('Saved ✓'); await load(); C.open('goals');
        }, 'primary'), (g.id && (lvl === 'milestone' || lvl === 'week')) ? btn('Archive', async () => { await C.api('goal_archive', { id: g.id }); await load(); C.open('goals'); }) : null,
          btn('Close', async () => editor.replaceChildren()))));
      editor.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); title.focus();
    };
    const item = (lvl, g, sub) => h('div', { class: 'citem' + ((g.done || g.status === 'done') ? ' done' : ''), onclick: () => form(lvl, g) },
      h('b', {}, g.title), sub ? h('small', {}, sub) : null, (lvl !== 'dream' && (g.progress || 0) > 0) ? bar(g.progress) : null);
    const col = (title, hint, lvl, list, sub) => h('div', { class: 'ccol' }, h('div', { class: 'ccolh' }, h('b', {}, title), h('button', { class: 'btn sm', onclick: () => form(lvl) }, '+')),
      h('small', { class: 'cmuted' }, hint), ...(list.length ? list.map(g => item(lvl, g, sub && sub(g))) : [h('div', { class: 'cempty' }, 'Nothing yet')]));
    const gname = (p) => { if (!p) return ''; if (String(p).startsWith('g:')) { const x = G.goals.find(z => 'g:' + z.id === p); return x ? '↑ ' + x.title : ''; } const m = G.milestones.find(z => z.id === p); return m ? '↑ ' + m.title : ''; };
    el.append(card('One list for your goals', h('p', { class: 'cmuted' }, 'Big dreams → this year’s goals → this month’s milestones → 1–3 focus items for this week → today’s tasks in the Tracker. The coach checks the week and the day against this.'),
      h('div', { class: 'cwarn info' }, h('b', {}, 'Dreams and ' + new Date().getFullYear() + ' goals are the same list as Tracker › Inspo'), h('span', {}, 'Add, change or tick one here or there — it is one copy, so it can never disagree. Milestones and This week are the plan under them and live here; Tracker › Inspo shows each goal’s plan.'))));
    const sugg = ['A house for the family', 'Brother in Beaconhouse', 'My own agency'].filter(s => !G.dreams.concat(G.goals).some(x => x.title.toLowerCase().includes(s.split(' ').slice(-1)[0].toLowerCase())));
    if (sugg.length) el.append(h('div', { class: 'row csugg' }, h('small', { class: 'cmuted' }, 'You told me about these — add as dreams?'), sugg.map(s => btn('+ ' + s, async () => { await C.api('goal_save', { level: 'dream', title: s }); await load(); C.open('goals'); }))));
    el.append(h('div', { class: 'cpipe' },
      col('Dreams', 'No dates. Same list as Tracker › Inspo › Raw dreams.', 'dream', G.dreams.filter(x => !x.done)),
      col(`${new Date().getFullYear()} goals`, 'Measurable, this year. Same list as Tracker › Inspo.', 'goal', G.goals, g => [g.due ? 'by ' + day(g.due) : '', g.done ? 'achieved' : ''].filter(Boolean).join(' · ')),
      col('Milestones', 'This month — steps to a goal.', 'milestone', G.milestones, m => [gname(m.parent), m.target ? 'by ' + day(m.target) : '', m.status !== 'active' ? m.status : ''].filter(Boolean).join(' · ')),
      col('This week', '1–3 things. Then plan them as tasks.', 'week', G.week_items, w => [gname(w.parent), w.status !== 'active' ? w.status : ''].filter(Boolean).join(' · '))));
    el.append(editor);
    if (G.old_week_items.length) el.append(card('Still open from earlier weeks', ...G.old_week_items.map(w => h('div', { class: 'crow' }, h('span', { class: 'cgrow' }, w.title),
      btn('This week', async () => { await C.api('move_week_item', { id: w.id, to: 'this_week' }); await load(); C.open('goals'); }),
      btn('Done', async () => { await C.api('move_week_item', { id: w.id, to: 'done' }); await load(); C.open('goals'); }),
      btn('Drop', async () => { await C.api('move_week_item', { id: w.id, to: 'drop' }); await load(); C.open('goals'); })))));
    const wk = h('textarea', { class: 'inp ctext', rows: 3, placeholder: 'Weekend plan' }); wk.value = (G.this_week || {}).weekend || '';
    const rv = h('textarea', { class: 'inp ctext', rows: 3, placeholder: 'Review of this week: what worked, what did not, what to change' }); rv.value = (G.this_week || {}).review || '';
    el.append(card('This week (' + day(G.week) + ')', h('label', { class: 'clabel' }, 'Weekend plan'), wk, h('label', { class: 'clabel' }, 'Week review'), rv,
      h('div', { class: 'row' }, btn('Save', async () => { await C.api('week_save', { weekend: wk.value, review: rv.value }); C.toast('Saved ✓'); }, 'primary')),
      (G.last_week || {}).review ? h('p', { class: 'cmuted' }, 'Last week: ' + G.last_week.review) : null));
  }

  // ── Mistakes & lessons ──
  function mistakesView(el) {
    const h = C.h, A = Object.fromEntries(D.areas || []);
    const editor = h('div', { class: 'ceditor' });
    const form = (m = {}) => {
      const title = h('input', { class: 'inp', value: m.title || '', placeholder: 'Short name — e.g. "Too many things at once", "Careless with a client"' });
      const what = h('textarea', { class: 'inp ctext', rows: 4, placeholder: 'What happened (your words). Each time it happens again, add a line.' }); what.value = m.what || '';
      const lesson = h('textarea', { class: 'inp ctext', rows: 2, placeholder: 'The lesson — what to do instead next time' }); lesson.value = m.lesson || '';
      const area = h('select', { class: 'inp' }, (D.areas || []).map(([k, t]) => h('option', { value: k, selected: k === (m.area || 'other') }, t)));
      const status = h('select', { class: 'inp' }, [['active', 'Still working on it'], ['better', 'Getting better — not happening now']].map(([k, t]) => h('option', { value: k, selected: k === (m.status || 'active') }, t)));
      editor.replaceChildren(card(m.id ? 'Edit mistake' : 'New mistake to watch', title, h('div', { class: 'cgrid2' }, h('label', { class: 'clabel' }, 'Area', area), h('label', { class: 'clabel' }, 'Status', status)),
        h('label', { class: 'clabel' }, 'What happened', what), h('label', { class: 'clabel' }, 'Lesson', lesson),
        h('div', { class: 'row' }, btn('Save', async () => { await C.api('mistake_save', { id: m.id, title: title.value, what: what.value, lesson: lesson.value, area: area.value, status: status.value }); C.toast('Saved ✓'); await load(); C.open('mistakes'); }, 'primary'),
          m.id ? btn('It happened again', async () => { await C.api('mistake_save', { id: m.id, again: true }); C.toast('Counted ✓ — the coach will watch it closer'); await load(); C.open('mistakes'); }) : null,
          m.id ? btn('Archive', async () => { await C.api('mistake_archive', { id: m.id }); await load(); C.open('mistakes'); }) : null,
          btn('Close', async () => editor.replaceChildren()))));
      editor.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); title.focus();
    };
    const cks = D.checks || [];
    const NAMES = { today_many: 'Too many tasks in one day', doing_many: 'Starting many things at once', overdue: 'Letting old tasks pile up', overplan: 'Planning more than I can do',
      goals_many: 'Too many goals at once', milestones_many: 'Too many milestones open', week_many: 'Too many focus items in one week' };
    el.append(card('What the coach sees in your plans right now', h('p', { class: 'cmuted' }, 'From your Tracker and Goals — checked again every time the coach writes to you.'),
      ...(cks.length ? cks.map(c => h('div', { class: 'cwarn' + (c.level === 'warn' ? '' : ' info') }, h('b', {}, (c.level === 'warn' ? '⚠️ ' : '• ') + c.title), h('span', {}, c.detail),
        c.level === 'warn' ? h('button', { class: 'btn sm', onclick: () => form({ title: NAMES[c.id] || c.title, area: c.area, what: new Date().toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) + ': ' + c.title, lesson: c.detail }) }, 'Save as a mistake to watch') : null))
        : [h('p', { class: 'cmuted' }, 'Nothing worrying in your plans right now ✓')])));
    const src = { me: 'you wrote it', 'coach chat': 'from a coach talk', whatsapp: 'from WhatsApp', 'ask ai': 'from Ask AI', coach: 'the coach saw it' };
    const item = (m) => h('div', { class: 'citem cmis' + (m.status === 'better' ? ' done' : ''), onclick: () => form(m) },
      h('div', { class: 'row', style: 'gap:6px;flex-wrap:wrap' }, h('b', {}, m.title), h('span', { class: 'cpill' }, A[m.area] || 'Other'), m.times > 1 ? h('span', { class: 'cpill hot' }, m.times + '× so far') : null),
      m.lesson ? h('span', {}, '→ ' + m.lesson) : null,
      h('small', {}, [src[m.source] || m.source, m.last_seen ? 'last ' + when(m.last_seen) : '', m.recalls ? `reminded ${m.recalls}×` : ''].filter(Boolean).join(' · ')));
    const act = D.mistakes.filter(m => m.status === 'active'), better = D.mistakes.filter(m => m.status !== 'active');
    el.append(card('Mistakes & lessons', h('p', { class: 'cmuted' }, 'The mistakes you don’t want to repeat. You can write them here, or just tell Curio on WhatsApp or in a chat (“ye meri galti thi…”) — they land here. The coach checks your plans against them, reminds you before a repeat, and tells you when one stops happening.'),
      h('div', { class: 'row' }, btn('+ Add a mistake', async () => form(), 'primary')),
      ...(act.length ? act.map(item) : [h('p', { class: 'cmuted' }, 'Nothing here yet.')])));
    el.append(editor);
    if (better.length) el.append(card('Getting better', ...better.map(item)));
  }

  // ── About me ──
  function me(el) {
    const h = C.h, inputs = {};
    const hints = { name: 'Inshall Adnan', age: '', city: 'Karachi', routine: 'e.g. office 9–5, home 6:30, client work 7–12, sleep ~2', work: 'e.g. my brands, the projects I am on, my own store, regular clients', past: 'e.g. where I grew up, what I studied, big turning points, how life was and how it is now', type: 'e.g. INTJ, introvert…', tone: 'e.g. like a friend, straight, Roman Urdu, no lectures', never: 'e.g. never shame me, never message after 1:30 am' };
    const rows = D.fields.map(([k, label]) => { const t = h('textarea', { class: 'inp ctext', rows: k === 'name' || k === 'age' || k === 'city' ? 1 : 2, placeholder: hints[k] || '' }); t.value = D.profile[k] || ''; inputs[k] = t; return h('label', { class: 'cfield' }, h('span', {}, label), t); });
    el.append(card('About me', h('p', { class: 'cmuted' }, 'Your own words — the coach (and Ask AI) read this. Write as much or as little as you like.'), h('div', { class: 'cform' }, rows),
      h('div', { class: 'row' }, btn('Save', async () => { const a = {}; for (const k in inputs) a[k] = inputs[k].value; await C.api('save_profile', a); C.toast('Saved ✓'); }, 'primary'))));
    const G = D.goals || { dreams: [], goals: [] };                          // 10.94: dreams are not typed here any more — one list, in the Tracker
    el.append(card('My dreams and ' + new Date().getFullYear() + ' goals', h('p', { class: 'cmuted' }, 'These come from your one goals list (Tracker › Inspo = Coach › Goals pipeline), so they are never written twice.'),
      ...(G.dreams.filter(x => !x.done).length ? [h('small', { class: 'clabel' }, 'Dreams'), ...G.dreams.filter(x => !x.done).map(x => h('div', { class: 'crow' }, h('span', { class: 'cgrow' }, x.title)))] : []),
      ...(G.goals.length ? [h('small', { class: 'clabel' }, 'Goals'), ...G.goals.map(x => h('div', { class: 'crow' + (x.done ? ' st-done' : '') }, h('span', { class: 'cgrow' }, x.title)))] : []),
      h('div', { class: 'row' }, btn('Edit in Goals pipeline', async () => C.open('goals')))));
    const list = h('div', {});
    const noteRow = (n) => {
      const t = h('input', { class: 'inp', value: n.title || '', placeholder: 'Title' });
      const b = h('textarea', { class: 'inp ctext', rows: 4, placeholder: 'Anything the coach should know — a habit, a rule for yourself, something that happened…' }); b.value = n.body || '';
      return h('div', { class: 'cnote' }, t, b, h('div', { class: 'row' }, btn('Save', async () => { const r = await C.api('note_save', { id: n.id, title: t.value, body: b.value }); n.id = r.id; C.toast('Saved ✓'); }, 'primary'),
        n.id ? btn('Archive', async () => { await C.api('note_archive', { id: n.id }); await load(); C.open('me'); }) : null));
    };
    list.append(...D.notes.map(noteRow));
    el.append(card('Notes for my coach', list, h('div', { class: 'row' }, btn('+ New note', async () => list.prepend(noteRow({}))))));
  }

  // ── Access ──
  function access(el) {
    const h = C.h, A = Object.assign({}, D.access);
    const toggles = D.access_list.map(([k, name, what]) => { const cb = h('input', { type: 'checkbox' }); cb.checked = !!A[k]; cb.onchange = () => { A[k] = cb.checked; }; return h('label', { class: 'ctoggle' }, cb, h('b', {}, name), h('small', {}, what)); });
    const off = new Set(A.off_dbs || []);
    const dbs = D.dbs.filter(d => !d.copy).map(d => { const cb = h('input', { type: 'checkbox' }); cb.checked = !off.has(d.id); cb.onchange = () => { cb.checked ? off.delete(d.id) : off.add(d.id); }; return h('label', { class: 'ctoggle sm' }, cb, h('span', {}, d.title), h('small', {}, d.n + ' entries')); });
    el.append(card('What the coach can see', h('p', { class: 'cmuted' }, 'Only for the coach (check-ins and Talk to your coach). Ask AI itself still answers from all your Curio.'), h('div', { class: 'ctoggles' }, toggles),
      h('h4', {}, 'Docs databases'), h('p', { class: 'cmuted' }, 'Untick the ones the coach should not read (when “Other Docs pages” is on).'), h('div', { class: 'ctoggles cols' }, dbs),
      h('div', { class: 'row' }, btn('Save', async () => { A.off_dbs = [...off]; await C.api('set_access', A); C.toast('Saved ✓'); await load(); }, 'primary'))));
  }

  // ── Check-ins sent ──
  function log(el) {
    const h = C.h;
    if (!D.log.length) { el.append(card('Check-ins sent', h('p', { class: 'cmuted' }, 'Nothing yet. The first check-in comes at the next time in Coach settings — or press “Send me a check-in now” on Today.'))); return; }
    el.append(card('Check-ins sent', ...D.log.map(r => h('div', { class: 'clog' }, h('div', { class: 'clogh' }, h('b', {}, ({ morning: 'Morning plan', midday: 'Midday nudge', evening: 'Evening check', night: 'Night review', followup: 'Follow-up', weekend: 'Weekend plan', weekly: 'Week planning', test: 'Sent now' }[r.kind] || r.kind)),
      h('span', { class: 'cpill' }, r.style || ''), r.image ? h('span', { class: 'cpill' }, '🖼 picture') : null, h('span', { class: 'cgrow' }), h('small', {}, when(r.ts) + ' · ' + (r.status || ''))), h('div', { class: 'cwa', html: wa(r.text) })))));
  }

  // ── Settings ──
  function settings(el) {
    const h = C.h, c = JSON.parse(JSON.stringify(D.cfg));
    const on = h('input', { type: 'checkbox' }); on.checked = !!c.on;
    const sel = (opts, v) => h('select', { class: 'inp' }, opts.map(([k, t]) => h('option', { value: k, selected: String(k) === String(v) }, t)));
    const chan = sel([['whatsapp', 'WhatsApp (and here)'], ['panel', 'Only here in Curio']], c.channel);
    const inten = sel([['light', 'Light — morning + night'], ['normal', 'Normal — morning, evening, night'], ['strict', 'Strict — 4 a day + faster follow-ups']], c.intensity);
    const times = {}; const trow = D.slots.map(s => { const t = h('input', { class: 'inp', type: 'time', value: c.times[s.id] }); times[s.id] = t; return h('label', { class: 'clabel' }, s.label, t); });
    const qf = h('input', { class: 'inp', type: 'time', value: c.quiet_from }), qt = h('input', { class: 'inp', type: 'time', value: c.quiet_to });
    const fu = h('input', { class: 'inp', type: 'number', min: 0.5, max: 12, step: 0.5, value: c.followup_h }), mx = h('input', { class: 'inp', type: 'number', min: 1, max: 12, value: c.max_day });
    const days = [[0, 'Monday'], [1, 'Tuesday'], [2, 'Wednesday'], [3, 'Thursday'], [4, 'Friday'], [5, 'Saturday'], [6, 'Sunday']];
    const wd = sel(days, c.weekend_day), wa_ = h('input', { class: 'inp', type: 'time', value: c.weekend_at }), kd = sel(days, c.weekly_day), ka = h('input', { class: 'inp', type: 'time', value: c.weekly_at });
    el.append(card('Coach settings', h('label', { class: 'ctoggle' }, on, h('b', {}, 'Coach is on'), h('small', {}, 'Check-ins at the times below')),
      h('div', { class: 'cgrid2' }, h('label', { class: 'clabel' }, 'Where', chan), h('label', { class: 'clabel' }, 'How often', inten)), h('div', { class: 'cgrid2' }, trow),
      h('div', { class: 'cgrid2' }, h('label', { class: 'clabel' }, 'Quiet from', qf), h('label', { class: 'clabel' }, 'Quiet until', qt), h('label', { class: 'clabel' }, 'Follow up after (hours without a reply)', fu), h('label', { class: 'clabel' }, 'At most per day', mx)),
      h('div', { class: 'cgrid2' }, h('label', { class: 'clabel' }, 'Weekend plan on', wd), h('label', { class: 'clabel' }, 'at', wa_), h('label', { class: 'clabel' }, 'Week planning on', kd), h('label', { class: 'clabel' }, 'at', ka)),
      h('p', { class: 'cmuted' }, 'WhatsApp lets Curio write freely for 24 hours after your last message there. When it is closed, check-ins wait here.'),
      h('div', { class: 'row' }, btn('Save', async () => {
        const t = {}; for (const k in times) t[k] = times[k].value;
        await C.api('set_config', { on: on.checked, channel: chan.value, intensity: inten.value, times: t, quiet_from: qf.value, quiet_to: qt.value, followup_h: +fu.value, max_day: +mx.value, weekend_day: +wd.value, weekend_at: wa_.value, weekly_day: +kd.value, weekly_at: ka.value });
        C.toast('Saved ✓'); await load();
      }, 'primary'))));
  }

  const VIEWS = { today, goals: goalsView, mistakes: mistakesView, me, access, log, settings };
  window.CurioCoach = {
    SECTIONS,
    async render(el, section, ctx) {
      C = ctx; el.replaceChildren(C.h('div', { class: 'cmuted', style: 'padding:30px' }, 'Loading…'));
      try { await load(); } catch (e) { el.replaceChildren(C.h('div', { class: 'ccard' }, e.message)); return; }
      const box = C.h('div', { class: 'coach' }); el.replaceChildren(box);
      (VIEWS[section] || today)(box);
    },
  };
})();
