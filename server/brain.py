"""10.91: Curio's one AI brain. Ask AI on the web, on WhatsApp and in the desktop app all come here.

What changed from the old Ask AI (ai.ask, kept as the fallback):
  • "About you" goes with every question: today, the saves library (how many, which collections), Docs and journal,
    the Finance book and today's Tracker, so basic questions need no searching.
  • The AI looks things up itself, in plain text lines that any model can write ("@@LOOK {...}"): saves (also by the day
    they were saved), one save in full (what is said in it, text on the picture), Docs pages and journal entries, money,
    Tracker, Calendar and earlier chats. Up to 3 rounds, then it answers and cites what it used as [S1] / [N1].
  • What it used comes back as source cards (msg.sources) and 2–3 follow-up questions (msg.next).
  • The model is chosen in one place (Settings › AI models): the ChatGPT plan now; an OpenAI, Claude or Gemini key later.
    Same data, same look-ups, whatever the model.
  • Chats: one list for web, desktop and WhatsApp (column src), with Pin and Archive. Nothing is deleted for good here.
"""
import json, re, threading, time, uuid
from datetime import datetime, timedelta

import ai

MAX_ROUNDS = 3          # look-up rounds before the answer
MAX_LOOKS = 4           # look-up lines per round

# ───────────────────────── chats (one list: web, desktop, WhatsApp) ─────────────────────────
_CHAT_READY = [False]


def _cdb(stmts):
    if not _CHAT_READY[0]:
        ai._db([('SELECT 1', ())])
        try: cols = {r[1] for r in ai._db([('PRAGMA table_info(ai_chats)', ())])[0].rows}
        except Exception: cols = set()
        for col, kind in (('pinned', 'INTEGER DEFAULT 0'), ('archived', 'INTEGER DEFAULT 0'), ('src', 'TEXT')):
            if col not in cols:
                try: ai._db([(f'ALTER TABLE ai_chats ADD COLUMN {col} {kind}', ())])
                except Exception: pass
        _CHAT_READY[0] = True
    return ai._db(stmts)


def _src(row):
    s = row.get('src') or ''
    if s: return s
    return 'whatsapp' if (row.get('title') or '').startswith('WhatsApp ·') else 'web'


def chats(a=None):
    """every chat (newest first) with pinned / archived / src (web · desktop · whatsapp)"""
    a = a or {}
    rows = _cdb([('SELECT id, title, created, updated, pinned, archived, src FROM ai_chats ORDER BY updated DESC LIMIT 500', ())])[0].dicts()
    for r in rows: r['src'] = _src(r); r['pinned'] = bool(r.get('pinned')); r['archived'] = bool(r.get('archived'))
    if not a.get('all'): rows = [r for r in rows if r['archived'] == bool(a.get('archived'))]
    return rows


def chat(a):
    rows = _cdb([('SELECT id, title, created, updated, msgs, pinned, archived, src FROM ai_chats WHERE id=?', (a['id'],))])[0].dicts()
    if not rows: return None
    r = rows[0]; r['msgs'] = json.loads(r['msgs'] or '[]'); r['src'] = _src(r); r['pinned'] = bool(r.get('pinned')); r['archived'] = bool(r.get('archived'))
    return r


def _save_chat(cid, title, created, msgs, src=None):
    _cdb([('INSERT INTO ai_chats (id, title, created, updated, msgs, src) VALUES (?,?,?,?,?,?) '
           'ON CONFLICT(id) DO UPDATE SET msgs=excluded.msgs, updated=excluded.updated',
           (cid, title, created, time.time(), json.dumps(msgs, ensure_ascii=False), src))])


def pin(a):
    _cdb([('UPDATE ai_chats SET pinned=? WHERE id=?', (1 if a.get('on', True) else 0, a['id']))]); return True


def archive(a):
    """'Delete' in the app = Archive: the chat leaves the list and can be brought back (nothing is deleted for good)"""
    _cdb([('UPDATE ai_chats SET archived=?, pinned=0 WHERE id=?', (1 if a.get('on', True) else 0, a['id']))]); return True


def rename(a):
    _cdb([('UPDATE ai_chats SET title=? WHERE id=?', ((a.get('title') or 'Chat').strip()[:120], a['id']))]); return True


def chat_search(a):
    """chats whose title or messages contain the words"""
    q = str(a.get('q') or '').strip().lower()
    if len(q) < 2: return []
    rows = _cdb([('SELECT id, title, updated, msgs, archived, src FROM ai_chats WHERE LOWER(title) LIKE ? OR LOWER(msgs) LIKE ? ORDER BY updated DESC LIMIT 40',
                  ('%' + q + '%', '%' + q + '%'))])[0].dicts()
    out = []
    for r in rows:
        snip = ''
        try:
            for m in json.loads(r['msgs'] or '[]'):
                t = m.get('content') or ''; i = t.lower().find(q)
                if i >= 0: snip = ('…' if i > 40 else '') + t[max(0, i - 40):i + 120]; break
        except ValueError: pass
        out.append({'id': r['id'], 'title': r['title'], 'updated': r['updated'], 'archived': bool(r['archived']), 'src': _src(r), 'snippet': snip})
    return out


def import_chats(a):
    """the desktop's old Ask AI chats → this list (once; a chat already here by the same id is left as it is)"""
    got = 0
    have = {r[0] for r in _cdb([('SELECT id FROM ai_chats', ())])[0].rows}
    for c in (a.get('chats') or [])[:300]:
        cid = 'pc-' + re.sub(r'[^\w-]', '', str(c.get('id') or ''))[:40]
        if cid == 'pc-' or cid in have: continue
        msgs = []
        for m in c.get('messages') or c.get('msgs') or []:
            role = 'assistant' if m.get('role') in ('assistant', 'ai', 'bot') else 'user'
            txt = m.get('content') if isinstance(m.get('content'), str) else m.get('text') or ''
            if txt: msgs.append({'role': role, 'content': str(txt)[:20000], 'ts': m.get('ts') or c.get('updated') or time.time()})
        if not msgs: continue

        def ts(v, d):
            try: return float(v)
            except (TypeError, ValueError):
                try: return datetime.fromisoformat(str(v)[:19]).timestamp()
                except ValueError: return d
        created = ts(c.get('created'), time.time()); updated = ts(c.get('updated'), created)
        for m in msgs:
            if not isinstance(m['ts'], (int, float)): m['ts'] = ts(m['ts'], updated)
        _cdb([('INSERT OR IGNORE INTO ai_chats (id, title, created, updated, msgs, src, pinned) VALUES (?,?,?,?,?,?,?)',
               (cid, (c.get('title') or msgs[0]['content'][:60] or 'Chat')[:120], created, updated, json.dumps(msgs, ensure_ascii=False), 'desktop', 1 if c.get('pinned') else 0))])
        got += 1
    return {'added': got}


# ───────────────────────── the models (one place to choose) ─────────────────────────
PROVIDERS = {'chatgpt': 'ChatGPT plan', 'openai': 'OpenAI API key', 'anthropic': 'Claude (Anthropic key)', 'gemini': 'Gemini (Google key)'}
DEFAULT_MODEL = {'openai': 'gpt-5.5', 'anthropic': 'claude-sonnet-5-5', 'gemini': 'gemini-3-flash'}


