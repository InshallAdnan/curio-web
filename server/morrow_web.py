"""Morrow on Curio Web (10.69).

The same Morrow app as on the desktop (public/morrow/) talks to /curio/api/<call> exactly as it talks to Curio's little
desktop server. Here the "folder of Markdown files" (the vault) lives in the database (table morrow_fs), and the same
two-way sync as the desktop (morrow_sync.py + docs_mirror.py) keeps it equal to Curio Docs:
  • a page you write in Morrow on the web goes into Docs (and from there to every PC);
  • a page that changes in Docs (web or PC) is written into the web vault.
Each warm server keeps a working copy of the vault in /tmp and brings it up to date from the database on every call."""
import hashlib, json, mimetypes, os, re, secrets, shutil, threading, time, uuid
from pathlib import Path

import tdb

ROOT = Path('/tmp' if os.environ.get('VERCEL') else os.path.join(os.getcwd(), '.data')) / 'morrow-web'
VAULT = ROOT / 'Vault'
STATE = '.morrow/curio-sync.json'                    # kept inside the vault, so it is saved in the database with it
MAX_TEXT = 2_000_000
_lock = threading.RLock()
_local = {}                                          # path → mtime of the copy in /tmp
_ready = [False]
_snaps = {}                                          # Morrow tab (its token) → {path: mtime} it has seen
_last_docs_rev = [None]


def _ms(t): return int(t * 1000)


def _db(stmts):
    r = tdb.remote()
    if not _ready[0]:
        r.run([('CREATE TABLE IF NOT EXISTS morrow_fs (path TEXT PRIMARY KEY, data BLOB, mtime REAL, size INTEGER)', ())]); _ready[0] = True
    return r.run(stmts)


def _is_page(rel): return rel.lower().endswith(('.md', '.canvas'))


def _hidden(rel): return any(part.startswith('.') and not (i == 0 and part == '.trash') for i, part in enumerate(rel.split('/')))


# ───────────────────────── the working copy in /tmp ─────────────────────────
def _pull():
    """the database → /tmp (only what changed since the last call)"""
    rows = _db([('SELECT path, mtime FROM morrow_fs', ())])[0].rows
    want = {p: float(m or 0) for p, m in rows}
    need = [p for p, m in want.items() if _local.get(p) != m or not (VAULT / p).exists()]
    for i in range(0, len(need), 80):
        part = need[i:i + 80]
        res = _db([('SELECT path, data, mtime FROM morrow_fs WHERE path IN (%s)' % ','.join('?' * len(part)), tuple(part))])[0].rows
        for p, data, m in res:
            f = VAULT / p; f.parent.mkdir(parents=True, exist_ok=True)
            b = data if isinstance(data, (bytes, bytearray)) else (data or '').encode('utf-8')
            f.write_bytes(b); os.utime(f, (float(m), float(m))); _local[p] = float(m)
    for p in list(_local):
        if p not in want:
            try: (VAULT / p).unlink()
            except OSError: pass
            _local.pop(p, None)
    VAULT.mkdir(parents=True, exist_ok=True)


def _walk():
    out = {}
    if not VAULT.exists(): return out
    for dp, dns, fns in os.walk(VAULT):
        for fn in fns:
            f = Path(dp) / fn; rel = f.relative_to(VAULT).as_posix()
            try: out[rel] = f.stat().st_mtime
            except OSError: pass
    return out


def _push(before):
    """/tmp → the database: every file that is new, changed or gone since `before`"""
    now = _walk(); stmts = []
    for rel, m in now.items():
        if before.get(rel) != m or _local.get(rel) != m:
            data = (VAULT / rel).read_bytes()
            stmts.append(('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', (rel, data, m, len(data)))); _local[rel] = m
    for rel in before:
        if rel not in now: stmts.append(('DELETE FROM morrow_fs WHERE path=?', (rel,))); _local.pop(rel, None)
    for i in range(0, len(stmts), 40): _db(stmts[i:i + 40])


# ───────────────────────── Docs: the same sync as the desktop ─────────────────────────
def _origin():
    return os.environ.get('CURIO_ORIGIN') or ('https://' + os.environ['VERCEL_PROJECT_PRODUCTION_URL'] if os.environ.get('VERCEL_PROJECT_PRODUCTION_URL') else '')


class _Con:
    """morrow_sync wants a sqlite connection it can commit and close: here it is the Docs copy of this call"""
    def __init__(self, c): self.raw = c
    def execute(self, *a): return self.raw.execute(*a)
    def executemany(self, *a): return self.raw.executemany(*a)
    def commit(self): pass
    def close(self): pass


