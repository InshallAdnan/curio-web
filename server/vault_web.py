"""Curio Web 10.96 — Morrow is the main app: the same Morrow on every PC and on Curio Web, with no Docs in between.

Curio Web's Morrow vault (table morrow_fs) is the meeting point. Each PC's vault_sync.py (desktop 10.87+) asks what the
web has, sends its new / changed pages and takes the web's (desktop key, POST /api/desktop/do op 'vault').
  • list  → {path: {sig, size}} of every page (.md / .canvas) — sig = mtime:size, so nothing big is read
  • get   → the text of some pages     • put → save pages     • trash → into the web's Morrow trash (kept, never deleted)
  • done  → a PC says its round went through (with its version) — see "The cut" below.
Morrow's own files (.morrow/…) and the trash are never touched here.

The cut (Inshall, 25 Dec 2026: "Docs aur Morrow ka link khatam… Morrow main… Docs ko khaali kar do"):
until every PC that uses Curio runs 10.87, the web still keeps Morrow ↔ Docs (the old PCs need it). As soon as every
desktop key used in the last 3 days has finished a vault round with 10.87+, cut() runs once:
  1. kv 'morrow_docs_cut' is set — Morrow on the web stops talking to Docs (morrow_web._round);
  2. Docs is emptied: every table of Docs is first copied to archive_<table> (kept), then its rows are removed through
     the same change number as any edit, so the PCs' Docs empty too. Pictures (files) stay — Morrow uses them;
  3. the old link marks (curio_id) leave Morrow's pages.
Docs is then its own little app; Ask AI, WhatsApp, the Coach and the Tracker read and write Morrow (vault.py)."""
import json, re, time

import morrow_web as MW

_PAGE = re.compile(r'(?:[^/.][^/]*/)*[^/.][^/]*\.(?:md|canvas)')
MIN_VERSION = (10, 87)
ACTIVE = 3 * 86400


def ok_path(p):
    return isinstance(p, str) and '..' not in p and bool(_PAGE.fullmatch(p)) and not p.lower().startswith('attachments/')


def _b(data): return data if isinstance(data, (bytes, bytearray)) else (data or '').encode('utf-8')


def _ver(v):
    try: return tuple(int(x) for x in re.findall(r'\d+', str(v))[:2])
    except ValueError: return (0, 0)


def _kid():
    import desktop
    return getattr(desktop.CUR, 'kid', None)


def _clients(stmts=None):
    MW._db([('CREATE TABLE IF NOT EXISTS vault_clients (kid TEXT PRIMARY KEY, version TEXT, name TEXT, last REAL, rounds INTEGER DEFAULT 0)', ())])
    return MW._db(stmts) if stmts else None