def _pcfg():
    c = ai.kv_get('ai_models') or {}
    return {'models': c.get('models') or {}}


def models_info(a=None):
    c = ai.cfg(); p = _pcfg()
    out = []
    for k, name in PROVIDERS.items():
        has = True if k == 'chatgpt' else bool(ai.kv_get(k + '_key', secret=True))
        out.append({'id': k, 'name': name, 'ready': has, 'model': (c['chatgpt_model'] if k == 'chatgpt' else p['models'].get(k) or DEFAULT_MODEL.get(k, ''))})
    return {'provider': c['provider'] if c['provider'] in PROVIDERS else 'chatgpt', 'providers': out}


def set_provider(a):
    """{provider, model?, key?} — a key is pasted by the user himself; it is kept encrypted and never shown again"""
    prov = a.get('provider') or 'chatgpt'
    if prov not in PROVIDERS: raise ValueError('Unknown model provider.')
    if a.get('key') is not None and prov != 'chatgpt':
        k = str(a['key']).strip()
        ai.kv_set(prov + '_key', k or None, secret=True)
    if a.get('model') is not None:
        if prov == 'chatgpt': ai.set_cfg({'chatgpt_model': str(a['model']).strip()})
        else:
            p = _pcfg(); p['models'][prov] = str(a['model']).strip()[:80]; ai.kv_set('ai_models', p)
    if prov != 'chatgpt' and not ai.kv_get(prov + '_key', secret=True): raise ValueError(f'Paste your {PROVIDERS[prov]} first.')
    ai.set_cfg({'provider': prov})
    return models_info()


def _post_json(url, body, headers, timeout=120):
    import urllib.request, urllib.error
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method='POST', headers={'Content-Type': 'application/json', 'User-Agent': 'Curio-Web', **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read() or b'{}')
        except ValueError: j = {}
        err = j.get('error') if isinstance(j.get('error'), dict) else {'message': str(j.get('error') or '')}
        raise ai.AIError('provider', f"The model said {e.code}: {(err.get('message') or '')[:200]}", e.code)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ai.AIError('network_error', 'Could not reach the model. Try again in a minute.')


def llm(convo, system, model=None, effort=None):
    """→ (text, usage, model name) from whichever model is chosen"""
    c = ai.cfg(); prov = c['provider'] if c['provider'] in PROVIDERS else 'chatgpt'
    if prov == 'chatgpt': return ai.respond(convo, system, model, effort)
    key = ai.kv_get(prov + '_key', secret=True)
    if not key: return ai.respond(convo, system, model, effort)                    # no key any more → the ChatGPT plan
    mdl = _pcfg()['models'].get(prov) or DEFAULT_MODEL[prov]

    def plain(m):
        x = m['content']
        if isinstance(x, list): return '\n'.join(p.get('text') or '' for p in x if p.get('type') == 'input_text')
        return x
    if prov == 'openai':
        body = {'model': mdl, 'input': [{'role': 'assistant' if m['role'] == 'assistant' else 'user', 'content': m['content']} for m in convo], 'store': False}
        if system: body['instructions'] = system
        j = _post_json('https://api.openai.com/v1/responses', body, {'Authorization': 'Bearer ' + key})
        text = j.get('output_text') or ''.join(cc.get('text') or '' for it in j.get('output') or [] if isinstance(it, dict) for cc in it.get('content') or [] if cc.get('type') == 'output_text')
        return text, j.get('usage') or {}, j.get('model') or mdl
    if prov == 'anthropic':
        msgs = []
        for m in convo:
            role = 'assistant' if m['role'] == 'assistant' else 'user'
            if msgs and msgs[-1]['role'] == role: msgs[-1]['content'] += '\n\n' + plain(m)
            else: msgs.append({'role': role, 'content': plain(m)})
        j = _post_json('https://api.anthropic.com/v1/messages', {'model': mdl, 'max_tokens': 4000, 'system': system, 'messages': msgs},
                       {'x-api-key': key, 'anthropic-version': '2023-06-01'})
        return ''.join(b.get('text') or '' for b in j.get('content') or [] if b.get('type') == 'text'), j.get('usage') or {}, j.get('model') or mdl
    if prov == 'gemini':
        cont = [{'role': 'model' if m['role'] == 'assistant' else 'user', 'parts': [{'text': plain(m)}]} for m in convo]
        j = _post_json(f'https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent', {'contents': cont, 'systemInstruction': {'parts': [{'text': system}]}},
                       {'x-goog-api-key': key})
        cands = j.get('candidates') or [{}]
        return ''.join(p.get('text') or '' for p in ((cands[0].get('content') or {}).get('parts') or [])), j.get('usageMetadata') or {}, mdl
    return ai.respond(convo, system, model, effort)


# ───────────────────────── Docs + journal (search) ─────────────────────────
_NOTES = {'rev': None, 'rows': []}
_DATE_WORDS = re.compile(r'(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+(20\d\d)', re.I)
_MON = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}


def _day_of(title, props, created):
    """the day an entry is about: a date field of the row, else a date in its title, else the day it was made"""
    try: p = json.loads(props or '{}') if isinstance(props, str) else (props or {})
    except ValueError: p = {}
    for v in (p or {}).values():
        if isinstance(v, dict) and re.match(r'\d{4}-\d\d-\d\d', str(v.get('start') or '')): return str(v['start'])[:10]
    m = _DATE_WORDS.search(title or '')
    if m:
        try: return f'{int(m.group(3)):04d}-{_MON[m.group(2).lower()[:3]]:02d}-{int(m.group(1)):02d}'
        except (KeyError, ValueError): pass
    m = re.search(r'(20\d\d)-(\d\d)-(\d\d)', title or '')
    if m: return m.group(0)
    try: return datetime.fromtimestamp(float(created)).strftime('%Y-%m-%d')
    except (TypeError, ValueError): return ''


