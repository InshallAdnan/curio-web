"""Curio Web 10.96 — Morrow (the main app) for the web's own features: Ask AI, WhatsApp, the Coach, Home.

After the cut (vault_web.cut) Docs is a separate empty app, so these features read and write Morrow's pages here
instead (Curio Web's Morrow vault, table morrow_fs — the PCs get every change through vault_sync.py).
A page is a Markdown file; its title is the front matter's title or the file name; a database is a page with
`kind: "database"` whose rows are the pages in the folder of the same name (row values are front matter lines)."""
import json, re, time

import morrow_web as MW

_CACHE = {'sig': None, 'pages': []}
_BAD = re.compile(r'[\\/:*?"<>|#^\[\]]')


def cut():
    import ai
    try: d = ai.kv_get('morrow_docs_cut') or {}
    except Exception: return False
    return bool(d.get('at'))


def _b(d): return d if isinstance(d, (bytes, bytearray)) else (d or '').encode('utf-8')


def split(t):
    if t.startswith('---\n'):
        i = t.find('\n---', 4)
        if i > -1: return t[4:i], t[i + 4:].lstrip('\n')
    return '', t


def front(fm):
    """front matter → {key: value} (values as JSON when they look like it, else plain text)"""
    out = {}
    for line in fm.splitlines():
        if not line or line.startswith((' ', '\t', '#')) or ':' not in line: continue
        k, v = line.split(':', 1); v = v.strip()
        try: out[k.strip()] = json.loads(v) if v[:1] in '["{' or v in ('true', 'false') or re.fullmatch(r'-?\d+(\.\d+)?', v) else v
        except ValueError: out[k.strip()] = v.strip('"')
    return out


def _fm_line(k, v): return f'{k}: {json.dumps(v, ensure_ascii=False)}'


def plain(md):
    """Markdown → text for search / the AI (pictures and links kept short)"""
    t = re.sub(r'!\[([^\]]*)\]\([^)]*\)', r'[picture \1]', md or '')
    t = re.sub(r'!\[\[([^\]]+)\]\]', r'[\1]', t); t = re.sub(r'\[\[([^\]|]+)(\|[^\]]*)?\]\]', r'\1', t)
    t = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', t)
    return re.sub(r'\n{3,}', '\n\n', t).strip()


def _ids():
    try:
        r = MW._db([("SELECT data FROM morrow_fs WHERE path='.morrow/workspace.json'", ())])[0].rows
        return {p: v.get('id') for p, v in (json.loads(_b(r[0][0]).decode('utf-8')).get('pages') or {}).items()} if r else {}
    except Exception: return {}


def pages():
    """every Morrow page: [{path, id (#/page/… link), title, icon, where, text, props, kind, mtime}] — read once per change"""
    sig = MW._db([("SELECT COUNT(*), MAX(mtime) FROM morrow_fs WHERE path NOT LIKE '.%'", ())])[0].rows[0]
    if _CACHE['sig'] == tuple(sig) and _CACHE['pages']: return _CACHE['pages']
    rows = MW._db([("SELECT path, data, mtime FROM morrow_fs WHERE path NOT LIKE '.%' AND path LIKE '%.md'", ())])[0].rows
    ids = _ids(); titles = {}; raw = []
    for p, d, m in rows:
        if p.lower().startswith('attachments/'): continue
        fm, body = split(_b(d).decode('utf-8', 'replace')); props = front(fm)
        t = str(props.get('title') or p.rsplit('/', 1)[-1][:-3]).strip() or 'Untitled'
        titles[p[:-3]] = t; raw.append((p, props, body, float(m or 0), t))
    out = []
    for p, props, body, m, t in raw:
        parent = p.rsplit('/', 1)[0] if '/' in p else ''
        pid = ids.get(p)
        out.append({'path': p, 'id': f'#/page/{pid}' if pid else 'm:' + p, 'title': t, 'icon': str(props.get('icon') or ''),
                    'where': titles.get(parent, parent.rsplit('/', 1)[-1]) if parent else '', 'text': plain(body), 'body': body,
                    'props': {k: v for k, v in props.items() if k not in ('title', 'icon', 'cover', 'kind', 'database', 'curio_id')},
                    'kind': str(props.get('kind') or 'page'), 'mtime': m, 'journal': p.startswith('Journal/')})
    _CACHE.update(sig=tuple(sig), pages=out)
    return out


