"""10.93: the Coach — Inshall's accountability partner and personal coach, the same on WhatsApp, the web and the desktop.

What it keeps (online, in this database):
  • About me — what he writes about himself (fields) + his own notes for the coach. Nothing is filled in for him.
  • Access — which parts of Curio the coach may read: Tracker, Calendar, Journal (with its pictures), goals, Finance, saves,
    other Docs databases (each one can be switched off), the WhatsApp chat.
  • The goals pipeline — Dreams and this year's Goals are the Tracker's own (Inspo › Goals, so the desktop shows them too);
    the coach adds Milestones (this month) and This week (1–3 focus items), plus a weekend plan and a weekly review.
  • A log of every check-in it wrote, and whether he answered.

What it does (Tracker tick, every minute):
  • At the times in Settings (morning plan · evening check · night review; Friday weekend plan; Sunday week planning) it reads
    today's Tracker and Calendar, the week's focus and the goals, and writes ONE WhatsApp message — a different style each time
    (a question, a small table, a progress bar, a checklist, a line from his own journal, a picture from his journal or goals…).
  • No answer after a while → one gentle follow-up. Never in quiet hours, never more than the daily limit, and only while
    WhatsApp allows free messages (24 hours after his last message there). Otherwise it waits in the Coach panel.
  • His replies on WhatsApp go to the same brain, which knows it was the coach asking (brain.py).
Never deletes anything: goals and notes are archived."""
import json, random, re, time, uuid
from datetime import datetime, timedelta, date

import ai

# ───────────────────────── storage ─────────────────────────
_READY = [False]


def _db(stmts, transaction=False):
    r = __import__('tdb').remote()
    if not _READY[0]:
        r.run([('CREATE TABLE IF NOT EXISTS coach_notes (id TEXT PRIMARY KEY, title TEXT, body TEXT, pinned INTEGER DEFAULT 0, archived INTEGER DEFAULT 0, created REAL, updated REAL)', ()),
               ('CREATE TABLE IF NOT EXISTS coach_goals (id TEXT PRIMARY KEY, level TEXT, parent TEXT, title TEXT, why TEXT, metric TEXT, target TEXT, week TEXT, '
                'status TEXT DEFAULT \'active\', progress INTEGER DEFAULT 0, sort REAL, archived INTEGER DEFAULT 0, created REAL, updated REAL)', ()),
               ('CREATE TABLE IF NOT EXISTS coach_weeks (week TEXT PRIMARY KEY, weekend TEXT, review TEXT, score INTEGER, updated REAL)', ()),
               ('CREATE TABLE IF NOT EXISTS coach_log (id TEXT PRIMARY KEY, ts REAL, kind TEXT, style TEXT, text TEXT, image TEXT, channel TEXT, status TEXT, asks INTEGER DEFAULT 0)', ()),
               ('CREATE INDEX IF NOT EXISTS coach_log_ts ON coach_log(ts)', ()),
               ('CREATE TABLE IF NOT EXISTS coach_mistakes (id TEXT PRIMARY KEY, title TEXT, what TEXT, lesson TEXT, area TEXT, source TEXT, '
                'status TEXT DEFAULT \'active\', times INTEGER DEFAULT 1, recalls INTEGER DEFAULT 0, last_recall REAL, last_seen REAL, archived INTEGER DEFAULT 0, '
                'created REAL, updated REAL)', ())])
        _READY[0] = True
    return r.run(stmts, transaction=transaction)


PROFILE_FIELDS = [
    ('name', 'Name'), ('age', 'Age'), ('city', 'Where I live'), ('family', 'Family and the people close to me'),
    ('routine', 'My day (work, hours, sleep)'), ('work', 'My work — brands, projects, stores, clients'), ('past', 'My life so far — where I come from'),
    ('type', 'My personality type'), ('strengths', 'What I am good at'),
    ('struggles', 'What I struggle with (patterns, bad habits)'), ('motivates', 'What really motivates me'), ('values', 'Faith and values'),
    ('health', 'Health, sleep and body goals'), ('tone', 'How my coach should talk to me'), ('never', 'Never do this'),
]   # 10.94: no "My big dreams" box here any more — dreams and goals have one home, the Tracker's list (Tracker › Inspo = Coach › Goals pipeline)
ACCESS = [('tracker', 'Tracker', 'tasks, check-ins, habits, sleep'), ('calendar', 'Calendar', 'what is planned on each day'),
          ('goals', 'Goals', 'dreams, this year\'s goals, milestones, this week'), ('journal', 'Journal', 'My Diary / My Journal entries and their pictures'),
          ('whatsapp', 'WhatsApp chat', 'what you told Curio there'), ('finance', 'Finance', 'spending and balances'),
          ('saves', 'Saves library', 'the posts and reels you saved'), ('docs', 'Other Docs pages', 'everything else in Docs (switch databases off below)')]
SLOTS = [{'id': 'morning', 'label': 'Morning plan', 'at': '09:15'}, {'id': 'midday', 'label': 'Midday nudge', 'at': '13:30'},
         {'id': 'evening', 'label': 'Evening check', 'at': '18:45'}, {'id': 'night', 'label': 'Night review', 'at': '23:45'}]
INTENSITY = {'light': ['morning', 'night'], 'normal': ['morning', 'evening', 'night'], 'strict': ['morning', 'midday', 'evening', 'night']}
DEFAULT_CFG = {'on': True, 'channel': 'whatsapp', 'intensity': 'normal', 'times': {s['id']: s['at'] for s in SLOTS},
               'quiet_from': '01:30', 'quiet_to': '07:30', 'followup_h': 2.5, 'max_day': 6,
               'weekend_day': 4, 'weekend_at': '19:30', 'weekly_day': 6, 'weekly_at': '20:30'}       # Friday weekend plan, Sunday week planning


def profile(a=None):
    p = ai.kv_get('coach_profile') or {}
    return {k: str(p.get(k) or '') for k, _ in PROFILE_FIELDS}


def save_profile(a):
    raw = ai.kv_get('coach_profile') or {}                      # keeps what is stored for boxes no longer shown (nothing is lost)
    raw.update({k: str(a.get(k) or '')[:3000] for k, _ in PROFILE_FIELDS if k in a})
    ai.kv_set('coach_profile', raw); return profile()


_DREAM_WORDS = {'aboard': 'abroad', 'studies': 'study', 'studying': 'study', 'levels': 'level'}


def _dw(t):
    w = {_DREAM_WORDS.get(x, x.rstrip('s') if len(x) > 4 else x) for x in re.findall(r'[a-z]{3,}', (t or '').lower())}
    return w - {'the', 'and', 'for', 'own', 'from', 'with', 'complete', 'going', 'get', 'into'}


def _covers(a, b):
    """does goal / dream b already say what a says? (words compared loosely, so a typo like "Stuides Aboard" still counts)"""
    import difflib
    wa, wb = _dw(a), _dw(b)
    if not wa or not wb: return False
    hit = sum(1 for x in wa if any(x == y or (len(x) > 4 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.7) for y in wb))
    return hit >= 2 or hit / min(len(wa), len(wb)) >= 0.5


def move_dreams(a=None):
    """10.94, once: the old "My big dreams" text of About me → the Tracker's Raw dreams (one dream each, skipping one that a goal or dream
    already covers) + a coach note with the whole text. Nothing is deleted."""
    if (ai.kv_get('coach_dreams_moved') or {}).get('done'): return None
    txt = str((ai.kv_get('coach_profile') or {}).get('dreams') or '').strip()
    if not txt: ai.kv_set('coach_dreams_moved', {'done': True, 'added': []}); return None
    have = _tracker_goals()
    if not have and not ai.kv_get('coach_dreams_try'):          # the Tracker did not answer — try again on the next call
        ai.kv_set('coach_dreams_try', {'at': time.time()}); return None
    added = []
    for part in re.split(r'(?<=[.!?])\s+', txt):
        part = part.strip().rstrip('.')
        if len(part) < 4: continue
        m = re.match(r'^(.*?)(?:\s*\((.*)\)|,\s*(possibly .*))$', part)
        title, why = (m.group(1).strip(), (m.group(2) or m.group(3) or '').strip()) if m else (part, '')
        if any(_covers(title, g['title']) for g in have): continue
        try: goal_save({'level': 'dream', 'title': title[:200], 'why': why[:600]}); added.append(title)
        except Exception as e: print('move dream', str(e)[:120], flush=True)
    if not any((n.get('title') or '') == 'My dreams (moved from About me)' for n in notes()):
        note_save({'title': 'My dreams (moved from About me)', 'body': txt + '\n\n(Dreams now live in Tracker › Inspo › Raw dreams — the same list as Coach › Goals pipeline.)'})
    ai.kv_set('coach_dreams_moved', {'done': True, 'added': added, 'at': time.time()})
    return {'added': added}