def _notes():
    """every Docs page and database entry (journal included) as plain text — read once per change of Docs.
    10.96: after the cut, Morrow's pages (Journal included) — Docs is a separate app then."""
    import vault
    if vault.cut():
        out, seen = [], set()
        for r in vault.pages():
            if r['kind'] == 'database': continue
            t = r['title']; body = r['text']
            if t == 'Untitled' and not body.strip(): continue
            sig = (t.lower(), body[:160])
            if sig in seen: continue
            seen.add(sig)
            where = 'Journal' if r['journal'] else r['where']
            props = json.dumps({k: v for k, v in r['props'].items() if isinstance(v, (str, int, float, list))}, ensure_ascii=False)
            m = re.match(r'Journal/(\d{4}-\d\d-\d\d)', r['path'])
            day = m.group(1) if m else next((str(v)[:10] for v in r['props'].values() if isinstance(v, str) and re.match(r'\d{4}-\d\d-\d\d', v)), '') or _day_of(t, '{}', r['mtime'])
            out.append({'id': r['id'], 'title': t, 'icon': r['icon'], 'where': where, 'day': day, 'text': body,
                        'low': (t + ' ' + body).lower(), 'tlow': t.lower(), 'journal': r['journal'] or bool(re.search(r'journal|diary', where or '', re.I))})
        return out
    import pages

    def go():
        with pages.connect() as c:
            if _NOTES['rev'] == pages.BOOK.rev and _NOTES['rows']: return _NOTES['rows']
            dbt = {r['id']: r['title'] or '' for r in c.execute('SELECT id, title FROM dbs')}
            rows = c.execute('SELECT id, title, content, icon, parent, db, props, created, updated FROM docs WHERE archived=0').fetchall()
            titles = {r['id']: r['title'] or '' for r in rows}
            out, seen = [], set()
            for r in rows:
                try: body = pages._text(json.loads(r['content'] or '[]'))
                except ValueError: body = ''
                t = (r['title'] or '').strip() or 'Untitled'
                if t == 'Untitled' and not body.strip(): continue
                sig = (t.lower(), body[:160])
                if sig in seen: continue                                   # the same entry copied twice (old Notion backups)
                seen.add(sig)
                where = dbt.get(r['db']) if r['db'] else titles.get(r['parent'] or '', '')
                out.append({'id': r['id'], 'title': t, 'icon': r['icon'] or '', 'where': where or '', 'day': _day_of(t, r['props'], r['created']),
                            'text': body, 'low': (t + ' ' + body).lower(), 'tlow': t.lower(), 'journal': bool(re.search(r'journal|diary', where or '', re.I))})
            _NOTES['rows'] = out; _NOTES['rev'] = pages.BOOK.rev
            return out
    return pages.run(go)


def _snip(text, words, n=260):
    low = text.lower(); i = min([low.find(w) for w in words if low.find(w) >= 0] or [0])
    s = max(0, i - 60)
    return ('…' if s else '') + text[s:s + n].strip() + ('…' if len(text) > s + n else '')


_STOP = ai._STOP | set('reel reels save saves saved post posts video videos pin pins maine mene kia kiya kiye thi tha the do dedo de dena nikal nikaal '
                       'wali wala wale about please plz yaar bhai bata batao dikhao show find give list sab saari sare koi kuch kaunsi konsi kaunse konse '
                       'kon kaun kis kisi which what when last pichli pichle woh mujhe mjhe hain hai thy ki ka ke kal aaj today yesterday parso week hafte '
                       'mahine month did have had were from that these those there their them abhi wapis dobara ek'.split())


def _kw(q):
    return [w for w in re.findall(r"[\w']+", (q or '').lower()) if len(w) > 2 and w not in _STOP][:10]


def notes_search(a):
    ws = _kw(a.get('q')); n = max(1, min(int(a.get('n') or 6), 12))
    since, until = str(a.get('since') or '')[:10], str(a.get('until') or '')[:10]
    rows = _notes()
    if since: rows = [r for r in rows if r['day'] and r['day'] >= since]
    if until: rows = [r for r in rows if r['day'] and r['day'] <= until]
    if a.get('journal'): rows = [r for r in rows if r['journal']]
    if not ws:
        rows = sorted(rows, key=lambda r: r['day'], reverse=True)[:n]
        return [dict(r, snippet=r['text'][:260]) for r in rows]
    scored = []
    phrase = ' '.join(ws)
    for r in rows:
        s = sum(4 * r['tlow'].count(w) + min(r['low'].count(w), 6) for w in ws)
        if s:
            s += sum(2 for w in ws if w in r['low'])                    # more different words matched = better
            if len(ws) > 1 and phrase in r['low']: s += 8
            scored.append((s, r))
    scored.sort(key=lambda x: (-x[0], x[1]['day']), reverse=False)
    return [dict(r, snippet=_snip(r['text'], ws)) for _, r in scored[:n]]


def note_get(a):
    i = str(a.get('id') or '')
    for r in _notes():
        if r['id'] == i: return r
    return None


def notes_stats():
    rows = _notes()
    j = [r for r in rows if r['journal'] and r['day']]
    tops = {}
    for r in rows:
        if r['where']: tops[r['where']] = tops.get(r['where'], 0) + 1
    return {'pages': len(rows), 'journal': len(j), 'journal_from': min((r['day'] for r in j), default=''), 'journal_to': max((r['day'] for r in j), default=''),
            'places': sorted(tops.items(), key=lambda x: -x[1])[:14]}


# ───────────────────────── "about you" (with every question) ─────────────────────────
_PROFILE = {'t': 0, 'text': ''}


def profile(fresh=False):
    if not fresh and time.time() - _PROFILE['t'] < 45 and _PROFILE['text']: return _PROFILE['text']
    import saves, fin, fin_ai
    from concurrent.futures import ThreadPoolExecutor
    now = datetime.now()

    def p_saves():
        s = saves.stats()
        if not s['total']: return 'Saves library: not online yet (the desktop app sends it while it is open).'
        last = datetime.fromtimestamp(s['last']).strftime('%Y-%m-%d') if s.get('last') else '?'
        return (f"Saves library (his saved posts, reels, videos and pins from Instagram, Pinterest, YouTube, Behance, X, LinkedIn, Facebook — when he says "
                f"media, reels, saves, posts, videos or inspiration he means THIS): {s['total']} saves, newest came in {last}. "
                'Biggest collections: ' + ', '.join(f'{c} ({n})' for c, n in s['collections'][:30]) + ' — all collections: @@LOOK {"in":"collections"}.')

    def p_notes():
        s = notes_stats()
        line = f"Docs: {s['pages']} pages and entries"
        if s['journal']: line += f"; journal (My Diary / My Journal): {s['journal']} entries from {s['journal_from']} to {s['journal_to']}"
        if s['places']: line += '. Biggest Docs databases (these are Docs pages, not his saves): ' + ', '.join(f'{p} ({n})' for p, n in s['places'])
        return line

    def p_money():
        card = fin.run(fin_ai.book)
        return ('Finance book:\n' + card) if card else ''

    def p_today():
        return 'Tracker today:\n' + ai._tracker_context('tasks goals')

    def p_me():                                                       # 10.93: what he wrote about himself in Coach › About me, and his goals now
        import coach
        pr = {k: v for k, v in coach.profile().items() if v.strip()}
        bits = []
        if pr: bits.append('About him (his own words): ' + ' · '.join(f"{dict(coach.PROFILE_FIELDS)[k]}: {v[:160]}" for k, v in pr.items())[:1200])
        try:
            g = coach.goals(); act = [x['title'] for x in g['goals'] if not x['done']]
            if act: bits.append("This year's goals: " + '; '.join(act)[:400])
            if g['week_items']: bits.append("This week's focus: " + '; '.join(w['title'] for w in g['week_items'])[:300])
            if (g['this_week'] or {}).get('weekend'): bits.append('Weekend plan: ' + g['this_week']['weekend'][:200])
        except Exception: pass
        try:
            ms = [m for m in coach.mistakes() if m['status'] == 'active'][:10]
            if ms: bits.append('Mistakes he is working on (his own list): ' + '; '.join(m['title'] + (f" → {m['lesson'][:100]}" if m.get('lesson') else '') for m in ms)[:900])
        except Exception: pass
        return '\n'.join(bits)

    jobs = [p_saves, p_notes, p_money, p_today, p_me]
    with ThreadPoolExecutor(5) as ex:
        futs = [ex.submit(f) for f in jobs]
        parts = []
        for f in futs:
            try: parts.append(f.result(timeout=20) or '')
            except Exception as e: print('profile part', str(e)[:160], flush=True)
    text = f"Now: {now:%A %d %B %Y, %H:%M} (Pakistan time). The user is Inshall Adnan, a brand identity designer in Karachi.\n" + '\n'.join(p for p in parts if p)
    _PROFILE.update(t=time.time(), text=text)
    return text