def api(a):
    a = a or {}; op = a.get('op')
    with MW._lock:
        if op == 'list':
            if not cut_done():                             # before the cut: what an older PC wrote into Docs comes into Morrow first
                try: MW._round()
                except Exception:
                    import logging; logging.exception('vault list → docs round')
            rows = MW._db([('SELECT path, mtime, size FROM morrow_fs', ())])[0].rows
            files = {p: {'sig': f'{float(m or 0):.3f}:{int(s or 0)}', 'size': int(s or 0), 'mtime': float(m or 0)} for p, m, s in rows if ok_path(p)}
            return {'files': files, 'origin': MW._origin(), 'cut': bool(cut_done())}
        if op == 'get':
            want = [p for p in (a.get('paths') or []) if ok_path(p)][:200]; out = {}
            for i in range(0, len(want), 80):
                part = want[i:i + 80]
                for p, data, m, s in MW._db([('SELECT path, data, mtime, size FROM morrow_fs WHERE path IN (%s)' % ','.join('?' * len(part)), tuple(part))])[0].rows:
                    out[p] = {'text': _b(data).decode('utf-8', 'replace'), 'sig': f'{float(m or 0):.3f}:{int(s or 0)}'}
            return out
        if op == 'put':
            stmts, done = [], {}
            for f in (a.get('files') or [])[:200]:
                p = f.get('path')
                if not ok_path(p) or not isinstance(f.get('text'), str): continue
                b = f['text'].encode('utf-8')
                if len(b) > MW.MAX_TEXT: continue
                m = round(float(f.get('mtime') or time.time()), 3)
                stmts.append(('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', (p, b, m, len(b))))
                done[p] = f'{m:.3f}:{len(b)}'
            for i in range(0, len(stmts), 40): MW._db(stmts[i:i + 40])
            if any(p.startswith('Journal/') for p in done) and not MW._db([("SELECT 1 FROM morrow_fs WHERE path='Journal.md'", ())])[0].rows:
                MW._db([('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', ('Journal.md', b'---\nkind: journal\n---\n', time.time(), 22))])
            if done: _after_write()
            return {'saved': done}
        if op == 'trash':
            moved = []
            for p in [p for p in (a.get('paths') or []) if ok_path(p)][:400]:
                rows = MW._db([('SELECT data FROM morrow_fs WHERE path=?', (p,))])[0].rows
                if not rows: continue
                b = _b(rows[0][0]); keep = f'.morrow/deleted/{int(time.time() * 1000)}-{p.rsplit("/", 1)[-1]}'
                MW._db([('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', (keep, b, time.time(), len(b))),
                        ('DELETE FROM morrow_fs WHERE path=?', (p,))])
                moved.append(p)
            if moved: _after_write()
            return {'moved': moved}
        if op == 'done':
            kid = _kid()
            if kid:
                _clients([('INSERT INTO vault_clients (kid, version, name, last, rounds) VALUES (?,?,?,?,1) ON CONFLICT(kid) DO UPDATE SET '
                           'version=excluded.version, name=excluded.name, last=excluded.last, rounds=vault_clients.rounds+1',
                           (kid, str(a.get('version') or '')[:20], str(a.get('name') or '')[:60], time.time()))])
            try: res = maybe_cut()
            except Exception as e:
                import logging; logging.exception('morrow cut'); res = {'error': str(e)}
            return {'ok': True, 'cut': res}
    raise ValueError('unknown vault op')


def _after_write():
    """before the cut, what a PC sent still goes on into Docs (the old PCs read it there)"""
    if cut_done(): return
    try: MW._round.dirty = True; MW._round()
    except Exception:
        import logging; logging.exception('vault → docs')


# ───────────────────────── the cut ─────────────────────────
def cut_done():
    import ai
    try: d = ai.kv_get('morrow_docs_cut') or {}
    except Exception: return None
    return d.get('at') if d.get('state') == 'done' else None


def waiting():
    """which PCs still hold the cut back: [{name, version, last_used}]"""
    import desktop
    keys = desktop.keys()
    _clients()
    cl = {r[0]: r for r in MW._db([('SELECT kid, version, name, last, rounds FROM vault_clients', ())])[0].rows}
    now = time.time(); out = []
    active = [k for k in keys if k.get('last_used') and now - float(k['last_used']) <= ACTIVE]
    if not active: return [{'name': 'no PC seen in the last 3 days', 'version': '', 'last_used': None}]
    for k in active:
        c = cl.get(k['id'])
        if not c or _ver(c[1]) < MIN_VERSION or (c[4] or 0) < 2:          # two full rounds with 10.87+ (the first brings everything in)
            out.append({'name': k.get('name') or 'Desktop', 'version': c[1] if c else 'older', 'last_used': k['last_used']})
    return out


def maybe_cut(force=False):
    if cut_done(): return {'done': True}
    w = waiting()
    if w and not force: return {'waiting': w}
    return cut()


