/* Curio Web — the shell: sidebar, sign-in check, Home, Settings (with the one-time import from the desktop app).
   Pages and Finance run in their own frames, kept alive while you move around. */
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
  const toast = (m) => { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove('on'), 2600); };
  const post = async (url, body) => {
    const r = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Curio': '1' }, body: JSON.stringify(body) });
    if (r.status === 401) { signIn(); throw new Error('Signing you in…'); }
    const j = await r.json(); if (j.error) throw new Error(j.error); return j;
  };
  const fin = async (op, args = {}) => (await post('/api/fin', { op, args })).data;
  const ai = async (op, args = {}) => (await post('/api/ai', { op, args })).data;
  const signIn = () => { location.href = '/api/auth/login?next=' + encodeURIComponent(location.pathname + location.hash); };

  // ── icons (simple line icons) ──
  const P = {
    home: 'M3 10.5 12 3l9 7.5V21a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z', explore: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm4 6-2.5 5.5L8 16l2.5-5.5z',
    grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', bookmark: 'M6 3h12v18l-6-4-6 4z', globe: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM2 12h20M12 2c3 3 3 17 0 20M12 2c-3 3-3 17 0 20',
    chart: 'M4 20V10M10 20V4M16 20v-7M22 20H2', spark: 'M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2zM19 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z', users: 'M16 20v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 20v-1a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8',
    play: 'M2 7a3 3 0 0 1 3-3h14a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3zM10 9l5 3-5 3z', music: 'M9 18V5l12-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM21 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z',
    bot: 'M12 8V4M8 4h8M5 8h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2zM9 14h.01M15 14h.01', book: 'M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5zM4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5',
    page: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h6', wallet: 'M3 7a2 2 0 0 1 2-2h14v4M3 7v10a2 2 0 0 0 2 2h16V9H5a2 2 0 0 1-2-2zM16 14h.01',
    cal: 'M4 5h16v16H4zM16 3v4M8 3v4M4 10h16', gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
    check: 'M20 6 9 17l-5-5', morrow: 'M4 4h11l5 5v11H4zM15 4v5h5M8 13h8M8 17h5', more: 'M5 12h.01M12 12h.01M19 12h.01', search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3',
    insta: 'M7 2h10a5 5 0 0 1 5 5v10a5 5 0 0 1-5 5H7a5 5 0 0 1-5-5V7a5 5 0 0 1 5-5zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM17.5 6.5h.01', pin: 'M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zM12 11.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
    plus: 'M12 5v14M5 12h14', eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', eyeoff: 'M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.2M6.6 6.6A17 17 0 0 0 2 12s3.5 7 10 7a9.7 9.7 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2',
    bank: 'M3 10h18M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 21h18M12 3 3 8h18z', alert: 'M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z', moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z',
    fb: 'M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z', upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12', out: 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9',
  };
  const ic = (n) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('fill', 'none'); s.setAttribute('stroke', 'currentColor');
    s.setAttribute('stroke-width', '1.8'); s.setAttribute('stroke-linecap', 'round'); s.setAttribute('stroke-linejoin', 'round'); const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', P[n] || ''); s.append(p); return s; };

  // ── what is in the sidebar ──
  // 10.69: like the desktop menu — what works on the web, nothing marked “Soon”
  const LIVE = { home: 1, tracker: 1, pages: 1, morrow: 1, finance: 1, calendar: 1, settings: 1, ask: 1, moodboard: 1, boards: 1, organize: 1 };
  const NAV = [
    [null, [['home', 'Home', 'home']]],
    ['AI', [['ask', 'Ask AI', 'bot']]],
    ['Workspace', [['tracker', 'Tracker', 'check'], ['pages', 'Docs', 'page'], ['morrow', 'Morrow', 'morrow'], ['finance', 'Finance', 'wallet'], ['calendar', 'Calendar', 'cal']]],
    ['Library', [['moodboard', 'Moodboard', 'grid'], ['boards', 'My Boards', 'bookmark']]],
  ];
  const TABBAR = [['tracker', 'Tracker', 'check'], ['pages', 'Docs', 'page'], ['morrow', 'Morrow', 'morrow'], ['calendar', 'Calendar', 'cal'], ['more', 'More', 'more']];
  const TITLE = Object.fromEntries(NAV.flatMap(([, items]) => items.map(([k, t]) => [k, t]))); TITLE.settings = 'Settings';
  const ICON = Object.fromEntries(NAV.flatMap(([, items]) => items.map(([k, , i]) => [k, i])));
  let ME = null;

  function buildSide() {
    const side = $('#side'); side.replaceChildren();
    side.append(h('a', { class: 'brand', href: '#/home' }, h('div', { class: 'logo' }, 'C'), h('div', {}, h('b', {}, 'Curio'), h('small', {}, 'Your inspiration library'))));
    let shut = {}; try { shut = JSON.parse(localStorage.getItem('curio-nav-shut') || '{}'); } catch (e) { /* none */ }
    for (const [sec, items] of NAV) {
      const box = h('div', { class: 'navgrp' + (sec && shut[sec] ? ' shut' : '') });
      if (sec) side.append(h('button', { class: 'sec', onclick: () => { box.classList.toggle('shut'); shut[sec] = box.classList.contains('shut'); try { localStorage.setItem('curio-nav-shut', JSON.stringify(shut)); } catch (e) { /* private */ } } }, sec, h('span', { class: 'chev' }, '⌄')));
      for (const [k, t, i] of items) box.append(h('a', { class: 'nav', href: '#/' + k, 'data-k': k }, ic(i), t));
      side.append(box);
    }
    side.append(h('div', { class: 'grow' }));
    side.append(h('a', { class: 'nav', href: '#/settings', 'data-k': 'settings' }, ic('gear'), 'Settings'));
    const me = h('div', { class: 'me' }, ME && ME.pic ? h('img', { src: ME.pic, alt: '', referrerpolicy: 'no-referrer' }) : h('div', { class: 'av' }, ((ME && ME.name) || 'Y')[0].toUpperCase()), h('span', {}, (ME && ME.name) || 'You'),
      h('a', { class: 'btn ghost', href: '/api/auth/logout', title: 'Sign out', style: 'padding:0 8px' }, ic('out')));
    side.append(me);
  }

  // ── views ──
  const views = {};
  function view(k, make) {
    if (!views[k]) { const v = h('section', { class: 'view', 'data-v': k }); $('#main').append(v); views[k] = v; make(v); }
    return views[k];
  }
  const theme = () => document.documentElement.dataset.theme || 'light';
  function frame(k, src) {
    return view(k, (v) => { v.classList.add('frame'); v.append(h('iframe', { src, title: TITLE[k], allow: 'microphone' })); });
  }

  // 10.79: a click on a menu item opens that part at its start (Tracker › Home, Docs › list), not where you left it
  let RESET = null;
  document.addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a.nav, .tab[data-k]'); if (a && a.dataset.k) { RESET = a.dataset.k; if (location.hash === '#/' + a.dataset.k) route(); } }, true);
  const START = { tracker: '#home', pages: '#/documents', moodboard: '#moodboard', boards: '#boards', morrow: '#/journal' };   // 10.94: Morrow always opens on the Journal
  function toStart(k) {
    const f = views[k] && views[k].querySelector('iframe'); if (!f || !START[k]) return;
    try { if (f.contentWindow.location.hash !== START[k]) f.contentWindow.location.hash = START[k]; } catch (e) {}
  }
  function route() {
    const k = (location.hash.match(/^#\/([\w-]+)/) || [])[1] || 'home';
    if (RESET === k) { RESET = null; toStart(k); }
    let v;
    if (k === 'pages') v = frame('pages', '/pages/index.html?theme=' + theme() + '#/documents');
    else if (k === 'finance') v = frame('finance', '/finance/index.html?theme=' + theme());
    else if (k === 'moodboard') v = frame('moodboard', '/library/index.html?theme=' + theme() + '#moodboard');
    else if (k === 'boards') v = frame('boards', '/library/index.html?theme=' + theme() + '#boards');
    else if (k === 'calendar') v = frame('calendar', '/calendar/index.html?theme=' + theme());
    else if (k === 'tracker') v = frame('tracker', '/tracker/index.html?theme=' + theme());
    else if (k === 'morrow') v = frame('morrow', '/morrow/#/journal');
    else if (k === 'home') { v = view('home', () => {}); renderHome(v); }
    else if (k === 'settings') { v = view('settings', () => {}); renderSettings(v); }
    else if (k === 'ask') v = frame('ask', '/ai/index.html?theme=' + theme());          // 10.91: the new Ask AI page (same as in the desktop app)
    else if (k === 'organize') v = view('organize', (el) => renderOrganize(el));
    else { v = view('soon-' + k, (el) => renderSoon(el, k)); }
    for (const x of Object.values(views)) x.classList.toggle('on', x === v);
    document.querySelectorAll('.nav, .tab').forEach(n => n.classList.toggle('on', n.dataset.k === k));
    $('#toptitle').textContent = TITLE[k] || 'Curio'; document.title = (TITLE[k] ? TITLE[k] + ' · ' : '') + 'Curio';
    $('#side').classList.remove('open'); $('#scrim').classList.remove('on');
  }

  // ── Organize: tidy my own YouTube playlists and Pinterest boards (under development, after API approval) ──
  function renderOrganize(el) {
    const li = (t) => h('li', {}, t);
    el.append(h('div', { class: 'page fade' }, h('div', { class: 'soonbox' },
      h('div', { class: 'ic' }, ic('grid')), h('h1', {}, 'Organize'),
      h('p', {}, h('span', { class: 'pill warn' }, 'Under development — after API approval')),
      h('p', { class: 'sub', style: 'max-width:560px;margin:12px auto 10px' }, 'One place to tidy my own YouTube playlists and Pinterest boards from inside Curio. Every change goes through the official API, only on my own account, only when I press a button.'),
      h('ul', { style: 'text-align:left;max-width:520px;margin:0 auto 18px' },
        li('Make, rename and reorder my playlists and boards'), li('Move saved videos and pins between them — several at once, drag and drop'),
        li('See saves by month'), li('Explore and Moodboard show the result right away, no new scan')),
      h('p', { class: 'faint' }, 'YouTube: waiting for Google API approval · Pinterest: waiting for Pinterest API approval'),
      h('div', { class: 'row', style: 'justify-content:center;margin-top:14px' }, h('a', { class: 'btn', href: '/inshall/', target: '_blank', rel: 'noopener' }, 'About Curio'), h('a', { class: 'btn', href: '/inshall/privacy-policy/', target: '_blank', rel: 'noopener' }, 'Privacy Policy')))));
  }

  function renderSoon(el, k) {
    const ai = k === 'ask' || k === 'notebooks';
    el.append(h('div', { class: 'page fade' }, h('div', { class: 'soonbox' },
      h('div', { class: 'ic' }, ic(ICON[k] || 'spark')), h('h1', {}, TITLE[k]),
      h('p', { class: 'sub', style: 'max-width:520px;margin:8px auto 22px' }, ai
        ? 'ChatGPT is coming to Curio Web with “Sign in with ChatGPT” — the same account you use in the desktop app, no API key. Until then it works in the desktop app.'
        : 'This part of Curio works in the desktop app. On the web it is coming soon — Pages and Finance are already here.'),
      h('div', { class: 'row', style: 'justify-content:center' }, h('a', { class: 'btn primary', href: '#/pages' }, ic('page'), 'Open Docs'), h('a', { class: 'btn', href: '#/finance' }, ic('wallet'), 'Open Finance')))));
  }

  const money = (m, cur) => {
    if (m == null) return '—'; const neg = m < 0; let a = Math.abs(Math.round(m)); a = Math.round(a / 100) * 100;
    const sym = { PKR: 'Rs', USD: '$', EUR: '€', GBP: '£', INR: '₹' }[cur] || cur || '';
    return (neg ? '−' : '') + (sym ? sym + (sym.length > 1 ? ' ' : '') : '') + (a / 100).toLocaleString('en-US', { maximumFractionDigits: 0 });
  };

  // ══════════════ Home — the dashboard (10.86) ══════════════
  // Built on what good dashboards do: the answer first (one sentence), today top-left and biggest, only a few cards,
  // things that need you in one place, details one click away. It opens at once from the last copy kept in this browser
  // and refreshes in the background (one call to /api/home reads Tracker, Finance, bank emails and Docs at the same time).
  const home = async (op, args = {}) => (await post('/api/home', { op, args })).data;
  const HKEY = 'curio-home-v1';
  let HOME = null, HOME_BUSY = false;
  const t12 = (x) => { if (!x) return ''; let [a, b] = x.split(':').map(Number); return `${a % 12 || 12}:${String(b).padStart(2, '0')} ${a < 12 ? 'AM' : 'PM'}`; };
  const rs = (paisa, cur) => money(paisa, cur || (HOME && HOME.money && HOME.money.base) || 'PKR');
  const ago = (ts) => { const s = Math.round(Date.now() / 1000 - ts); return s < 60 ? 'just now' : s < 3600 ? Math.round(s / 60) + ' min ago' : Math.round(s / 3600) + ' h ago'; };
  const hm = (m) => m < 60 ? `${m}m` : `${Math.floor(m / 60)}h ${m % 60}m`;
  function ring(done, total, size = 92) {
    const r = (size - 10) / 2, c = 2 * Math.PI * r, f = total ? Math.min(1, done / total) : 0;
    const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', `0 0 ${size} ${size}`); svg.setAttribute('width', size); svg.setAttribute('height', size); svg.setAttribute('class', 'ring');
    const mk = (cls, extra) => { const e = document.createElementNS(ns, 'circle'); e.setAttribute('cx', size / 2); e.setAttribute('cy', size / 2); e.setAttribute('r', r); e.setAttribute('class', cls); for (const k in extra) e.setAttribute(k, extra[k]); return e; };
    svg.append(mk('rbg', {})); if (f > 0) svg.append(mk('rfg', { 'stroke-dasharray': `${c * f} ${c}`, transform: `rotate(-90 ${size / 2} ${size / 2})` }));
    return svg;
  }
  async function renderHome(v) {
    if (!v.firstChild) { try { HOME = JSON.parse(localStorage.getItem(HKEY) || 'null'); } catch (e) { HOME = null; } }
    drawHome(v);
    if (HOME_BUSY) return; HOME_BUSY = true;
    try { HOME = await home('summary'); try { localStorage.setItem(HKEY, JSON.stringify(HOME)); } catch (e) { /* full */ } drawHome(v); }
    catch (e) { if (!HOME) v.replaceChildren(h('div', { class: 'page fade' }, h('div', { class: 'card' }, h('h3', {}, 'Home'), h('p', {}, e.message)))); else toast(e.message); }
    HOME_BUSY = false;
  }
  function brief(d) {
    // "answer before they ask" — one sentence that says how the day stands
    const parts = [];
    const t = d.today; if (t && !t.empty) {
      const left = t.total - t.done, next = (t.timeline || []).find(x => x.state === 'upcoming' && x.time && x.kind !== 'sleep');
      parts.push(left ? `${left} thing${left > 1 ? 's' : ''} left today` + (next ? ` — next: ${next.title} at ${t12(next.time)}` : '') : 'Everything for today is done ✓');
    }
    const m = d.money; if (m && !m.empty) {
      if (m.today) parts.push(`${rs(m.today)} spent today`);
      const diff = m.month.expense - m.last_same.expense;
      if (m.last_same.expense) parts.push(`${rs(Math.abs(diff))} ${diff > 0 ? 'more' : 'less'} spent than last month by this date`);
    }
    const n = (d.bank || []).length; if (n) parts.push(`${n} bank email${n > 1 ? 's' : ''} waiting for your OK`);
    return parts.join(' · ') || 'Your day at a glance.';
  }
  function drawHome(v) {
    const hour = new Date().getHours(), greet = hour < 5 ? 'Good night' : hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : hour < 21 ? 'Good evening' : 'Good night';
    const name = ((ME && ME.name) || '').split(' ')[0];
    const d = HOME;
    const head = h('div', { class: 'dhead' },
      h('div', {}, h('h1', {}, `${greet}${name ? ', ' + name : ''}`), h('p', { class: 'sub' }, new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }) + (d ? ' · ' + brief(d) : ''))),
      h('div', { class: 'dacts' },
        h('button', { class: 'btn', onclick: () => quickTask(v) }, ic('plus'), 'Task'),
        h('button', { class: 'btn', onclick: () => quickMoney(v) }, ic('plus'), 'Money'),
        h('a', { class: 'btn primary', href: '#/tracker' }, ic('check'), 'Open Tracker')));
    if (!d) { v.replaceChildren(h('div', { class: 'page fade dash' }, head, h('div', { class: 'dgrid' }, h('div', { class: 'card dskel' }), h('div', { class: 'card dskel' }), h('div', { class: 'card dskel' })))); return; }
    const cards = [todayCard(d, v), moneyCard(d, v), needsCard(d, v), weekCard(d), recentMoneyCard(d), docsCard(d, (d.bank || []).length)].filter(Boolean);
    const foot = h('p', { class: 'faint dfoot' }, `Updated ${ago(d.at)}` + (d.wa && d.wa.on ? (d.wa.free_until * 1000 > Date.now() ? ` · WhatsApp can message you until ${new Date(d.wa.free_until * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : ' · WhatsApp: send the bot a message so it can write to you again') : ''),
      Object.keys(d.errors || {}).length ? ` · not loaded: ${Object.keys(d.errors).join(', ')}` : '');
    v.replaceChildren(h('div', { class: 'page fade dash' }, head, h('div', { class: 'dgrid' }, cards), foot));
  }
  function todayCard(d, v) {
    const t = d.today; if (!t) return null;
    if (t.empty) return h('a', { class: 'card dtoday', href: '#/tracker' }, h('h3', {}, 'Today'), h('p', {}, 'Nothing planned yet — open the Tracker to add tasks and check-ins.'));
    const items = (t.timeline || []).filter(x => (x.kind === 'task' || x.kind === 'habit'));
    const open = items.filter(x => x.state !== 'done'), done = items.filter(x => x.state === 'done');
    const row = (x) => h('label', { class: 'drow' + (x.state === 'done' ? ' done' : x.state === 'late' ? ' late' : '') },
      h('input', { type: 'checkbox', checked: x.state === 'done', onchange: async (e) => {
        try { await home('quick', { kind: 'done', what: x.kind, id: x.ref, on: e.target.checked }); x.state = e.target.checked ? 'done' : 'upcoming'; t.done += e.target.checked ? 1 : -1; drawHome(v); refreshSoon(v); }
        catch (err) { toast(err.message); e.target.checked = !e.target.checked; } } }),
      h('span', { class: 'dtime' }, x.time ? t12(x.time) : ''), h('span', { class: 'dtitle' }, x.title), h('span', { class: 'dtag', style: `--c:${x.color || 'var(--muted)'}` }, x.tag));
    const left = t.total - t.done;
    return h('div', { class: 'card dtoday' },
      h('div', { class: 'dtop' },
        h('div', { class: 'dring' }, ring(t.done, t.total), h('div', { class: 'dringtxt' }, h('b', {}, `${t.done}/${t.total}`), h('span', {}, 'done'))),
        h('div', {}, h('h3', {}, 'Today'), h('div', { class: 'big' }, left ? `${left} left` : 'All done ✓'),
          t.overdue && t.overdue.length ? h('a', { class: 'dwarn', href: '#/tracker' }, ic('alert'), `${t.overdue.length} older task${t.overdue.length > 1 ? 's' : ''} still open — move or finish them`) : null)),
      (t.top3 || []).length ? h('div', { class: 'dtop3' }, h('div', { class: 'faint' }, 'Top 3'), (t.top3 || []).map(x => h('div', { class: 'dpill' + (x.done ? ' done' : '') }, x.title))) : null,
      h('div', { class: 'dlist' }, open.slice(0, 9).map(row), done.length ? h('details', { class: 'ddone' }, h('summary', {}, `${done.length} done`), done.map(row)) : null,
        open.length > 9 ? h('a', { class: 'faint', href: '#/tracker' }, `+ ${open.length - 9} more in the Tracker`) : null));
  }
  function moneyCard(d, v) {
    const m = d.money; if (!m) return null;
    if (m.empty) return h('a', { class: 'card', href: '#/finance' }, h('h3', {}, 'Money'), h('p', {}, 'No accounts yet — open Finance.'));
    const diff = m.month.expense - m.last_same.expense, up = diff > 0;
    const eye = h('button', { class: 'btn ghost dicon', title: m.hide ? 'Show the total' : 'Hide the total', onclick: async (e) => {
      e.preventDefault(); m.hide = !m.hide; drawHome(v);
      try { await fin('settings_set', { hide_total: m.hide ? '1' : '0' }); } catch (err) { toast(err.message); } } }, ic(m.hide ? 'eye' : 'eyeoff'));
    return h('div', { class: 'card dmoney' },
      h('div', { class: 'row', style: 'justify-content:space-between' }, h('h3', {}, 'Money this month'), h('a', { class: 'faint', href: '#/finance' }, 'Finance →')),
      h('div', { class: 'big', style: 'color:var(--expense)' }, rs(m.month.expense)), h('p', {}, 'spent so far'),
      m.last_same.expense ? h('div', { class: 'dchip ' + (up ? 'bad' : 'good') }, `${up ? '▲' : '▼'} ${rs(Math.abs(diff))} ${up ? 'more' : 'less'} than last month by the ${m.day}${['th', 'st', 'nd', 'rd'][(m.day % 10 < 4 && Math.floor(m.day / 10) !== 1) ? m.day % 10 : 0]}`) : null,
      h('div', { class: 'dstats' },
        h('div', {}, h('span', { class: 'faint' }, 'Today'), h('b', {}, rs(m.today))),
        h('div', {}, h('span', { class: 'faint' }, 'Money in'), h('b', { style: 'color:var(--income)' }, rs(m.month.income))),
        h('div', {}, h('span', { class: 'faint' }, 'Total'), h('b', { class: 'dtotal' }, m.hide ? '••••••' : rs(m.total), eye))),
      (m.upcoming || []).length ? h('div', { class: 'dup' }, h('div', { class: 'faint' }, 'Due in the next 7 days'),
        m.upcoming.map(u => h('div', { class: 'row', style: 'justify-content:space-between' }, h('span', {}, u.name), h('span', { class: 'faint' }, new Date(u.date + 'T00:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric' }) + ' · ' + rs(u.cost, u.currency))))) : null);
  }
  function needsCard(d, v) {
    // 10.87: money read from bank emails is NOT recorded until he answers here or on WhatsApp
    const items = d.bank || []; if (!items.length) return null;
    const cats = ((d.money && d.money.categories) || []); const accs = ((d.money && d.money.accounts) || []);
    const row = (x) => {
      const kind = x.dir === 'out' ? 'expense' : 'income';
      const g = x.sugg || {};
      const sel = h('select', { class: 'inp' },
        (g.as === 'expense' || g.as === 'income') && !g.category ? h('option', { value: '' }, 'What was it…') : h('option', { value: 'ok' }, 'Yes — ' + x.guess),
        h('optgroup', { label: kind === 'expense' ? 'Expense' : 'Income' }, cats.filter(c => c.kind === kind).map(c => h('option', { value: 'cat:' + c.name }, c.name))),
        h('optgroup', { label: x.dir === 'out' ? 'Own transfer to' : 'Own transfer from' }, accs.map(a => h('option', { value: 'tf:' + a.id }, a.name))),
        h('option', { value: 'reversal' }, 'Refund / reversal — don’t record'),
        h('option', { value: 'ignore' }, 'Don’t record'));
      const name = h('input', { class: 'inp', value: g.title || x.party || '', placeholder: 'Name' });
      const ok = h('button', { class: 'btn primary', onclick: async () => {
        const val = sel.value; const a = { n: x.n };
        if (val === 'ok') { a.as = 'ok'; if (name.value && name.value !== (g.title || x.party)) a.title = name.value; }
        else if (val.startsWith('cat:')) Object.assign(a, { as: kind, category: val.slice(4), title: name.value });
        else if (val.startsWith('tf:')) Object.assign(a, { as: 'transfer', [x.dir === 'out' ? 'to' : 'from']: val.slice(3) });
        else a.as = val;
        if (!val) { toast('Pick what it was'); return; }
        ok.disabled = true;
        try { const r = await home('confirm', a); d.bank = d.bank.filter(y => y !== x); drawHome(v); toast(String(r || 'Done').split('\n')[0].replace(/^[^ ]+ /, '')); refreshSoon(v); }
        catch (e) { toast(e.message); ok.disabled = false; } } }, 'OK');
      return h('div', { class: 'dneed' },
        h('div', {}, h('b', { style: `color:var(--${kind})` }, `${x.dir === 'out' ? '−' : '+'}${Number(x.amount).toLocaleString('en-US')}`), ' ', h('span', {}, x.bank + (x.party ? ' · ' + x.party : '')),
          h('div', { class: 'faint' }, `#${x.n} · ` + (x.at || '').replace('T', ' '))),
        h('div', { class: 'dform' }, name, sel, ok));
    };
    return h('div', { class: 'card dneeds' }, h('div', { class: 'row', style: 'justify-content:space-between' }, h('h3', {}, 'Needs you'), h('span', { class: 'pill warn' }, items.length)),
      h('p', { style: 'margin-bottom:8px' }, 'Money from your bank emails. Nothing is recorded until you say what it is — here or on WhatsApp.'), items.map(row));
  }
  function weekCard(d) {
    const t = d.today; if (!t || t.empty) return null;
    const days = (t.strip || []).map(x => { const dt = new Date(x.day + 'T00:00'); const f = x.total ? x.done / x.total : 0;
      return h('div', { class: 'dday' + (x.day === (t.strip[t.strip.length - 1] || {}).day ? ' now' : '') }, ring(x.done, x.total, 34), h('span', {}, dt.toLocaleDateString('en-GB', { weekday: 'narrow' })), h('i', { title: `${x.done} of ${x.total}` }, Math.round(f * 100) + '%')); });
    const sl = t.sleep, q = (t.quit || [])[0], goal = t.sleep_goal || 450;
    return h('a', { class: 'card dweek', href: '#/tracker' }, h('h3', {}, 'Your week'), h('div', { class: 'ddays' }, days),
      h('div', { class: 'dstats' },
        sl ? h('div', {}, h('span', { class: 'faint' }, 'Last night'), h('b', { style: `color:${sl.color || 'inherit'}` }, hm(sl.minutes)),
          h('span', { class: 'faint' }, sl.minutes >= goal ? 'goal met' : `${hm(goal - sl.minutes)} under goal`)) : null,
        q ? h('div', {}, h('span', { class: 'faint' }, q.name), h('b', {}, `${q.days}-day streak`), h('span', { class: 'faint' }, `best ${q.best}`)) : null));
  }
  function recentMoneyCard(d) {
    const m = d.money; if (!m || m.empty || !(m.recent || []).length) return null;
    return h('a', { class: 'card drecent', href: '#/finance' }, h('h3', {}, 'Latest money'),
      m.recent.map(r => h('div', { class: 'drow2' }, h('span', { class: 'faint' }, new Date(r.date + 'T00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })),
        h('span', { class: 'dtitle' }, r.title || r.category || (r.kind === 'income' ? 'Income' : 'Expense')),
        h('b', { style: `color:var(--${r.kind === 'income' ? 'income' : 'expense'})` }, (r.kind === 'income' ? '+' : '−') + rs(r.amount, r.currency)))));
  }
  function docsCard(d, wide) {
    const docs = d.docs || []; if (!docs.length) return null;
    return h('div', { class: 'card ddocs' + (wide ? ' wide' : '') }, h('div', { class: 'row', style: 'justify-content:space-between' }, h('h3', {}, 'Recent pages'), h('a', { class: 'faint', href: docs.some(x => /^(#\/|m:)/.test(String(x.id))) ? '#/morrow' : '#/pages' }, docs.some(x => /^(#\/|m:)/.test(String(x.id))) ? 'Morrow →' : 'Docs →')),
      h('div', { class: 'links' }, docs.map(x => {
        const m = /^(#\/|m:)/.test(String(x.id));                               // 10.96: Morrow pages after the cut
        return h('a', { href: m ? '#/morrow' : '#/pages', onclick: (e) => { if (!m) return openPage(x.id); e.preventDefault(); location.hash = '#/morrow';
          if (String(x.id).startsWith('#/')) setTimeout(() => { const f = views.morrow && views.morrow.querySelector('iframe'); try { f.contentWindow.location.hash = x.id; } catch (err) { /* */ } }, 400); } },
          h('span', {}, x.icon || '📄'), x.title); })));
  }
  let _soon = null;
  function refreshSoon(v) { clearTimeout(_soon); _soon = setTimeout(() => renderHome(v), 1500); }
  function dialog(title, body, onOk) {
    const dlg = h('dialog', { class: 'ddlg' }, h('form', { method: 'dialog' }, h('h3', {}, title), body,
      h('div', { class: 'row', style: 'justify-content:flex-end;margin-top:14px;gap:8px' }, h('button', { class: 'btn', value: 'cancel', formnovalidate: true }, 'Cancel'), h('button', { class: 'btn primary', value: 'ok' }, 'Save'))));
    document.body.append(dlg);
    dlg.addEventListener('close', async () => { if (dlg.returnValue === 'ok') { try { await onOk(); } catch (e) { toast(e.message); } } dlg.remove(); });
    dlg.showModal(); const f = dlg.querySelector('input'); if (f) f.focus();
  }
  function quickTask(v) {
    const title = h('input', { class: 'inp', placeholder: 'What to do', required: true }), day = h('input', { class: 'inp', type: 'date', value: new Date().toLocaleDateString('en-CA') }), time = h('input', { class: 'inp', type: 'time' });
    dialog('New task', h('div', { class: 'dfields' }, title, h('div', { class: 'row', style: 'gap:8px' }, day, time)), async () => {
      if (!title.value.trim()) return; await home('quick', { kind: 'task', title: title.value, day: day.value, time: time.value || null }); toast('Task added'); refreshSoon(v); });
  }
  function quickMoney(v) {
    const m = (HOME && HOME.money) || {};
    if (!m.accounts) { location.hash = '#/finance'; return; }
    const kind = h('select', { class: 'inp' }, h('option', { value: 'expense' }, 'Spent'), h('option', { value: 'income' }, 'Got money'));
    const amount = h('input', { class: 'inp', inputmode: 'decimal', placeholder: 'Amount', required: true }), title = h('input', { class: 'inp', placeholder: 'What for' });
    const acc = h('select', { class: 'inp' }, m.accounts.map(a => h('option', { value: a.id }, a.name)));
    const cat = h('select', { class: 'inp' });
    const fill = () => cat.replaceChildren(h('option', { value: '' }, 'Category…'), (m.categories || []).filter(c => c.kind === kind.value).map(c => h('option', { value: c.id }, c.name)));
    kind.addEventListener('change', fill); fill();
    dialog('New money entry', h('div', { class: 'dfields' }, h('div', { class: 'row', style: 'gap:8px' }, kind, amount), title, h('div', { class: 'row', style: 'gap:8px' }, acc, cat)), async () => {
      if (!amount.value.trim()) return;
      await home('quick', { kind: kind.value, amount: amount.value, title: title.value, account: acc.value, category: cat.value || null }); toast('Saved in Finance'); refreshSoon(v); });
  }
  async function pagesList() {
    const r = await fetch('/api/pages/rpc', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Curio': '1' }, body: JSON.stringify({ o: 'curio', m: 'list', a: [] }) });
    const j = await r.json(); return Array.isArray(j) ? j : [];
  }
  // 10.43: a page opened inside the Tracker asks for the full Docs
  window.addEventListener('message', (e) => { if (e.origin === location.origin && e.data && e.data.curio === 'openPage' && e.data.id) { location.hash = '#/pages'; setTimeout(() => openPage(e.data.id), 60); } });
  function openPage(id) {
    const v = frame('pages', '/pages/index.html?theme=' + theme() + '#/documents/' + id);
    const f = v.querySelector('iframe'); try { f.contentWindow.location.hash = '#/documents/' + id; } catch (e) { /* first load uses the src */ }
  }

  // ── Settings + import ──
  function renderSettings(v) {
    v.replaceChildren(h('div', { class: 'page fade' }, h('h1', {}, 'Settings'), h('p', { class: 'sub' }, 'Curio on the web — your Pages and Finance, from any device.'),
      h('div', { class: 'grid', style: 'grid-template-columns:1fr' }, aiCard(), waCard(), themeCard(), desktopCard(), advanced(), accountCard())));
      // 10.83: storage / database details and legal pages are rarely needed — folded under one "Advanced" line
      function advanced() { const d = h('details', { class: 'card adv' }, h('summary', { style: 'cursor:pointer;font-weight:700' }, 'Advanced — where your data lives, legal pages')); let filled = false;
        d.addEventListener('toggle', () => { if (d.open && !filled) { filled = true; d.append(storageCard(), legalCard()); } }); return d; }
  }
  function legalCard() {
    const a = (href, t) => h('a', { class: 'btn', href, target: '_blank', rel: 'noopener' }, t);
    return h('div', { class: 'card' }, h('h3', { style: 'margin:0' }, 'About & legal'),
      h('p', { style: 'margin-top:8px' }, 'Curio by Inshall is a personal app, not for sale. These pages are public (no sign-in) — Pinterest and Google read them when they check the app.'),
      h('div', { class: 'row', style: 'margin-top:10px;flex-wrap:wrap' }, a('/inshall/', 'About Curio'), a('/inshall/privacy-policy/', 'Privacy Policy'), a('/inshall/terms/', 'Terms of Use')),
      null);
  }
  function storageCard() {
    // 10.52: Where your data lives — every online place, live; the desktop app has the same panel (plus its own PC folders)
    const box = h('div', { class: 'links', style: 'margin-top:10px' }, h('p', { class: 'muted' }, 'Checking…'));
    const fx = async (op, args = {}) => (await post('/api/files', { op, args })).data;
    const mb = (n) => n >= 1e9 ? (n / 1e9).toFixed(2) + ' GB' : (n / 1e6).toFixed(1) + ' MB';
    const ago = (s) => s == null ? 'never' : s < 90 ? 'just now' : s < 3600 ? Math.round(s / 60) + ' min ago' : Math.round(s / 3600) + ' h ago';
    const row = (name, okv, what, lines) => h('div', { style: 'padding:10px 0;border-bottom:1px solid var(--line, rgba(127,127,127,.18))' },
      h('div', { class: 'row', style: 'justify-content:space-between' }, h('b', {}, name), h('span', { class: 'pill ' + (okv === true ? 'ok' : okv === false ? 'warn' : '') }, okv === true ? 'Working' : okv === false ? 'Not set up' : '—')),
      h('div', { class: 'muted', style: 'margin-top:2px' }, what), ...lines.map(t => h('div', { class: 'faint', style: 'margin-top:2px;word-break:break-all' }, t)));
    async function draw() {
      let w;
      try { w = await fx('where'); } catch (e) { box.replaceChildren(h('p', { style: 'color:var(--expense)' }, e.message)); return; }
      const f = w.files || {}, c = w.clock || {}, d = w.database || {};
      const url = h('input', { class: 'inp', type: 'url', placeholder: 'https://curio-files.<you>.workers.dev', value: f.worker || '', style: 'flex:1;min-width:220px' });
      const save = h('button', { class: 'btn', onclick: async () => { try { await fx('set_worker', { url: url.value }); toast('Saved'); draw(); } catch (e) { toast(e.message); } } }, 'Save');
      box.replaceChildren(
        row('App — ' + w.app.name, true, w.app.what, [`Address: ${location.host} · Region: ${w.app.region}`]),
        row('Database — ' + d.name, d.where && !/this computer/.test(d.where), d.what, [`Where: ${d.where}`, `Change numbers: Finance ${d.parts?.finance ?? 0} · Docs ${d.parts?.pages ?? 0} · Tracker ${d.parts?.tracker ?? 0} — the desktop app checks these and copies changes by itself (both ways)`]),
        row('Files — ' + f.name, f.on ? !!f.worker_ok : false, f.what,
            [f.on ? `Worker: ${f.worker}` : 'Not switched on yet: put the Worker address below.', `On R2: ${f.r2_files ?? 0} files · ${mb(f.r2_bytes || 0)}  ·  Older small files in the database: ${f.db_files ?? 0} · ${mb(f.db_bytes || 0)}`]),
        h('div', { class: 'row', style: 'margin:8px 0 4px;gap:8px' }, url, save),
        row('Clock — ' + c.name, c.ago != null && c.ago < 300, c.what, [`Last call: ${ago(c.ago)}`]),
        h('p', { class: 'faint', style: 'margin-top:10px' }, 'Google only checks it is you when you sign in. Backups: Finance › Settings › Download finance.db or CSV · Docs › ⋯ › Import & export. Your social media library stays on your PC; a collection you send online from the desktop shows in Moodboard here.'));
    }
    draw();
    return h('div', { class: 'card' }, h('div', { class: 'row' }, h('h3', { style: 'margin:0' }, 'Where your data lives'), h('button', { class: 'btn', onclick: () => draw() }, 'Check again')), box);
  }
  // ── Connect desktop: a read-only key the desktop app uses for "Update from web" ──
  function desktopCard() {
    const dk = async (op, args = {}) => (await post('/api/desktop', { op, args })).data;
    const pill = h('span', { class: 'pill' }, '…');
    const list = h('div', { class: 'links', style: 'margin-top:12px' });
    const fresh = h('div');
    const name = h('input', { class: 'inp', type: 'text', placeholder: 'Name, e.g. Home PC', maxlength: '40', autocomplete: 'off', style: 'flex:1;min-width:160px' });
    const make = h('button', { class: 'btn primary', onclick: async () => {
      make.disabled = true;
      try {
        const k = await dk('create', { name: name.value || 'Desktop' }); name.value = '';
        const box = h('code', { style: 'display:block;padding:10px 12px;border-radius:10px;background:var(--hover, rgba(127,127,127,.12));word-break:break-all;user-select:all;margin-top:8px' }, k.key);
        const copy = h('button', { class: 'btn', onclick: async () => { try { await navigator.clipboard.writeText(k.key); toast('Key copied'); } catch (e) { toast('Select the key and copy it'); } } }, 'Copy key');
        fresh.replaceChildren(h('div', { class: 'card', style: 'margin-top:12px;border-color:var(--accent, #f2602d)' },
          h('b', {}, `Key for “${k.name}”`), box,
          h('div', { class: 'row', style: 'margin-top:10px' }, copy, h('button', { class: 'btn', onclick: () => fresh.replaceChildren() }, 'Done')),
          h('p', { class: 'faint', style: 'margin-top:8px' }, 'Shown only this once. In the desktop app: Settings › Where your data lives › Online › paste the key › Save.')));
        draw();
      } catch (e) { toast(e.message); }
      make.disabled = false;
    } }, 'Make a desktop key');
    const when = (t) => t ? new Date(t * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : 'never';
    async function draw() {
      let ks;
      try { ks = await dk('keys'); } catch (e) { list.replaceChildren(h('p', { style: 'color:var(--expense)' }, e.message)); return; }
      pill.textContent = ks.length ? (ks.length === 1 ? '1 desktop' : ks.length + ' desktops') : 'Not connected';
      pill.className = 'pill ' + (ks.length ? 'ok' : 'warn');
      list.replaceChildren(...ks.map(k => h('div', { class: 'row', style: 'justify-content:space-between;gap:10px' },
        h('div', {}, h('b', {}, k.name), h('span', { class: 'muted' }, ` · made ${when(k.created)} · last update ${when(k.last_used)}`)),
        h('button', { class: 'btn', onclick: async () => {
          if (!confirm(`Remove the key “${k.name}”? That desktop can no longer update from the web until you give it a new key.`)) return;
          try { await dk('revoke', { id: k.id }); toast('Key removed'); draw(); } catch (e) { toast(e.message); }
        } }, 'Remove'))));
    }
    draw();
    return h('div', { class: 'card' }, h('div', { class: 'row' }, h('h3', { style: 'margin:0' }, 'Connect desktop'), pill),
      h('p', { style: 'margin-top:8px' }, 'Your desktop app and this website use the same data. With a desktop key the desktop copies every change from here by itself, and sends its own changes here — no button.'),
      h('div', { class: 'row', style: 'margin-top:12px;gap:8px' }, name, make), fresh, list);
  }
  function themeCard() {
    const cur = localStorage.getItem('curio-theme') || 'system';
    const seg = h('div', { class: 'seg' }, ['light', 'dark', 'system'].map(t => h('button', { class: t === cur ? 'on' : '', onclick: () => setTheme(t) }, t[0].toUpperCase() + t.slice(1))));
    return h('div', { class: 'card' }, h('h3', {}, 'Appearance'), h('p', { style: 'margin-bottom:12px' }, 'Light, dark, or follow this device.'), seg);
  }
  function setTheme(t) {
    try { localStorage.setItem('curio-theme', t); } catch (e) { /* private window */ }
    location.reload();
  }
  function accountCard() {
    return h('div', { class: 'card' }, h('h3', {}, 'Account'), h('p', {}, `Signed in as ${ME ? ME.email : ''} with Google. Only this account can open your Curio.`),
      h('div', { class: 'row', style: 'margin-top:12px' }, h('a', { class: 'btn', href: '/api/auth/logout' }, ic('out'), 'Sign out')),
      h('p', { class: 'faint', style: 'margin-top:14px' }, 'The desktop app keeps working on its own, with its own data.'));
  }

  function importCard() {
    const log = h('div', { class: 'faint', style: 'margin-top:10px;white-space:pre-line' });
    const bar = h('div', { class: 'bar', style: 'display:none' }, h('i'));
    const pick = (label, accept, multi) => { const i = h('input', { type: 'file', accept, multiple: multi || false }); return [h('label', { class: 'muted' }, label), i]; };
    const [l1, fFin] = pick('finance.db', '.db,.sqlite'), [l2, fPg] = pick('pages.db', '.db,.sqlite'), [l3, fFiles] = pick('Pictures (optional)', 'image/*,*', true);
    const go = h('button', { class: 'btn primary', onclick: run }, ic('upload'), 'Import');
    async function run() {
      if (!fFin.files[0] && !fPg.files[0]) return toast('Choose finance.db and/or pages.db first');
      if (!confirm('This replaces the Finance and/or Pages data on the web with the files you chose. Your desktop app is not touched. Continue?')) return;
      go.disabled = true; bar.style.display = 'block'; log.textContent = '';
      const say = (t) => { log.textContent += t + '\n'; };
      const prog = (p) => { bar.firstChild.style.width = Math.round(p * 100) + '%'; };
      try {
        const SQL = await loadSQL();
        if (fFin.files[0]) { say('Finance: reading…'); await importDb(SQL, fFin.files[0], 'finance', say, prog); }
        if (fPg.files[0]) { say('Pages: reading…'); await importDb(SQL, fPg.files[0], 'pages', say, prog); }
        if (fFiles.files.length) {
          say(`Pictures: ${fFiles.files.length}…`); let i = 0;
          for (const f of fFiles.files) {
            if (f.size > 3.2e6) { say(`  skipped ${f.name} (bigger than 3 MB)`); continue; }
            await post('/api/import/file', { name: f.name, mime: f.type, b64: await b64(f) }); prog(++i / fFiles.files.length);
          }
        }
        if (fPg.files[0] || fFiles.files.length) await post('/api/import/end', { domain: 'pages' });
        say('Done ✓ — open Finance and Pages.'); prog(1); toast('Imported');
        for (const k of ['pages', 'finance']) if (views[k]) { views[k].remove(); delete views[k]; }
      } catch (e) { say('Stopped: ' + e.message); }
      go.disabled = false;
    }
    return h('div', { class: 'card' }, h('h3', {}, 'Bring your desktop data in (once)'),
      h('p', {}, 'Your files are read here in the browser and sent straight to your own database — nobody else sees them.'),
      h('div', { class: 'steps', style: 'margin:16px 0' },
        h('div', { class: 'step' }, h('div', {}, 'On your PC open your Curio data folder (yours: ', h('code', {}, 'C:\\AI\\Projects\\curio\\Media'), ').')),
        h('div', { class: 'step' }, h('div', {}, 'Finance: ', h('code', {}, 'finance\\finance.db'), '  ·  Pages: ', h('code', {}, 'pages\\pages.db'), '  ·  pictures in ', h('code', {}, 'pages\\files'), ' (select them all).')),
        h('div', { class: 'step' }, h('div', {}, 'Close Curio on the PC first, so the files are complete.'))),
      h('div', { class: 'drop' }, l1, fFin), h('div', { class: 'drop', style: 'margin-top:8px' }, l2, fPg), h('div', { class: 'drop', style: 'margin-top:8px' }, l3, fFiles),
      h('div', { class: 'row', style: 'margin-top:14px' }, go), bar, log);
  }
  let _sql = null;
  function loadSQL() {
    if (_sql) return _sql;
    _sql = new Promise((ok, bad) => {
      const s = h('script', { src: '/vendor/sql-wasm.js' }); s.onload = () => window.initSqlJs({ locateFile: f => '/vendor/' + f }).then(ok, bad); s.onerror = () => bad(new Error('Could not load the reader')); document.head.append(s);
    });
    return _sql;
  }
  const b64 = (file) => new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(',')[1]); r.readAsDataURL(file); });
  const bytesB64 = (u8) => { let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); };
  const TABLES = {
    finance: ['settings', 'accounts', 'categories', 'transactions', 'transfers', 'goals', 'goal_contributions', 'subscriptions', 'sub_periods', 'sub_charges', 'assets', 'asset_events', 'rates', 'rate_history'],
    pages: ['docs', 'dbs', 'page_meta', 'page_comments'],
  };
  async function importDb(SQL, file, domain, say, prog) {
    const db = new SQL.Database(new Uint8Array(await file.arrayBuffer()));
    const want = TABLES[domain];
    const q = (sql) => { const r = db.exec(sql); return r.length ? r[0] : { columns: [], values: [] }; };
    const sch = q("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'");
    const schema = sch.values.map(r => ({ type: r[0], name: r[1], tbl_name: r[2], sql: r[3] })).filter(s => want.includes(s.tbl_name));
    if (!schema.some(s => s.type === 'table' && s.name === want[1])) throw new Error(`${file.name} is not a Curio ${domain} file.`);
    await post('/api/import/begin', { domain, schema });
    const tables = schema.filter(s => s.type === 'table').map(s => s.name);
    let total = 0, done = 0; const counts = {};
    for (const t of tables) { counts[t] = q(`SELECT COUNT(*) FROM "${t}"`).values[0][0]; total += counts[t]; }
    for (const t of tables) {
      const r = q(`SELECT * FROM "${t}"`); let batch = [], size = 0;
      const flush = async () => { if (!batch.length) return; await post('/api/import/rows', { table: t, cols: r.columns, rows: batch }); done += batch.length; prog(total ? done / total : 1); batch = []; size = 0; };
      for (const row of r.values) {
        const vals = row.map(x => x instanceof Uint8Array ? { $b: bytesB64(x) } : x);
        const len = JSON.stringify(vals).length;
        if (size + len > 900000 || batch.length >= 400) await flush();
        batch.push(vals); size += len;
      }
      await flush(); say(`  ${t}: ${counts[t]}`);
    }
    if (domain === 'finance') await post('/api/import/end', { domain });
    db.close();
  }

  // ── AI models (Settings) ──
  function aiCard() {
    const body = h('div', {}, h('p', {}, 'Loading…'));
    const pill = h('span', { class: 'pill' }, '…');
    const card = h('div', { class: 'card', id: 'aicard' },
      h('div', { class: 'row' }, h('h3', { style: 'margin:0' }, 'AI models'), pill),
      h('p', { style: 'margin-top:6px' }, 'Connect the AI that Ask AI uses. ChatGPT runs on your own ChatGPT Plus / Pro plan — no API key.'), body);
    const draw = async () => {
      let s;
      try { s = await ai('settings'); } catch (e) { body.replaceChildren(h('p', { style: 'margin-top:10px;color:var(--expense)' }, e.message)); return; }
      const c = s.chatgpt, ready = c.state === 'ready';
      pill.textContent = ready ? 'ChatGPT connected' : c.state === 'no_plan' ? 'Plan usage not allowed' : 'Not connected';
      pill.className = 'pill ' + (ready ? 'ok' : 'warn');
      const rowsP = h('div', { class: 'providers' });
      const gpt = h('div', { class: 'prov' + (ready ? ' on' : '') },
        h('div', { class: 'prov-ic gpt' }, ic('bot')),
        h('div', { class: 'prov-t' }, h('b', {}, 'ChatGPT'), h('span', { class: 'muted' }, ready ? `Signed in${c.email ? ' as ' + c.email : ''} · uses your ChatGPT plan` : 'Sign in with ChatGPT — your Plus / Pro plan, no API key')),
        ready ? h('span', { class: 'pill ok' }, 'Active') : null);
      rowsP.append(gpt);
      const parts = [rowsP];
      if (ready) {
        const sel = h('select', { class: 'inp', onchange: async () => { await ai('set_cfg', { chatgpt_model: sel.value }); toast('Model saved'); } }, h('option', { value: '' }, 'Default (first on your plan)'));
        ai('models').then(ms => { for (const m of ms) sel.append(h('option', { value: m.slug, selected: m.slug === s.cfg.chatgpt_model }, m.name)); }).catch(e => toast(e.message));
        const ctx = h('input', { type: 'checkbox', checked: s.cfg.context !== false, onchange: async () => { await ai('set_cfg', { context: ctx.checked }); toast('Saved'); } });
        const fon = h('input', { type: 'checkbox', checked: s.cfg.finance !== false, onchange: async () => { await ai('set_cfg', { finance: fon.checked }); toast('Saved'); } });
        const fauto = h('input', { type: 'checkbox', checked: !!s.cfg.fin_auto, onchange: async () => { await ai('set_cfg', { fin_auto: fauto.checked }); toast('Saved'); } });
        const frules = h('textarea', { class: 'inp area', rows: 4, placeholder: 'e.g.  Default account: Meezan Bank. Food, chai, lunch → category Food. Petrol → Fuel from Cash. Titles short in English.' }, s.cfg.fin_rules || '');
        frules.addEventListener('change', async () => { await ai('set_cfg', { fin_rules: frules.value }); toast('Rules saved'); });
        parts.push(h('div', { class: 'form2' },
          h('label', {}, h('span', { class: 'muted' }, 'Model'), sel),
          h('label', { class: 'chk' }, ctx, h('span', {}, 'Let Ask AI look in my Pages when a question is about them')),
          h('label', { class: 'chk' }, fon, h('span', {}, 'Connect Finance — ChatGPT sees my accounts, balances and entries, and can record money for me')),
          h('label', { class: 'chk' }, fauto, h('span', {}, 'Save right away (no Save button) when ChatGPT records something')),
          h('label', {}, h('span', { class: 'muted' }, 'My rules for recording (ChatGPT always follows these)'), frules,
            h('span', { class: 'faint' }, 'Saved when you click outside the box.'))),
          h('div', { class: 'row', style: 'margin-top:14px' },
            h('a', { class: 'btn primary', href: '#/ask' }, ic('bot'), 'Open Ask AI'),
            h('a', { class: 'btn', href: 'https://chatgpt.com/settings/usage', target: '_blank', rel: 'noopener' }, 'See usage in ChatGPT'),
            h('button', { class: 'btn ghost', onclick: async () => { if (!confirm('Disconnect ChatGPT from Curio Web?')) return; await ai('logout'); draw(); } }, 'Disconnect')));
      } else {
        const paste = h('input', { class: 'inp', placeholder: 'http://127.0.0.1:1455/auth/callback?code=…', autocomplete: 'off', spellcheck: 'false' });
        const fin2 = h('button', { class: 'btn primary', onclick: async () => {
          if (!paste.value.trim()) return toast('Paste the address first');
          fin2.disabled = true;
          try { await ai('finish', { url: paste.value }); toast('ChatGPT connected ✓'); draw(); } catch (e) { toast(e.message); fin2.disabled = false; }
        } }, 'Finish');
        const go = h('button', { class: 'btn primary', onclick: async () => {
          const w = window.open('about:blank', '_blank');
          try { const r = await ai('start', c.state === 'no_plan' ? { reconsent: true } : {}); if (w) w.location = r.url; else location.href = r.url; step2.style.display = ''; paste.focus(); }
          catch (e) { if (w) w.close(); toast(e.message); }
        } }, ic('bot'), 'Continue with ChatGPT');
        const step2 = h('div', { class: 'steps', style: (c.pending ? '' : 'display:none;') + 'margin-top:16px' },
          h('div', { class: 'step' }, h('div', {}, 'In the new tab sign in to ChatGPT and approve ', h('b', {}, 'Curio'), '.')),
          h('div', { class: 'step' }, h('div', {}, 'The tab then goes to an address starting with ', h('code', {}, 'http://127.0.0.1:1455'), ' and says it can\'t connect — that is expected. Copy that whole address from the address bar.')),
          h('div', { class: 'step' }, h('div', { style: 'flex:1' }, 'Paste it here:', h('div', { class: 'row', style: 'margin-top:8px;flex-wrap:nowrap' }, paste, fin2))));
        parts.push(h('div', { class: 'row', style: 'margin-top:14px' }, go,
          c.state !== 'none' ? h('button', { class: 'btn ghost', onclick: async () => { if (!confirm('Forget the ChatGPT connection completely and register Curio again?')) return; await ai('reset'); draw(); } }, 'Start over') : null), step2,
          h('p', { class: 'faint', style: 'margin-top:12px' }, 'Needs a personal ChatGPT Plus or Pro account. Your sign-in is kept encrypted in your own database and only used for Ask AI answers on your plan — it cannot read your ChatGPT chats. You can limit or remove Curio any time in ChatGPT › Settings.'));
      }
      body.replaceChildren(...parts);
    };
    draw();
    return card;
  }

  // ── WhatsApp (Settings) — 10.61: talk to Ask AI from your own WhatsApp (WhatsApp › Settings › Agents) ──
  const wa = async (op, args = {}) => (await post('/api/wa', { op, args })).data;
  function waCard() {
    const body = h('div', {}, h('p', {}, 'Loading…'));
    const pill = h('span', { class: 'pill' }, '…');
    const card = h('div', { class: 'card', id: 'wacard' },
      h('div', { class: 'row' }, h('h3', { style: 'margin:0' }, 'WhatsApp'), pill),
      h('p', { style: 'margin-top:6px' }, 'Chat with Ask AI on WhatsApp — tasks, money entries, notes, questions. Your Tracker reminders come there too.'), body);
    const draw = async () => {
      let s;
      try { s = await wa('status'); } catch (e) { body.replaceChildren(h('p', { style: 'margin-top:10px;color:var(--expense)' }, e.message)); return; }
      pill.textContent = s.connected ? (s.chatting ? 'Connected' : 'Key saved — send a message') : 'Not connected';
      pill.className = 'pill ' + (s.connected ? 'ok' : 'warn');
      const parts = [];
      const hookUrl = location.origin + '/api/wa/hook';
      const copyRow = (label, val) => h('div', { class: 'row', style: 'margin-top:6px;flex-wrap:nowrap;gap:8px' },
        h('span', { class: 'faint', style: 'min-width:92px' }, label),
        h('code', { style: 'flex:1;overflow:auto;white-space:nowrap;padding:6px 8px;border-radius:8px;background:var(--soft,rgba(127,127,127,.12))' }, val),
        h('button', { class: 'btn', onclick: () => { navigator.clipboard.writeText(val); toast('Copied'); } }, 'Copy'));
      const lastLine = () => h('p', { class: 'faint', style: 'margin-top:10px' },
        (s.last_in ? 'Last message: ' + s.last_in.replace('T', ' ').slice(0, 16) + '. ' : '') + (s.listening ? 'Listening now. ' : '') + (s.last_error ? '⚠ ' + s.last_error : ''));
      if (s.cloud) {
        pill.textContent = s.owner ? 'Connected' : 'Saved — send a message'; pill.className = 'pill ok';
        parts.push(h('div', { class: 'steps', style: 'margin-top:12px' },
          h('div', { class: 'step' }, h('div', {}, 'Write to ', h('b', {}, s.number || 'the Curio number'), ' on WhatsApp — e.g. ', h('i', {}, '“kal 5 baje client call ka task”'), ' or ', h('i', {}, '“aaj 1200 lunch Meezan se”'), '. Only the first number that writes is answered (you).')),
          h('div', { class: 'step' }, h('div', {}, 'Money cards come as a list — reply ', h('b', {}, 'save'), ' (or ', h('b', {}, 'save 1 3'), ') or ', h('b', {}, 'cancel'), '. ', h('b', {}, 'new chat'), ' starts a fresh chat.')),
          h('div', { class: 'step' }, h('div', {}, 'Tracker reminders also come here — free while it is within 24 hours of your last WhatsApp message (send anything once a day to keep it on).'))));
        const gk = h('input', { class: 'inp', type: 'password', placeholder: s.voice ? 'Saved ✓ — paste a new key to change' : 'Paste the Groq key (gsk_…)', autocomplete: 'off', spellcheck: 'false' });
        parts.push(h('div', { class: 'step', style: 'margin-top:12px' }, h('div', { style: 'flex:1' },
          h('b', {}, 'Voice notes ' + (s.voice ? '✓' : '(free key needed)')), ' — console.groq.com › sign in with Google › ', h('b', {}, 'API Keys › Create API Key'), ' › copy, paste here:',
          h('div', { class: 'row', style: 'margin-top:8px;flex-wrap:nowrap' }, gk,
            h('button', { class: 'btn', onclick: async () => { try { await wa('set_groq', { key: gk.value }); gk.value = ''; toast('Voice notes on ✓'); draw(); } catch (e) { toast(e.message); } } }, 'Save')))));
        parts.push(h('details', { style: 'margin-top:10px' }, h('summary', { class: 'faint' }, 'Webhook (for Meta)'), copyRow('Callback URL', hookUrl), copyRow('Verify token', s.verify)));
        parts.push(lastLine());
        parts.push(h('div', { class: 'row', style: 'margin-top:10px' },
          h('button', { class: 'btn', onclick: async () => { try { const r = await wa('subscribe'); toast(r.linked && r.linked.length ? 'Linked ✓ — now send "hi" on WhatsApp' : ('Not linked: ' + ((r.errors || []).join('; ') || 'no account found'))); } catch (e) { toast(e.message); } draw(); } }, 'Refresh'),
          h('button', { class: 'btn ghost', onclick: async () => { if (!confirm('Disconnect WhatsApp from Curio Web?')) return; await wa('forget_cloud'); draw(); } }, 'Disconnect')));
      } else if (s.connected) {
        parts.push(h('div', { class: 'steps', style: 'margin-top:12px' },
          h('div', { class: 'step' }, h('div', {}, 'Open the ', h('b', {}, 'Curio'), ' chat in WhatsApp and write anything. The first answer can take up to a minute; after that it replies live for a few minutes.')),
          h('div', { class: 'step' }, h('div', {}, 'Money cards come as a list — reply ', h('b', {}, 'save'), ' or ', h('b', {}, 'cancel'), '.'))));
        parts.push(lastLine());
        parts.push(h('div', { class: 'row', style: 'margin-top:10px' },
          h('button', { class: 'btn', onclick: draw }, 'Refresh'),
          h('button', { class: 'btn ghost', onclick: async () => { if (!confirm('Disconnect WhatsApp from Curio Web?')) return; await wa('forget'); draw(); } }, 'Disconnect')));
      } else {
        const inp = (ph, type = 'text') => h('input', { class: 'inp', type, placeholder: ph, autocomplete: 'off', spellcheck: 'false' });
        const pid = inp('Phone number ID (numbers only)'), tok = inp('Access token', 'password'), sec = inp('App secret', 'password');
        const save = h('button', { class: 'btn primary', onclick: async () => {
          save.disabled = true;
          try { await wa('set_cloud', { phone_id: pid.value, token: tok.value, app_secret: sec.value }); tok.value = sec.value = ''; toast('WhatsApp connected ✓'); draw(); }
          catch (e) { toast(e.message); save.disabled = false; }
        } }, 'Connect');
        parts.push(h('div', { class: 'steps', style: 'margin-top:12px' },
          h('div', { class: 'step' }, h('div', {}, 'On ', h('b', {}, 'developers.facebook.com'), ' › My Apps › Create app › use case ', h('b', {}, 'Connect with customers through WhatsApp'), '. Meta gives a free ', h('b', {}, 'test number'), '.')),
          h('div', { class: 'step' }, h('div', {}, 'WhatsApp › ', h('b', {}, 'API Setup'), ': add your own phone in the "To" list (code comes on WhatsApp). Copy the ', h('b', {}, 'Phone number ID'), '.')),
          h('div', { class: 'step' }, h('div', {}, 'Make a permanent token: business.facebook.com › Settings › ', h('b', {}, 'System users'), ' › Add (Admin) › Assign assets (the app, full control) › ', h('b', {}, 'Generate token'), ' › Never expires › tick whatsapp_business_messaging + whatsapp_business_management.')),
          h('div', { class: 'step' }, h('div', {}, 'App settings › Basic › ', h('b', {}, 'App secret'), ' › Show › copy.')),
          h('div', { class: 'step' }, h('div', { style: 'flex:1' }, 'Paste all three (kept encrypted in your database):',
            h('div', { style: 'display:grid;gap:8px;margin-top:8px' }, pid, tok, sec, h('div', {}, save)))),
          h('div', { class: 'step' }, h('div', { style: 'flex:1' }, 'Then in Meta: WhatsApp › ', h('b', {}, 'Configuration › Webhook › Edit'), ', paste these two, Verify and save, then ', h('b', {}, 'Manage'), ' › subscribe ', h('b', {}, 'messages'), ':',
            copyRow('Callback URL', hookUrl), copyRow('Verify token', s.verify)))));
        parts.push(h('p', { class: 'faint', style: 'margin-top:10px' }, 'Needs ChatGPT connected above. Free: Meta does not charge for replies to your own messages. (If WhatsApp › Settings › Agents ever shows on your phone, that works too — tell Claude.)'));
      }
      body.replaceChildren(...parts);
    };
    draw();
    return card;
  }

  // ── Ask AI ──
  const esc = (t) => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function md(t, pagesUsed) {
    const blocks = String(t || '').split(/```/);
    return blocks.map((b, i) => {
      if (i % 2) { const nl = b.indexOf('\n'); return '<pre><code>' + esc(nl > -1 ? b.slice(nl + 1) : b) + '</code></pre>'; }
      let x = esc(b);
      x = x.replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<i>$2</i>');
      x = x.replace(/\[P(\d+)\]/g, (m, n) => { const p = (pagesUsed || [])[n - 1]; return p ? `<a class="cite" data-doc="${esc(p.id)}" title="${esc(p.title)}">${esc(p.icon || '📄')} ${esc(p.title)}</a>` : m; });
      x = x.replace(/\[(\w[^\]]*)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
      const lines = x.split('\n'); let out = '', list = null;
      for (const ln of lines) {
        const ul = ln.match(/^\s*[-*•]\s+(.*)/), ol = ln.match(/^\s*\d+[.)]\s+(.*)/), hd = ln.match(/^\s*#{1,4}\s+(.*)/);
        const want = ul ? 'ul' : ol ? 'ol' : null;
        if (list && want !== list) { out += `</${list}>`; list = null; }
        if (want) { if (!list) { out += `<${want}>`; list = want; } out += `<li>${(ul || ol)[1]}</li>`; continue; }
        if (hd) { out += `<h4>${hd[1]}</h4>`; continue; }
        out += ln.trim() ? `<p>${ln}</p>` : '';
      }
      if (list) out += `</${list}>`;
      return out;
    }).join('');
  }
  // ── voice: speak instead of typing (the browser turns speech into text), and listen to an answer ──
  // 10.69: voice typing lives in /voice.js (English + Roman Urdu by default; the mic always switches off)
  const micButton = (input, onDone) => window.CurioVoice ? CurioVoice.mic(input, onDone, { h, toast }) : h('span');
  function speakButton(getText) {
    if (!('speechSynthesis' in window)) return null;
    const b = h('button', { class: 'btn ghost sm speak', title: 'Listen to this answer' }, '🔊 Listen');
    b.onclick = () => {
      if (speechSynthesis.speaking) { speechSynthesis.cancel(); document.querySelectorAll('.speak.on').forEach(x => { x.classList.remove('on'); x.textContent = '🔊 Listen'; }); if (b._on) { b._on = false; return; } }
      const txt = getText().replace(/[#*_`>|]/g, ' ').replace(/\[P\d+\]/g, ''); const u = new SpeechSynthesisUtterance(txt);
      const vs = speechSynthesis.getVoices(); const hasDeva = /[\u0900-\u097F]/.test(txt), hasArab = /[\u0600-\u06FF]/.test(txt);
      const want = hasDeva ? 'hi' : hasArab ? 'ur' : 'en'; u.voice = vs.find(v => v.lang.toLowerCase().startsWith(want + '-in')) || vs.find(v => v.lang.toLowerCase().startsWith(want)) || null; if (u.voice) u.lang = u.voice.lang;
      u.onend = u.onerror = () => { b._on = false; b.classList.remove('on'); b.textContent = '🔊 Listen'; };
      b._on = true; b.classList.add('on'); b.textContent = '■ Stop'; speechSynthesis.speak(u);
    };
    return b;
  }

  function renderAsk(el) {
    let cur = null, busy = false, status = null;
    const list = h('div', { class: 'chatlist' });
    const log = h('div', { class: 'chatlog' });
    const input = h('textarea', { class: 'chatin', rows: 1, placeholder: 'Ask anything — “is mahine food pe kitna kharch hua?”, “summarise my Ideas page”…' });
    const send = h('button', { class: 'btn primary send', title: 'Send', onclick: () => go() }, '↑');
    const modelTag = h('span', { class: 'faint' });
    const banner = h('div');
    const wrap = h('div', { class: 'ask' },
      h('aside', { class: 'askside' }, h('button', { class: 'btn primary', style: 'width:100%;justify-content:center', onclick: () => open(null) }, '+ New chat'), list),
      h('section', { class: 'askmain' }, banner, log, h('div', { class: 'composer' }, h('div', { class: 'cbox' }, input, micButton(input, () => go()), send), h('div', { class: 'row', style: 'justify-content:space-between;margin-top:6px' }, modelTag,
        h('span', { class: 'faint' }, 'Enter to send · Shift+Enter new line · 🎙 speak (right-click: language)')))));
    el.append(wrap);
    input.addEventListener('input', () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 200) + 'px'; });
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go(); } });
    log.addEventListener('click', (e) => { const a = e.target.closest('.cite'); if (a) { openPage(a.dataset.doc); location.hash = '#/pages'; } });

    let FM = null;
    const fmeta = async (fresh) => { if (!FM || fresh) FM = await ai('fin_meta'); return FM; };
    const money = (v, c) => Number(v || 0).toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + (c || '');
    function finCard(m, mi, p, i) {
      const box = h('div', { class: 'fcard ' + (p.type === 'transfer' ? 'tf' : p.kind) + ' ' + p.status });
      const label = p.type === 'transfer' ? 'Transfer' : p.kind === 'income' ? 'Income' : 'Expense';
      const sign = p.type === 'transfer' ? '⇄' : p.kind === 'income' ? '+' : '−';
      const summary = p.type === 'transfer' ? `${p.from_name || '?'} → ${p.to_name || '?'}` : [p.category, p.account].filter(Boolean).join(' · ');
      const draw = async () => {
        const head = h('div', { class: 'fhead' }, h('span', { class: 'fsign' }, sign), h('b', {}, label), h('span', { class: 'famt' }, money(p.amount, p.currency)),
          h('span', { class: 'fstat' }, p.status === 'saved' ? '✓ Saved' : p.status === 'cancelled' ? 'Cancelled' : 'Not saved yet'));
        if (p.status !== 'pending') {
          box.replaceChildren(head, h('div', { class: 'fline' }, [summary, p.title, p.date].filter(Boolean).join(' · '),
            p.status === 'saved' ? h('a', { href: '#/finance', class: 'flink' }, 'Open in Finance') : null));
          return;
        }
        const M = await fmeta().catch(() => ({ accounts: [], categories: [] }));
        const accSel = (val) => h('select', { class: 'inp' }, h('option', { value: '' }, 'Choose account…'), M.accounts.map(a => h('option', { value: a.id, selected: a.id === val }, `${a.name} (${a.currency})`)));
        const amt = h('input', { class: 'inp', inputmode: 'decimal', value: p.amount });
        const date = h('input', { class: 'inp', type: 'date', value: p.date });
        const title = h('input', { class: 'inp', value: p.title || '', placeholder: 'Title' });
        let fields, read;
        if (p.type === 'transfer') {
          const f = accSel(p.from_id), t = accSel(p.to_id);
          fields = [h('label', {}, 'From', f), h('label', {}, 'To', t), h('label', {}, 'Amount', amt), h('label', {}, 'Date', date), h('label', { class: 'wide' }, 'Note', title)];
          read = () => ({ from_id: f.value, to_id: t.value, amount: amt.value, date: date.value, title: title.value });
        } else {
          const acc = accSel(p.account_id);
          const dl = 'fc' + mi + '_' + i;
          const cat = h('input', { class: 'inp', value: p.category || '', list: dl, placeholder: 'Category' });
          const opts = h('datalist', { id: dl }, M.categories.filter(c => c.kind === p.kind).map(c => h('option', { value: c.name })));
          fields = [h('label', {}, 'Amount', amt), h('label', {}, 'Account', acc), h('label', {}, 'Category', cat, opts), h('label', {}, 'Date', date), h('label', { class: 'wide' }, 'Title', title)];
          read = () => { const c = M.categories.find(x => x.kind === p.kind && x.name.toLowerCase() === cat.value.trim().toLowerCase());
            return { amount: amt.value, account_id: acc.value, category: cat.value.trim(), category_id: c ? c.id : '', date: date.value, title: title.value }; };
        }
        const save = h('button', { class: 'btn primary', onclick: async () => {
          save.disabled = true;
          try { const r = await ai('fin_card', { id: cur.id, msg: mi, i, edits: read() }); Object.assign(p, r); m.actions[i] = p; toast('Saved in Finance ✓'); fmeta(true); draw(); }
          catch (e) { toast(e.message); save.disabled = false; }
        } }, 'Save');
        const cancel = h('button', { class: 'btn ghost', onclick: async () => { try { Object.assign(p, await ai('fin_card', { id: cur.id, msg: mi, i, cancel: true })); draw(); } catch (e) { toast(e.message); } } }, 'Cancel');
        box._save = () => save.click();
        box.replaceChildren(...[head, h('div', { class: 'fgrid' }, fields), p.problem ? h('div', { class: 'fprob' }, p.problem) : null, h('div', { class: 'row', style: 'margin-top:10px' }, save, cancel)].filter(Boolean));
      };
      draw();
      return box;
    }
    const bubble = (m, mi) => {
      if (m.role === 'user') return h('div', { class: 'msg me' }, h('div', { class: 'b' }, m.content));
      const used = [];
      for (const p of m.pages || []) used.push(h('a', { class: 'chip', onclick: () => { openPage(p.id); location.hash = '#/pages'; } }, (p.icon || '📄') + ' ' + p.title));
      if (m.finance) used.push(h('a', { class: 'chip', href: '#/finance' }, '💰 Finance'));
      return h('div', { class: 'msg ai' + (m.err ? ' err' : '') }, h('div', { class: 'av' }, ic('bot')), h('div', { class: 'b' }, h('div', { class: 'mdx', html: md(m.content, m.pages) }),
        used.length ? h('div', { class: 'used' }, h('span', { class: 'faint' }, 'Looked at:'), used) : null,
        (m.actions && m.actions.length) ? (() => {
          const cards = m.actions.map((p, i) => finCard(m, mi, p, i));
          const pend = m.actions.filter(p => p.status === 'pending').length;
          return h('div', { class: 'fcards' }, cards, pend > 1 ? h('button', { class: 'btn', onclick: () => cards.forEach(c => c._save && m.actions[cards.indexOf(c)].status === 'pending' && c._save()) }, `Save all ${pend}`) : null);
        })() : null,
        h('div', { class: 'row', style: 'margin-top:6px;gap:8px' }, m.err ? null : speakButton(() => m.content || ''), m.model ? h('span', { class: 'faint' }, m.model) : null)));
    };
    const empty = () => h('div', { class: 'askempty' }, h('div', { class: 'soonbox', style: 'padding:40px 10px' }, h('div', { class: 'ic' }, ic('bot')), h('h1', {}, 'Ask AI'),
      h('p', { class: 'sub', style: 'max-width:480px;margin:8px auto 18px' }, 'Chat with ChatGPT on your own plan. It knows your Finance, Tracker, Docs and Calendar — ask anything, or say “record 1200 lunch”, “kal 5 baje client call”, “Fajr done” and it does it. Same brain as WhatsApp.'),
      h('div', { class: 'row', style: 'justify-content:center' }, ['Is mahine maine kis cheez pe sab se zyada kharch kiya?', 'Meri pages me ideas ka summary do', 'Aaj lunch 1200 ka Meezan se kharch hua'].map(t =>
        h('button', { class: 'btn', onclick: () => { input.value = t; go(); } }, t)))));
    async function loadList() {
      let rows = []; try { rows = await ai('chats'); } catch (e) { /* shown on send */ }
      list.replaceChildren(...rows.map(r => h('div', { class: 'chatitem' + (cur && cur.id === r.id ? ' on' : ''), onclick: () => open(r.id) },
        h('span', {}, r.title || 'Chat'),
        h('button', { class: 'x', title: 'Delete chat', onclick: async (e) => { e.stopPropagation(); if (!confirm('Delete this chat?')) return; await ai('delete', { id: r.id }); if (cur && cur.id === r.id) open(null); else loadList(); } }, '×'))));
      if (!rows.length) list.append(h('p', { class: 'faint', style: 'padding:10px' }, 'Your chats are saved here.'));
    }
    async function open(id) {
      cur = id ? await ai('chat', { id }) : null;
      log.replaceChildren(...(cur && cur.msgs.length ? cur.msgs.map((m, i) => bubble(m, i)) : [empty()]));
      log.scrollTop = log.scrollHeight; loadList(); input.focus();
    }
    async function checkStatus() {
      try { status = (await ai('settings')).chatgpt; } catch (e) { status = { state: 'none' }; }
      banner.replaceChildren(status.state === 'ready' ? '' : h('div', { class: 'askwarn' }, h('span', {}, 'ChatGPT is not connected yet.'), h('a', { class: 'btn primary', href: '#/settings', onclick: () => setTimeout(() => { const c = document.getElementById('aicard'); if (c) c.scrollIntoView({ behavior: 'smooth' }); }, 60) }, 'Connect in Settings')));
      modelTag.textContent = status.state === 'ready' ? 'ChatGPT' + (status.model ? ' · ' + status.model : '') + (status.email ? ' · ' + status.email : '') : '';
    }
    async function go() {
      if (window.CurioVoice) CurioVoice.stopAll(false);
      const text = input.value.trim(); if (!text || busy) return;
      busy = true; send.disabled = true; input.value = ''; input.style.height = 'auto';
      if (!cur) { log.replaceChildren(); cur = { id: null, msgs: [] }; }
      log.append(bubble({ role: 'user', content: text }));
      const wait = h('div', { class: 'msg ai' }, h('div', { class: 'av' }, ic('bot')), h('div', { class: 'b' }, h('span', { class: 'dots' }, h('i'), h('i'), h('i'))));
      log.append(wait); log.scrollTop = log.scrollHeight;
      try {
        const r = await ai('ask', { id: cur.id, text });
        cur.id = r.id; cur.msgs = cur.msgs || []; cur.msgs[r.index] = r.msg; wait.replaceWith(bubble(r.msg, r.index)); loadList();
      } catch (e) { wait.replaceWith(bubble({ role: 'assistant', content: e.message, err: true })); input.value = text; if (/connect|sign in/i.test(e.message)) checkStatus(); }
      busy = false; send.disabled = false; log.scrollTop = log.scrollHeight; input.focus();
    }
    checkStatus(); open(null);
    window.addEventListener('hashchange', () => { if (location.hash === '#/ask') checkStatus(); });
  }

  // ── start ──
  async function start() {
    try {
      const r = await fetch('/api/me', { credentials: 'same-origin' });
      if (r.status === 401) { const j = await r.json().catch(() => ({})); location.href = j.configured === false ? '/login.html?setup=1' : '/api/auth/login?next=' + encodeURIComponent(location.pathname + location.hash); return; }
      ME = await r.json();
    } catch (e) { ME = null; }
    buildSide(); route();
    window.addEventListener('hashchange', route);
    // phone: a tab bar at the bottom (like an app) — More opens the full menu
    const tb = h('nav', { class: 'tabbar' }, TABBAR.map(([k, t, i]) => k === 'more'
      ? h('button', { class: 'tab', onclick: () => { $('#side').classList.add('open'); $('#scrim').classList.add('on'); } }, ic(i), h('span', {}, t))
      : h('a', { class: 'tab', href: '#/' + k, 'data-k': k }, ic(i), h('span', {}, t))));
    document.body.append(tb);
    // 10.62: floating Ask AI button (like the desktop) — hidden on the Ask AI page
    const fab = h('a', { href: '#/ask', class: 'ask-fab', title: 'Ask AI' }, '✦');
    document.body.append(fab);
    const fabShow = () => { fab.style.display = location.hash.startsWith('#/ask') ? 'none' : ''; };
    window.addEventListener('hashchange', fabShow); fabShow();
    $('#menu').onclick = () => { $('#side').classList.add('open'); $('#scrim').classList.add('on'); };
    $('#scrim').onclick = () => { $('#side').classList.remove('open'); $('#scrim').classList.remove('on'); };
    window.addEventListener('message', (e) => {
      if (e.origin !== location.origin || !e.data || e.data.curio !== 'go') return;
      if (e.data.to === 'pages' && e.data.doc) openPage(e.data.doc);
      location.hash = '#/' + e.data.to;
      if (e.data.to === 'morrow' && e.data.hash) {                             // 10.96: Ask AI opens a Morrow page
        const go2 = (n = 0) => {
          const f = views.morrow && views.morrow.querySelector('iframe');
          if (!f) { if (n < 20) setTimeout(() => go2(n + 1), 150); return; }
          try { f.contentWindow.location.hash = e.data.hash; } catch (err) { f.src = '/morrow/' + e.data.hash; }
        };
        setTimeout(go2, 120);
      }
      if (e.data.to === 'tracker' && e.data.coach) {                            // 10.95: the Coach lives in Tracker › Coach
        const msg = { curio: 'coach', section: e.data.coach };
        const send = (n = 0) => {
          const f = views.tracker && views.tracker.querySelector('iframe');
          if (!f) { if (n < 20) setTimeout(() => send(n + 1), 150); return; }
          const post = () => { try { f.contentWindow.postMessage(msg, location.origin); } catch (err) { /* */ } };
          let ready = false; try { ready = f.contentDocument && f.contentDocument.readyState === 'complete' && !!f.contentWindow.TrackerCoach; } catch (err) { /* */ }
          if (ready) post(); else f.addEventListener('load', () => setTimeout(post, 300), { once: true });
        };
        setTimeout(send, 120);
      }
    });
  }
  start();
})();