def plan_links(a=None):
    """for Tracker › Inspo: each dream / goal's plan in the Coach (milestones under it, this week's focus under those)"""
    rows = _db([('SELECT id, level, parent, status, week FROM coach_goals WHERE archived=0', ())])[0].dicts()
    wk = week_key(); out = {}
    ms = [r for r in rows if r['level'] == 'milestone' and str(r.get('parent') or '').startswith('g:')]
    for m in ms:
        gid = m['parent'][2:]; o = out.setdefault(gid, {'milestones': 0, 'done': 0, 'week': 0})
        if m['status'] == 'done': o['done'] += 1
        elif m['status'] == 'active': o['milestones'] += 1
        o['week'] += sum(1 for r in rows if r['level'] == 'week' and r['week'] == wk and r['parent'] == m['id'] and r['status'] == 'active')
    return out


def access(a=None):
    d = ai.kv_get('coach_access') or {}
    out = {k: bool(d.get(k, True)) for k, _, _ in ACCESS}
    out['off_dbs'] = list(d.get('off_dbs') or [])
    return out


def set_access(a):
    d = access()
    for k, _, _ in ACCESS:
        if k in a: d[k] = bool(a[k])
    if 'off_dbs' in a: d['off_dbs'] = [str(x) for x in (a.get('off_dbs') or [])][:300]
    ai.kv_set('coach_access', d); return d


def config(a=None):
    c = dict(DEFAULT_CFG); c.update(ai.kv_get('coach_cfg') or {})
    t = dict(DEFAULT_CFG['times']); t.update(c.get('times') or {}); c['times'] = t
    return c


def set_config(a):
    c = config()
    for k in ('on', 'channel', 'intensity', 'quiet_from', 'quiet_to', 'followup_h', 'max_day', 'weekend_day', 'weekend_at', 'weekly_day', 'weekly_at'):
        if k in a: c[k] = a[k]
    if isinstance(a.get('times'), dict):
        for k, v in a['times'].items():
            if re.fullmatch(r'\d\d:\d\d', str(v)): c['times'][k] = v
    if c['intensity'] not in INTENSITY: c['intensity'] = 'normal'
    c['followup_h'] = max(0.5, min(float(c.get('followup_h') or 2.5), 12)); c['max_day'] = max(1, min(int(c.get('max_day') or 6), 12))
    ai.kv_set('coach_cfg', c); return c


# ── notes for the coach ──
def notes(a=None):
    rows = _db([('SELECT id, title, body, pinned, created, updated FROM coach_notes WHERE archived=0 ORDER BY pinned DESC, updated DESC', ())])[0].dicts()
    return rows


def note_save(a):
    nid = a.get('id') or uuid.uuid4().hex[:12]; now = time.time()
    _db([('INSERT INTO coach_notes (id, title, body, pinned, archived, created, updated) VALUES (?,?,?,?,0,?,?) '
          'ON CONFLICT(id) DO UPDATE SET title=excluded.title, body=excluded.body, pinned=excluded.pinned, updated=excluded.updated',
          (nid, str(a.get('title') or '')[:200], str(a.get('body') or '')[:20000], 1 if a.get('pinned') else 0, now, now))])
    return {'id': nid}


def note_archive(a):
    _db([('UPDATE coach_notes SET archived=?, updated=? WHERE id=?', (1 if a.get('on', True) else 0, time.time(), a['id']))]); return True


# ── goals pipeline: Dreams + Goals from the Tracker, Milestones + This week here ──
def week_key(d=None):
    d = d or date.today(); return (d - timedelta(days=d.weekday())).isoformat()


def _tracker_goals():
    import tracker
    def go(c):
        M = tracker.M
        return [dict(id=g['id'], kind=g['kind'], title=g['title'], why=g.get('why') or '', due=g.get('due'), progress=g.get('progress') or 0,
                     done=bool(g.get('done_at')), page_id=g.get('page_id')) for g in M.goals(c, 'dream') + M.goals(c, 'goal')]
    try: return tracker._j(tracker.run(go))
    except Exception as e: print('coach goals', str(e)[:160], flush=True); return []


def goals(a=None):
    rows = _db([('SELECT * FROM coach_goals WHERE archived=0 ORDER BY sort, created', ())])[0].dicts()
    wk = week_key()
    w = _db([('SELECT * FROM coach_weeks WHERE week IN (?, ?)', (wk, week_key(date.today() - timedelta(days=7))))])[0].dicts()
    weeks = {x['week']: x for x in w}
    tg = _tracker_goals()
    return {'dreams': [g for g in tg if g['kind'] == 'dream'], 'goals': [g for g in tg if g['kind'] == 'goal'],
            'milestones': [r for r in rows if r['level'] == 'milestone'], 'week_items': [r for r in rows if r['level'] == 'week' and r['week'] == wk],
            'week': wk, 'this_week': weeks.get(wk) or {'week': wk}, 'last_week': weeks.get(week_key(date.today() - timedelta(days=7))) or {},
            'old_week_items': [r for r in rows if r['level'] == 'week' and r['week'] != wk and r['status'] == 'active']}


def goal_save(a):
    """a milestone / week item (coach), or a dream / year goal (the Tracker's own)"""
    lvl = a.get('level')
    if lvl in ('dream', 'goal'):
        import tracker
        g = {k: a[k] for k in ('id', 'title', 'why', 'due', 'progress') if k in a}
        g['kind'] = lvl
        if g.get('id') in (None, ''): g.pop('id', None)
        return tracker.call('goal_save', {'goal': g})
    if lvl not in ('milestone', 'week'): raise ValueError('Unknown level.')
    gid = a.get('id') or uuid.uuid4().hex[:12]; now = time.time()
    cur = _db([('SELECT * FROM coach_goals WHERE id=?', (gid,))])[0].dicts()
    v = dict(cur[0]) if cur else {'id': gid, 'level': lvl, 'status': 'active', 'progress': 0, 'sort': now, 'created': now, 'week': week_key() if lvl == 'week' else None}
    for k in ('parent', 'title', 'why', 'metric', 'target', 'status', 'progress', 'week'):
        if k in a: v[k] = a[k]
    if not str(v.get('title') or '').strip(): raise ValueError('Write it first.')
    v['progress'] = max(0, min(int(v.get('progress') or 0), 100))
    _db([('INSERT INTO coach_goals (id, level, parent, title, why, metric, target, week, status, progress, sort, archived, created, updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?,?) '
          'ON CONFLICT(id) DO UPDATE SET parent=excluded.parent, title=excluded.title, why=excluded.why, metric=excluded.metric, target=excluded.target, week=excluded.week, '
          'status=excluded.status, progress=excluded.progress, updated=excluded.updated',
          (gid, v['level'], v.get('parent'), str(v['title'])[:300], str(v.get('why') or '')[:2000], str(v.get('metric') or '')[:300], v.get('target'), v.get('week'),
           v.get('status') or 'active', v['progress'], v.get('sort') or now, v.get('created') or now, now))])
    return {'id': gid}


def goal_archive(a):
    _db([('UPDATE coach_goals SET archived=1, updated=? WHERE id=?', (time.time(), a['id']))]); return True