def _sync(force=False):
    """Morrow (the vault) ↔ Docs, both ways. → number of Docs changes taken from Morrow"""
    import docs_mirror, morrow_sync, pages
    if not (VAULT / '.morrow' / 'workspace.json').exists(): return 0
    origin = _origin()

    class WebMirror(docs_mirror.Mirror):
        def _file(self, url, name=''):                       # pictures stay on Curio Web: Morrow shows them from there
            m = re.search(r'(?:pages/files/|/api/file/)([\w.-]+)', (url or '').split('?')[0])
            return f'{origin}/api/file/{m.group(1)}' if m else None

    class WebSync(morrow_sync.Sync):
        def _docs_url(self, p, st):                           # a picture added in Morrow on the web → Docs' files
            key = f'{p.relative_to(self.vault).as_posix()}|{p.stat().st_size}'
            fid = st['att'].get(key)
            if not fid:
                fid = f'{uuid.uuid4().hex[:12]}{p.suffix.lower()}'; data = p.read_bytes()
                pages.direct([('INSERT OR REPLACE INTO files (id, name, mime, data, size, created) VALUES (?,?,?,?,?,?)',
                               (fid, p.name, mimetypes.guess_type(p.name)[0] or 'application/octet-stream', data, len(data), time.time()))])
                st['att'][key] = fid
            return '/api/file/' + fid

    def go(c):
        pages._schema(c)
        stamp = lambda: float(c.execute('SELECT MAX(m) FROM (SELECT MAX(updated) m FROM docs UNION ALL SELECT MAX(updated) FROM dbs)').fetchone()[0] or 0)
        s = WebSync(VAULT, ROOT / 'none.db', ROOT / 'files', VAULT / STATE, connect=lambda: _Con(c), docs_stamp=stamp, mirror_cls=WebMirror)
        got, _res = s.run(force=force)
        if got and origin:                                     # links Morrow had as https://…/api/file/x stay short in Docs
            for r in c.execute("SELECT id, content FROM docs WHERE content LIKE ?", (f'%{origin}/api/file/%',)).fetchall():
                c.execute('UPDATE docs SET content=? WHERE id=?', (r['content'].replace(origin + '/api/file/', '/api/file/'), r['id']))
        return got
    return pages.BOOK.run(go)


def _docs_rev():
    try: return _db([("SELECT rev FROM _rev WHERE name='pages'", ())])[0].rows[0][0]
    except Exception: return None


_CUT = [None, 0.0]


def _cut():
    """has Morrow been cut from Docs (vault_web.cut)? asked at most every 30 s"""
    if _CUT[0] or time.time() - _CUT[1] < 30: return bool(_CUT[0])
    _CUT[1] = time.time()
    try:
        import ai; _CUT[0] = (ai.kv_get('morrow_docs_cut') or {}).get('at')
    except Exception: pass
    return bool(_CUT[0])


def _round(force=False):
    """bring /tmp up to date, run the sync when Docs or the vault changed, save what changed"""
    _pull(); before = _walk()
    if _cut():                                         # 10.96: after the cut Morrow is on its own — no Docs any more
        _round.dirty = False; _push(before); return
    rev = _docs_rev()
    if force or rev != _last_docs_rev[0] or getattr(_round, 'dirty', False):
        try: _sync(force=force)
        except tdb.Conflict: pass
        _last_docs_rev[0] = _docs_rev(); _round.dirty = False
    _push(before)


# ───────────────────────── Morrow's calls ─────────────────────────
def _resolve(rel):
    rel = (rel or '').replace('\\', '/').lstrip('/')
    p = (VAULT / rel).resolve()
    if p != VAULT.resolve() and VAULT.resolve() not in p.parents: raise ValueError('That path is outside the vault.')
    return p


HOME_PATH = '/Curio Web'


def _state():
    return {'current': HOME_PATH if (VAULT / '.morrow' / 'vault.json').exists() else None, 'recent': [{'path': HOME_PATH, 'name': 'Curio', 'exists': True}]}


def _ensure():
    vj = VAULT / '.morrow' / 'vault.json'
    if not vj.exists():
        vj.parent.mkdir(parents=True, exist_ok=True); vj.write_text(json.dumps({'version': 1, 'id': secrets.token_hex(16), 'name': 'Curio'}, indent=2) + '\n', encoding='utf-8')
    return HOME_PATH