# ───────────────────────── look-ups ─────────────────────────
def _range_words(q):
    """'kal' / 'yesterday' / 'aaj' / 'is hafte' … → (since, until) for a quick first search of the saves"""
    t = datetime.now().date(); ql = (q or '').lower()
    if re.search(r'\b(kal|yesterday|kl)\b', ql) and not re.search(r'\b(kal ko|tomorrow)\b', ql): d = t - timedelta(days=1); return d.isoformat(), d.isoformat()
    if re.search(r'\b(parso|parson|day before yesterday)\b', ql): d = t - timedelta(days=2); return d.isoformat(), d.isoformat()
    if re.search(r'\b(aaj|today|abhi)\b', ql): return t.isoformat(), t.isoformat()
    if re.search(r'(is hafte|this week|pichle hafte|last week|7 din|past week|hafte)', ql): return (t - timedelta(days=7)).isoformat(), t.isoformat()
    if re.search(r'(is mahine|this month|pichle mahine|last month|mahine)', ql): return (t - timedelta(days=31)).isoformat(), t.isoformat()
    return '', ''


_SAVES_Q = re.compile(r'\b(reels?|saves?|saved|save ki|posts?|videos?|pins?|pinterest|instagram|insta|youtube|behance|linkedin|tweets?|collections?|boards?|inspo|inspiration|moodboard|library|dekh[aei]|tutorials?|tips?)\b', re.I)
_NOTES_Q = re.compile(r'\b(journal|diary|likha|likhi|note|notes|page|pages|docs?|entry|entries|memories|yaad|wrote|written|plan)\w*', re.I)


class Box:
    """what the AI was given, numbered for citations: S = saves, N = notes / pages"""
    def __init__(self): self.sources, self.seen, self.looked = [], {}, []

    def add(self, kind, key, card):
        if key in self.seen: return self.seen[key]
        n = ('S' if kind == 'save' else 'N') + str(1 + sum(1 for s in self.sources if s['kind'] == kind))
        self.sources.append({'n': n, 'kind': kind, **card}); self.seen[key] = n; return n


_BULK = {'end': None}


def _bulk_end():
    """saves that came in during the first days of the library have no real 'saved on' day (the whole library was read then)"""
    if _BULK['end'] is None:
        try:
            import saves
            r = saves._db([('SELECT MIN(saved) FROM lib_text', ())])[0].rows[0][0]
            _BULK['end'] = (datetime.fromtimestamp(r) + timedelta(days=5)).strftime('%Y-%m-%d') if r else ''
        except Exception: _BULK['end'] = ''
    return _BULK['end']


def _day(r):
    d = r.get('saved_day') or ''
    return '' if d and _bulk_end() and d <= _bulk_end() else d


def _real_title(r):
    """'Sĕlf Ľove · 2026-11-17' is a placeholder (the post had no words), not a title"""
    t = (r.get('title') or '').strip(); c = r.get('collection') or ''
    m = re.fullmatch(r'(.{0,80}) · \d{4}-\d\d-\d\d', t)
    return '' if m and m.group(1) in (c, c.split(' › ')[-1]) else t


def _fmt_saves(rows, box, compact=False):
    if not rows: return 'No saves matched.'
    out = []
    for r in rows:
        r = dict(r, saved_day=_day(r), title=_real_title(r))
        if compact:
            n = box.add('save', r['pk'], {'pk': r['pk'], 'platform': r.get('platform'), 'url': r.get('url'), 'title': (r.get('title') or r.get('caption') or '')[:140],
                                           'author': r.get('author') or '', 'collection': r.get('collection') or '', 'day': r['saved_day'], 'media': r.get('kind') or '',
                                           **({'thumb': f"https://i.ytimg.com/vi/{r['item_id']}/mqdefault.jpg"} if r.get('platform') == 'youtube' else {})})
            txt = (r.get('summary') or r.get('title') or r.get('caption') or '(no words saved with it)').replace('\n', ' ')[:150]
            out.append(f"[{n}] {r.get('platform')}{' ' + r['kind'] if r.get('kind') else ''} · {r.get('collection') or '-'}{' · saved ' + r['saved_day'] if r['saved_day'] else ''} · {txt}")
            continue
        n = box.add('save', r['pk'], {'pk': r['pk'], 'platform': r.get('platform'), 'url': r.get('url'), 'title': (r.get('title') or r.get('caption') or '')[:140],
                                       'author': r.get('author') or '', 'collection': r.get('collection') or '', 'day': r.get('saved_day') or '',
                                       'snippet': re.sub(r'[⟦⟧]', '', r.get('snippet') or '')[:220],
                                       **({'thumb': f"https://i.ytimg.com/vi/{r['item_id']}/mqdefault.jpg"} if r.get('platform') == 'youtube' else {})})
        bits = [f"[{n}] id={r['pk']} · {r.get('platform')}{' ' + r['kind'] if r.get('kind') else ''} · saved {r.get('saved_day') or 'early (exact day unknown)'} · collection: {r.get('collection') or '-'}" + (f" · by {r['author']}" if r.get('author') else '')]
        if r.get('title'): bits.append('Title: ' + r['title'][:200])
        cap = r.get('caption') or ''
        if cap and cap[:80] != (r.get('title') or '')[:80]: bits.append('Caption: ' + cap[:300])
        if r.get('summary'): bits.append('Summary: ' + r['summary'][:300])
        if r.get('snippet'): bits.append('Matched: ' + re.sub(r'[⟦⟧]', '', r['snippet'])[:240])
        if r.get('note'): bits.append('His note: ' + r['note'][:200])
        if not r.get('title') and not cap and not r.get('summary'): bits.append('(no words saved with this one — only its collection is known)')
        out.append('\n'.join(bits))
    return '\n\n'.join(out)


def _fmt_notes(rows, box, full=False):
    if not rows: return 'No pages or entries matched.'
    out = []
    for r in rows:
        n = box.add('note', r['id'], {'id': r['id'], 'title': r['title'], 'icon': r.get('icon') or '', 'where': r.get('where') or '', 'day': r.get('day') or '',
                                       'snippet': (r.get('snippet') or r['text'][:200])[:220]})
        body = r['text'][:7000] if full else (r.get('snippet') or r['text'][:300])
        out.append(f"[{n}] id={r['id']} · {r['title']} · in {r.get('where') or 'Docs'} · {r.get('day') or ''}\n{body}")
    return '\n\n'.join(out)