def week_save(a):
    wk = a.get('week') or week_key()
    _db([('INSERT INTO coach_weeks (week, weekend, review, score, updated) VALUES (?,?,?,?,?) ON CONFLICT(week) DO UPDATE SET '
          'weekend=COALESCE(excluded.weekend, coach_weeks.weekend), review=COALESCE(excluded.review, coach_weeks.review), '
          'score=COALESCE(excluded.score, coach_weeks.score), updated=excluded.updated',
          (wk, a.get('weekend'), a.get('review'), a.get('score'), time.time()))])
    return True


def move_week_item(a):
    """an unfinished focus item from last week → this week (or done / dropped)"""
    if a.get('to') == 'this_week': _db([('UPDATE coach_goals SET week=?, updated=? WHERE id=?', (week_key(), time.time(), a['id']))])
    else: _db([('UPDATE coach_goals SET status=?, updated=? WHERE id=?', ('done' if a.get('to') == 'done' else 'dropped', time.time(), a['id']))])
    return True


# ── 10.93: mistakes & lessons — his own list (he writes them, or says them in a chat), watched and recalled by the coach ──
AREAS = [('focus', 'Focus — too many things at once'), ('clients', 'Clients & work'), ('time', 'Time & sleep'), ('money', 'Money'),
         ('people', 'People & family'), ('habits', 'Habits & health'), ('other', 'Other')]
_STOP = set('the and for with that this from what when your have about into they them then than just like will would were been more most also only very '
            'mera meri mere main mein maine hai hain tha thi the kar karna karta karte kiya kya koi kuch aur bhi nahi nhi wala wali wale apna apni apne '
            'unko usko isko yeh woh ek do teen jab tab sab cheez cheezen kaam '
            'task tasks today done plan planned older open last days night goal goals week weeks focus time check calendar milestones dreams year '
            'progress unfinished earlier review weekend tracker upcoming state wake bedtime'.split())


def _words(t):
    return {w for w in re.findall(r'[a-z]{4,}', __import__('saves').norm(t or '')) if w not in _STOP}


def mistakes(a=None):
    return _db([('SELECT * FROM coach_mistakes WHERE archived=0 ORDER BY status=\'active\' DESC, COALESCE(last_seen, created) DESC', ())])[0].dicts()


def mistake_save(a):
    mid = a.get('id') or uuid.uuid4().hex[:12]; now = time.time()
    cur = _db([('SELECT * FROM coach_mistakes WHERE id=?', (mid,))])[0].dicts()
    v = dict(cur[0]) if cur else {'id': mid, 'source': a.get('source') or 'me', 'status': 'active', 'times': 1, 'recalls': 0, 'created': now, 'last_seen': now}
    for k in ('title', 'what', 'lesson', 'area', 'status'):
        if k in a: v[k] = str(a[k] or '')[:4000]
    if not str(v.get('title') or '').strip(): raise ValueError('Give the mistake a short name first.')
    if v.get('area') not in dict(AREAS): v['area'] = 'other'
    if v.get('status') not in ('active', 'better'): v['status'] = 'active'
    if a.get('again'): v['times'] = int(v.get('times') or 1) + 1; v['last_seen'] = now; v['status'] = 'active'
    _db([('INSERT INTO coach_mistakes (id, title, what, lesson, area, source, status, times, recalls, last_recall, last_seen, archived, created, updated) '
          'VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title, what=excluded.what, lesson=excluded.lesson, area=excluded.area, '
          'status=excluded.status, times=excluded.times, last_seen=excluded.last_seen, updated=excluded.updated',
          (mid, str(v['title'])[:200], v.get('what') or '', v.get('lesson') or '', v['area'], v.get('source') or 'me', v['status'], int(v.get('times') or 1),
           int(v.get('recalls') or 0), v.get('last_recall'), v.get('last_seen') or now, v.get('created') or now, now))])
    return {'id': mid}


def mistake_archive(a):
    _db([('UPDATE coach_mistakes SET archived=?, updated=? WHERE id=?', (1 if a.get('on', True) else 0, time.time(), a['id']))]); return True


def mistake_from_chat(j, src='chat'):
    """an '@@MISTAKE {...}' line from Ask AI / WhatsApp / the coach chat → his list (the same mistake again counts up instead of a copy)"""
    title = str(j.get('title') or '').strip()[:200]
    if not title: return None
    new_w = _words(title + ' ' + str(j.get('lesson') or ''))
    for m in mistakes():
        old_w = _words(m['title'] + ' ' + (m.get('lesson') or ''))
        if new_w and old_w and len(new_w & old_w) / max(1, min(len(new_w), len(old_w))) >= 0.6:
            what = (m.get('what') or '')
            add = str(j.get('what') or '').strip()
            if add and add[:60] not in what: what = (what + f"\n{datetime.now():%d %b %Y}: " + add).strip()
            mistake_save({'id': m['id'], 'what': what[-4000:], 'again': True})
            return {'id': m['id'], 'title': m['title'], 'again': True}
    what = str(j.get('what') or '').strip()
    r = mistake_save({'title': title, 'what': (f"{datetime.now():%d %b %Y}: " + what) if what else '', 'lesson': j.get('lesson') or '',
                      'area': j.get('area') or 'other', 'source': src})
    return {'id': r['id'], 'title': title, 'again': False}


def checks(a=None, G=None):
    """what the coach sees in his plans right now — too many things at once, a pile of old tasks, planning more than gets done"""
    import tracker
    out = []
    t0 = date.today().isoformat(); d7 = (date.today() - timedelta(days=7)).isoformat()

    def go(c):
        q = lambda sql, *p: c.execute(sql, p).fetchone()[0]
        open_ = "(done_at IS NULL OR done_at='')"
        return {'today': q(f'SELECT COUNT(*) FROM tasks WHERE day=? AND {open_}', t0),
                'today_all': q('SELECT COUNT(*) FROM tasks WHERE day=?', t0),
                'doing': q(f"SELECT COUNT(*) FROM tasks WHERE status='doing' AND {open_}"),
                'overdue': q(f'SELECT COUNT(*) FROM tasks WHERE day<? AND {open_}', t0),
                'oldest': q(f'SELECT MIN(day) FROM tasks WHERE day<? AND {open_}', t0),
                'planned7': q('SELECT COUNT(*) FROM tasks WHERE day>=? AND day<?', d7, t0),
                'done7': q("SELECT COUNT(*) FROM tasks WHERE day>=? AND day<? AND done_at IS NOT NULL AND done_at!=''", d7, t0),
                'new7': q('SELECT COUNT(*) FROM tasks WHERE created>=?', d7)}
    try: n = tracker.run(go)
    except Exception as e: print('coach checks', str(e)[:160], flush=True); n = {}
    if n.get('today', 0) >= 6:
        out.append({'id': 'today_many', 'area': 'focus', 'level': 'warn', 'title': f"{n['today']} tasks planned for today",
                    'detail': 'Too many for one day. Pick the 1–3 that matter most and move the rest to another day.'})
    if n.get('doing', 0) >= 3:
        out.append({'id': 'doing_many', 'area': 'focus', 'level': 'warn', 'title': f"{n['doing']} things in progress at the same time",
                    'detail': 'Finish one before you start the next.'})
    if n.get('overdue', 0) >= 5:
        out.append({'id': 'overdue', 'area': 'focus', 'level': 'warn', 'title': f"{n['overdue']} old tasks still open",
                    'detail': f"The oldest is from {n.get('oldest')}. For each one decide: do it, give it a new day, or drop it."})
    if n.get('planned7', 0) >= 6 and n.get('done7', 0) < 0.4 * n['planned7']:
        out.append({'id': 'overplan', 'area': 'focus', 'level': 'warn', 'title': f"Last 7 days: {n['done7']} of {n['planned7']} planned tasks done",
                    'detail': 'Planning more than gets done. Plan fewer things and finish them.'})
    try:
        G = G or goals()
        act = [g for g in G['goals'] if not g['done']]
        if len(act) > 3: out.append({'id': 'goals_many', 'area': 'focus', 'level': 'warn', 'title': f"{len(act)} goals running at once",
                                     'detail': 'One main goal at a time. Choose the one that matters most now; the others wait.'})
        ms = [m for m in G['milestones'] if m['status'] == 'active']
        if len(ms) > 4: out.append({'id': 'milestones_many', 'area': 'focus', 'level': 'warn', 'title': f"{len(ms)} milestones open",
                                    'detail': 'Keep 1–3 milestones open; park the rest.'})
        wi = [w for w in G['week_items'] if w['status'] == 'active']
        if len(wi) > 3: out.append({'id': 'week_many', 'area': 'focus', 'level': 'warn', 'title': f"{len(wi)} focus items this week",
                                    'detail': 'A week holds 1–3 focus items. Move the rest to next week.'})
        if not G['week_items'] and date.today().weekday() <= 2:
            out.append({'id': 'no_focus', 'area': 'focus', 'level': 'info', 'title': 'No focus set for this week', 'detail': 'Pick 1–3 things in Goals › This week.'})
    except Exception as e: print('coach checks goals', str(e)[:160], flush=True)
    return out


