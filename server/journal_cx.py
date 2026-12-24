"""Curio 10.75 — the Journal in Morrow, made the way Inshall wants it.  (Curio Web 10.94: the same file as the desktop's
journal_cx.py; only where the vault and the Tracker settings live differs — see "Curio Web" below.)

  • Templates: journal templates are pages in Morrow's Templates page named "Journal – <name>". "Set as default" copies one
    into "Templates/Daily note" — Morrow itself uses the "Daily note" template for every new daily note (cover, icon, tags
    and the text all come along). The first time, a "Journal – Simple" template is made: yellow cover + a divider line.
  • Daily note: Auto = Curio makes today's note by itself in the morning (from the default template); Manual = you make it.
  • Reminders: at the times you choose (default 21:00, 22:00, 23:00) Curio reminds you while today's note is empty —
    a desktop notification here, and WhatsApp through Curio Web (the "journal_last" setting tells the web it is written).
  • Memory of the day: picked from your old journal notes (same date in an earlier month / year first).
Morrow's own app (morrow_web.zip) is not changed; the look changes come from a small style + script Curio adds."""
import json, logging, random, re, threading, time
from datetime import date, datetime, timedelta
from pathlib import Path

PREFIX = 'Journal – '
DAILY = 'Daily note'
DEFAULTS = {'mode': 'manual', 'remind': True, 'times': ['21:00', '22:00', '23:00'], 'auto_at': '06:00', 'default': PREFIX + 'Simple'}
SIMPLE = '---\ncover: gradient-6\n---\n---\n\n'          # yellow cover · (title + tags come from Morrow) · a divider line · then you write
_lock = threading.RLock()


def _vault():
    """Curio Web: the web vault's working copy (morrow_web) — brought up to date from the database first"""
    try:
        import morrow_web
        morrow_web._pull()
        return morrow_web.VAULT if (morrow_web.VAULT / '.morrow').exists() else None
    except Exception:
        logging.debug('journal vault', exc_info=True); return None



KEYS = {'mode': 'journal_mode', 'remind': 'journal_remind', 'times': 'journal_times', 'auto_at': 'journal_auto_at', 'default': 'journal_default', 'title_style': 'journal_title_style'}


def _old_file():
    return {}                                                    # Curio Web: no journal.json here (the desktop's old fallback)


def settings():
    """kept in the Tracker settings (synced with Curio Web), so the web knows Auto / Manual, the times and the title too"""
    d = {**DEFAULTS, 'title_style': 'name_date', **_old_file()}
    try:
        import tracker
        vals = tracker.run(lambda cc: {key: tracker.M.setting(cc, key) for key in KEYS.values()})
        try:
            for k, key in KEYS.items():
                v = vals.get(key)
                if v in (None, ''): continue
                if k == 'remind': d[k] = v == '1'
                elif k == 'times': d[k] = [t for t in v.split(',') if t]
                else: d[k] = v
        finally: pass
    except Exception: logging.debug('journal settings', exc_info=True)
    return d


def save_settings(**kw):
    with _lock:
        d = settings(); d.update({k: v for k, v in kw.items() if k in KEYS})
    _tell_tracker(d)
    return d


def _tell_tracker(d=None):
    """the Tracker (synced with Curio Web) holds the journal settings and whether today's note is written — WhatsApp uses it"""
    d = d or settings()
    try:
        import tracker
        M = tracker.M
        try:
            want = {'journal_remind': '1' if d['remind'] else '0', 'journal_times': ','.join(d['times']), 'journal_mode': d['mode'],
                    'journal_auto_at': d['auto_at'], 'journal_default': d['default'], 'journal_title_style': d.get('title_style') or 'name_date'}
            if written(): want['journal_last'] = date.today().isoformat()
            def go(c):
                for k, v in want.items():
                    if M.setting(c, k) != v: M.set_setting(c, k, v)
            tracker.run(go)
        finally: pass
    except Exception: logging.exception('journal → tracker')


def _date_title(d):
    return d.strftime('%A, %B ') + str(d.day) + d.strftime(', %Y')          # Monday, December 21, 2026 — like Morrow