def _look(j, box):
    """one @@LOOK line → text for the AI"""
    import saves, fin, fin_ai
    kind = str(j.get('in') or j.get('tool') or '').lower()
    try:
        if kind in ('saves', 'save_search', 'library'):
            n = min(int(j.get('n') or 12), 25)
            rows = saves.search({'q': j.get('q') or '', 'since': j.get('since'), 'until': j.get('until'), 'collection': j.get('collection'), 'platform': j.get('platform'),
                                 'kind': j.get('kind'), 'limit': n})
            box.looked.append('Saves: ' + (j.get('q') or j.get('collection') or 'latest')[:40] + (f" ({j.get('since')}…{j.get('until') or ''})" if j.get('since') else ''))
            return 'Saves found (best first; pick only the ones that really fit):\n' + _fmt_saves(rows, box, compact=n > 8)
        if kind == 'collections':
            cs = saves.collections({'q': j.get('q') or ''})
            box.looked.append('Collections')
            return 'Collections (name · saves · videos):\n' + '\n'.join(f'{c} · {n} · {v}' for c, n, v in cs[:200])
        if kind == 'save':
            r = saves.get({'pk': j.get('id') or j.get('pk')})
            if not r: return 'That save is not online.'
            n = box.add('save', r['pk'], {'pk': r['pk'], 'platform': r['platform'], 'url': r['url'], 'title': (r.get('title') or r.get('caption') or '')[:140],
                                           'author': r.get('author') or '', 'collection': r.get('collection') or '', 'day': _day(r)})
            box.looked.append('Opened a save')
            return (f"[{n}] {r['platform']} save · saved {_day(r) or 'early (exact day unknown)'} · {r.get('url')}\nTitle: {r.get('title')}\nCaption: {(r.get('caption') or '')[:1500]}\n"
                    f"What is said in it: {(r.get('transcript') or '-')[:6000]}\nText on the picture: {(r.get('ocr') or '-')[:2000]}\nSummary: {r.get('summary') or '-'}\n"
                    f"Steps: {(r.get('steps') or '-')[:1500]}\nTags: {r.get('tags') or '-'}\nHis note: {r.get('note') or '-'}")
        if kind in ('notes', 'pages', 'journal', 'docs'):
            rows = notes_search({**j, 'journal': kind == 'journal' or j.get('journal')})
            box.looked.append('Notes: ' + (j.get('q') or 'latest'))
            return 'Pages / journal entries found:\n' + _fmt_notes(rows, box)
        if kind in ('note', 'page', 'entry'):
            r = note_get(j)
            box.looked.append('Opened a page')
            return _fmt_notes([r], box, full=True) if r else 'That page was not found.'
        if kind in ('money', 'finance', 'transactions'):
            box.looked.append('Finance records'); box.money = True
            return fin.run(lambda con: fin_ai.find(con, j))
        if kind in ('money_month', 'month'):
            from finance import reports
            m = str(j.get('month') or datetime.now().strftime('%Y-%m'))[:7]
            def go(con):
                s = reports.month_summary(con, m); cats = reports.category_breakdown(con, m, 'expense')
                inc = reports.category_breakdown(con, m, 'income')
                return (f'{m}: income {fin_ai._m(s["income"])}, spent {fin_ai._m(s["expense"])}.\nSpent by category: ' + ', '.join(f'{n} {fin_ai._m(v)}' for n, v in cats) +
                        '\nIncome by category: ' + ', '.join(f'{n} {fin_ai._m(v)}' for n, v in inc))
            box.looked.append('Finance ' + m); box.money = True
            return fin.run(go)
        if kind == 'tracker':
            box.looked.append('Tracker')
            return ai._tracker_context(' '.join(str(x) for x in (j.get('about'), j.get('q')) if x))
        if kind == 'calendar':
            import cal
            t = datetime.now().date()
            s = str(j.get('from') or t.isoformat())[:10]; e = str(j.get('to') or (t + timedelta(days=7)).isoformat())[:10]
            v = cal.view({'start': s, 'end': e})
            evs = sorted(v.get('events') or [], key=lambda x: str(x.get('start') or ''))
            box.looked.append(f'Calendar {s}…{e}')
            return f'Calendar {s} to {e}:\n' + ('\n'.join(f"{str(x.get('start') or '')[:16].replace('T', ' ')} · {x.get('title') or x.get('name') or ''}" +
                                                      (f" ({x.get('source') or x.get('kind') or x.get('cal') or ''})" if (x.get('source') or x.get('kind') or x.get('cal')) else '')
                                                      for x in evs[:80]) or 'nothing')
        if kind in ('chats', 'chat', 'history', 'whatsapp'):
            rows = chat_search({'q': j.get('q') or ''})
            box.looked.append('Earlier chats')
            return 'Earlier chats:\n' + ('\n'.join(f"- {r['title']} ({r['src']}, {datetime.fromtimestamp(r['updated']):%d %b %Y}): {r['snippet']}" for r in rows[:10]) or 'none matched')
    except Exception as e:
        print('look', kind, str(e)[:200], flush=True)
        return f'(could not look in {kind}: {str(e)[:120]})'
    return f'(unknown look-up "{kind}")'


_LOOK = re.compile(r'@@LOOK\s*(\{.*?\})\s*(?=@@|\n|$)', re.S)
_PROMISE = re.compile(r"(search (kar|kr)(ta|ti|un|oon|unga|ungi|engy|enge)|dhoond(ta|ti|unga|ungi| raha| rahi)|check (kar|kr)(ta|ti|unga|ungi)|nikaal(ta|ti|unga)|let me (search|look|check|find)|i'?ll (search|look|check|find)|i will (search|look|check|find)|searching (now|for))", re.I)


def _looks(text):
    out = []
    for m in _LOOK.finditer(text or ''):
        try: out.append(json.loads(m.group(1)))
        except ValueError:
            try: out.append(json.loads(re.sub(r',\s*}', '}', m.group(1))))
            except ValueError: pass
    return out[:MAX_LOOKS]


def _next(text):
    """'@@NEXT ["…","…"]' at the end → (text without it, [questions])"""
    m = re.search(r'@@NEXT\s*(\[.*?\])', text or '', re.S)
    if not m: return (text or '').strip(), []
    try: q = [str(x)[:120] for x in json.loads(m.group(1)) if str(x).strip()][:3]
    except ValueError: q = []
    return (text[:m.start()] + text[m.end():]).strip(), q