def cut():
    """once: Morrow stops talking to Docs, Docs is emptied (everything kept in archive_<table>), curio_id leaves Morrow"""
    import ai, logging, pages, tdb
    if cut_done(): return {'done': True}
    ai.kv_set('morrow_docs_cut', {'at': time.time(), 'state': 'started'})
    r = tdb.remote(); counts = {}
    have = {row[0] for row in r.run([("SELECT name FROM sqlite_master WHERE type='table'", ())])[0].rows}
    stmts = []
    for t in pages.TABLES:
        if t not in have: continue
        counts[t] = r.run([(f'SELECT COUNT(*) FROM "{t}"', ())])[0].rows[0][0]
        r.run([(f'CREATE TABLE IF NOT EXISTS "archive_{t}" AS SELECT * FROM "{t}" WHERE 0', ())])
        if r.run([(f'SELECT COUNT(*) FROM "archive_{t}"', ())])[0].rows[0][0] < counts[t]:     # (a second try does not copy twice)
            r.run([(f'DELETE FROM "archive_{t}"', ()), (f'INSERT INTO "archive_{t}" SELECT * FROM "{t}"', ())])
        got = r.run([(f'SELECT COUNT(*) FROM "archive_{t}"', ())])[0].rows[0][0]
        if got < counts[t]: raise RuntimeError(f'archive of {t} is short ({got} < {counts[t]}) — nothing removed')
        stmts.append((f'DELETE FROM "{t}"', ()))
    brought = _bring_missing()                                         # nothing is left only in Docs (read before it is emptied)
    tdb.Snapshot._ensure_rev(r); r.run([("INSERT OR IGNORE INTO _rev (name, rev) VALUES ('pages', 0)", ())])
    for _ in range(6):
        cur = r.run([("SELECT rev FROM _rev WHERE name='pages'", ())])[0].rows[0][0]
        if r.guarded('UPDATE _rev SET rev=? WHERE name=? AND rev=?', (cur + 1, 'pages', cur), stmts): break
    else: raise RuntimeError('Docs was busy — the cut runs again next time')
    links = {}                                                         # old Docs id → Morrow page (Tracker goals keep their pictures)
    for p, data in MW._db([("SELECT path, data FROM morrow_fs WHERE CAST(data AS TEXT) LIKE '%curio_id:%'", ())])[0].rows:
        m = re.search(r'^curio_id:\s*"?([0-9a-f]+)', _b(data).decode('utf-8', 'replace')[:600], re.M)
        if m and ok_path(p): links[m.group(1)] = p
    ai.kv_set('morrow_links', links)
    stripped = _strip_links()
    ai.kv_set('morrow_docs_cut', {'at': time.time(), 'state': 'done', 'archived': counts, 'stripped': stripped, 'brought': brought})
    logging.info('morrow docs cut %s', {'archived': counts, 'stripped': stripped, 'brought': brought})
    return {'cut': True, 'archived': counts, 'stripped': stripped, 'brought': brought}


_LINK = re.compile(r'^curio_id:.*\n', re.M)


def _strip_links():
    """the curio_id line (Morrow ↔ Docs link) leaves every page's front matter"""
    rows = MW._db([("SELECT path, data, mtime FROM morrow_fs WHERE CAST(data AS TEXT) LIKE '%curio_id:%'", ())])[0].rows
    stmts, n = [], 0
    for p, data, m in rows:
        if not ok_path(p): continue
        t = _b(data).decode('utf-8', 'replace')
        if not t.startswith('---\n'): continue
        end = t.find('\n---', 4)
        if end < 0: continue
        fm = _LINK.sub('', t[4:end + 1]); new = ('---\n' + fm + t[end + 1:]) if fm.strip() else t[end + 5:].lstrip('\n')
        if new != t:
            b = new.encode('utf-8'); stmts.append(('UPDATE morrow_fs SET data=?, mtime=?, size=? WHERE path=?', (b, time.time(), len(b), p))); n += 1
    for i in range(0, len(stmts), 40): MW._db(stmts[i:i + 40])
    return n