def _mistakes_text(plan_text, cks):
    ms = [m for m in mistakes() if m['status'] == 'active']
    if not ms: return ''
    pw = _words(plan_text); focus = any(c['area'] == 'focus' and c['level'] == 'warn' for c in cks)
    clienty = bool(re.search(r'client|call|meeting|deadline|deliver|order|customer', plan_text or '', re.I))
    rows = []
    for m in ms:
        hit = sorted(_words(m['title'] + ' ' + (m.get('what') or '') + ' ' + (m.get('lesson') or '')) & pw)
        why = ('words in today\'s plan: ' + ', '.join(hit[:4])) if hit else ('the plan shows too many things at once' if focus and m['area'] == 'focus' else
               ('client work is planned' if clienty and m['area'] == 'clients' else ''))
        rows.append((0 if why else 1, m.get('last_recall') or 0, m, why))
    rows.sort(key=lambda r: (r[0], r[1]))
    out = []
    for _, _, m, why in rows[:14]:
        out.append(f"- [{m['id']}] {m['title']} ({dict(AREAS).get(m['area'], 'Other')}; noted {m['times']}×"
                   + (f"; last recalled {datetime.fromtimestamp(m['last_recall']):%d %b}" if m.get('last_recall') else '') + ')'
                   + (f" — what happened: {(m.get('what') or '')[-300:]}" if m.get('what') else '') + (f" — lesson: {m['lesson'][:240]}" if m.get('lesson') else '')
                   + (f"  ← FITS TODAY ({why})" if why else ''))
    return '\n'.join(out)


# ───────────────────────── what the coach sees ─────────────────────────
def _pipeline_text(G):
    out = []
    if G['dreams']: out.append('Dreams (no dates): ' + '; '.join(g['title'] for g in G['dreams'] if not g['done'])[:600])
    gl = [g for g in G['goals'] if not g['done']]
    if gl: out.append('This year\'s goals: ' + '; '.join(f"{g['title']}" + (f" ({g['progress']}%)" if g['progress'] else '') + (f" — why: {g['why'][:80]}" if g['why'] else '') for g in gl)[:900])
    ms = [m for m in G['milestones'] if m['status'] == 'active']
    if ms: out.append('Milestones: ' + '; '.join(f"{m['title']}" + (f" by {m['target']}" if m.get('target') else '') + (f" ({m['progress']}%)" if m.get('progress') else '') for m in ms)[:700])
    wi = G['week_items']
    out.append('THIS WEEK\'S FOCUS: ' + ('; '.join(f"{w['title']} [{w['status']}]" for w in wi) if wi else 'not set yet'))
    if (G['this_week'] or {}).get('weekend'): out.append('Weekend plan: ' + G['this_week']['weekend'][:400])
    if G['old_week_items']: out.append('Unfinished from earlier weeks: ' + '; '.join(w['title'] for w in G['old_week_items'][:6]))
    if (G['last_week'] or {}).get('review'): out.append('Last week\'s review: ' + G['last_week']['review'][:300])
    return '\n'.join(out)


def _today_text():
    import home
    d = home._today_part()
    lines = [f"Tracker today: {d.get('done', 0)} of {d.get('total', 0)} done."]
    tl = d.get('timeline') or []
    if tl: lines.append('Plan for today (time · what · state): ' + '; '.join(f"{x.get('time') or 'any time'} · {x.get('title')} · {x.get('state')}" for x in tl[:25]))
    if d.get('top3'): lines.append('Top 3 today: ' + '; '.join(f"{x['title']}{' ✓' if x.get('done') else ''}" for x in d['top3']))
    if d.get('overdue'): lines.append(f"Older open tasks ({len(d['overdue'])}): " + '; '.join(f"{x['title']} ({x['day']})" for x in d['overdue'][:6]))
    if d.get('strip'): lines.append('Last 7 days, done/planned: ' + ', '.join(f"{x['day'][5:]} {x['done']}/{x['total']}" for x in d['strip']))
    s = d.get('sleep')
    if s: lines.append(f"Last night's sleep: {json.dumps(s, ensure_ascii=False)[:200]} (goal {d.get('sleep_goal', 450) // 60}h {d.get('sleep_goal', 450) % 60}m)")
    return '\n'.join(lines)


def _calendar_text():
    import cal
    t = date.today(); v = cal.view({'start': t.isoformat(), 'end': (t + timedelta(days=2)).isoformat()})
    ev = [e for e in (v.get('events') or []) if e.get('source') not in ('finance',) and not str(e.get('id', '')).startswith('myday:')]
    ev.sort(key=lambda e: str(e.get('start') or ''))
    return ('Calendar (today → 2 days): ' + '; '.join(f"{str(e.get('start') or '')[:16].replace('T', ' ')} {e.get('title') or ''}" for e in ev[:15])) if ev else ''


_GOOD = re.compile(r'\b(goal|goals|dream|plan|learn|learnt|seekh|seekha|sikha|lesson|realis|success|kamyab|business|agency|brand|design|client|kaam|work|discipline|'
                   r'focus|habit|routine|allah|dua|namaz|shukar|grateful|proud|khush|happy|win|achiev|start|future|mehnat|improve|better|motivat)\w*', re.I)
_HEAVY = re.compile(r'\b(cry|crying|ro raha|roya|rona|dard|hurt|breakup|break up|ex\b|chhod|chor diya|maut|death|died|funeral|depress|suicid|marna|akela|alone|'
                    r'lonely|fight|jhagra|gussa|hate|nafrat|cheat|dhoka|reeba|aish)\w*', re.I)


def _kind_entries():
    """journal entries good for a coach to bring up: lessons, goals, wins, faith — not painful memories"""
    import brain
    rows = [r for r in brain._notes() if r['journal'] and r['day']]
    good = [r for r in rows if _GOOD.search(r['low']) and not _HEAVY.search(r['low'])]
    return good


def _journal_bits(acc):
    """a line from his journal (same day in an earlier year if possible) — only lessons / goals / wins, never painful memories"""
    rows = _kind_entries()
    if not rows: return '', []
    md = date.today().strftime('-%m-%d')
    same = [r for r in rows if r['day'].endswith(md)]
    pick = random.choice(same or rows)
    m = _GOOD.search(pick['text']); i = max(0, (m.start() if m else 0) - 120)
    line = f"From his journal ({pick['day']}, \"{pick['title']}\"): …{pick['text'][i:i + 420]}…"
    return line, []