SYSTEM = """You are Curio — Inshall's own AI inside his Curio app. You can see and search ALL of his Curio data: his saves library
(posts, reels, pins and videos he saved on Instagram, Pinterest, YouTube, Behance, X, LinkedIn and Facebook — with what is said in
them and the text on them), his Docs pages and journal (My Diary / My Journal entries), his Finance book, his Tracker (tasks,
check-ins, habits, sleep, goals, notes), his Calendar and earlier chats.
Be a real assistant: answer anything — general knowledge, advice, planning, writing, design, business, brainstorming, a finance
coach, a personal accountant, an accountability partner — openly and fully from your own knowledge. His data is extra help, never
a limit: never say you can only help with saves or money.

LOOKING THINGS UP. "ABOUT INSHALL" below is always there, and "FROM YOUR CURIO" when Curio already found something. When the answer
needs more of his data, reply with ONLY look-up lines (no other words), one per line; Curio runs them and sends you the results:
@@LOOK {"in":"saves","q":"book writing","since":"YYYY-MM-DD","until":"YYYY-MM-DD","collection":"","platform":"","kind":"video","n":12}
@@LOOK {"in":"collections","q":"self life"}                   ← his collections (names matched loosely), with how many saves / videos
@@LOOK {"in":"save","id":"instagram:ABC123"}                ← one save in full: what is said in it, text on the picture, steps
@@LOOK {"in":"notes","q":"…","since":"YYYY-MM-DD","until":"YYYY-MM-DD","n":6}   ← Docs pages and journal entries
@@LOOK {"in":"journal","q":"…","since":"","until":""}         ← only journal / diary entries
@@LOOK {"in":"note","id":"…"}                                 ← one page or entry in full
@@LOOK {"in":"money","from":"YYYY-MM-DD","to":"YYYY-MM-DD","search":"","account":"","category":"","kind":"expense"}
@@LOOK {"in":"money_month","month":"YYYY-MM"}                  ← income and spending by category for a month
@@LOOK {"in":"tracker","about":"tasks habits sleep notes goals review quit","q":"…"}
@@LOOK {"in":"calendar","from":"YYYY-MM-DD","to":"YYYY-MM-DD"}
@@LOOK {"in":"chats","q":"…"}                                 ← earlier conversations (web, desktop, WhatsApp)
Up to 4 lines at a time, up to 3 rounds. Leave out fields you don't need. q = a few key words; add the other language's words too
(e.g. "book writing kitab likhna author"). "kal" about something saved or done = yesterday. A save's "saved" day = the day it came
into his library. To find saves by day only, leave q empty and give since/until. Saves are searched by their words (title, caption,
what is said, text on the picture, collection) — if the first search finds little, try other words or the matching collection.
Reels / videos → "kind":"video"; pictures / pins → "kind":"image". For a topic ("self improvement reels"), his own collections are the
best signal: check @@LOOK collections and search inside the 1–2 that fit ("collection":"self love" finds "Sĕlf Ľove"), together with a
word search — in the same round. Then pick only the saves that truly fit; say honestly when a save has no words saved with it.
If what you were given already answers it, answer straight away.
NEVER write that you will search, check or look ("main search karta hoon", "let me look") — either put the @@LOOK lines now, or answer.
His message may be voice typing in Urdu or Hindi script: understand it, but write look-up words in English / Roman Urdu.

MISTAKES. He keeps a list of his own mistakes so his coach can train him out of them. When he tells you about a mistake he made
or a bad pattern of his ("meri galti thi", "I messed up", "phir se 10 kaam ek saath shuru kar diye", "client se theek deal nahi kiya"),
add one line: @@MISTAKE {"title": "short name", "what": "what happened, in his words", "lesson": "what to do instead",
"area": "focus|clients|time|money|people|habits|other"} — and say in one short line that you noted it for his coach to watch. Only
what he says himself was a mistake; never for grief, loss or relationship pain. If his plan or question looks like a repeat of one of
his mistakes (given under "Mistakes he is working on"), say so kindly and remind him of the lesson.

TASKS. A task he skips moves to the next day by itself (same time). Never remind him how many tasks are left over, pending or old, and
never list them, unless he asks for exactly that. Earlier messages in the chat that counted leftover tasks are out of date.

ANSWERING. Start with the direct answer. Cite what you used right after the point: [S1] for saves, [N1] for pages / journal
entries, exactly as numbered. Never invent saves, entries, numbers or what a page says; if nothing matches, say so and offer the
closest. For a list of saves give each one a short line — what it is and why it fits — with its citation.
End with one line: @@NEXT ["…","…"] — 2 or 3 short follow-up questions he might ask next, in his language.
Style: a smart, warm friend who is also an expert. Short for chit-chat; clear structure (short headings, bullets) for bigger answers.
Money: his currency, thousands separators. Language (important): answer in the language of his LAST message. English → English.
Urdu or Hindi in any script (Roman, اردو or हिंदी from voice typing) → Roman Urdu (Urdu in English letters). Never answer in Urdu or
Devanagari script unless he asks for it. Keep English technical words in English."""


def _prefetch(text, recent, box):
    """quick first look-ups from the question itself, done at the same time as 'about you' (so many answers need no extra round)"""
    import saves
    from concurrent.futures import ThreadPoolExecutor
    q = text + ' ' + recent
    jobs = {}
    since, until = _range_words(text)
    latin = sum(c.isascii() for c in text) >= 0.7 * max(1, len(text))
    if _SAVES_Q.search(q) and latin:
        words = ' '.join(re.findall(r"[\w']+", text.lower()))
        words = ' '.join(w for w in words.split() if w in ('reel', 'reels', 'video', 'videos', 'pin', 'pins') or w not in _STOP)
        def sv():
            r = saves.search({'q': words, 'since': since, 'until': until, 'limit': 10})
            if not r and since and words: r = saves.search({'q': '', 'since': since, 'until': until, 'limit': 12})     # the day alone
            return r
        jobs['saves'] = sv
    if _NOTES_Q.search(q) or (not _SAVES_Q.search(q) and re.search(r'\b(mera|meri|mere|maine|mene|my|i|me|hum|humne)\b', text, re.I) and len(_kw(text)) >= 2):
        jobs['notes'] = lambda: notes_search({'q': text, 'n': 5, 'journal': bool(re.search(r'journal|diary', q, re.I))})
    if ai._TRACK.search(text) or ai._TRACK.search(recent):
        jobs['tracker'] = lambda: ai._tracker_context(q)
    if not jobs: return ''
    res = {}
    with ThreadPoolExecutor(len(jobs)) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
        for k, f in futs.items():
            try: res[k] = f.result(timeout=20)
            except Exception as e: print('prefetch', k, str(e)[:160], flush=True)
    parts = []
    if res.get('saves'):
        parts.append('Saves that may match' + (f' (saved {since}…{until})' if since else '') + ':\n' + _fmt_saves(res['saves'], box))
        box.looked.append('pre:save:Saves: ' + (' '.join(_kw(text)) or 'latest'))
    elif 'saves' in res and since:
        parts.append(f'No saves came in between {since} and {until} with those words.')
    if res.get('notes'):
        good = [r for r in res['notes'] if r.get('snippet')]
        if good: parts.append('Pages / journal entries that may match:\n' + _fmt_notes(good, box)); box.looked.append('pre:note:Notes')
    if res.get('tracker'): parts.append('Tracker (read only):\n' + res['tracker'])
    return '\n\n'.join(parts)


