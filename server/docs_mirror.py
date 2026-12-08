"""Curio 10.57 — a copy of your Curio Docs as Markdown files, for trying Morrow (Docs › Morrow · testing).
10.68: both ways now (morrow_sync.py). Pages sit at the top of the vault in the same tree as in Docs (no folder of their
own), each file starts with `curio_id: <its Docs id>`, a page that is only a database is written as a Morrow database,
and only what changed in Docs is written again (`known` = what morrow_sync knows about each file).


Curio Docs stays the main place. This writes every page, database and row into the Morrow vault, in a folder
called "From Curio Docs": pages as .md files (subpages in a folder of the same name), databases the way Morrow
keeps them (a page with kind: database, one .md file per row with its values at the top), and pictures and
videos in "From Curio Docs/attachments" (linked, not copied, where Windows allows — so they take no extra space).

One way only: Curio Docs → Morrow. "Bring my Docs in again" writes the copy afresh; a page that left Curio Docs
goes to Morrow's trash folder (.trash), it is never deleted."""
import json, logging, os, re, shutil, sqlite3, time
from datetime import datetime, timezone
from pathlib import Path

ROOT_NAME = 'From Curio Docs'
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_LOCAL = re.compile(r'(?:file:///.*?/pages/files/|(?:https?://[^/\s]+)?/api/file/)([\w.-]+)$')
_ID = re.compile(r'[^A-Za-z0-9_-]')
COLORS = {'gray', 'brown', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink', 'red'}
TYPES = {'text': 'text', 'number': 'number', 'select': 'select', 'status': 'select', 'multi_select': 'multiSelect',
         'multiselect': 'multiSelect', 'multi-select': 'multiSelect', 'date': 'date', 'created_time': 'date', 'checkbox': 'checkbox',
         'url': 'url', 'email': 'text', 'phone': 'text', 'relation': 'text', 'files': 'text'}
VIEWS = {'table', 'board', 'calendar', 'list', 'gallery', 'timeline'}


def _name(title, used):
    """a safe, unique file name for a page title (Windows rules)"""
    base = _BAD.sub(' ', (title or '').strip()) or 'Untitled'
    base = re.sub(r'\s+', ' ', base).strip(' .')[:80].strip(' .') or 'Untitled'
    if base.upper() in ('CON', 'PRN', 'AUX', 'NUL') or re.fullmatch(r'(COM|LPT)\d', base.upper()): base += ' page'
    cand, n = base, 2
    while cand.lower() in used: cand = f'{base} {n}'; n += 1
    used.add(cand.lower()); return cand


def _yaml_key(k):
    return k if re.fullmatch(r'[A-Za-z_][\w -]*', k) and not k.endswith(' ') and ':' not in k else json.dumps(k, ensure_ascii=False)


def _front(fields):
    """frontmatter as YAML (values written as JSON, which YAML reads as is)"""
    if not fields: return ''
    return '---\n' + ''.join(f'{_yaml_key(k)}: {json.dumps(v, ensure_ascii=False)}\n' for k, v in fields.items()) + '---\n\n'


class Mirror:
    def __init__(self, pages_db, files_dir, vault, known=None, con=None):
        self.db, self.files, self.vault = Path(pages_db), Path(files_dir), Path(vault)
        self.con = con                                          # 10.69: Curio Web hands its own database connection
        self.two_way = known is not None                       # 10.68: the vault's top is Docs' top
        self.old = dict(known or {}); self.known = {}           # vault file → {id, kind, h (what was written), du (Docs' updated then)}
        self.root = self.vault if self.two_way else self.vault / ROOT_NAME
        self.att = self.vault / 'attachments' if self.two_way else self.root / 'attachments'
        self.written, self.kept_files, self.wanted, self.n_pages, self.n_rows, self.n_files, self.problems = 0, 0, set(), 0, 0, 0, []

    # ── reading Curio Docs ──
    def load(self):
        c = self.con or sqlite3.connect(str(self.db)); c.row_factory = sqlite3.Row
        try:
            cols = {r[1] for r in c.execute('PRAGMA table_info(docs)')}
            self.docs = [dict(r) for r in c.execute('SELECT * FROM docs')]
            self.dbs = [dict(r) for r in c.execute('SELECT * FROM dbs')] if c.execute("SELECT 1 FROM sqlite_master WHERE name='dbs'").fetchone() else []
        finally:
            if self.con is None: c.close()
        if 'db' not in cols:
            for d in self.docs: d['db'] = None
        self.doc = {d['id']: d for d in self.docs}
        self.dbmap = {d['id']: d for d in self.dbs}
        self.paths = {}                                    # page / db id → vault path without .md

    # ── turning blocks into Markdown ──
    def _file(self, url, name=''):
        """a picture or video of Docs → its name in attachments (or None: keep the web address)"""
        url = (url or '').strip(); m = _LOCAL.search(url.split('?')[0])
        if not m: return None
        fid = m.group(1); src = self.files / fid
        if not src.is_file(): return None
        ext = Path(fid).suffix or Path(name or '').suffix or ''
        dst_name = Path(fid).stem + ext.lower()
        dst = self.att / dst_name; self.wanted.add(dst)
        try:
            if not (dst.exists() and dst.stat().st_size == src.stat().st_size):
                self.att.mkdir(parents=True, exist_ok=True)
                if dst.exists(): dst.unlink()
                try: os.link(src, dst)                      # no extra space on the same drive
                except OSError: shutil.copy2(src, dst)
                self.n_files += 1
            else: self.kept_files += 1
        except OSError as e: self.problems.append(f'{dst_name}: {e}'); return None
        return dst_name

    def inline(self, items):
        out = []
        for it in items or []:
            if isinstance(it, str): out.append(_esc(it)); continue
            t = it.get('type')
            if t == 'text': out.append(_styled(it.get('text') or '', it.get('styles') or {}))
            elif t == 'link':
                label = self.inline(it.get('content') or []) or _esc(it.get('href') or '')
                out.append(f'[{label}](<{it.get("href") or ""}>)')
            elif t in ('pageLink', 'mention', 'page'):
                pid = (it.get('props') or {}).get('pageId') or (it.get('props') or {}).get('id') or it.get('pageId')
                out.append(self._wiki(pid) or _esc((it.get('props') or {}).get('title') or 'page'))
            elif it.get('content'): out.append(self.inline(it['content']))
            elif it.get('text'): out.append(_esc(it['text']))
        return ''.join(out)

    def _wiki(self, pid, label=None):
        p = self.paths.get(pid)
        if not p: return None
        title = label or (self.doc.get(pid) or self.dbmap.get(pid) or {}).get('title') or p.split('/')[-1]
        return f'[[{p}|{title}]]' if title != p.split('/')[-1] else f'[[{p}]]'

    def blocks(self, blocks, depth=0):
        parts, prev_list = [], False
        num = 0
        for b in blocks or []:
            t = b.get('type'); pr = b.get('props') or {}; text = self.inline(b.get('content') if isinstance(b.get('content'), list) else [])
            kids = b.get('children') or []
            is_list = t in ('bulletListItem', 'numberedListItem', 'checkListItem')
            num = num + 1 if t == 'numberedListItem' else 0
            if is_list:
                mark = '- ' if t == 'bulletListItem' else f'{num}. ' if t == 'numberedListItem' else ('- [x] ' if pr.get('checked') else '- [ ] ')
                body = mark + (text or '')
                if kids:
                    sub = self.blocks(kids, depth + 1)
                    pad = ' ' * (2 if mark.startswith('- ') else len(mark))
                    body += '\n' + '\n'.join(pad + ln if ln else ln for ln in sub.split('\n'))
                parts.append(('list', body)); prev_list = True; continue
            prev_list = False
            md = None
            if t == 'paragraph': md = text
            elif t == 'heading':
                lv = max(1, min(6, int(pr.get('level') or 1)))
                if pr.get('isToggleable') and kids:
                    md = f'<details>\n<summary><h{lv}>{_html(text)}</h{lv}></summary>\n\n{self.blocks(kids)}\n\n</details>'; kids = []
                else: md = '#' * lv + ' ' + text
            elif t == 'toggleListItem':
                md = f'<details>\n<summary>{_html(text)}</summary>\n\n{self.blocks(kids)}\n\n</details>'; kids = []
            elif t == 'quote': md = '\n'.join('> ' + ln for ln in (text or '').split('\n'))
            elif t == 'callout':
                icon = pr.get('emoji') or pr.get('icon') or ''
                head = '[!note' + (f'|icon:{icon}' if icon else '') + ']'
                inner = (text + ('\n\n' + self.blocks(kids) if kids else '')).strip(); kids = []
                md = '\n'.join('> ' + ln if ln else '>' for ln in (head + '\n' + inner).split('\n'))
            elif t == 'codeBlock':
                code = ''.join(x.get('text', '') for x in b.get('content') or [] if isinstance(x, dict))
                fence = '```' + ('`' * max(0, _longest(code, '`') - 2))
                md = f'{fence}{pr.get("language") or ""}\n{code}\n{fence}'
            elif t in ('divider', 'horizontalRule'): md = '---'
            elif t == 'table': md = self._table(b)
            elif t in ('image', 'video', 'audio', 'file', 'pdf'):
                url = pr.get('url') or ''; name = pr.get('name') or ''; cap = pr.get('caption') or ''
                local = self._file(url, name)
                if t == 'image':
                    md = f'![{_alt(cap or name)}]({local or "<" + url + ">"})' if (local or url) else ''
                elif local: md = f'[{_esc(name or local)}]({local})'
                elif url: md = f'[{_esc(name or cap or url)}](<{url}>)'
                if cap and t != 'image' and md: md += f'\n\n*{_esc(cap)}*'
            elif t == 'database':
                p = self.paths.get(pr.get('dbId') or pr.get('id'))
                md = f'![[{p}]]' if p else ''
            elif t in ('pageLink', 'page', 'subpage'):
                md = self._wiki(pr.get('docId') or pr.get('pageId')) or ''
            else:
                md = text
            if md is not None: parts.append(('block', md))
            if kids: parts.append(('block', self.blocks(kids, depth)))
        out = []
        for i, (kind, md) in enumerate(parts):
            if i: out.append('\n' if kind == 'list' and parts[i - 1][0] == 'list' else '\n\n')
            out.append(md)
        return ''.join(out).strip('\n')

    def _table(self, b):
        rows = ((b.get('content') or {}).get('rows') or []) if isinstance(b.get('content'), dict) else []
        cells = []
        for r in rows:
            line = []
            for c in r.get('cells') or []:
                inner = c.get('content') if isinstance(c, dict) else c
                line.append(self.inline(inner if isinstance(inner, list) else []).replace('|', '\\|').replace('\n', '<br>'))
            cells.append(line)
        if not cells: return ''
        w = max(len(r) for r in cells); cells = [r + [''] * (w - len(r)) for r in cells]
        head, body = cells[0], cells[1:]
        return '\n'.join(['| ' + ' | '.join(head) + ' |', '|' + '---|' * w] + ['| ' + ' | '.join(r) + ' |' for r in body])

    def content(self, raw):
        try: blocks = json.loads(raw or '[]')
        except (TypeError, ValueError): return (raw or '').strip()
        if isinstance(blocks, dict): blocks = blocks.get('blocks') or blocks.get('content') or []
        return self.blocks(blocks if isinstance(blocks, list) else [])

    # ── writing the vault ──
    def _write(self, path, text, mtime=None):
        path.parent.mkdir(parents=True, exist_ok=True); self.wanted.add(path)
        try:
            if path.exists() and path.read_text(encoding='utf-8') == text: return
        except OSError: pass
        tmp = path.with_name('.morrow-tmp-curio' + str(os.getpid()))
        tmp.write_text(text, encoding='utf-8'); os.replace(tmp, path); self.written += 1
        if mtime:
            try: os.utime(path, (mtime, mtime))
            except OSError: pass

    def _db_def(self, d):
        props, ids = [], set()
        for p in json.loads(d.get('props') or '[]') or []:
            t = TYPES.get(p.get('type'))
            if not t or p.get('type') == 'title': continue
            pid = _ID.sub('', str(p.get('id') or ''))[:60] or f'p{len(props)}'
            while pid in ids: pid += 'x'
            ids.add(pid); p['_mid'] = pid
            opts = []
            for o in p.get('options') or []:
                oid = _ID.sub('', str(o.get('id') or ''))[:60] or f'o{len(opts)}'
                opts.append({'id': oid, 'name': str(o.get('name') or '')[:200], 'color': o.get('color') if o.get('color') in COLORS else 'gray'})
            props.append(({'id': pid, 'name': str(p.get('name') or 'Property')[:120], 'type': t, **({'options': opts} if t in ('select', 'multiSelect') and opts else {})}, p))
        views = []
        for i, v in enumerate(json.loads(d.get('views') or '[]') or []):
            typ = v.get('type') if v.get('type') in VIEWS else 'table'
            vid = _ID.sub('', str(v.get('id') or ''))[:60] or f'v{i}'
            gb = v.get('groupBy') or v.get('group') or v.get('group_by')
            dp = v.get('dateProp') or v.get('date') or v.get('dateBy')
            mid = {str(src.get('id')): m['id'] for m, src in props}
            view = {'id': vid, 'name': str(v.get('name') or typ.title())[:80], 'type': typ}
            if gb and str(gb) in mid: view['groupBy'] = mid[str(gb)]
            if typ == 'board' and 'groupBy' not in view:
                sel = next((m['id'] for m, _ in props if m['type'] == 'select'), None)
                if sel: view['groupBy'] = sel
            if dp and str(dp) in mid: view['dateProp'] = mid[str(dp)]
            if typ == 'calendar' and 'dateProp' not in view:
                dt = next((m['id'] for m, _ in props if m['type'] == 'date'), None)
                if dt: view['dateProp'] = dt
            hid = [mid[str(h)] for h in (v.get('hidden') or []) if str(h) in mid]
            if hid: view['hidden'] = hid
            views.append(view)
        if not views: views = [{'id': 'v0', 'name': 'Table', 'type': 'table'}]
        return props, {'properties': [m for m, _ in props], 'views': views}

    def _value(self, m, src, v, rel_titles):
        t, st = m['type'], src.get('type')
        if v is None or v == '' or v == []: return None
        opt = {str(o.get('id')): o.get('name') for o in src.get('options') or []}
        if t == 'select': return opt.get(str(v), v if isinstance(v, str) and v not in opt else None)
        if t == 'multiSelect':
            names = [opt.get(str(x), x) for x in (v if isinstance(v, list) else [v])]
            return [n for n in names if isinstance(n, str) and n] or None
        if t == 'date':
            if isinstance(v, dict): v = v.get('start')
            if isinstance(v, (int, float)): v = datetime.fromtimestamp(v, timezone.utc).strftime('%Y-%m-%d')
            return str(v)[:10] if v else None
        if t == 'checkbox': return bool(v)
        if t == 'number':
            try: return float(v) if '.' in str(v) else int(v)
            except (TypeError, ValueError): return None
        if st == 'relation':
            names = [rel_titles.get(x) for x in (v if isinstance(v, list) else [v])]
            return ', '.join(n for n in names if n) or None
        if isinstance(v, (dict, list)): return json.dumps(v, ensure_ascii=False)
        return str(v)

    def plan_paths(self):
        """every page and database gets its place first, so links inside pages can point anywhere"""
        kids = {}
        for d in self.docs:
            if d.get('db') or d.get('archived'): continue
            kids.setdefault(d.get('parent') if d.get('parent') in self.doc else None, []).append(('page', d))
        for d in self.dbs:
            kids.setdefault(d.get('parent') if d.get('parent') in self.doc else None, []).append(('db', d))
        for lst in kids.values(): lst.sort(key=lambda x: (x[1].get('sort') or x[1].get('created') or 0))
        self.kids = kids
        self.full = {}                                          # 10.68: page id → its database, when the page is just that database
        if self.two_way:
            for d in self.docs:
                if d.get('db') or d.get('archived'): continue
                try: bl = json.loads(d.get('content') or '[]')
                except (TypeError, ValueError): continue
                if not isinstance(bl, list): continue
                real = [b for b in bl if not (isinstance(b, dict) and b.get('type') == 'paragraph' and not b.get('content') and not b.get('children'))]
                if len(real) == 1 and isinstance(real[0], dict) and real[0].get('type') == 'database':
                    dbid = (real[0].get('props') or {}).get('dbId'); sub = kids.get(d['id'], [])
                    if dbid in self.dbmap and len(sub) == 1 and sub[0][1]['id'] == dbid: self.full[d['id']] = dbid
        old_by_id = {v['id']: k[:-3] for k, v in self.old.items()}

        def taken(folder):
            """names in this folder that are not Docs' (Morrow's own pages) — a Docs page does not take their place"""
            out = set(); d = self.vault / folder if folder else self.vault
            if not self.two_way or not d.is_dir(): return out
            ours = {k[:-3].lower() for k in self.old}
            for q in d.iterdir():
                if q.name.startswith('.'): continue
                stem = q.name[:-3] if q.is_file() and q.name.lower().endswith('.md') else q.name if q.is_dir() else (q.stem if q.suffix.lower() == '.canvas' else None)
                if stem is None: continue
                rel = f'{folder}/{stem}' if folder else stem
                if rel.lower() not in ours: out.add(stem.lower())
            if not folder: out.add('attachments')
            return out

        def names(items, folder):
            """each item its file name; one that already has a file under its own name keeps it (no shuffling)"""
            used = taken(folder); got = {}
            for d in items:
                was = old_by_id.get(d['id'])
                if was and was.rsplit('/', 1)[-1].lower() not in used and (was.rsplit('/', 1)[0] if '/' in was else '') == folder:
                    want = _name(d.get('title') or 'Untitled', set())
                    if was.rsplit('/', 1)[-1] == want: got[d['id']] = want; used.add(want.lower())
            for d in items:
                if d['id'] not in got: got[d['id']] = _name(d.get('title') or 'Untitled', used)
            return got

        def walk(parent, folder):
            items = kids.get(parent, []); nm = names([d for _, d in items], folder)
            for kind, d in items:
                base = nm[d['id']]; p = f'{folder}/{base}' if folder else base; self.paths[d['id']] = p
                if kind == 'page' and d['id'] in self.full:
                    dbid = self.full[d['id']]; self.paths[dbid] = p; kind, d = 'db', self.dbmap[dbid]
                if kind == 'page': walk(d['id'], p)
                else:
                    rows = self._rows(d['id']); rn = names(rows, p)
                    for r in rows: self.paths[r['id']] = f'{p}/{rn[r["id"]]}'
        walk(None, '' if self.two_way else ROOT_NAME)

    def _rows(self, dbid):
        rows = [d for d in self.docs if d.get('db') == dbid]
        rows.sort(key=lambda r: (r.get('sort') if r.get('sort') is not None else r.get('created') or 0))
        return rows

    def run(self):
        self.load(); self.plan_paths()
        stamp = time.strftime('%d %b %Y, %H:%M')
        if not self.two_way: self._write(self.vault / f'{ROOT_NAME}.md', _front({'icon': '📂'}) +
                    f'> [!info] A copy of your Curio Docs\n> Made {stamp}. Curio Docs is still the main place — changes made here are **not** '
                    f'sent back. It updates by itself when Docs change (or press “Update from Docs now” in Curio).\n')
        for d in self.docs:
            if d.get('db') or d.get('archived') or d['id'] not in self.paths or d['id'] in getattr(self, 'full', {}): continue
            if self._same(d['id'], 'page', d.get('updated')): self.n_pages += 1; continue
            fields = {'curio_id': d['id']} if self.two_way else {}
            base = self.paths[d['id']].split('/')[-1]
            if (d.get('title') or 'Untitled') != base: fields['title'] = d.get('title') or 'Untitled'
            if d.get('icon') and len(d['icon']) <= 8: fields['icon'] = d['icon']
            body = self.content(d.get('content'))
            self._put(d['id'], 'page', _front(fields) + body + '\n', d.get('updated'))
            self.n_pages += 1
        wraps = {v: k for k, v in getattr(self, 'full', {}).items()}
        for d in self.dbs:
            if d['id'] not in self.paths: continue
            props, ddef = self._db_def(d)
            wrap = self.doc.get(wraps.get(d['id'])) if d['id'] in wraps else None
            du = max(float(d.get('updated') or 0), float((wrap or {}).get('updated') or 0))
            fields = {'kind': 'database'}
            if self.two_way: fields['curio_id'] = d['id']
            title = (wrap or d).get('title') or d.get('title') or 'Untitled'; icon = (wrap or {}).get('icon') or d.get('icon')
            base = self.paths[d['id']].split('/')[-1]
            if title != base: fields['title'] = title
            if icon and len(icon) <= 8: fields['icon'] = icon
            fields['database'] = ddef
            if not self._same(d['id'], 'db', du, wrap and wrap['id']): self._put(d['id'], 'db', _front(fields), du, wrap and wrap['id'])
            rel_titles = {}
            for m, src in props:
                rdb = ((src.get('relation') or {}) if isinstance(src.get('relation'), dict) else {}).get('db')
                if src.get('type') == 'relation' and rdb: rel_titles.update({r['id']: r.get('title') or 'Untitled' for r in self._rows(rdb)})
            for r in self._rows(d['id']):
                if self._same(r['id'], 'row', r.get('updated')): self.n_rows += 1; continue
                rp = json.loads(r.get('props') or '{}') or {}
                f = {'curio_id': r['id']} if self.two_way else {}
                base = self.paths[r['id']].split('/')[-1]
                if (r.get('title') or 'Untitled') != base: f['title'] = r.get('title') or 'Untitled'
                if r.get('icon') and len(r['icon']) <= 8: f['icon'] = r['icon']
                for m, src in props:
                    val = self._value(m, src, rp.get(src.get('id')), rel_titles)
                    if src.get('type') == 'created_time' and val is None and r.get('created'):
                        val = datetime.fromtimestamp(r['created']).strftime('%Y-%m-%d')
                    if val is not None: f[m['name']] = val
                self._put(r['id'], 'row', _front(f) + self.content(r.get('content')) + '\n', r.get('updated'))
                self.n_rows += 1
        self._sweep()
        return {'pages': self.n_pages, 'rows': self.n_rows, 'databases': len([d for d in self.dbs if d['id'] in self.paths]),
                'files': self.n_files + self.kept_files, 'changed': self.written, 'problems': self.problems[:20], 'gone': self.gone}

    # ── 10.68: what morrow_sync knows ──
    def _same(self, did, kind, du, wrap=None):
        """unchanged in Docs since it was last written (or taken in from Morrow) → the file stays as Morrow has it"""
        if not self.two_way: return False
        rel = self.paths[did] + '.md'; v = self.old.get(rel)
        if not v or v.get('id') != did or abs(float(v.get('du') or 0) - float(du or 0)) > 1e-6 or not (self.vault / rel).is_file(): return False
        self.known[rel] = dict(v); self.wanted.add(self.vault / rel); return True

    def _put(self, did, kind, text, du, wrap=None):
        rel = self.paths[did] + '.md'
        if self.two_way:                                        # renamed / moved in Docs → the file moves (not a new file + trash)
            was = next((k for k, v in self.old.items() if v.get('id') == did and k != rel), None)
            if was and (self.vault / was).is_file() and not (self.vault / rel).exists():
                try: (self.vault / rel).parent.mkdir(parents=True, exist_ok=True); os.replace(self.vault / was, self.vault / rel)
                except OSError: pass
            if (self.vault / rel).is_file() and kind != 'row':      # what Morrow added at the top (tags, cover…) stays
                try:
                    import morrow_sync as MS
                    old, _ = MS.split_front((self.vault / rel).read_text(encoding='utf-8')); new, body = MS.split_front(text)
                    extra = {k: v for k, v in old.items() if k not in new and k not in ('title', 'icon', 'kind', 'database', 'curio_id')}
                    if extra: text = _front({**new, **extra}) + body
                except Exception: pass
        self._write(self.vault / rel, text, du)
        if self.two_way:
            import hashlib
            self.known[rel] = {'id': did, 'kind': kind, 'h': hashlib.sha1(text.encode('utf-8')).hexdigest(), 'du': float(du or 0), **({'wrap': wrap} if wrap else {})}

    def _sweep(self):
        if self.two_way: return self._sweep_known()
        """pages that left Curio Docs go to Morrow's trash (never deleted). 10.67: each page goes straight into
        Morrow's trash folder, so Morrow shows it in Trash and not in Pages"""
        self.gone = 0
        if not self.root.exists(): return
        tr = self.vault / '.trash'; moved = {}
        self._tidy_trash(tr)
        for p in sorted(self.root.rglob('*'), key=lambda x: -len(x.parts)):
            if p.is_file() and p not in self.wanted and not p.name.startswith('.'):
                if p.parent == self.att: continue               # pictures stay (a page may come back)
                rel = p.relative_to(self.root); top = rel.parts[0]
                if top not in moved: moved[top] = _free(tr / top)
                dst = moved[top] / Path(*rel.parts[1:]) if len(rel.parts) > 1 else moved[top]
                dst.parent.mkdir(parents=True, exist_ok=True)
                try: shutil.move(str(p), str(dst)); self.gone += 1
                except OSError: pass
            elif p.is_dir() and p != self.att:
                try: p.rmdir()                                  # only empty folders
                except OSError: pass

    def _sweep_known(self):
        """10.68: files this sync wrote earlier that Docs no longer has (or that moved) go to Morrow's trash — Morrow's own files are never touched"""
        self.gone = 0; tr = self.vault / '.trash'
        for rel in sorted(set(self.old) - set(self.known), key=lambda r: -r.count('/')):
            p = self.vault / rel
            if not p.is_file(): continue
            try:
                dst = _free(tr / rel); dst.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(p), str(dst)); self.gone += 1
            except OSError: pass
        for rel in sorted(self.old, key=lambda r: -r.count('/')):        # folders a moved / renamed page left empty
            folder = self.vault / rel[:-3]
            if folder.is_dir() and rel not in self.known:
                try: folder.rmdir()
                except OSError: pass

    @staticmethod
    def _tidy_trash(tr):
        """10.67: the older "From Curio Docs (removed …)" holders showed up in Pages — their pages go into the trash itself"""
        if not tr.exists(): return
        for holder in list(tr.glob('From Curio Docs (removed *')):
            if not holder.is_dir(): continue
            for child in list(holder.iterdir()):
                try: shutil.move(str(child), str(_free(tr / child.name)))
                except OSError: pass
            try: holder.rmdir()
            except OSError: pass