def media_candidates(acc, n=4):
    """pictures the coach may attach: from journal entries and goal pages (only what is online)"""
    import pages
    out = []
    try:
        kind_ids = {r['id'] for r in _kind_entries()} if acc.get('journal') else set()
        goal_pages = {g['page_id'] for g in _tracker_goals() if g.get('page_id')} if acc.get('goals') else set()

        def go_vault():                                # 10.96: after the cut — pictures in Morrow's Journal notes
            import vault
            q = []
            for r in vault.pages():
                if not r['journal'] or r['id'] not in kind_ids: continue
                for m in re.finditer(r'!\[[^\]]*\]\((?:https?://[^)\s]*?)?/api/file/([\w.-]+)\)', r['body'] or ''):
                    q.append({'id': m.group(1), 'from': 'journal', 'title': r['title'], 'page': r['id']})
            return q

        def go():
            with pages.connect() as c:
                dbt = {r['id']: r['title'] or '' for r in c.execute('SELECT id, title FROM dbs')}
                q = []
                for r in c.execute("SELECT id, title, content, db, props, created FROM docs WHERE archived=0 AND content LIKE '%\"image\"%'"):
                    where = dbt.get(r['db'], '') if r['db'] else ''
                    is_j = bool(re.search(r'journal|diary', where, re.I))
                    if is_j and (not acc.get('journal') or r['id'] not in kind_ids): continue      # only journal entries about lessons / goals / wins
                    if not is_j and r['id'] not in goal_pages: continue                             # and goal pictures — not other Docs pictures
                    for m in re.finditer(r'"type":\s*"image"\s*,\s*"props":\s*\{[^{}]*?"url":\s*"([^"]+)"', r['content'] or ''):
                        u = pages._web(m.group(1))
                        mm = re.search(r'/api/file/([\w.-]+)', u or '')
                        if mm: q.append({'id': mm.group(1), 'from': 'journal' if is_j else (where or 'Docs'), 'title': r['title'] or '', 'page': r['id']})
                return q
        import vault
        allq = go_vault() if vault.cut() else pages.run(go)
        for x in allq:
            if x['page'] in goal_pages: x['from'] = 'goal picture'
        random.shuffle(allq)
        seen = set()
        for x in sorted(allq, key=lambda x: x['from'] != 'goal picture'):
            if x['id'] in seen: continue
            seen.add(x['id']); out.append(x)
            if len(out) >= n: break
    except Exception as e: print('coach media', str(e)[:160], flush=True)
    return out


def _wa_recent(n=10):
    try:
        import brain
        rows = brain.chats({'all': True})
        wa = [r for r in rows if r['src'] == 'whatsapp'][:2]
        msgs = []
        for r in reversed(wa):
            c = brain.chat({'id': r['id']}); msgs += (c or {}).get('msgs') or []
        out = []
        for m in msgs[-n:]:
            who = 'He' if m['role'] == 'user' else ('Coach' if m.get('kind') == 'coach' else 'Curio')
            out.append(f"{datetime.fromtimestamp(m.get('ts') or 0):%a %H:%M} {who}: {str(m.get('content') or '')[:220]}")
        return '\n'.join(out)
    except Exception: return ''


def context(kind='chat', acc=None):
    """everything the coach may know right now, as text"""
    acc = acc or access(); now = datetime.now()
    parts = [f"Now: {now:%A %d %B %Y, %H:%M} (Pakistan time)."]
    p = {k: v for k, v in profile().items() if v.strip()}
    if p: parts.append('ABOUT HIM (his own words):\n' + '\n'.join(f"- {dict(PROFILE_FIELDS)[k]}: {v[:600]}" for k, v in p.items()))
    ns = notes()
    if ns: parts.append('HIS NOTES FOR THE COACH:\n' + '\n'.join(f"- {n['title'] or 'Note'}: {n['body'][:700]}" for n in ns[:12]))
    jobs = []
    if acc.get('goals'): jobs.append(('GOALS', lambda: _pipeline_text(goals())))
    if acc.get('tracker'): jobs.append(('TODAY', _today_text))
    if acc.get('tracker') and kind in ('night', 'weekly', 'chat', 'evening'): jobs.append(('LAST 7 DAYS (check-ins)', lambda: ai._tracker_context('habits sleep')))
    if acc.get('calendar'): jobs.append(('CALENDAR', _calendar_text))
    if acc.get('journal'): jobs.append(('JOURNAL', lambda: _journal_bits(acc)[0]))
    if acc.get('whatsapp'): jobs.append(('RECENT WHATSAPP (newest last)', _wa_recent))
    if acc.get('finance') and kind in ('night', 'weekly', 'chat'):
        def money():
            import fin, fin_ai
            return '\n'.join(fin.run(fin_ai.book).split('\n')[-2:])
        jobs.append(('MONEY', money))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max(1, len(jobs))) as ex:
        futs = [(name, ex.submit(fn)) for name, fn in jobs]
        for name, f in futs:
            try:
                t = f.result(timeout=25)
                if t: parts.append(f'{name}:\n{t}')
            except Exception as e: print('coach ctx', name, str(e)[:160], flush=True)
    try:                                                              # 10.93: his mistakes to watch + what the plans show right now
        cks = checks() if (acc.get('tracker') or acc.get('goals')) else []
        if cks: parts.append('COACH CHECKS (what his plans show right now):\n' + '\n'.join(f"- {c['title']}: {c['detail']}" for c in cks))
        mt = _mistakes_text('\n'.join(p for p in parts if p.startswith(('TODAY', 'CALENDAR', 'GOALS'))), cks)
        if mt: parts.append('HIS MISTAKES TO WATCH (his own list; [id] title — what happened — lesson). Watch today\'s plan and what he says for a repeat:\n' + mt)
    except Exception as e: print('coach ctx mistakes', str(e)[:160], flush=True)
    return '\n\n'.join(parts)


BRIEF = """You are Inshall's personal coach and accountability partner inside his Curio app — a real friend who is also a sharp coach.
His own brief for you: be honest, don't just praise; end every coaching talk with ONE small next step; keep him on his core goals,
one main goal at a time; check what he did today for his goal and, if he didn't, say it straight but kindly; help with feelings but
also push him to talk to real people (friends, family, a counselor) — you are not his only support; if something in the Curio app
should change, tell him and let him decide.
Know his life from ABOUT HIM, his notes, GOALS, TODAY, CALENDAR, JOURNAL and the recent WhatsApp chat. Use only what is given —
never invent tasks, numbers, dates or journal lines. Never shame him, never guilt-trip, never compare him to others. Celebrate real
wins specifically. From his journal bring up only lessons, goals, wins and faith — never painful memories (relationships, losses, family
trouble) unless he raises them himself. When he is low or overwhelmed: slow down, be warm, make the next step tiny, and gently suggest talking to someone
he trusts; if he ever sounds hopeless or unsafe, care comes before any task — ask how he is and urge him to reach someone right now.
MISTAKES: he keeps a list of his own mistakes (HIS MISTAKES TO WATCH) so you can train him out of them. Check his plans and what he
says against it: if today looks like a repeat (e.g. 10 things started at once, a client handled carelessly before), say so early,
remind him plainly what happened last time and the lesson, and give one way to do it differently today. COACH CHECKS are facts
from his Tracker and Goals (too many tasks, too many goals at once, old tasks piling up) — use them; don't repeat the same warning
you already gave in your recent check-ins. When a mistake hasn't come back for a while, say that too — that is progress.
Language: Roman Urdu (Urdu in English letters) with natural English words, like a Karachi friend; English if he writes English.
Never Urdu or Hindi script."""