def _scan(token):
    files, folders, others, snap = [], [], [], {}
    for dp, dns, fns in os.walk(VAULT):
        d = Path(dp)
        for dn in list(dns):
            rel = (d / dn).relative_to(VAULT).as_posix()
            if _hidden(rel): dns.remove(dn); continue
            try: folders.append({'path': rel, 'mtime': _ms((d / dn).stat().st_mtime), 'empty': not any((d / dn).iterdir())})
            except OSError: pass
        for fn in fns:
            f = d / fn; rel = f.relative_to(VAULT).as_posix()
            if _hidden(rel): continue
            st = f.stat(); snap[rel] = st.st_mtime
            if _is_page(rel) and st.st_size <= MAX_TEXT:
                files.append({'path': rel, 'text': f.read_bytes().decode('utf-8', 'replace'), 'mtime': _ms(st.st_mtime), 'birthtime': _ms(st.st_mtime)})
            else: others.append(rel)
    _snaps[token] = snap
    have = set(others)                                    # 10.96f: pictures kept in Curio's file store show as vault files
    for f in files:
        for fid in _BARE.findall(f['text']):
            rel = 'attachments/' + fid
            if rel not in have: others.append(rel); have.add(rel)

    def js(rel):
        try: return json.loads((VAULT / rel).read_text(encoding='utf-8'))
        except Exception: return None
    return {'files': files, 'folders': folders, 'others': others, 'registry': js('.morrow/workspace.json'), 'recent': js('.morrow/recent.json')}


def _changes(token):
    now = {k: v for k, v in _walk().items() if not _hidden(k)}; old = _snaps.get(token)
    _snaps[token] = now
    if old is None: return []
    out = []
    for rel, m in now.items():
        if old.get(rel) == m: continue
        f = VAULT / rel
        if not _is_page(rel): out.append({'path': rel, 'text': '', 'mtime': _ms(m), 'birthtime': _ms(m), 'other': True})
        else: out.append({'path': rel, 'text': f.read_bytes().decode('utf-8', 'replace'), 'mtime': _ms(m), 'birthtime': _ms(m)})
    for rel in old:
        if rel not in now: out.append({'path': rel, 'text': None, 'mtime': _ms(time.time()), 'birthtime': 0, 'dir': not _is_page(rel), 'other': not _is_page(rel)})
    return out


def _apply(ops):
    res = []
    for op in ops if isinstance(ops, list) else []:
        try: r = _one(op)
        except Exception as e: r = {'ok': False, 'code': 'error', 'message': str(e)}
        res.append(r)
        if not r.get('ok'): break
    return res


def _one(op):
    kind = op.get('op')
    if kind == 'write':
        p = _resolve(op['path'])
        if 'expect' in op:
            cur = p.read_bytes().decode('utf-8', 'replace') if p.exists() else None
            if cur != op['expect']: return {'ok': False, 'code': 'conflict', 'message': f'{op["path"]} changed.', 'current': cur}
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes((op.get('text') or '').encode('utf-8')); return {'ok': True}
    if kind == 'rename':
        a, b = _resolve(op['from']), _resolve(op['to'])
        if not a.exists(): return {'ok': True} if op.get('optional') else {'ok': False, 'code': 'error', 'message': f'{op["from"]} is missing.'}
        if str(a).lower() != str(b).lower() and b.exists(): return {'ok': False, 'code': 'exists', 'message': f'{op["to"]} already exists.'}
        b.parent.mkdir(parents=True, exist_ok=True); os.replace(a, b); return {'ok': True}
    if kind == 'remove':
        p = _resolve(op['path'])
        if not p.exists(): return {'ok': True}
        keep = VAULT / '.morrow' / 'deleted' / f'{_ms(time.time())}-{p.name}'; keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(keep)); return {'ok': True}
    if kind == 'delete':
        if not op.get('path', '').startswith('.morrow/'): return {'ok': False, 'code': 'error', 'message': 'Only Morrow files can be deleted.'}
        try: _resolve(op['path']).unlink()
        except FileNotFoundError: pass
        return {'ok': True}
    if kind == 'rmdir':
        try: _resolve(op['path']).rmdir()
        except OSError: pass
        return {'ok': True}
    return {'ok': False, 'code': 'error', 'message': 'Unknown operation.'}


def _identity():
    f = VAULT / '.morrow' / 'vault.json'
    try: raw = json.loads(f.read_text(encoding='utf-8'))
    except Exception: raw = {}
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', str(raw.get('id') or '')):
        raw = dict(raw, version=1, id=secrets.token_hex(16)); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(raw, indent=2) + '\n', encoding='utf-8')
    return {'id': raw['id'], 'name': raw.get('name') or 'Curio'}