def note_title(d, s=None):
    """a new daily note is called after its template: "<template name> — <date>" (or "<date> — <name>", or just the date)"""
    s = s or settings(); style = s.get('title_style') or 'name_date'
    name = s['default'][len(PREFIX):] if s['default'].startswith(PREFIX) else s['default']
    if style == 'date' or not name.strip(): return None
    return f'{_date_title(d)} — {name}' if style == 'date_name' else f'{name} — {_date_title(d)}'


# ───────────────────────── files ─────────────────────────
def _split(text):
    """(front matter lines as a dict-ish text, body)"""
    if text.startswith('---\n'):
        end = text.find('\n---', 4)
        if end != -1:
            nl = text.find('\n', end + 4)
            return text[4:end], (text[nl + 1:] if nl != -1 else '')
    return '', text


def _templates_dir(v):
    return v / 'Templates'


def ensure(v=None):
    """the Templates page + the first journal template + the Daily note (only what is missing)"""
    v = v or _vault()
    if not v: return
    with _lock:
        td = _templates_dir(v); td.mkdir(exist_ok=True)
        tp = v / 'Templates.md'
        if not tp.exists(): tp.write_text('---\nkind: templates\n---\n', encoding='utf-8')
        if not any(p.name.startswith(PREFIX) for p in td.glob('*.md')):
            (td / (PREFIX + 'Simple.md')).write_text(SIMPLE, encoding='utf-8')
        if not (td / (DAILY + '.md')).exists():
            src = td / (settings()['default'] + '.md')
            if not src.exists(): src = sorted(p for p in td.glob('*.md') if p.name.startswith(PREFIX))[0]
            (td / (DAILY + '.md')).write_text(src.read_text(encoding='utf-8'), encoding='utf-8')


def templates():
    v = _vault()
    if not v: return []
    ensure(v); d = settings()['default']
    out = []
    for p in sorted(_templates_dir(v).glob('*.md')):
        if not p.stem.startswith(PREFIX): continue
        out.append({'name': p.stem, 'label': p.stem[len(PREFIX):], 'default': p.stem == d})
    return out


def _sync_default(v):
    """keep Templates/Daily note the same as the chosen template (you may have changed the template since)"""
    d = settings()['default']; src = _templates_dir(v) / (d + '.md'); dst = _templates_dir(v) / (DAILY + '.md')
    if src.exists():
        t = src.read_text(encoding='utf-8')
        if not dst.exists() or dst.read_text(encoding='utf-8') != t: dst.write_text(t, encoding='utf-8')


def set_default(name):
    v = _vault(); src = _templates_dir(v) / (name + '.md')
    if not src.exists(): raise ValueError('That template is not there any more.')
    save_settings(default=name); _sync_default(v); return True


def new_template(label=''):
    v = _vault(); ensure(v); td = _templates_dir(v)
    base = _clean_label(label or 'New template'); name = PREFIX + base; i = 2
    while (td / (name + '.md')).exists(): name = f'{PREFIX}{base} {i}'; i += 1
    src = td / (settings()['default'] + '.md')
    (td / (name + '.md')).write_text(src.read_text(encoding='utf-8') if src.exists() else SIMPLE, encoding='utf-8')
    return name


def _clean_label(label):
    label = re.sub(r'[\\/:*?"<>|]', '-', (label or '').strip())[:60]
    if not label: raise ValueError('Give the template a name.')
    return label


def rename_template(name, label):
    """the template's name is also the name of every new daily note made from it"""
    v = _vault(); td = _templates_dir(v); src = td / (name + '.md'); new = PREFIX + _clean_label(label)
    if not src.exists(): raise ValueError('That template is not there any more.')
    if new == name: return name
    if (td / (new + '.md')).exists(): raise ValueError('A template with that name is already there.')
    src.rename(td / (new + '.md'))
    if (td / name).is_dir(): (td / name).rename(td / new)               # its subpages, if any
    if settings()['default'] == name: save_settings(default=new); _sync_default(v)
    return new