def databases():
    """database title (lower) → its page path"""
    return {p['title'].strip().lower(): p['path'] for p in pages() if p['kind'] == 'database'}


def rows(db_path):
    folder = db_path[:-3] + '/'
    return sorted([p for p in pages() if p['path'].startswith(folder) and '/' not in p['path'][len(folder):]], key=lambda p: p['mtime'])


def find_page(name):
    n = (name or '').strip().lower()
    if not n: return None
    ps = [p for p in pages() if p['kind'] != 'database']
    return next((p['path'] for p in ps if p['title'].lower() == n), None) or next((p['path'] for p in ps if n in p['title'].lower()), None)


def _free(folder, title):
    base = (_BAD.sub(' ', title or 'Untitled').strip() or 'Untitled')[:120]
    have = {r[0] for r in MW._db([('SELECT path FROM morrow_fs WHERE path LIKE ?', ((folder + '/' if folder else '') + '%',))])[0].rows}
    name, n = base, 2
    while (f'{folder}/{name}.md' if folder else f'{name}.md') in have: name = f'{base} {n}'; n += 1
    return f'{folder}/{name}.md' if folder else f'{name}.md'


def write(path, text):
    """save one page (and let Morrow on the web see it; before the cut it still goes on into Docs too)"""
    with MW._lock:
        b = text.encode('utf-8')
        MW._db([('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', (path, b, round(time.time(), 3), len(b)))])
        try: MW._round.dirty = True; MW._round()
        except Exception:
            import logging; logging.exception('vault write')
    _CACHE['sig'] = None
    return path


def read(path):
    r = MW._db([('SELECT data FROM morrow_fs WHERE path=?', (path,))])[0].rows
    return _b(r[0][0]).decode('utf-8', 'replace') if r else None


def compose(props, body, title=None):
    lines = ([_fm_line('title', title)] if title else []) + [_fm_line(k, v) for k, v in (props or {}).items() if v not in (None, '', [])]
    return ('---\n' + '\n'.join(lines) + '\n---\n\n' if lines else '') + (body or '').strip() + '\n'


def add_row(db_path, title, props=None, body=''):
    path = _free(db_path[:-3], title)
    return write(path, compose(props, body))


def create_page(parent_path, title, body=''):
    folder = parent_path[:-3] if parent_path else ''
    return write(_free(folder, title), compose({}, body))


def update(path, title=None, props=None, append=None, body=None):
    t = read(path)
    if t is None: raise ValueError('That page is not in Morrow any more.')
    fm, old = split(t); cur = {}
    for line in fm.splitlines():
        if ':' in line and not line.startswith((' ', '\t')): cur[line.split(':', 1)[0].strip()] = line
    for k, v in (props or {}).items():
        if v in (None, '', []): cur.pop(k, None)
        else: cur[k] = _fm_line(k, v)
    if title: cur['title'] = _fm_line('title', title)
    new_body = body if body is not None else old
    if append: new_body = new_body.rstrip() + '\n\n' + append.strip() + '\n'
    return write(path, ('---\n' + '\n'.join(cur.values()) + '\n---\n\n' if cur else '') + new_body.lstrip('\n'))


def blocks_md(blocks):
    """Docs blocks (what WhatsApp makes) → Markdown"""
    out = []
    for b in blocks or []:
        p = b.get('props') or {}
        if b.get('type') == 'image': out.append(f"![{p.get('name') or 'picture'}]({p.get('url')})")
        elif b.get('type') == 'file': out.append(f"[{p.get('name') or 'file'}]({p.get('url')})")
        else: out.append(''.join(x.get('text') or '' for x in (b.get('content') or []) if isinstance(x, dict)))
    return '\n\n'.join(x for x in out if x)