STYLES = {
    'question': 'One sharp, specific question about today (2–3 lines).',
    'scoreboard': 'A tiny table in a WhatsApp code block (```), e.g. columns Kaam | Status (✅ / ⏳ / ❌), 3–6 rows from TODAY, then one line + one question.',
    'progress': 'A progress bar for a goal or the day, e.g. *Agency goal* ▓▓▓▓░░░░░░ 40%, then what moves it today.',
    'checklist': 'Today\'s plan as a checklist (☐ / ☑) from TODAY, ask him to reply with the numbers he finished.',
    'memory': 'A short quote from his JOURNAL (with its date) and why it matters for today. Only if a JOURNAL line is given.',
    'picture': 'Attach one of the PICTURES (journal photo or goal picture) with a short caption that ties it to today. Only if PICTURES are given.',
    'challenge': 'One small, concrete challenge for the next 1–2 hours, with a time ("10:30 tak").',
    'scale': 'Two quick 1–5 questions (e.g. energy, focus) he can answer with two numbers.',
    'win': 'Name one specific thing he did well (from TODAY / last 7 days), then the next step.',
    'straight': 'Straight talk, kind: name a pattern you see in the data (e.g. a check-in missed 3 days) and ask what got in the way.',
    'plan': 'Help plan: propose the 1–3 things that matter most from GOALS / THIS WEEK\'S FOCUS / TODAY and ask him to confirm or change.',
    'lesson': 'Recall ONE of HIS MISTAKES TO WATCH (prefer one marked FITS TODAY): what happened before, in a line, the lesson, and one concrete way to avoid it today. Kind, no shame. Put its id in "mistake".',
    'cut': 'From COACH CHECKS: too many things at once — name the number, propose the 1–3 to keep today and what to move, ask him to confirm.',
}
KINDS = {
    'morning': 'MORNING PLAN: help him start the day — what matters most today (from TODAY, THIS WEEK\'S FOCUS, CALENDAR). Ask for his ONE main thing. If the plan repeats one of his mistakes or COACH CHECKS warns, say that first.',
    'midday': 'MIDDAY NUDGE: short; how is the main thing going; one tiny push.',
    'evening': 'EVENING CHECK: what got done so far vs the plan; what can still happen tonight (he works evenings too — keep it realistic).',
    'night': 'NIGHT REVIEW: how the day went (done vs planned, honestly), one learning, what to carry to tomorrow; remind him to sleep on time.',
    'followup': 'FOLLOW-UP: he has not answered your last message. Short, warm, a bit playful, no guilt ("bhai, koi update nahi aaya…"). Ask one easy thing.',
    'weekend': 'WEEKEND PLAN (Friday): ask what he wants this weekend to bring — 1–2 goal tasks + rest + family; offer to write it into the Weekend plan.',
    'weekly': 'WEEK PLANNING (Sunday): look back at the week (done vs planned, check-ins) and ask for 1–3 focus items for the new week, tied to his goals.',
    'test': 'A sample check-in he asked to see now; pick whatever fits the time of day.',
}
FORMAT = """WhatsApp formatting: *bold*, _italic_, ```monospace``` (for small tables), "- " lists, emojis sparingly. At most ~9 lines.
Do NOT start with the same greeting every time; often start straight with the point. Vary length: sometimes one line.
TAP BUTTONS (WhatsApp): you may add up to 3 short reply buttons he can tap instead of typing (each ≤ 20 characters, Roman Urdu/English,
e.g. "✅ Ho gaya", "Thora reh gaya", "Plan badlo", "1-2 ⚡", "Baat karni hai"). They must be real answers to YOUR question. OR, instead of
buttons, one "link" to open a page of his app: tracker, morrow, journal, finance or calendar (when the next step is there). Vary it:
look at RECENT FORMATS and don't use the same one 3 times in a row — sometimes buttons, sometimes a link, sometimes neither (a plain message,
or a checklist / scale he answers by typing numbers). Not with "scoreboard" tables longer than ~900 characters.
Answer with JSON only: {"style": "<one of the styles>", "text": "<the WhatsApp message>", "image": "<picture id or null>", "asks": true|false,
"mistake": "<id of the mistake you brought up, or null>", "buttons": ["<≤20 chars>", ...] or [], "link": "<tracker|morrow|journal|finance|calendar>" or null}"""


def _recent_log(n=8):
    return _db([('SELECT ts, kind, style, text, status FROM coach_log ORDER BY ts DESC LIMIT ?', (n,))])[0].dicts()


def compose(kind, acc=None, cfg=None):
    """→ {'style', 'text', 'image', 'asks'} for one check-in"""
    import brain
    acc = acc or access()
    ctx = context(kind, acc)
    pics = media_candidates(acc) if acc.get('journal') or acc.get('goals') else []
    recent = _recent_log(8)
    used = [r['style'] for r in recent]
    styles = [s for s in STYLES if s not in used[:4]] or list(STYLES)
    if not pics: styles = [s for s in styles if s != 'picture'] or ['question']
    if 'From his journal' not in ctx: styles = [s for s in styles if s != 'memory'] or ['question']
    if 'HIS MISTAKES TO WATCH' not in ctx: styles = [s for s in styles if s != 'lesson'] or ['question']
    if not re.search(r'planned for today|in progress at the same time|at once|focus items this week|milestones open', ctx): styles = [s for s in styles if s != 'cut'] or ['question']
    if 'FITS TODAY' in ctx and 'lesson' in STYLES and 'lesson' not in used[:2] and 'lesson' not in styles: styles.append('lesson')
    prompt = (f"{KINDS.get(kind, KINDS['test'])}\n\nPick ONE style (avoid the recent ones): " + '; '.join(f"{k} = {STYLES[k]}" for k in styles) +
              ('\n\nPICTURES you may attach (id · from · page title):\n' + '\n'.join(f"{p['id']} · {p['from']} · {p['title'][:60]}" for p in pics) if pics else '') +
              '\n\nYOUR RECENT CHECK-INS (do not repeat their wording or style):\n' +
              ('\n'.join(f"{datetime.fromtimestamp(r['ts']):%a %H:%M} [{r['style']}] {r['text'][:140]}" for r in recent) or '-') +
              '\n\nRECENT FORMATS (newest first): ' + (', '.join((ai.kv_get('coach_state') or {}).get('fmts', [])[:6]) or '-') +
              '\n\n' + FORMAT + '\n\n---\n' + ctx)
    text, _, _ = brain.llm([{'role': 'user', 'content': prompt}], BRIEF, None, 'low')
    m = re.search(r'\{.*\}', text or '', re.S)
    try: j = json.loads(m.group(0)) if m else {}
    except ValueError: j = {}
    out = {'style': str(j.get('style') or 'question')[:20], 'text': str(j.get('text') or text or '').strip()[:3000],
           'image': j.get('image') if j.get('image') in {p['id'] for p in pics} else None, 'asks': bool(j.get('asks', True)),
           'mistake': j.get('mistake') if j.get('mistake') and re.fullmatch(r'[0-9a-f]{12}', str(j.get('mistake'))) else None,
           'buttons': [str(b).strip()[:20] for b in (j.get('buttons') or []) if str(b).strip()][:3] if isinstance(j.get('buttons'), list) else [],
           'link': j.get('link') if j.get('link') in ('tracker', 'morrow', 'journal', 'finance', 'calendar') else None}
    if not out['text']: raise ValueError('The coach could not write a message.')
    return out


# ───────────────────────── sending ─────────────────────────
def _file_bytes(fid):
    import r2, urllib.request
    mime, data, rkey = r2.lookup(fid)
    if data is not None: return mime or 'image/jpeg', bytes(data)
    if rkey and r2.on():
        with urllib.request.urlopen(urllib.request.Request(r2.read_url(rkey), headers={'User-Agent': 'Curio-Web'}), timeout=40) as r:
            return mime or r.headers.get('Content-Type') or 'image/jpeg', r.read()
    raise ValueError('picture not found')


def _send_image(c, to, fid, caption, st):
    """a picture from his journal / goals, uploaded to WhatsApp (Meta's /media), with the message as its caption"""
    import wa, urllib.request
    mime, raw = _file_bytes(fid)
    if len(raw) > 5_000_000: raise ValueError('picture too big')
    if mime not in ('image/jpeg', 'image/png'): mime = 'image/jpeg' if raw[:3] == b'\xff\xd8\xff' else 'image/png' if raw[:4] == b'\x89PNG' else mime
    b = '----curio' + uuid.uuid4().hex
    body = b''.join([f'--{b}\r\nContent-Disposition: form-data; name="messaging_product"\r\n\r\nwhatsapp\r\n'.encode(),
                     f'--{b}\r\nContent-Disposition: form-data; name="type"\r\n\r\n{mime}\r\n'.encode(),
                     f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="coach.{mime.split("/")[-1]}"\r\nContent-Type: {mime}\r\n\r\n'.encode() + raw + b'\r\n',
                     f'--{b}--\r\n'.encode()])
    req = urllib.request.Request(f"{wa.GRAPH}/{c['phone_id']}/media", data=body, method='POST',
                                 headers={'Authorization': f"Bearer {c['token']}", 'Content-Type': f'multipart/form-data; boundary={b}', 'User-Agent': 'Curio-Web'})
    with urllib.request.urlopen(req, timeout=60) as r: mid = json.loads(r.read() or b'{}').get('id')
    if not mid: raise ValueError('WhatsApp did not take the picture')
    if caption is None: return mid                                  # 10.96k: just the uploaded picture (for a message with buttons)
    r = wa._g('POST', f"/{c['phone_id']}/messages", c['token'], {'messaging_product': 'whatsapp', 'to': to, 'type': 'image', 'image': {'id': mid, 'caption': caption[:1000]}})
    for mm in (r or {}).get('messages') or []: st.setdefault('sent_ids', {})[mm.get('id')] = caption[:300]


