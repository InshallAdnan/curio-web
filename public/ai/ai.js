/* Curio · Ask AI (10.91) — the same page on Curio Web and inside the desktop app (?desk=1).
   One chat list for web, desktop and WhatsApp · answers with source cards (saves, pages, journal) and follow-up questions ·
   voice through the same speech-to-text as WhatsApp · the model is chosen in one place · "Delete" = Archive (nothing is lost). */
(function () {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const h = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'html') e.innerHTML = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) e.setAttribute(k, v === true ? '' : v);
    }
    for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
    return e;
  };
  const toast = (m) => { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove('on'), 2800); };
  const Q = new URLSearchParams(location.search);
  const DESK = !!Q.get('desk');
  const inFrame = (() => { try { return window.top !== window; } catch (e) { return true; } })();

  async function api(op, args = {}) {
    const r = await fetch('/api/ai', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Curio': '1' }, body: JSON.stringify({ op, args }) });
    if (r.status === 401) {
      if (DESK) throw new Error('Curio Web needs this PC connected again — Settings › Curio Web › Connect desktop.');
      (inFrame ? window.top : window).location.href = '/api/auth/login?next=' + encodeURIComponent('/#/ask'); throw new Error('Signing you in…');
    }
    const j = await r.json(); if (j.error) throw new Error(j.error); return j.data;
  }
  // talk to the shell around this page (web) or to the desktop app (desk)
  const go = (to, extra = {}) => {
    if (DESK) { console.log('CURIO:' + JSON.stringify({ to, ...extra })); return; }      // the desktop app listens (no page change)
    if (inFrame) window.parent.postMessage({ curio: 'go', to, ...extra }, location.origin); else location.href = '/#/' + to;
  };
  const openPage = (id) => go('pages', { doc: id });
  const openSave = (s) => { if (DESK) go('save', { pk: s.pk, url: s.url || '' }); else if (s.url) window.open(s.url, '_blank', 'noopener'); };

  // ── icons ──
  const P = {
    plus: 'M12 5v14M5 12h14', search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3', more: 'M5 12h.01M12 12h.01M19 12h.01',
    pin: 'M9 4h6l-1 6 4 3v2H6v-2l4-3zM12 15v6', archive: 'M3 4h18v4H3zM5 8v12h14V8M10 12h4', edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',
    copy: 'M9 9h11v11H9zM5 15H4V4h11v1', retry: 'M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5', speak: 'M11 5 6 9H2v6h4l5 4zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14',
    mic: 'M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3', stop: 'M7 7h10v10H7z', send: 'M12 19V5M5 12l7-7 7 7',
    menu: 'M4 7h16M4 12h16M4 17h16', chat: 'M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z', wa: 'M3 21l1.6-4.8A9 9 0 1 1 8 19.6zM8.5 9.5c0 3 3 6 6 6l1.5-1.5-2-1-1 1c-1 0-2.5-1.5-2.5-2.5l1-1-1-2z',
    gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
    spark: 'M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2z', back: 'M15 18l-6-6 6-6', compass: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM16 8l-2.5 5.5L8 16l2.5-5.5z',
  };
  const ic = (n, size = 17) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', size); s.setAttribute('height', size);
    s.setAttribute('fill', 'none'); s.setAttribute('stroke', 'currentColor'); s.setAttribute('stroke-width', '1.8'); s.setAttribute('stroke-linecap', 'round'); s.setAttribute('stroke-linejoin', 'round');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', P[n] || ''); s.append(p); return s; };

  // ── state ──
  let CHATS = [], TAB = 'chats', cur = null, busy = false, SEARCH = '', FOUND = null, STATUS = null, PROV = null, poll = null, COACH = null;

  // ── markdown (small and safe) ──
  const esc = (t) => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function md(t, m) {
    const srcs = (m && m.sources) || [], pages = (m && m.pages) || [];
    const blocks = String(t || '').split(/```/);
    return blocks.map((b, i) => {
      if (i % 2) { const nl = b.indexOf('\n'); return '<pre><code>' + esc(nl > -1 ? b.slice(nl + 1) : b) + '</code></pre>'; }
      let x = esc(b);
      x = x.replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, '$1<i>$2</i>');
      x = x.replace(/\[([SN])(\d+)\]/g, (all, k, n) => { const s = srcs.find(z => z.n === k + n); return s ? `<a class="cite${k === 'N' ? ' n' : ''}" data-n="${k}${n}" title="${esc(s.title || '')}">${n}</a>` : ''; });
      x = x.replace(/\[P(\d+)\]/g, (all, n) => { const p = pages[n - 1]; return p ? `<a class="cite n old" data-doc="${esc(p.id)}" title="${esc(p.title)}">${esc(p.icon || '📄')} ${esc(p.title)}</a>` : all; });
      x = x.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
      x = x.replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
      const lines = x.split('\n'); let out = '', list = null, table = null;
      const flushTable = () => { if (table) { out += '<table>' + table.map((r, ri) => '<tr>' + r.map(c => ri ? `<td>${c}</td>` : `<th>${c}</th>`).join('') + '</tr>').join('') + '</table>'; table = null; } };
      for (const ln of lines) {
        if (/^\s*\|.*\|\s*$/.test(ln)) {
          if (list) { out += `</${list}>`; list = null; }
          if (/^\s*\|[\s:|-]+\|\s*$/.test(ln)) continue;
          (table = table || []).push(ln.trim().slice(1, -1).split('|').map(c => c.trim())); continue;
        }
        flushTable();
        const ul = ln.match(/^\s*[-*•]\s+(.*)/), ol = ln.match(/^\s*\d+[.)]\s+(.*)/), hd = ln.match(/^\s*#{1,4}\s+(.*)/);
        const want = ul ? 'ul' : ol ? 'ol' : null;
        if (list && want !== list) { out += `</${list}>`; list = null; }
        if (want) { if (!list) { out += `<${want}>`; list = want; } out += `<li>${(ul || ol)[1]}</li>`; continue; }
        if (hd) { out += `<h4>${hd[1]}</h4>`; continue; }
        out += ln.trim() ? `<p>${ln}</p>` : '';
      }
      flushTable(); if (list) out += `</${list}>`;
      return out;
    }).join('');
  }

  // ── left: the chat list ──
  const side = $('#side'), main = $('#main'), scrim = $('#scrim');
  const openSide = (on) => { side.classList.toggle('open', on); scrim.classList.toggle('on', on); };
  scrim.onclick = () => openSide(false);
  const searchIn = h('input', { placeholder: 'Search chats', spellcheck: 'false' });
  const tabsBox = h('div', { class: 'tabs' });
  const listBox = h('div', { class: 'clist' });
  const archBtn = h('button', { title: 'Archived chats' }, ic('archive', 15), 'Archived');
  const modelBtn = h('button', { title: 'Which AI answers' }, ic('gear', 15), 'AI model');
  side.append(h('div', { class: 'top' },
    h('button', { class: 'newbtn', onclick: () => { openChat(null); openSide(false); } }, ic('plus', 16), 'New chat'),
    h('label', { class: 'search' }, ic('search', 15), searchIn), tabsBox), listBox, h('div', { class: 'foot' }, archBtn, modelBtn));
  archBtn.onclick = () => { TAB = TAB === 'archived' ? 'chats' : 'archived'; loadList(); };
  modelBtn.onclick = (e) => modelPop(e.currentTarget);
  let st = null;
  searchIn.addEventListener('input', () => {
    clearTimeout(st); SEARCH = searchIn.value.trim();
    if (SEARCH.length < 2) { FOUND = null; drawList(); return; }
    st = setTimeout(async () => { try { FOUND = await api('search', { q: SEARCH }); } catch (e) { FOUND = []; } drawList(); }, 280);
  });

  function day0(ts) { const d = new Date(ts * 1000); d.setHours(0, 0, 0, 0); return d.getTime(); }
  function groupOf(r) {
    if (r.pinned && TAB !== 'archived') return 'Pinned';
    const t0 = new Date(); t0.setHours(0, 0, 0, 0); const d = day0(r.updated || r.created || 0), day = 864e5;
    if (d >= t0.getTime()) return 'Today'; if (d >= t0.getTime() - day) return 'Yesterday';
    if (d >= t0.getTime() - 6 * day) return 'This week'; if (d >= t0.getTime() - 30 * day) return 'This month';
    return new Date(d).toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
  }
  function chatItem(r, sub) {
    const badge = r.src === 'whatsapp' ? h('span', { class: 'src wa', title: 'WhatsApp' }, 'WA') : r.src === 'desktop' ? h('span', { class: 'src pc', title: 'From the desktop app' }, 'PC') : null;
    const more = h('button', { class: 'more', title: 'More', onclick: (e) => { e.stopPropagation(); chatMenu(e.currentTarget, r); } }, ic('more', 16));
    return h('div', { class: 'ci' + (cur && cur.id === r.id ? ' on' : ''), onclick: () => { openChat(r.id); openSide(false); } },
      badge, h('div', { class: 't' }, r.title || 'Chat', sub ? h('span', { class: 'sub' }, sub) : null), r.pinned ? h('span', { class: 'pin' }, '●') : null, more);
  }
  function drawList() {
    const wa = CHATS.filter(r => r.src === 'whatsapp');
    tabsBox.replaceChildren(
      h('button', { class: TAB === 'chats' ? 'on' : '', onclick: () => { TAB = 'chats'; loadList(); } }, ic('chat', 14), 'Chats'),
      h('button', { class: TAB === 'whatsapp' ? 'on' : '', onclick: () => { TAB = 'whatsapp'; loadList(); } }, ic('wa', 14), 'WhatsApp', wa.length ? h('span', { class: 'n' }, wa.length) : null),
      h('button', { class: TAB === 'coach' ? 'on' : '', onclick: () => { TAB = 'coach'; loadList(); openCoach(COACH || 'today'); } }, ic('compass', 14), 'Coach'));
    tabsBox.style.display = TAB === 'archived' ? 'none' : '';
    archBtn.classList.toggle('on', TAB === 'archived');
    if (FOUND) {
      listBox.replaceChildren(h('div', { class: 'grp' }, FOUND.length ? 'Found' : 'Nothing found'), ...FOUND.map(r => chatItem(r, r.snippet)));
      return;
    }
    if (TAB === 'coach' && window.CurioCoach) {                      // 10.93: the Coach — its pages, then the talks with the coach
      const out = [h('div', { class: 'grp' }, 'Coach')];
      for (const [k, t, e] of CurioCoach.SECTIONS) out.push(h('div', { class: 'ci' + (COACH === k && !(cur && cur.id) ? ' on' : ''), onclick: () => { openCoach(k); openSide(false); } }, h('span', { class: 'cemoji' }, e), h('div', { class: 't' }, t)));
      out.push(h('div', { class: 'grp', style: 'display:flex;align-items:center' }, 'Talks with your coach', h('span', { style: 'flex:1' }), h('button', { class: 'gbtn', title: 'New talk with your coach', onclick: () => newCoachChat() }, ic('plus', 14))));
      const talks = CHATS.filter(r => r.src === 'coach');
      out.push(...(talks.length ? talks.map(r => chatItem(r)) : [h('div', { class: 'emptylist' }, 'Talk to your coach about your day, your goals or how you feel.')]));
      listBox.replaceChildren(...out); return;
    }
    let rows = TAB === 'whatsapp' ? wa : TAB === 'archived' ? CHATS : CHATS.filter(r => r.src !== 'whatsapp' && r.src !== 'coach');
    if (TAB === 'archived') rows = rows.slice();
    const out = []; let g = null;
    const sorted = rows.slice().sort((a, b) => (TAB !== 'archived' && (b.pinned - a.pinned)) || (b.updated - a.updated));
    for (const r of sorted) { const k = groupOf(r); if (k !== g) { out.push(h('div', { class: 'grp' }, k)); g = k; } out.push(chatItem(r)); }
    if (!rows.length) out.push(h('div', { class: 'emptylist' }, TAB === 'whatsapp' ? 'Your WhatsApp chats with Curio show here.' : TAB === 'archived' ? 'No archived chats. Archived chats can be brought back any time.' : 'Your chats are saved here — on the web and in the desktop app.'));
    if (TAB === 'archived') out.unshift(h('div', { class: 'grp', style: 'display:flex;align-items:center;gap:6px;cursor:pointer', onclick: () => { TAB = 'chats'; loadList(); } }, ic('back', 13), 'Archived'));
    listBox.replaceChildren(...out);
  }
  async function loadList() {
    try { CHATS = await api('chats', TAB === 'archived' ? { archived: true } : {}); } catch (e) { CHATS = []; toast(e.message); }
    drawList();
  }

  function closeMenus() { document.querySelectorAll('.menu, .pop').forEach(m => m.remove()); }
  document.addEventListener('mousedown', (e) => { if (!e.target.closest('.menu, .pop')) closeMenus(); });
  function place(el, anchor) {
    document.body.append(el); const r = anchor.getBoundingClientRect(), w = el.offsetWidth, hh = el.offsetHeight;
    el.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px';
    el.style.top = (r.bottom + hh + 8 > innerHeight ? Math.max(8, r.top - hh - 6) : r.bottom + 6) + 'px';
  }
  function chatMenu(anchor, r) {
    closeMenus();
    const m = h('div', { class: 'menu' });
    const item = (i, t, fn) => h('button', { onclick: async () => { closeMenus(); try { await fn(); } catch (e) { toast(e.message); } } }, ic(i, 15), t);
    m.append(item('edit', 'Rename', async () => { const t = prompt('Chat name', r.title || ''); if (t == null || !t.trim()) return; await api('rename', { id: r.id, title: t.trim() }); if (cur && cur.id === r.id) { cur.title = t.trim(); drawHead(); } loadList(); }));
    if (!r.archived) m.append(item('pin', r.pinned ? 'Unpin' : 'Pin to top', async () => { await api('pin', { id: r.id, on: !r.pinned }); loadList(); }));
    m.append(h('div', { class: 'sep' }));
    m.append(item('archive', r.archived ? 'Bring back' : 'Archive', async () => {
      await api('archive', { id: r.id, on: !r.archived }); toast(r.archived ? 'Chat is back in the list' : 'Archived — find it under Archived');
      if (cur && cur.id === r.id && !r.archived) openChat(null); loadList();
    }));
    place(m, anchor);
  }

  // ── the model (one place to choose) ──
  async function modelPop(anchor) {
    closeMenus();
    const pop = h('div', { class: 'pop' }, h('h4', {}, 'Which AI answers'), h('div', { class: 'faint', style: 'color:var(--muted);font-size:12px' }, 'Loading…'));
    place(pop, anchor);
    let info, chatModels = [];
    try { [info, STATUS] = await Promise.all([api('providers'), api('settings').then(s => s.chatgpt)]); } catch (e) { pop.replaceChildren(h('h4', {}, 'Which AI answers'), h('p', {}, e.message)); return; }
    try { chatModels = STATUS && STATUS.state === 'ready' ? await api('models') : []; } catch (e) { /* not signed in */ }
    PROV = info;
    const body = [h('h4', {}, 'Which AI answers')];
    for (const p of info.providers) {
      const on = p.id === info.provider;
      const sub = p.id === 'chatgpt' ? (STATUS && STATUS.state === 'ready' ? 'Your ChatGPT plan · ' + (p.model || 'default model') : 'Not connected — Settings › AI models') : (p.ready ? 'Key saved · ' + p.model : 'Paste your own key to use it');
      const row = h('div', { class: 'opt' + (on ? ' on' : '') + (p.ready ? ' ready' : '') }, h('span', { class: 'dot' }), h('div', { style: 'flex:1' }, h('b', {}, p.name), h('small', {}, sub)));
      row.onclick = () => {
        if (p.id === 'chatgpt') {
          const sel = h('select', { class: 'inp', style: 'width:100%;margin-top:8px' }, h('option', { value: '' }, 'Default model'), chatModels.map(x => h('option', { value: x.slug, selected: x.slug === p.model }, x.name)));
          const save = h('button', { class: 'btn primary', style: 'margin-top:8px' }, 'Use ChatGPT');
          save.onclick = async () => { try { await api('set_provider', { provider: 'chatgpt', model: sel.value }); toast('ChatGPT will answer ✓'); closeMenus(); drawModelChip(); } catch (e) { toast(e.message); } };
          row.after(h('div', { style: 'padding:0 8px 8px' }, sel, save)); row.onclick = null;
        } else {
          const key = h('input', { class: 'inp', type: 'password', placeholder: p.ready ? 'Saved ✓ — paste a new key to change' : 'Paste your key', autocomplete: 'off', style: 'width:100%;margin-top:8px' });
          const mdl = h('input', { class: 'inp', value: p.model, placeholder: 'Model name', style: 'width:100%;margin-top:6px' });
          const save = h('button', { class: 'btn primary', style: 'margin-top:8px' }, 'Use ' + p.name.split(' (')[0]);
          save.onclick = async () => { try { await api('set_provider', { provider: p.id, model: mdl.value, ...(key.value.trim() ? { key: key.value.trim() } : {}) }); toast(p.name + ' will answer ✓'); closeMenus(); drawModelChip(); } catch (e) { toast(e.message); } };
          row.after(h('div', { style: 'padding:0 8px 8px' }, key, mdl, save)); row.onclick = null;
        }
      };
      body.push(row);
    }
    body.push(h('p', { style: 'font-size:11.5px;color:var(--muted);margin:8px 4px 0' }, 'Same data and the same look-ups whichever AI you pick. Keys are kept encrypted and never shown again.'));
    pop.replaceChildren(...body); place(pop, anchor);
  }
  const modelChip = h('button', { class: 'chip', title: 'Which AI answers' }, ic('spark', 13), h('span', {}, 'AI'));
  modelChip.onclick = (e) => modelPop(e.currentTarget);
  async function drawModelChip() {
    try {
      const [info, s] = await Promise.all([api('providers'), api('settings').then(x => x.chatgpt)]); PROV = info; STATUS = s;
      const p = info.providers.find(x => x.id === info.provider) || info.providers[0];
      modelChip.lastChild.textContent = p.id === 'chatgpt' ? 'ChatGPT' + (p.model ? ' · ' + p.model : (s && s.model ? ' · ' + s.model : '')) : p.name.split(' (')[0] + ' · ' + p.model;
    } catch (e) { /* signed out */ }
  }

  // ── the conversation ──
  const head = h('div', { class: 'head' });
  const log = h('div', { class: 'log' });
  const col = h('div', { class: 'col' }); log.append(col);
  const input = h('textarea', { rows: 1, placeholder: 'Ask anything — your saves, journal, money, plans… or anything at all' });
  const sendBtn = h('button', { class: 'send', title: 'Send (Enter)' }, ic('send', 18));
  const micBtn = h('button', { class: 'mic', title: 'Speak (same voice typing as WhatsApp)' }, ic('mic', 18));
  const recTime = h('span', { class: 'rectime' });
  const composer = h('div', { class: 'composer' }, h('div', { class: 'cbox' }, input, h('div', { class: 'cbar' }, modelChip, recTime, h('span', { class: 'sp' }), micBtn, sendBtn)),
    h('div', { class: 'hint' }, 'Enter to send · Shift+Enter for a new line · it can read your saves, journal, Docs, Finance, Tracker and Calendar'));
  const waNote = h('div', { class: 'composer' }, h('div', { class: 'wa-note' }, 'This is your WhatsApp chat with Curio — reply on WhatsApp. Reminders Curio sent show here too.'));
  main.append(head, log, composer);
  input.addEventListener('input', () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 220) + 'px'; sendBtn.disabled = !input.value.trim() || busy; });
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(); } });
  sendBtn.onclick = () => ask();
  sendBtn.disabled = true;

  function drawHead() {
    const isWa = cur && cur.src === 'whatsapp';
    const kids = [h('button', { class: 'iconbtn menu-only', title: 'Chats', onclick: () => openSide(true) }, ic('menu', 19)),
      h('div', { class: 'title' }, cur && cur.id ? (cur.title || 'Chat') : cur && cur.src === 'coach' ? 'Talk to your coach' : 'New chat')];
    if (isWa) kids.push(h('span', { class: 'badge' }, 'WhatsApp'));
    if (cur && cur.src === 'coach') kids.push(h('span', { class: 'badge coachb' }, 'Coach'));
    if (cur && cur.id) {
      kids.push(h('button', { class: 'iconbtn', title: cur.pinned ? 'Unpin' : 'Pin to top', onclick: async () => { await api('pin', { id: cur.id, on: !cur.pinned }); cur.pinned = !cur.pinned; drawHead(); loadList(); } }, ic('pin', 17)));
      kids.push(h('button', { class: 'iconbtn', title: 'More', onclick: (e) => chatMenu(e.currentTarget, cur) }, ic('more', 18)));
    }
    head.replaceChildren(...kids);
    composer.style.display = isWa ? 'none' : ''; if (isWa && !waNote.isConnected) main.append(waNote); if (!isWa) waNote.remove();
  }

  function fmtTime(ts) { if (!ts) return ''; const d = new Date(ts * 1000); return d.toLocaleString(undefined, { hour: 'numeric', minute: '2-digit', day: 'numeric', month: 'short' }); }
  const PLAT = { instagram: 'IG', pinterest: 'P', youtube: '▶', behance: 'Bē', x: '𝕏', linkedin: 'in', facebook: 'f' };
  function srcCard(s) {
    let th;
    if (s.kind === 'save') {
      th = h('div', { class: 'th p-' + (s.platform || '') }, s.thumb ? h('img', { src: s.thumb, alt: '', loading: 'lazy', onerror: (e) => e.target.remove() }) : PLAT[s.platform] || '•',
        s.thumb ? h('span', { class: 'k' }, PLAT[s.platform] || '') : null, s.media === 'video' ? h('span', { class: 'v' }, '▶') : null);
    } else th = h('div', { class: 'th p-note' }, s.icon || '📄');
    const meta = s.kind === 'save' ? [s.media === 'video' ? 'Video' : '', s.collection, s.author ? '@' + s.author : '', s.day ? 'saved ' + s.day : ''].filter(Boolean).join(' · ') : [s.where, s.day].filter(Boolean).join(' · ');
    const a = h('a', { class: 'scard', 'data-n': s.n, title: s.snippet || s.title || '' }, th, h('div', { class: 'tx' }, h('div', { class: 'tt' }, h('b', { style: 'color:var(--accent);margin-right:5px' }, s.n.slice(1)), s.title || (s.kind === 'save' ? 'Saved post' : 'Page')), h('div', { class: 'mt' }, meta)));
    a.onclick = (e) => { e.preventDefault(); if (s.kind === 'save') openSave(s); else openPage(s.id); };
    return a;
  }

  // finance cards (record money from an answer — same as before)
  let FM = null;
  const fmeta = async (fresh) => { if (!FM || fresh) FM = await api('fin_meta'); return FM; };
  const money = (v, c) => Number(v || 0).toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + (c || '');
  function finCard(m, mi, p, i) {
    const box = h('div', { class: 'fcard ' + (p.type === 'transfer' ? 'tf' : p.kind) + ' ' + p.status });
    const label = p.type === 'transfer' ? 'Transfer' : p.kind === 'income' ? 'Income' : 'Expense';
    const sign = p.type === 'transfer' ? '⇄' : p.kind === 'income' ? '+' : '−';
    const summary = p.type === 'transfer' ? `${p.from_name || '?'} → ${p.to_name || '?'}` : [p.category, p.account].filter(Boolean).join(' · ');
    const draw = async () => {
      const top = h('div', { class: 'fhead' }, h('span', { class: 'fsign' }, sign), h('b', {}, label), h('span', { class: 'famt' }, money(p.amount, p.currency)),
        h('span', { class: 'fstat' }, p.status === 'saved' ? '✓ Saved' : p.status === 'cancelled' ? 'Cancelled' : 'Not saved yet'));
      if (p.status !== 'pending') { box.replaceChildren(top, h('div', { class: 'fline' }, [summary, p.title, p.date].filter(Boolean).join(' · '), p.status === 'saved' ? h('a', { href: '#', onclick: (e) => { e.preventDefault(); go('finance'); } }, 'Open in Finance') : null)); return; }
      const M = await fmeta().catch(() => ({ accounts: [], categories: [] }));
      const accSel = (val) => h('select', { class: 'inp' }, h('option', { value: '' }, 'Choose account…'), M.accounts.map(a => h('option', { value: a.id, selected: a.id === val }, `${a.name} (${a.currency})`)));
      const amt = h('input', { class: 'inp', inputmode: 'decimal', value: p.amount }), date = h('input', { class: 'inp', type: 'date', value: p.date }), title = h('input', { class: 'inp', value: p.title || '', placeholder: 'Title' });
      let fields, read;
      if (p.type === 'transfer') {
        const f = accSel(p.from_id), t = accSel(p.to_id);
        fields = [h('label', {}, 'From', f), h('label', {}, 'To', t), h('label', {}, 'Amount', amt), h('label', {}, 'Date', date), h('label', { class: 'wide' }, 'Note', title)];
        read = () => ({ from_id: f.value, to_id: t.value, amount: amt.value, date: date.value, title: title.value });
      } else {
        const acc = accSel(p.account_id), dl = 'fc' + mi + '_' + i;
        const cat = h('input', { class: 'inp', value: p.category || '', list: dl, placeholder: 'Category' });
        const opts = h('datalist', { id: dl }, M.categories.filter(c => c.kind === p.kind).map(c => h('option', { value: c.name })));
        fields = [h('label', {}, 'Amount', amt), h('label', {}, 'Account', acc), h('label', {}, 'Category', cat, opts), h('label', {}, 'Date', date), h('label', { class: 'wide' }, 'Title', title)];
        read = () => { const c = M.categories.find(x => x.kind === p.kind && x.name.toLowerCase() === cat.value.trim().toLowerCase()); return { amount: amt.value, account_id: acc.value, category: cat.value.trim(), category_id: c ? c.id : '', date: date.value, title: title.value }; };
      }
      const save = h('button', { class: 'btn primary', onclick: async () => { save.disabled = true; try { Object.assign(p, await api('fin_card', { id: cur.id, msg: mi, i, edits: read() })); toast('Saved in Finance ✓'); fmeta(true); draw(); } catch (e) { toast(e.message); save.disabled = false; } } }, 'Save');
      const cancel = h('button', { class: 'btn', onclick: async () => { try { Object.assign(p, await api('fin_card', { id: cur.id, msg: mi, i, cancel: true })); draw(); } catch (e) { toast(e.message); } } }, 'Cancel');
      box._save = () => save.click();
      box.replaceChildren(...[top, h('div', { class: 'fgrid' }, fields), p.problem ? h('div', { class: 'fprob' }, p.problem) : null, h('div', { class: 'row', style: 'margin-top:10px' }, save, cancel)].filter(Boolean));
    };
    draw(); return box;
  }

  function speak(b, text) {
    if (!('speechSynthesis' in window)) return;
    if (speechSynthesis.speaking) { speechSynthesis.cancel(); if (b._on) { b._on = false; b.lastChild.textContent = 'Listen'; return; } }
    const u = new SpeechSynthesisUtterance(text.replace(/[#*_`>|]/g, ' ').replace(/\[[SNP]\d+\]/g, ''));
    const vs = speechSynthesis.getVoices(); u.voice = vs.find(v => /en-IN/i.test(v.lang)) || vs.find(v => /^en/i.test(v.lang)) || null;
    u.onend = u.onerror = () => { b._on = false; b.lastChild.textContent = 'Listen'; };
    b._on = true; b.lastChild.textContent = 'Stop'; speechSynthesis.speak(u);
  }

  function turn(m, mi, isLast) {
    if (m.role === 'user') return h('div', { class: 'turn me' }, h('div', {}, h('div', { class: 'b' }, m.content), m.ts ? h('div', { class: 'when' }, fmtTime(m.ts)) : null));
    const remind = m.kind === 'reminder' || m.kind === 'coach';
    const card = h('div', { class: 'card' });
    if (m.looked && m.looked.length) card.append(h('div', { class: 'looked' }, 'Looked in:', m.looked.slice(0, 5).map(x => h('span', {}, x))));
    if (remind) card.append(h('div', { class: 'looked' }, h('span', {}, (m.kind === 'coach' ? '🧭 Coach check-in on WhatsApp · ' : '⏰ Reminder sent on WhatsApp · ') + fmtTime(m.ts))));
    if (m.noted && m.noted.length) card.append(h('div', { class: 'looked' }, m.noted.map(n => h('button', { class: 'notedchip', onclick: () => openCoach('mistakes') }, (n.again ? '🧱 Happened again — counted in Mistakes & lessons: ' : '🧱 Noted in Mistakes & lessons: ') + n.title))));
    card.append(h('div', { class: 'mdx', html: md(m.content, m) }));
    const srcs = m.sources || [];
    if (srcs.length) card.append(h('div', { class: 'srcs' }, srcs.map(srcCard)));
    if (m.actions && m.actions.length) {
      const cards = m.actions.map((p, i) => finCard(m, mi, p, i)); const pend = m.actions.filter(p => p.status === 'pending').length;
      card.append(h('div', { class: 'fcards' }, cards, pend > 1 ? h('button', { class: 'btn', onclick: () => cards.forEach((c, k) => c._save && m.actions[k].status === 'pending' && c._save()) }, `Save all ${pend}`) : null));
    }
    if (!remind && !m.err) {
      const copy = h('button', { title: 'Copy' }, ic('copy', 14), h('span', {}, 'Copy'));
      copy.onclick = async () => { try { await navigator.clipboard.writeText(m.content || ''); toast('Copied'); } catch (e) { toast('Could not copy'); } };
      const listen = h('button', { title: 'Listen' }, ic('speak', 14), h('span', {}, 'Listen')); listen.onclick = () => speak(listen, m.content || '');
      const acts = [copy, listen];
      if (isLast && cur && cur.src !== 'whatsapp') acts.push(h('button', { title: 'Ask again', onclick: () => retry() }, ic('retry', 14), h('span', {}, 'Retry')));
      card.append(h('div', { class: 'acts' }, acts, h('span', { class: 'model' }, [m.model, fmtTime(m.ts)].filter(Boolean).join(' · '))));
    }
    card.addEventListener('click', (e) => {
      const c = e.target.closest('.cite'); if (!c) return; e.preventDefault();
      if (c.dataset.doc) { openPage(c.dataset.doc); return; }
      const s = card.querySelector(`.scard[data-n="${c.dataset.n}"]`); if (s) { s.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); s.classList.add('flash'); setTimeout(() => s.classList.remove('flash'), 1400); }
    });
    const wrap = h('div', { class: 'turn' }, h('div', { class: 'ai' + (m.err ? ' err' : '') + (remind ? ' reminder' : '') }, h('div', { class: 'av' }, 'C'), card));
    if (isLast && m.next && m.next.length && cur && cur.src !== 'whatsapp') wrap.append(h('div', { class: 'next' }, m.next.map(q => h('button', { onclick: () => { input.value = q; ask(); } }, q))));
    return wrap;
  }

  function hello() {
    const tile = (emoji, name, qs) => h('div', { class: 'tile' }, h('b', {}, h('span', {}, emoji), name), qs.map(q => h('button', { onclick: () => { input.value = q; ask(); } }, q)));
    const stat = h('div', { class: 'stat' });
    api('profile_stats').then(s => { if (s) stat.textContent = s; }).catch(() => {});
    const warn = STATUS && STATUS.state !== 'ready' && (!PROV || PROV.provider === 'chatgpt')
      ? h('div', { class: 'wa-note', style: 'margin:0 0 16px;background:var(--accent-soft);color:var(--accent)' }, 'ChatGPT is not connected yet — ', h('a', { href: '#', onclick: (e) => { e.preventDefault(); go('settings'); } }, 'connect it in Settings › AI models'), '.') : null;
    const hr = new Date().getHours(), greet = hr < 5 ? 'Still up' : hr < 12 ? 'Good morning' : hr < 17 ? 'Good afternoon' : 'Good evening';
    return h('div', { class: 'hello' }, h('div', { class: 'logo' }, 'C'), h('h1', {}, `${greet}, Inshall`),
      h('p', { class: 'sub' }, 'Ask me anything. I can also search everything in your Curio — saves, journal, Docs, money, Tracker and Calendar — and do things for you.'), warn,
      h('div', { class: 'tiles' },
        tile('🔖', 'Your saves', ['Kal maine kaunsi reels save ki thi?', 'Book writing wali reels nikaal ke do', 'Logo design ke best saves dikhao']),
        tile('📔', 'Journal & Docs', ['Mere journal mein goals ke baare mein kya likha hai?', 'Pichle saal December mein kya likha tha?', 'Meri Ideas wali pages ka summary do']),
        tile('💰', 'Money coach', ['Is mahine kis cheez pe sab se zyada kharch hua?', 'Meri spending dekh ke saving plan banao', 'Aaj lunch 1200 ka Meezan se hua']),
        tile('✅', 'Plans & habits', ['Aaj mere kya kaam baqi hain?', 'Is hafte meri namaz aur neend kaisi rahi?', 'Kal 5 baje client call ka task bana do'])),
      stat);
  }

  function draw(scroll = true) {
    const msgs = (cur && cur.msgs) || [];
    if (!msgs.length) { col.replaceChildren(cur && cur.src === 'coach' ? coachHello() : hello()); return; }
    const lastAi = msgs.map(m => m.role).lastIndexOf('assistant');
    col.replaceChildren(...msgs.map((m, i) => turn(m, i, i === lastAi)));
    if (scroll) log.scrollTop = log.scrollHeight;
  }

  async function openChat(id) {
    clearInterval(poll); poll = null; COACH = COACH && TAB === 'coach' ? COACH : null; coachEl.remove(); log.style.display = '';
    if (!id) { cur = { id: null, msgs: [], src: 'web' }; if (TAB === 'coach') { TAB = 'chats'; } history.replaceState(null, '', location.pathname + location.search); drawHead(); draw(); drawList(); input.focus(); return; }
    try { cur = await api('chat', { id }); } catch (e) { toast(e.message); return; }
    if (!cur) { toast('That chat is gone'); return openChat(null); }
    history.replaceState(null, '', location.pathname + location.search + '#c=' + id);
    drawHead(); draw(); drawList();
    if (cur.src === 'whatsapp') poll = setInterval(async () => {                         // a WhatsApp chat keeps itself fresh
      try { const c = await api('chat', { id: cur.id }); if (c && c.msgs.length !== cur.msgs.length) { cur = c; draw(); } } catch (e) { /* offline */ }
    }, 15000);
    else input.focus();
  }

  function thinking(text) {
    const t = text.toLowerCase(), steps = ['Reading your question'];
    if (/reel|save|post|pin|video|insta|youtube|pinterest|behance|collection|inspo|tutorial/.test(t)) steps.push('Searching your saves');
    if (/journal|diary|likha|note|page|docs|plan|idea|yaad/.test(t)) steps.push('Reading your journal and Docs');
    if (/kharch|spend|spent|money|paise|balance|income|salary|bank|budget|saving|rs|pkr|\d{3,}/.test(t)) steps.push('Checking your Finance');
    if (/task|kaam|habit|namaz|sleep|neend|so(ya|na)|goal|aaj|kal|week|hafte|tracker|routine/.test(t)) steps.push('Checking your Tracker');
    steps.push('Writing the answer');
    const rows = steps.map(s => h('div', { class: 'st' }, h('i'), s));
    const el = h('div', { class: 'turn' }, h('div', { class: 'ai' }, h('div', { class: 'av' }, 'C'), h('div', { class: 'card' }, h('div', { class: 'thinking' }, rows))));
    let k = 0; rows[0].classList.add('on');
    el._t = setInterval(() => { if (k < rows.length - 1) { rows[k].classList.remove('on'); rows[k].classList.add('done'); k++; rows[k].classList.add('on'); } }, 1700);
    return el;
  }

  async function ask(textArg) {
    const text = (textArg != null ? textArg : input.value).trim(); if (!text || busy) return;
    if (rec) await stopRec(false);
    busy = true; sendBtn.disabled = true; input.value = ''; input.style.height = 'auto';
    if (!cur) cur = { id: null, msgs: [], src: 'web' };
    if (!cur.msgs.length) col.replaceChildren();
    col.querySelectorAll('.next').forEach(n => n.remove()); col.querySelectorAll('.acts button[title="Ask again"]').forEach(n => n.remove());
    col.append(turn({ role: 'user', content: text, ts: Date.now() / 1000 }));
    const wait = thinking(text); col.append(wait); log.scrollTop = log.scrollHeight;
    try {
      const r = await api('ask', { id: cur.id, text, src: cur.src === 'coach' ? 'coach' : DESK ? 'desktop' : 'web' });
      const fresh = !cur.id; cur.id = r.id; cur.title = r.title;
      cur.msgs.push({ role: 'user', content: text, ts: Date.now() / 1000 }); cur.msgs[r.index] = r.msg; cur.msgs.length = r.index + 1;
      clearInterval(wait._t); draw();
      if (fresh) { history.replaceState(null, '', location.pathname + location.search + '#c=' + r.id); drawHead(); }
      loadList();
    } catch (e) {
      clearInterval(wait._t); wait.replaceWith(turn({ role: 'assistant', content: e.message, err: true }));
      input.value = text; if (/connect|sign in|chatgpt/i.test(e.message)) drawModelChip();
    }
    busy = false; sendBtn.disabled = !input.value.trim(); log.scrollTop = log.scrollHeight; input.focus();
  }
  // ── 10.93: the Coach tab ──
  const coachEl = h('div', { class: 'coachwrap' });
  async function coachApi(op, args = {}) {
    const r = await fetch('/api/coach', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Curio': '1' }, body: JSON.stringify({ op, args }) });
    if (r.status === 401) throw new Error('Signed out — open Curio again.');
    const j = await r.json(); if (j.error) throw new Error(j.error); return j.data;
  }
  function openCoach(section) {
    if (!window.CurioCoach) { toast('The Coach is still loading…'); return; }
    clearInterval(poll); poll = null; TAB = 'coach'; COACH = section; cur = null;
    const name = (CurioCoach.SECTIONS.find(x => x[0] === section) || [, 'Coach'])[1];
    head.replaceChildren(h('button', { class: 'iconbtn menu-only', title: 'Menu', onclick: () => openSide(true) }, ic('menu', 19)), h('div', { class: 'title' }, 'Coach · ' + name), h('span', { class: 'badge coachb' }, 'Coach'));
    composer.style.display = 'none'; waNote.remove(); log.style.display = 'none';
    if (!coachEl.isConnected) main.insertBefore(coachEl, composer);
    history.replaceState(null, '', location.pathname + location.search + '#coach=' + section);
    CurioCoach.render(coachEl, section, { h, ic, toast, api: coachApi, open: openCoach, newChat: newCoachChat, go });
    drawList();
  }
  function newCoachChat(text) {
    clearInterval(poll); poll = null; coachEl.remove(); log.style.display = ''; TAB = 'coach'; COACH = null;
    cur = { id: null, msgs: [], src: 'coach' }; history.replaceState(null, '', location.pathname + location.search);
    drawHead(); col.replaceChildren(coachHello()); drawList(); input.focus();
    if (text) ask(text);
  }
  function coachHello() {
    const q = ['Aaj ka din kaisa gaya? Sach batao.', 'Is hafte ka focus set karne mein madad karo', 'Mere goals dekh ke batao main kahan atka hua hoon', 'Main aaj thaka hua hoon, ek chhota sa step batao'];
    return h('div', { class: 'hello' }, h('div', { class: 'logo' }, '🧭'), h('h1', {}, 'Your coach'),
      h('p', { class: 'sub' }, 'Honest, kind, and on your side. It knows your goals, today’s plan, your week and what you wrote about yourself — and keeps you on one main thing at a time.'),
      h('div', { class: 'tiles' }, h('div', { class: 'tile' }, h('b', {}, h('span', {}, '💬'), 'Start with'), q.map(t => h('button', { onclick: () => { input.value = t; ask(); } }, t)))));
  }
  function openFromStore() {                                          // Tracker › Goals › "Pipeline" opens Coach › Goals here
    try { const v = localStorage.getItem('curio-ai-open'); if (v && v.startsWith('coach:')) { localStorage.removeItem('curio-ai-open'); openCoach(v.slice(6) || 'today'); return true; } } catch (e) { /* no storage */ }
    return false;
  }
  window.addEventListener('focus', openFromStore); window.addEventListener('storage', openFromStore);
  window.addEventListener('message', (e) => { if (e.origin === location.origin && e.data && e.data.curio === 'coach') { try { localStorage.removeItem('curio-ai-open'); } catch (err) { /* no storage */ } openCoach(e.data.section || 'today'); } });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) openFromStore(); });

  function retry() { const last = [...((cur && cur.msgs) || [])].reverse().find(m => m.role === 'user'); if (last) ask(last.content); }

  // ── voice: recorded here, turned into text by the same speech-to-text as WhatsApp (Groq Whisper) ──
  let rec = null, chunks = [], t0 = 0, tick = null;
  async function startRec() {
    if (!navigator.mediaDevices || !window.MediaRecorder) { toast('Voice needs Chrome or Edge.'); return; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
    catch (e) { toast('The microphone is blocked — allow it for this site, then press the mic again.'); return; }
    const type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported(t)) || '';
    rec = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : undefined); chunks = [];
    rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    rec.start(250); t0 = Date.now(); micBtn.classList.add('rec'); micBtn.replaceChildren(ic('stop', 16)); micBtn.title = 'Stop and turn into text';
    tick = setInterval(() => { const s = Math.floor((Date.now() - t0) / 1000); recTime.textContent = '● ' + Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); if (s >= 240) stopRec(true); }, 250);
  }
  function stopRec(use) {
    return new Promise((res) => {
      if (!rec) return res();
      const r = rec; rec = null; clearInterval(tick); recTime.textContent = ''; micBtn.classList.remove('rec'); micBtn.replaceChildren(ic('mic', 18)); micBtn.title = 'Speak (same voice typing as WhatsApp)';
      r.onstop = async () => {
        r.stream.getTracks().forEach(t => t.stop());
        if (!use || !chunks.length) return res();
        const blob = new Blob(chunks, { type: r.mimeType || 'audio/webm' });
        if (blob.size < 1500) { toast('Nothing was heard — hold on a little longer.'); return res(); }
        recTime.textContent = 'Turning into text…'; micBtn.disabled = true;
        try {
          const b64 = await new Promise((ok, bad) => { const fr = new FileReader(); fr.onload = () => ok(fr.result); fr.onerror = bad; fr.readAsDataURL(blob); });
          const out = await api('transcribe', { b64, mime: blob.type });
          const txt = (out && out.text || '').trim();
          if (txt) { input.value = (input.value.trim() ? input.value.trim() + ' ' : '') + txt; input.dispatchEvent(new Event('input')); input.focus(); }
          else toast('Nothing was heard.');
        } catch (e) { toast(e.message); }
        recTime.textContent = ''; micBtn.disabled = false; res();
      };
      try { r.stop(); } catch (e) { res(); }
    });
  }
  micBtn.onclick = () => (rec ? stopRec(true) : startRec());

  // ── start ──
  async function start() {
    drawHead(); col.replaceChildren(h('div', { class: 'hello' }, h('div', { class: 'logo' }, 'C')));
    try { STATUS = (await api('settings')).chatgpt; } catch (e) { STATUS = null; }
    drawModelChip(); await loadList();
    const cm = location.hash.match(/coach=(\w+)/);
    if (openFromStore()) return;
    if (cm) { await loadList(); openCoach(cm[1]); return; }
    const m = location.hash.match(/[#&]c=([\w-]+)/);
    await openChat(m ? m[1] : null);
    if (Q.get('q')) { input.value = Q.get('q'); ask(); }
  }
  window.addEventListener('message', (e) => { if (e.origin === location.origin && e.data && e.data.curio === 'theme') document.documentElement.dataset.theme = e.data.theme; });
  // the desktop app talks to this page: "Ask AI about this save", the search palette, the theme
  window.CurioAsk = {
    ask: async (t) => { if (busy) return; await openChat(null); ask(t); },
    theme: (t) => { document.documentElement.dataset.theme = t; },
  };
  start();
})();