def _free(p):
    """a name in the trash nobody uses yet: X, X (2), X (3)…"""
    if not p.exists(): return p
    stem, suf = (p.stem, p.suffix) if p.is_file() else (p.name, '')
    for n in range(2, 999):
        q = p.with_name(f'{stem} ({n}){suf}')
        if not q.exists(): return q
    return p


def _esc(s):
    return re.sub(r'([\\`*_\[\]<>])', r'\\\1', s)


def _html(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;') if '<' in s or '>' in s else s


def _alt(s):
    return re.sub(r'[\[\]|]', '', s or '')


def _longest(text, ch):
    best = cur = 0
    for c in text:
        cur = cur + 1 if c == ch else 0; best = max(best, cur)
    return best


def _styled(text, st):
    if not text: return ''
    s = _esc(text) if not st.get('code') else text
    if st.get('code'): s = '`' + s.replace('`', 'ˋ') + '`'
    lead = len(s) - len(s.lstrip()); trail = len(s) - len(s.rstrip()); core = s.strip()
    if not core: return s
    if st.get('bold'): core = f'**{core}**'
    if st.get('italic'): core = f'*{core}*'
    if st.get('strike'): core = f'~~{core}~~'
    if st.get('underline'): core = f'<u>{core}</u>'
    if st.get('backgroundColor') and st['backgroundColor'] != 'default': core = f'=={core}=='
    return s[:lead] + core + (s[len(s) - trail:] if trail else '')


def mirror(pages_db, files_dir, vault):
    try: return Mirror(pages_db, files_dir, vault).run()
    except Exception as e:
        logging.exception('docs mirror'); return {'error': f'{type(e).__name__}: {e}'}