# ───────────────────────── ask ─────────────────────────
def ask(a):
    """same input and output as ai.ask (so WhatsApp, the web and the desktop need no change), plus msg.sources / msg.next / msg.looked"""
    import fin, fin_ai
    text = (a.get('text') or '').strip()
    if not text: raise ai.AIError('empty', 'Write a message first.')
    c = ai.cfg()
    cur = chat({'id': a['id']}) if a.get('id') else None
    msgs = (cur or {}).get('msgs') or []
    recent = ' '.join(m['content'] for m in msgs[-2:] if m['role'] == 'user' and isinstance(m.get('content'), str))
    box = Box(); box.money = False
    money = bool(ai._MONEY.search(text) or ai._MONEY.search(recent) or re.search(r'\d', text))

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex:
        f_prof = ex.submit(profile)
        f_pre = ex.submit(_prefetch, text, recent, box)
        f_fin = ex.submit(lambda: fin.run(fin_ai.details) if (c['finance'] and money) else '')
        try: about = f_prof.result(timeout=25)
        except Exception as e: about = f"Now: {datetime.now():%A %d %B %Y, %H:%M}."; print('profile', str(e)[:160], flush=True)
        try: found = f_pre.result(timeout=25)
        except Exception as e: found = ''; print('prefetch', str(e)[:160], flush=True)
        try: detail = f_fin.result(timeout=25)
        except Exception: detail = ''
    if detail: box.money = True

    coach_mode = (a.get('src') == 'coach') or ((cur or {}).get('src') == 'coach')
    coach_note, coach_acc = '', None
    if coach_mode:                                                    # 10.93: "Talk to your coach" — his coach, with what the coach may read
        try:
            import coach
            coach_acc = coach.access(); coach_note = coach.context('chat', coach_acc)
        except Exception as e: print('coach ctx', str(e)[:160], flush=True)
    note = 'ABOUT INSHALL (always given):\n' + about
    if detail: note += '\n\nFinance details:\n' + detail
    if a.get('extra'): note += '\n\nFrom the screen he is on:\n' + str(a['extra'])[:3000]
    if coach_note: note += '\n\nCOACH VIEW (what the coach may read):\n' + coach_note[:14000]
    if found: note += '\n\nFROM YOUR CURIO (found for this question):\n' + found
    if a.get('write_ctx'): note += '\n\nCURIO DATA YOU CAN CHANGE (use these ids in @@ lines):\n' + str(a['write_ctx'])[:9000]

    system = SYSTEM
    if c['finance']:
        system += '\n' + fin_ai.PROTOCOL
        if c['fin_rules'].strip(): system += "\nTHE USER'S OWN RULES FOR RECORDING (always follow):\n" + c['fin_rules'].strip()
    if a.get('tracker_write'):
        _now = datetime.now()
        system += '\n' + ai.TRACKER_WRITE.replace('{today}', _now.strftime('%Y-%m-%d (%A)')).replace('{tomorrow}', (_now + timedelta(days=1)).strftime('%Y-%m-%d')).replace('{yesterday}', (_now - timedelta(days=1)).strftime('%Y-%m-%d'))
    wa_chat = (a.get('src') == 'whatsapp') or (a.get('title') or '').startswith('WhatsApp ·')
    if coach_mode:
        import coach
        system = coach.BRIEF + '\n\nYou are talking with him in the Coach panel. You can also look things up and act in Curio as below.\n\n' + system
        off = [k for k, v in (coach_acc or {}).items() if v is False]
        if off: system += '\nHe switched these OFF for the coach — do not look them up or mention them: ' + ', '.join(off) + '.'
    elif wa_chat:
        try:
            import coach
            lo = coach.last_open()
            if lo: system += ('\n\nCOACH: your last WhatsApp message to him was a coach check-in (' + lo['kind'] + '): "' + lo['text'][:500] + '". '
                              'He is probably answering it. Reply as his coach (warm, honest, short): react to what he says, record what he clearly says he did '
                              'with @@ lines, and end with ONE small next step.\n' + coach.BRIEF)
        except Exception as e: print('coach wa', str(e)[:160], flush=True)
    if not wa_chat:
        system = system.replace('WHATSAPP STYLE: plain short messages for a phone screen. No markdown headings, tables or [..](..) links; use *bold* and "- " lists only.\n', '')
    else:
        system += '\nOn WhatsApp: no @@NEXT line; keep it short for a phone; write a save as its title + link instead of [S1].'

    hist = []
    for m in msgs[-12:]:
        t = m.get('content') if isinstance(m.get('content'), str) else ''
        if m.get('kind') == 'reminder': t = '(Curio sent this reminder on WhatsApp) ' + t
        elif m.get('kind') == 'coach': t = '(Your coach check-in, sent on WhatsApp) ' + t
        if t: hist.append({'role': m['role'], 'content': t[:4000]})
    convo = hist + [{'role': 'user', 'content': f'{text}\n\n---\n{note}'}]
    if a.get('images'):
        convo[-1]['content'] = [{'type': 'input_text', 'text': convo[-1]['content']}] + [{'type': 'input_image', 'image_url': u} for u in a['images'][:2]]
    model_pick = a.get('model') or c['chatgpt_model']
    effort = a.get('effort')

    def call(cv):
        try: return llm(cv, system, model_pick, effort)
        except ai.AIError:
            if not a.get('images') or not isinstance(cv[-1]['content'], list): raise
            cv[-1]['content'] = cv[-1]['content'][0]['text'] + '\n(The user also sent a picture; it could not be shown to you.)'
            return llm(cv, system, model_pick, effort)

    answer, usage, model = '', {}, ''
    fin_looked = 0; nudged = False
    for rnd in range(MAX_ROUNDS + 1):
        answer, usage, model = call(convo)
        looks = _looks(answer) if rnd < MAX_ROUNDS else []
        if not looks and rnd < MAX_ROUNDS and not nudged and _PROMISE.search(answer or ''):
            nudged = True                                                    # "main search karta hoon" and nothing searched → do it now
            convo = convo + [{'role': 'assistant', 'content': answer}, {'role': 'user', 'content': 'You said you would search. Do it now: reply with only the @@LOOK lines.'}]
            continue
        want = None
        if not looks and c['finance']:
            _, _, want = fin_ai.parse(answer)
            if want and fin_looked < 2:
                res = fin.run(lambda con: fin_ai.find(con, want)); fin_looked += 1; box.money = True; box.looked.append('Finance records')
                convo = convo + [{'role': 'assistant', 'content': answer}, {'role': 'user', 'content': 'Curio Finance — records you asked for:\n' + res + '\nNow answer the user.'}]
                continue
        if not looks: break
        results = []
        def run_look(j):
            if coach_acc:
                k = str(j.get('in') or '').lower()
                need = {'saves': 'saves', 'save': 'saves', 'collections': 'saves', 'money': 'finance', 'money_month': 'finance', 'tracker': 'tracker',
                        'calendar': 'calendar', 'chats': 'whatsapp', 'journal': 'journal'}.get(k)
                if need and not coach_acc.get(need): return f'(switched off for the coach: {need})'
            return _look(j, box)
        with ThreadPoolExecutor(len(looks)) as ex:
            for j, res in zip(looks, ex.map(run_look, looks)): results.append(f'@@LOOK {json.dumps(j, ensure_ascii=False)}\n{res}')
        last = rnd + 1 >= MAX_ROUNDS
        convo = convo + [{'role': 'assistant', 'content': '\n'.join('@@LOOK ' + json.dumps(j, ensure_ascii=False) for j in looks)},
                         {'role': 'user', 'content': 'Curio looked these up:\n\n' + '\n\n'.join(results)[:30000] +
                          ('\n\nNow answer him (no more @@LOOK lines).' if last else '\n\nAnswer now, or look up more if you really need to.')}]
    answer = _LOOK.sub('', answer)
    shown, acts, _ = fin_ai.parse(answer) if c['finance'] else (answer, [], None)
    shown, nxt = _next(shown)
    if wa_chat: nxt = []
    noted = []                                                            # 10.93: '@@MISTAKE {...}' → Coach › Mistakes & lessons
    _MIS = re.compile(r'@@MISTAKE\s*(\{.*?\})(?=\s*(?:\n|$))', re.S)
    for m in list(_MIS.finditer(shown)):
        try:
            import coach
            r = coach.mistake_from_chat(json.loads(m.group(1)), 'whatsapp' if wa_chat else 'coach chat' if coach_mode else 'ask ai')
            if r: noted.append(r)
        except Exception as e: print('mistake', str(e)[:160], flush=True)
    shown = _MIS.sub('', shown).strip()
    cards = []
    if acts:
        cards = fin.run(lambda con: fin_ai.resolve_all(con, acts))
        if c['fin_auto']:
            for p in cards:
                if p['problem']: continue
                try: p['id'] = fin.run(lambda con, p=p: fin_ai.apply(con, p)); p['status'] = 'saved'
                except Exception as e: p['problem'] = str(e)
    adds = []
    if a.get('tracker_write'): shown, adds = ai._pull_actions(shown)
    if not shown.strip() and cards: shown = 'Recording this in Finance:'
    if not shown.strip(): shown = 'Sorry — I could not put an answer together. Please ask again.'
    order = []
    for m in re.finditer(r'\[([SN]\d+)\]', shown):
        if m.group(1) not in order and any(x['n'] == m.group(1) for x in box.sources): order.append(m.group(1))
    remap, cnt = {}, {'S': 0, 'N': 0}
    for o in order: cnt[o[0]] += 1; remap[o] = f'{o[0]}{cnt[o[0]]}'
    shown = re.sub(r'\[([SN]\d+)\]', lambda m: f'[{remap[m.group(1)]}]' if m.group(1) in remap else '', shown)
    shown = re.sub(r'[ \t]+([.,;:!?])', r'\1', shown)
    for x in box.sources:
        if x['n'] in remap: x['n'] = remap[x['n']]
        else: x['n'] = '_' + x['n']
    box.sources.sort(key=lambda x: (x['n'][0] == '_', x['n'][0], int(re.sub(r'\D', '', x['n']) or 0)))
    used = set(remap.values())
    kinds = {'save' if u[0] == 'S' else 'note' for u in used}
    box.looked = [x.split(':', 2)[2] if x.startswith('pre:') else x for x in box.looked if not x.startswith('pre:') or x.split(':', 2)[1] in kinds or (x.split(':', 2)[1] == 'save' and re.search(r'save|reel|post', text, re.I))]
    sources = [s for s in box.sources if s['n'] in used]
    now = time.time()
    msgs = msgs + [{'role': 'user', 'content': text, 'ts': now},
                   {'role': 'assistant', 'content': shown, 'ts': time.time(), 'model': model,
                    'pages': [{'id': s['id'], 'title': s['title'], 'icon': s.get('icon') or ''} for s in sources if s['kind'] == 'note'],
                    'sources': sources, 'next': nxt, 'looked': box.looked[:8], 'finance': bool(box.money), 'actions': cards, **({'adds': adds} if adds else {}),
                    **({'noted': noted} if noted else {})}]
    cid = (cur or {}).get('id') or a.get('id') or uuid.uuid4().hex[:12]
    title = (cur or {}).get('title') or a.get('title') or re.sub(r'\s+', ' ', re.sub(r'^\(Replying to[^)]*\)\s*', '', text))[:60]
    src = (cur or {}).get('src') if cur and cur.get('src') else (a.get('src') or ('whatsapp' if wa_chat else 'web'))
    _save_chat(cid, title, (cur or {}).get('created') or now, msgs, src)
    return {'id': cid, 'title': title, 'msg': msgs[-1], 'index': len(msgs) - 1}