def delete_template(name):
    """moves the template to Morrow's Trash (it can be brought back from there)"""
    v = _vault(); td = _templates_dir(v); src = td / (name + '.md')
    if not src.exists(): raise ValueError('That template is not there any more.')
    left = [t for t in templates() if t['name'] != name]
    if not left: raise ValueError('Keep at least one template.')
    tr = v / '.trash'; tr.mkdir(exist_ok=True)
    dst = tr / src.name; i = 2
    while dst.exists(): dst = tr / f'{name} ({i}).md'; i += 1
    src.rename(dst)
    if (td / name).is_dir(): (td / name).rename(tr / (dst.stem))
    if settings()['default'] == name: save_settings(default=left[0]['name']); _sync_default(v)
    return True


# ───────────────────────── today's note ─────────────────────────
def _today_file(v, d=None):
    return v / 'Journal' / f'{(d or date.today()).isoformat()}.md'


def _clean(body):
    t = re.sub(r'^\s*(---|\*\*\*|___)\s*$', '', body, flags=re.M)      # divider lines
    return re.sub(r'\s+', ' ', t).strip()


def written(d=None):
    """today's note has something you wrote (more than the template)"""
    v = _vault()
    if not v: return False
    f = _today_file(v, d)
    if not f.exists(): return False
    body = _clean(_split(f.read_text(encoding='utf-8', errors='replace'))[1])
    tpl = _templates_dir(v) / (DAILY + '.md')
    base = _clean(_split(tpl.read_text(encoding='utf-8', errors='replace'))[1]) if tpl.exists() else ''
    return bool(body) and body != base


def auto_create(now=None):
    """Auto mode: make today's note from the default template once it is morning"""
    now = now or datetime.now(); s = settings()
    if s['mode'] != 'auto' or now.strftime('%H:%M') < s['auto_at']: return False
    v = _vault()
    if not v: return False
    with _lock:
        ensure(v); _sync_default(v)
        f = _today_file(v, now.date())
        if f.exists(): return False
        (v / 'Journal').mkdir(exist_ok=True)
        jp = v / 'Journal.md'
        if not jp.exists(): jp.write_text('---\nkind: journal\n---\n', encoding='utf-8')
        t = (_templates_dir(v) / (DAILY + '.md')).read_text(encoding='utf-8')
        title = note_title(now.date(), s) or _date_title(now.date())
        t = re.sub(r'\{\{\s*title\s*\}\}', title, t, flags=re.I)
        t = re.sub(r'\{\{\s*date(?::[^}]*)?\s*\}\}', now.date().isoformat(), t, flags=re.I)
        t = re.sub(r'\{\{\s*time(?::[^}]*)?\s*\}\}', now.strftime('%H:%M'), t, flags=re.I)
        f.write_text(t, encoding='utf-8'); _put_title(f, now.date(), s)
        return True


def _put_title(f, d, s=None):
    """give a daily note its title (front matter) once, if the default template has a name for notes"""
    nt = note_title(d, s)
    if not nt: return False
    txt = f.read_text(encoding='utf-8', errors='replace'); fm, body = _split(txt)
    if re.search(r'^title:', fm, re.M): return False
    line = 'title: ' + json.dumps(nt, ensure_ascii=False)
    if txt.startswith('---\n') and fm.strip(): new = '---\n' + fm.rstrip('\n') + '\n' + line + '\n---\n' + body
    else: new = '---\n' + line + '\n---\n' + txt
    f.write_text(new, encoding='utf-8'); return True


_seen = {'t': 0}


def fix_titles():
    """a note made today (also by Morrow's own "Open today's note") gets the title — checked every few seconds while Morrow is open"""
    if time.time() - _seen['t'] < 3: return
    _seen['t'] = time.time()
    try:
        v = _vault(); s = settings()
        if not v or not note_title(date.today(), s): return
        for d in (date.today(), date.today() + timedelta(days=1)):
            f = _today_file(v, d)
            if f.exists() and time.time() - f.stat().st_mtime > 1.5 and f.stat().st_ctime > time.time() - 36 * 3600: _put_title(f, d, s)
    except Exception: logging.debug('journal titles', exc_info=True)