def call(name, args, token, body=None, query=None):
    """one call from Morrow → (value, raw bytes or None, content type)"""
    with _lock:
        writes = name in ('vault_apply', 'vault_create_default', 'vault_create_file', 'vault_replace_file', 'vault_rename', 'vault_identity')
        if name in ('vault_scan', 'vault_changes', 'vault_open') or writes: _round()
        else: _pull()
        before = _walk() if writes else None
        a = args or {}
        if name == 'vault_state': out = _state()
        elif name == 'vault_create_default': out = _ensure()
        elif name in ('vault_choose', 'vault_forget', 'vault_reveal', 'vault_open_file', 'show_backups', 'write_backup'): out = None
        elif name == 'vault_select': _ensure(); out = {'ok': True}
        elif name == 'vault_open': out = {'ok': True, 'root': _ensure()}
        elif name == 'vault_scan': out = _scan(token)
        elif name == 'vault_changes': out = _changes(token)
        elif name == 'vault_apply': out = _apply(a.get('ops'))
        elif name == 'vault_read_text':
            p = _resolve(a.get('path') or ''); out = p.read_bytes().decode('utf-8', 'replace') if p.is_file() else None
        elif name == 'vault_exists': out = _resolve(a.get('path') or '').exists()
        elif name == 'vault_list':
            base = _resolve(a.get('path') or ''); out = []
            for dp, dns, fns in os.walk(base) if base.is_dir() else []:
                for fn in fns:
                    f = Path(dp) / fn; out.append({'path': f.relative_to(VAULT).as_posix(), 'size': f.stat().st_size, 'mtime': _ms(f.stat().st_mtime)})
        elif name == 'vault_manifest':
            out = {rel: hashlib.sha256((VAULT / rel).read_bytes()).hexdigest() for rel in _walk()}
        elif name == 'vault_identity': out = _identity()
        elif name == 'vault_rename':
            _identity(); f = VAULT / '.morrow' / 'vault.json'; raw = json.loads(f.read_text(encoding='utf-8'))
            nm = (a.get('name') or '').strip()[:80]
            if nm: raw['name'] = nm
            else: raw.pop('name', None)
            f.write_text(json.dumps(raw, indent=2) + '\n', encoding='utf-8'); out = {'name': raw.get('name') or 'Curio'}
        elif name == 'vault_read_bytes':
            p = _resolve((query or {}).get('path') or '')
            if p.is_file(): return None, p.read_bytes(), 'application/octet-stream'
            data, mime = _store_file((query or {}).get('path') or ''); return None, data, mime or 'application/octet-stream'
        elif name in ('vault_create_file', 'vault_replace_file'):
            p = _resolve((query or {}).get('path') or '')
            if name == 'vault_create_file' and p.exists(): raise ValueError('A file with that name already exists.')
            if name == 'vault_replace_file' and not p.is_file(): raise ValueError('The file is no longer there.')
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(body or b''); out = True
        elif name == 'copy_text': out = False
        elif name == 'open_external': out = None
        elif name == 'fetch_page_head': out = ''
        else: raise ValueError(f'Morrow on the web cannot do “{name}” yet.')
        if writes:
            _round.dirty = True
            _push(before)                                    # what Morrow wrote is saved first…
            try: _round()                                    # …then it goes into Docs (and Docs' answer comes back)
            except Exception: pass
        return out, None, None


_BARE = re.compile(r'!?\[[^\]\n]*\]\(([0-9a-f]{12}\.[A-Za-z0-9]{2,5})\)')   # pictures and other files (videos)


def _store_file(rel):
    """attachments/<id> that is not in the vault → the picture from Curio's file store (the same as /api/file/<id>)"""
    m = re.fullmatch(r'attachments/([0-9a-f]{12}\.[A-Za-z0-9]{2,5})', (rel or '').strip('/'))
    if not m: return None, None
    import r2, urllib.request
    mime, data, rkey = r2.lookup(m.group(1))
    if data is None and rkey and r2.on():
        try:
            with urllib.request.urlopen(urllib.request.Request(r2.read_url(rkey), headers={'User-Agent': 'Curio'}), timeout=60) as r: data = r.read()
        except Exception: data = None
    if isinstance(data, str): data = data.encode('latin-1', 'ignore')
    elif data is not None and not isinstance(data, bytes): data = bytes(data)
    return data, mime or mimetypes.guess_type(m.group(1))[0]


def file(rel):
    """/curio/file/vault/<path> — a picture in the vault (or, 10.96f, in Curio's file store under attachments/<id>)"""
    with _lock:
        _pull(); p = _resolve(rel)
        if not p.is_file():
            data, mime = _store_file(rel)
            return (data, mime or 'application/octet-stream') if data else (None, None)
        return p.read_bytes(), mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