def _bring_missing():
    """Docs pages / databases that Morrow never had (e.g. a database inside a database row) → Morrow › "From Docs",
    so nothing is left only in Docs when it is emptied. What sits in Docs' trash is not brought (it was thrown away)."""
    import docs_mirror as DM, pages
    have = set()
    for p, data in MW._db([("SELECT path, data FROM morrow_fs WHERE CAST(data AS TEXT) LIKE '%curio_id:%'", ())])[0].rows:
        m = re.search(r'^curio_id:\s*"?([0-9a-f]+)', _b(data).decode('utf-8', 'replace')[:600], re.M)
        if m: have.add(m.group(1))
    origin = MW._origin()

    class M(DM.Mirror):
        def _file(self, url, name=''):
            m = re.search(r'(?:pages/files/|/api/file/)([\w.-]+)', (url or '').split('?')[0])
            return f'{origin}/api/file/{m.group(1)}' if m else None

    def go(c):
        pages._schema(c)
        mi = M(MW.ROOT / 'none.db', MW.ROOT / 'files', MW.VAULT, con=MW._Con(c)); mi.load(); mi.plan_paths()
        doc, dbm = mi.doc, mi.dbmap

        def gone(pid, n=0):                                            # in Docs' trash (itself or a parent)
            if not pid or n > 30: return False
            if pid in doc:
                d = doc[pid]
                return bool(d.get('archived')) or gone(d.get('parent'), n + 1) or (bool(d.get('db')) and gone(d['db'], n + 1))
            if pid in dbm: return gone(dbm[pid].get('parent'), n + 1)
            return False
        files, used = {}, set()
        for d in mi.dbs:
            if d['id'] in have or gone(d.get('parent')): continue
            rows = [r for r in mi._rows(d['id']) if not r.get('archived') and r['id'] not in have]
            if not rows: continue
            props, ddef = mi._db_def(d); name = DM._name(d.get('title') or 'Untitled', used); folder = f'From Docs/{name}'
            files[folder + '.md'] = DM._front({'kind': 'database', **({'title': d['title']} if d.get('title') and d['title'] != name else {}), 'database': ddef})
            rused = set()
            for r in rows:
                rp = json.loads(r.get('props') or '{}') or {}; f = {}
                rn = DM._name(r.get('title') or 'Untitled', rused)
                if (r.get('title') or 'Untitled') != rn: f['title'] = r.get('title') or 'Untitled'
                for mm, src in props:
                    val = mi._value(mm, src, rp.get(src.get('id')), {})
                    if val is not None: f[mm['name']] = val
                try: body = mi.content(r.get('content'))
                except Exception: body = ''
                files[f'{folder}/{rn}.md'] = DM._front(f) + body + '\n'
        for d in mi.docs:
            if d.get('db') or d.get('archived') or d['id'] in have or gone(d.get('parent')) or d['id'] in getattr(mi, 'full', {}): continue
            try: body = mi.content(d.get('content'))
            except Exception: body = ''
            if not body.strip() and (d.get('title') or 'Untitled') == 'Untitled': continue
            name = DM._name(d.get('title') or 'Untitled', used)
            files[f'From Docs/{name}.md'] = DM._front({k: v for k, v in (('title', d.get('title')), ('icon', d.get('icon'))) if v and (k != 'title' or v != name)}) + body + '\n'
        return files
    files = pages.BOOK.run(go)
    if files:
        files['From Docs.md'] = ('---\nicon: "📦"\n---\n\nPages and databases that were only in Docs (25 Dec 2026, when Docs became a separate app). '
                                 'Nothing was left behind; what was in Docs\' trash stays in the archive.\n')
        now = time.time(); stmts = []
        for p, t in files.items():
            b = t.encode('utf-8'); stmts.append(('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', (p, b, now, len(b))))
        for i in range(0, len(stmts), 40): MW._db(stmts[i:i + 40])
    return len(files)