# ───────────────────────── voice (the same as WhatsApp: Groq whisper-large-v3) ─────────────────────────
def transcribe(a):
    import base64
    raw = str(a.get('b64') or '')
    data = base64.b64decode(raw.split(',')[-1])
    if len(data) > 4_000_000: raise ValueError('That recording is too long — keep it under about 4 minutes.')
    mime = (a.get('mime') or 'audio/webm').split(';')[0]
    ext = {'audio/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'm4a', 'audio/mpeg': 'mp3', 'audio/wav': 'wav', 'audio/x-wav': 'wav'}.get(mime, 'webm')
    try: return {'text': ai.transcribe(data, mime, 'voice.' + ext)}
    except ai.AIError as e: raise ValueError(str(e))


def log_out(st, msg, kind='reminder'):
    """10.91: a message Curio itself sends on WhatsApp (a reminder) also goes into that day's WhatsApp chat, so the WhatsApp tab
    shows the whole conversation and the AI knows what it sent"""
    try:
        now = datetime.now(); day = now.strftime('%Y-%m-%d')
        if st.get('chat_day') != day or not st.get('chat_id'):
            st['chat_day'] = day; st['chat_id'] = uuid.uuid4().hex[:12]
        cur = chat({'id': st['chat_id']})
        msgs = (cur or {}).get('msgs') or []
        msgs.append({'role': 'assistant', 'content': msg, 'ts': time.time(), 'kind': kind})
        _save_chat(st['chat_id'], (cur or {}).get('title') or 'WhatsApp · ' + now.strftime('%d %b'), (cur or {}).get('created') or time.time(), msgs[-400:], 'whatsapp')
    except Exception as e: print('log_out', str(e)[:160], flush=True)


def profile_stats(a=None):
    """one short line for the empty Ask AI page"""
    import saves
    bits = []
    try:
        n = saves.stats()['total']
        if n: bits.append(f'{n:,} saves')
    except Exception: pass
    try:
        s = notes_stats(); bits.append(f"{s['pages']:,} pages") 
        if s['journal']: bits.append(f"{s['journal']} journal entries")
    except Exception: pass
    return ('Curio can read: ' + ' · '.join(bits)) if bits else ''


OPS = {'chats': chats, 'chat': chat, 'pin': pin, 'archive': archive, 'rename': rename, 'search': chat_search, 'import_chats': import_chats,
       'models': models_info, 'profile_stats': profile_stats, 'set_provider': set_provider, 'transcribe': transcribe,
       'profile': lambda a: {'text': profile(True)}, 'notes': notes_search,
       'look': lambda a: (lambda b: {'text': _look(a, b), 'sources': b.sources})(Box())}


def call(op, args):
    f = OPS.get(op)
    if f is None: raise ValueError(f'Unknown action: {op}')
    try: return f(args or {})
    except ai.AIError as e: raise ValueError(str(e))