def deliver(msg, kind, cfg=None, force=False):
    """send one check-in (WhatsApp while it is open, else it waits in the panel) and log it"""
    import wa, brain
    cfg = cfg or config(); c = wa._cloud(); st = wa._st(); status = 'panel'; text = msg['text']
    window = c and st.get('owner') and time.time() - (st.get('last_in_ts') or 0) < 23.5 * 3600
    if cfg.get('channel') == 'whatsapp' and window:
        try:
            btns = msg.get('buttons') or []; link = msg.get('link'); fmt = 'buttons' if btns else 'link' if link else 'picture' if msg.get('image') else 'plain'
            sent = False
            if (btns or link) and len(text) <= 1024:                     # 10.96k: tap buttons / a link button (picture on top when there is one)
                try:
                    img = None
                    if msg.get('image'):
                        try: img = _send_image(c, st['owner'], msg['image'], None, st)
                        except Exception as e: print('coach picture', str(e)[:160], flush=True)
                    if btns: wa.cloud_interactive(c, st['owner'], text, buttons=[(f'coach:{i}', b) for i, b in enumerate(btns)], image_id=img, st=st)
                    else:
                        label, path = wa.PAGES[link]; wa.cloud_interactive(c, st['owner'], text, link=(label, wa.SITE + path), image_id=img, st=st)
                    status = 'sent+' + fmt + ('+picture' if img else ''); sent = True
                except Exception as e: print('coach buttons', str(e)[:160], flush=True)
            if sent: pass
            elif msg.get('image') and len(text) <= 1000:
                try: _send_image(c, st['owner'], msg['image'], text, st); status = 'sent+picture'
                except Exception as e: print('coach picture', str(e)[:160], flush=True); wa.cloud_send(c, st['owner'], text, st); status = 'sent'
            else: wa.cloud_send(c, st['owner'], text, st); status = 'sent'
            cs = ai.kv_get('coach_state') or {}; cs['fmts'] = ([fmt] + cs.get('fmts', []))[:8]; ai.kv_set('coach_state', cs)
            st.setdefault('recent_out', []).append(text[:160]); del st['recent_out'][:-10]
            st['last_event'] = 'coach'
            brain.log_out(st, text, kind='coach')
            wa._save(st)
        except Exception as e:
            status = 'failed: ' + str(e)[:120]
    elif cfg.get('channel') == 'whatsapp':
        status = 'waiting (WhatsApp opens 24 h after your last message there)'
    lid = uuid.uuid4().hex[:12]
    if msg.get('mistake') and not status.startswith('failed'):
        _db([('UPDATE coach_mistakes SET recalls=recalls+1, last_recall=? WHERE id=?', (time.time(), msg['mistake']))])
    _db([('INSERT INTO coach_log (id, ts, kind, style, text, image, channel, status, asks) VALUES (?,?,?,?,?,?,?,?,?)',
          (lid, time.time(), kind, msg.get('style'), text, msg.get('image'), cfg.get('channel'), status, 1 if msg.get('asks') else 0))])
    return {'id': lid, 'status': status, **msg}


# ───────────────────────── when (Tracker tick, every minute) ─────────────────────────
def _hm(s):
    try: h, m = str(s).split(':'); return int(h) * 60 + int(m)
    except ValueError: return None


def _quiet(now, cfg):
    a, b, t = _hm(cfg.get('quiet_from')), _hm(cfg.get('quiet_to')), now.hour * 60 + now.minute
    if a is None or b is None: return False
    return (a <= t < b) if a < b else (t >= a or t < b)


def due(now=None, cfg=None):
    """which check-in is due now (or None)"""
    cfg = cfg or config(); now = now or datetime.now()
    st = ai.kv_get('coach_state') or {}; day = now.strftime('%Y-%m-%d'); done = (st.get('days') or {}).get(day) or {}
    if len(done) >= int(cfg.get('max_day') or 6): return None
    t = now.hour * 60 + now.minute
    slots = [(s, cfg['times'].get(s)) for s in INTENSITY.get(cfg.get('intensity'), INTENSITY['normal'])]
    if now.weekday() == int(cfg.get('weekend_day', 4)): slots.append(('weekend', cfg.get('weekend_at')))
    if now.weekday() == int(cfg.get('weekly_day', 6)): slots.append(('weekly', cfg.get('weekly_at')))
    for sid, at in sorted(slots, key=lambda x: _hm(x[1]) or 0):
        m = _hm(at)
        if m is not None and m <= t < m + 120 and sid not in done: return sid
    last = st.get('last') or {}
    if last.get('asks') and not last.get('followed') and last.get('ts'):
        import wa
        replied = (wa._st().get('last_in_ts') or 0) > last['ts']
        if not replied and time.time() - last['ts'] > float(cfg.get('followup_h') or 2.5) * 3600 and time.time() - last['ts'] < 10 * 3600: return 'followup'
    return None


def tick():
    cfg = config()
    if not cfg.get('on'): return {'skip': 'off'}
    now = datetime.now()
    if _quiet(now, cfg): return {'skip': 'quiet hours'}
    kind = due(now, cfg)
    if not kind: return {'skip': 'nothing due'}
    st = ai.kv_get('coach_state') or {}
    if (st.get('busy') or 0) > time.time(): return {'skip': 'busy'}
    st['busy'] = time.time() + 150; ai.kv_set('coach_state', st)
    day = now.strftime('%Y-%m-%d')
    try:
        msg = compose(kind, cfg=cfg); out = deliver(msg, kind, cfg)
        st = ai.kv_get('coach_state') or {}
        st.setdefault('days', {}).setdefault(day, {})[kind] = time.time()
        st['days'] = {k: v for k, v in st['days'].items() if k >= (now - timedelta(days=3)).strftime('%Y-%m-%d')}
        if kind == 'followup': st.setdefault('last', {})['followed'] = True
        elif out['status'].startswith('sent'): st['last'] = {'ts': time.time(), 'asks': bool(msg.get('asks')), 'kind': kind, 'followed': False}
        return {'sent': kind, 'status': out['status']}
    except Exception as e:
        print('coach tick', kind, repr(e)[:200], flush=True)
        st = ai.kv_get('coach_state') or {}
        st.setdefault('days', {}).setdefault(day, {})[kind] = time.time()          # not again and again in the same slot
        return {'error': str(e)[:200]}
    finally:
        st['busy'] = 0; ai.kv_set('coach_state', st)


def last_open():
    """the coach's last WhatsApp message if it is still waiting for his answer (for brain.py)"""
    st = ai.kv_get('coach_state') or {}; last = st.get('last') or {}
    if not last.get('ts') or time.time() - last['ts'] > 8 * 3600: return None
    rows = _db([("SELECT text, kind FROM coach_log WHERE ts >= ? AND status LIKE 'sent%' ORDER BY ts DESC LIMIT 1", (last['ts'] - 5,))])[0].dicts()
    return rows[0] if rows else None