# ───────────────────────── memory of the day ─────────────────────────
def memory(today=None):
    """one old journal note to look back at today: {'title','text','day'} or None"""
    v = _vault(); t = today or date.today()
    if not v or not (v / 'Journal').is_dir(): return None
    notes = []
    for p in (v / 'Journal').glob('*.md'):
        try: d = date.fromisoformat(p.stem)
        except ValueError: continue
        if d >= t: continue
        raw = _split(p.read_text(encoding='utf-8', errors='replace'))[1]
        raw = re.sub(r'```.*?```', ' ', raw, flags=re.S)                                  # code blocks
        raw = re.sub(r'!?\[\[[^\]]*\]\]|<[^>]+>|\[![a-z]+\]|^\s*[-*+]\s*\[[ xX]?\]|[#>*`\\|_~]', ' ', raw, flags=re.M)
        txt = _clean(raw)
        if len(re.findall(r'[A-Za-z\u0600-\u06FF]{2,}', txt)) >= 3: notes.append((d, txt))      # at least a few real words
    if not notes: return None
    same = [n for n in notes if n[0].strftime('%m-%d') == t.strftime('%m-%d')] or [n for n in notes if n[0].day == t.day]
    d, txt = max(same) if same else random.Random(t.isoformat()).choice(sorted(notes))
    when = d.strftime('%d %b %Y')
    return {'title': f'Memory of the day — {when}', 'text': txt[:220], 'day': d.isoformat()}


# ───────────────────────── every half minute (from the Tracker reminders) ─────────────────────────
_last = {'k': None}


def tick():
    try:
        auto_create()
        key = (date.today().isoformat(), written())
        if _last['k'] != key:
            _last['k'] = key; _tell_tracker()
            m = memory()
            if m:
                import tracker
                val = json.dumps({'day': date.today().isoformat(), **m}, ensure_ascii=False)
                tracker.run(lambda c: tracker.M.setting(c, 'journal_memory') != val and tracker.M.set_setting(c, 'journal_memory', val))
    except Exception: logging.exception('journal tick')


# ───────────────────────── the Journal page in Morrow asks here ─────────────────────────
def api(a):
    op = a.get('op')
    if op == 'get':
        s = settings()
        return {'templates': templates(), 'mode': s['mode'], 'remind': s['remind'], 'times': s['times'], 'written': written(),
                'title_style': s.get('title_style') or 'name_date', 'preview': note_title(date.today(), s) or _date_title(date.today())}
    if op == 'rename': rename_template(a['name'], a.get('label') or ''); return api({'op': 'get'})
    if op == 'delete': delete_template(a['name']); return api({'op': 'get'})
    if op == 'set_default': set_default(a['name']); return api({'op': 'get'})
    if op == 'new': n = new_template(a.get('label') or ''); r = api({'op': 'get'}); r['made'] = n; return r
    if op == 'save':
        kw = {}
        if a.get('mode') in ('auto', 'manual'): kw['mode'] = a['mode']
        if 'remind' in a: kw['remind'] = bool(a['remind'])
        if a.get('title_style') in ('name_date', 'date_name', 'date'): kw['title_style'] = a['title_style']
        if 'times' in a:                                               # 10.85 / 10.94: the reminder times box is saved too
            ts = sorted({f'{int(h):02d}:{m}' for h, m in re.findall(r'\b([01]?\d|2[0-3])[:.]([0-5]\d)\b', str(a['times']))})
            if not ts: raise ValueError('Write the times like 21:00, 22:30.')
            kw['times'] = ts
        save_settings(**kw)
        if kw.get('mode') == 'auto': auto_create()
        return api({'op': 'get'})
    raise ValueError('unknown journal op')



# ───────────────────────── Curio Web: Morrow's Journal page asks here (/curio/api/cx_journal) ─────────────────────────
def web_api(a):
    """the same answers as api(); what it changes in the vault is saved to the database and synced into Docs like any Morrow edit.
    Auto mode stays the desktop's job (a note made on both sides would come twice)."""
    import morrow_web
    with morrow_web._lock:
        morrow_web._round(); before = morrow_web._walk()
        out = api(a)
        if morrow_web._walk() != before:
            morrow_web._round.dirty = True; morrow_web._push(before)
            try: morrow_web._round()
            except Exception: logging.exception('journal → docs')
        if a.get('op') == 'get':
            try: _tell_tracker()                                # today's note written on the web → no WhatsApp reminder
            except Exception: pass
        return out


def auto_create(now=None):
    """Curio Web: Auto mode makes today's note on the desktop only (made on both sides it would come twice)"""
    return False