# ── 10.93b: a one-time fill of About me / notes / mistakes from the COACH_SEED setting (he asked Claude to fill them in) ──
def seed_import():
    """reads COACH_SEED (JSON) once: fills only EMPTY About me fields, adds notes and mistakes whose titles are not there yet.
    Never overwrites what he wrote himself and never deletes anything. Runs from the tracker tick; the same seed is never imported twice."""
    import hashlib, os
    raw = (os.environ.get('COACH_SEED') or '').strip()
    if len(raw) < 10: return None
    h = hashlib.sha256(raw.encode()).hexdigest()[:16]
    if (ai.kv_get('coach_seed_done') or {}).get('hash') == h: return None
    try: d = json.loads(raw)
    except ValueError as e: return {'error': 'COACH_SEED is not valid JSON: ' + str(e)[:80]}
    out = {'fields': 0, 'notes': 0, 'mistakes': 0}
    p = profile(); new = {}
    for k, v in (d.get('profile') or {}).items():
        if k in p and str(v or '').strip() and not p[k].strip(): new[k] = str(v)
    if new: save_profile(new); out['fields'] = len(new)
    have = {(n.get('title') or '').strip().lower() for n in notes()}
    for n in d.get('notes') or []:
        if str(n.get('title') or '').strip().lower() not in have and str(n.get('body') or '').strip():
            note_save({'title': n.get('title'), 'body': n.get('body')}); out['notes'] += 1
    mine = {(m.get('title') or '').strip().lower() for m in mistakes()}
    for m in d.get('mistakes') or []:
        if str(m.get('title') or '').strip() and m['title'].strip().lower() not in mine:
            mistake_save({k: m.get(k) for k in ('title', 'what', 'lesson', 'area')} | {'source': 'me'}); out['mistakes'] += 1
    ai.kv_set('coach_seed_done', {'hash': h, 'at': time.time(), **out})
    return out


# ───────────────────────── the Coach panel ─────────────────────────
def _docs_dbs():
    import pages, vault
    if vault.cut():                                    # 10.96: Morrow's databases after the cut
        out, seen = [], set()
        for p in sorted(vault.pages(), key=lambda p: p['title'].lower()):
            if p['kind'] != 'database': continue
            t = p['title']; out.append({'id': p['path'], 'title': t, 'n': len(vault.rows(p['path'])), 'copy': t.lower() in seen}); seen.add(t.lower())
        return sorted(out, key=lambda x: -x['n'])
    def go():
        with pages.connect() as c:
            rows = c.execute('SELECT b.id, b.title, COUNT(d.id) AS n FROM dbs b LEFT JOIN docs d ON d.db=b.id AND d.archived=0 GROUP BY b.id ORDER BY n DESC').fetchall()
            seen, out = set(), []
            for r in rows:
                t = (r['title'] or 'Untitled').strip()
                out.append({'id': r['id'], 'title': t, 'n': r['n'], 'copy': t.lower() in seen}); seen.add(t.lower())
            return out
    return pages.run(go)


def panel(a=None):
    try: move_dreams()
    except Exception as e: print('move dreams', str(e)[:160], flush=True)
    import wa
    cfg = config(); st = wa._st(); now = datetime.now(); G = goals()
    open_until = (st.get('last_in_ts') or 0) + 24 * 3600
    nxt = []
    for sid in INTENSITY.get(cfg['intensity'], []):
        nxt.append({'id': sid, 'label': next(s['label'] for s in SLOTS if s['id'] == sid), 'at': cfg['times'].get(sid)})
    return {'profile': profile(), 'fields': PROFILE_FIELDS, 'notes': notes(), 'access': access(), 'access_list': ACCESS, 'dbs': _docs_dbs(),
            'cfg': cfg, 'slots': SLOTS, 'schedule': nxt, 'goals': G, 'mistakes': mistakes(), 'areas': AREAS, 'checks': checks(None, G),
            'log': _db([('SELECT * FROM coach_log ORDER BY ts DESC LIMIT 60', ())])[0].dicts(),
            'whatsapp': {'connected': bool(wa._cloud() and st.get('owner')), 'open_until': open_until, 'open': time.time() < open_until - 1800},
            'today': __import__('home')._today_part() if access().get('tracker') else None,
            'next': next_checkin(cfg), 'week': (G.get('this_week') or {})}


def next_checkin(cfg=None, now=None):
    """the next check-in the coach will write (today's still-open slots first, else tomorrow's first)"""
    cfg = cfg or config(); now = now or datetime.now()
    if not cfg.get('on'): return None
    st = ai.kv_get('coach_state') or {}; done = (st.get('days') or {}).get(now.strftime('%Y-%m-%d')) or {}
    lab = {s['id']: s['label'] for s in SLOTS}
    sl = sorted((cfg['times'].get(sid) or '', sid) for sid in INTENSITY.get(cfg['intensity'], []) if cfg['times'].get(sid))
    for at, sid in sl:
        if at > now.strftime('%H:%M') and sid not in done: return {'id': sid, 'label': lab.get(sid, sid), 'at': at, 'day': 'today'}
    if sl: return {'id': sl[0][1], 'label': lab.get(sl[0][1], sl[0][1]), 'at': sl[0][0], 'day': 'tomorrow'}
    return None


def talk(a=None):
    """the latest talk with the coach (Tracker › Coach shows its last messages and continues it)"""
    import brain
    a = a or {}
    cid = a.get('id')
    if not cid:
        c = next((r for r in brain.chats({}) if r.get('src') == 'coach'), None)
        cid = c and c['id']
    if not cid: return {'id': None, 'msgs': []}
    r = brain.chat({'id': cid}) or {}
    msgs = [{'role': m.get('role'), 'content': str(m.get('content') or '')[:3000], 'ts': m.get('ts')} for m in (r.get('msgs') or [])
            if m.get('role') in ('user', 'assistant') and isinstance(m.get('content'), str)][-int(a.get('n') or 8):]
    return {'id': cid, 'title': r.get('title'), 'msgs': msgs}


def brief(a=None):
    """a small, quick look for Tracker › Home and the top of Tracker › Coach: the last check-in, the next one, warnings, this week"""
    import wa
    cfg = config(); st = wa._st()
    last = _db([('SELECT kind, style, text, ts, status, channel FROM coach_log ORDER BY ts DESC LIMIT 1', ())])[0].dicts()
    open_until = (st.get('last_in_ts') or 0) + 24 * 3600
    G = goals()
    return {'on': bool(cfg.get('on')), 'last': last[0] if last else None, 'next': next_checkin(cfg),
            'whatsapp': {'connected': bool(wa._cloud() and st.get('owner')), 'open': time.time() < open_until - 1800, 'open_until': open_until},
            'warn': [c for c in checks(None, G) if c['level'] == 'warn'],
            'week': [w for w in G['week_items'] if w['status'] in ('active', 'done')],
            'watch': [{'id': m['id'], 'title': m['title'], 'lesson': m.get('lesson') or '', 'times': m.get('times') or 1} for m in mistakes() if m['status'] == 'active'][:3]}


def preview(a):
    return compose(a.get('kind') or 'test')


def send_now(a):
    """'Send me a check-in now' (to try it)"""
    kind = a.get('kind') or 'test'
    msg = compose(kind); out = deliver(msg, kind)
    if out['status'].startswith('sent'):
        st = ai.kv_get('coach_state') or {}; st['last'] = {'ts': time.time(), 'asks': bool(msg.get('asks')), 'kind': kind, 'followed': False}; ai.kv_set('coach_state', st)
    return out


OPS = {'panel': panel, 'save_profile': save_profile, 'note_save': note_save, 'note_archive': note_archive, 'set_access': set_access,
       'set_config': set_config, 'goals': goals, 'goal_save': goal_save, 'goal_archive': goal_archive, 'week_save': week_save,
       'move_week_item': move_week_item, 'preview': preview, 'send_now': send_now,
       'mistakes': mistakes, 'mistake_save': mistake_save, 'mistake_archive': mistake_archive, 'checks': checks,
       'plan_links': plan_links, 'move_dreams': move_dreams, 'brief': brief, 'talk': talk}


def call(op, args):
    f = OPS.get(op)
    if f is None: raise ValueError(f'Unknown action: {op}')
    try: return f(args or {})
    except ai.AIError as e: raise ValueError(str(e))
