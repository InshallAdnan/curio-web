"""Curio 10.68 — Morrow ↔ Curio Docs, both ways, by itself.

Morrow keeps every page as a Markdown file in its folder (the vault); Curio Docs keeps pages in pages.db, which goes to
Curio Web (live_sync.py). This keeps the two the same:
  • Docs → Morrow: every Docs page, database and row is a file in the vault, in the same tree as in Docs (no extra
    folder). docs_mirror.py writes them; only what changed in Docs is written again.
  • Morrow → Docs: a page, row or database you add, change, rename, move or put in the trash in Morrow (or an AI that
    edits the files) goes into Docs a few seconds later — and from Docs to Curio Web like any Docs change.
  • Each file carries `curio_id: …` at the top, so a page keeps its place in Docs when it is renamed or moved.
  • "Welcome to Morrow" (Morrow's own guide) stays only in Morrow.
  • Nothing is deleted for good: a page trashed in Morrow goes to Docs › Trash; a page edited in Morrow first leaves its
    old text in Docs › Page history ("Before a Morrow edit"); files Curio takes away go to Morrow's trash folder.
State: <data>/morrow/docs_sync.json (which file is which Docs page, and what was last written)."""
import hashlib, json, logging, os, re, shutil, threading, time, uuid
from pathlib import Path

MORROW_ONLY = {'welcome to morrow'}            # names at the top of the vault that stay only in Morrow
OLD_ROOT = 'From Curio Docs'                   # 10.57–10.67 kept the copy in this folder
VIDEO = {'.mp4', '.webm', '.mov', '.m4v', '.mkv', '.avi'}
AUDIO = {'.mp3', '.wav', '.m4a', '.ogg', '.flac', '.aac'}
IMAGE = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.avif', '.bmp'}
BACK_TYPES = {'text': 'text', 'number': 'number', 'select': 'select', 'multiSelect': 'multi_select', 'date': 'date',
              'checkbox': 'checkbox', 'url': 'url'}
MAX_REMOVE = 25                                # more than this vanishing at once looks like an accident — not passed on

_lock = threading.RLock()
_wake = threading.Event()
_status = {'last': 0.0, 'msg': '', 'err': ''}


def sha(text): return hashlib.sha1(text.encode('utf-8')).hexdigest()


# ───────────────────────── a small YAML reader (what Morrow and Curio write at the top of a file) ─────────────────────────
def _scalar(v):
    v = v.strip()
    if v == '' or v in ('~', 'null', 'Null', 'NULL'): return None
    if v in ('true', 'True', 'TRUE'): return True
    if v in ('false', 'False', 'FALSE'): return False
    if v[:1] in '"[{':
        try: return json.loads(v)
        except ValueError:
            if v[:1] == '[' and v.endswith(']'): return [_scalar(x) for x in v[1:-1].split(',') if x.strip()]
    if v[:1] == "'" and v.endswith("'") and len(v) > 1: return v[1:-1].replace("''", "'")
    if re.fullmatch(r'-?\d+', v): return int(v)
    if re.fullmatch(r'-?\d+\.\d+', v): return float(v)
    return re.sub(r'\s+#.*$', '', v)


def _ind(s): return len(s) - len(s.lstrip(' '))


def _yaml_block(lines, i, ind):
    """lines[i:] at indent `ind` → (value, next i)"""
    while i < len(lines) and not lines[i].strip(): i += 1
    if i >= len(lines): return None, i
    if lines[i].lstrip().startswith('- ') or lines[i].strip() == '-':
        out = []
        while i < len(lines):
            ln = lines[i]
            if not ln.strip(): i += 1; continue
            if _ind(ln) != ind or not (ln.lstrip().startswith('- ') or ln.strip() == '-'): break
            rest = ln.lstrip()[2:] if ln.strip() != '-' else ''
            if not rest.strip():
                val, i = _yaml_block(lines, i + 1, ind + 2); out.append(val); continue
            if re.match(r'^[^"\'\[{][^:]*:(\s|$)', rest) or re.match(r'^"[^"]*":(\s|$)', rest):
                sub = [' ' * (ind + 2) + rest]; i += 1
                while i < len(lines) and (not lines[i].strip() or _ind(lines[i]) > ind): sub.append(lines[i]); i += 1
                val, _ = _yaml_block(sub, 0, ind + 2); out.append(val); continue
            out.append(_scalar(rest)); i += 1
        return out, i
    out = {}
    while i < len(lines):
        ln = lines[i]
        if not ln.strip() or ln.lstrip().startswith('#'): i += 1; continue
        if _ind(ln) < ind: break
        if _ind(ln) > ind: i += 1; continue
        m = re.match(r'^\s*("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^:]+?)\s*:(?:\s+(.*))?$', ln)
        if not m: i += 1; continue
        k = m.group(1)
        if k[:1] == '"':
            try: k = json.loads(k)
            except ValueError: k = k.strip('"')
        elif k[:1] == "'": k = k[1:-1]
        v = (m.group(2) or '').rstrip()
        if v in ('|', '|-', '|+', '>', '>-', '>+'):
            i += 1; buf = []
            while i < len(lines) and (not lines[i].strip() or _ind(lines[i]) > ind): buf.append(lines[i]); i += 1
            base = min((_ind(x) for x in buf if x.strip()), default=0)
            txt = '\n'.join(x[base:] for x in buf).rstrip('\n')
            out[k] = txt if v.startswith('|') else re.sub(r'(?<!\n)\n(?!\n)', ' ', txt); continue
        if v == '':
            j = i + 1
            while j < len(lines) and not lines[j].strip(): j += 1
            if j < len(lines) and (_ind(lines[j]) > ind or (_ind(lines[j]) == ind and lines[j].lstrip().startswith('- '))):
                val, i = _yaml_block(lines, j, _ind(lines[j])); out[k] = val; continue
            out[k] = None; i += 1; continue
        out[k] = _scalar(v); i += 1
    return out, i


def split_front(text):
    """→ (frontmatter dict, body)"""
    t = text.replace('\r\n', '\n')
    if t.startswith('﻿'): t = t[1:]
    if not t.startswith('---\n'): return {}, t
    end = t.find('\n---', 4)
    while end != -1 and t[end + 4:end + 5] not in ('\n', ''): end = t.find('\n---', end + 4)
    if end == -1: return {}, t
    try: data, _ = _yaml_block(t[4:end].split('\n'), 0, 0)
    except Exception: data = {}
    body = t[end + 4:]
    return (data if isinstance(data, dict) else {}), body[1:] if body.startswith('\n') else body


# ───────────────────────── Markdown → Docs blocks ─────────────────────────
_INL = re.compile(r'\\([\\`*_\[\]<>~=#|!-])|(`+)(.+?)\2|\[\[([^\]]+)\]\]|!?\[((?:[^\[\]]|\[[^\]]*\])*)\]\((<[^>]*>|[^)\s]*)(?:\s+"[^"]*")?\)'
                  r'|\*\*(.+?)\*\*|__(.+?)__|~~(.+?)~~|==(.+?)==|<u>(.+?)</u>|(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\*)|(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])'
                  r'|(https?://[^\s<>()]+[^\s<>().,;:!?\'"])', re.S)


def inline(s, st=None, ctx=None):
    st = dict(st or {}); out = []

    def add(text, sty):
        if not text: return
        if out and out[-1].get('type') == 'text' and out[-1].get('styles', {}) == sty: out[-1]['text'] += text
        else: out.append({'type': 'text', 'text': text, 'styles': dict(sty)})
    pos = 0
    for m in _INL.finditer(s or ''):
        add((s or '')[pos:m.start()], st); pos = m.end()
        g = m.groups()
        if g[0] is not None: add(g[0], st)
        elif g[1] is not None: add(g[2], {**st, 'code': True})
        elif g[3] is not None:                                         # [[path|label]] inside text → its name
            target, _, label = g[3].partition('|'); add(label or target.split('/')[-1], st)
        elif g[4] is not None or g[5] is not None:
            href = (g[5] or '').strip('<>')
            kids = inline(g[4] or href, st, ctx) or [{'type': 'text', 'text': href, 'styles': dict(st)}]
            if m.group(0).startswith('!'): add(g[4] or href, st)
            else: out.append({'type': 'link', 'href': href, 'content': kids})
        elif g[6] is not None or g[7] is not None: out += inline(g[6] or g[7], {**st, 'bold': True}, ctx)
        elif g[8] is not None: out += inline(g[8], {**st, 'strike': True}, ctx)
        elif g[9] is not None: out += inline(g[9], {**st, 'backgroundColor': 'yellow'}, ctx)
        elif g[10] is not None: out += inline(g[10], {**st, 'underline': True}, ctx)
        elif g[11] is not None or g[12] is not None: out += inline(g[11] or g[12], {**st, 'italic': True}, ctx)
        elif g[13] is not None: out.append({'type': 'link', 'href': g[13], 'content': [{'type': 'text', 'text': g[13], 'styles': dict(st)}]})
    add((s or '')[pos:], st)
    for it in out:                                                     # tidy: no empty style dicts noise
        if it.get('type') == 'text' and not it['styles']: it['styles'] = {}
    return out


_LIST = re.compile(r'^(\s*)([-*+]|\d{1,9}[.)])\s+(?:\[([ xX])\]\s+)?(.*)$')
_FENCE = re.compile(r'^\s*(`{3,}|~{3,})\s*([\w+#.-]*)\s*$')
_HEAD = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
_HR = re.compile(r'^\s*([-*_])(\s*\1){2,}\s*$')
_IMGLINE = re.compile(r'^\s*!\[([^\]]*)\]\((<[^>]*>|[^)\s]+)(?:\s+"[^"]*")?\)\s*$')
_LINKLINE = re.compile(r'^\s*\[([^\]]*)\]\((<[^>]*>|[^)\s]+)\)\s*$')
_EMBED = re.compile(r'^\s*!\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]\s*$')
_WIKILINE = re.compile(r'^\s*\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]\s*$')
_CALLOUT = re.compile(r'^\[!(\w+)\]([-+]?)(?:\|icon:([^\]]*))?\]?\s*(.*)$')


def _unesc(s): return re.sub(r'\\([\\`*_\[\]<>~=#|!-])', r'\1', s or '')


class Md:
    """Markdown (as Morrow writes it, and as docs_mirror writes it) → Docs (BlockNote) blocks"""
    def __init__(self, ctx):
        self.ctx = ctx                                                  # .resolve_page(target) → (kind, id) | None, .media(src) → (type, url, name) | None

    def parse(self, body):
        """→ [(block, source text)] at the top level"""
        return self._lines(body.replace('\r\n', '\n').split('\n'))

    def blocks(self, body): return [b for b, _ in self.parse(body)]

    def _lines(self, L):
        out, i = [], 0
        while i < len(L):
            ln = L[i]
            if not ln.strip(): i += 1; continue
            j, blk = self._one(L, i)
            src = '\n'.join(x.rstrip() for x in L[i:j]).strip('\n')
            if blk is not None:
                for b in (blk if isinstance(blk, list) else [blk]): out.append((b, src))
            i = max(j, i + 1)
        return out

    def _para_end(self, L, i):
        j = i + 1
        while j < len(L) and L[j].strip() and not (_FENCE.match(L[j]) or _HEAD.match(L[j]) or _LIST.match(L[j]) or L[j].lstrip().startswith('>')
                                                   or L[j].strip().startswith('<details') or _HR.match(L[j]) or _IMGLINE.match(L[j]) or _EMBED.match(L[j])
                                                   or (L[j].lstrip().startswith('|') and j + 1 < len(L) and re.match(r'^\s*\|?\s*:?-{2,}', L[j + 1] or ''))):
            j += 1
        return j

    def _one(self, L, i):
        ln = L[i]; s = ln.strip()
        m = _FENCE.match(ln)
        if m:
            fence = m.group(1); j = i + 1; code = []
            while j < len(L) and not (L[j].strip().startswith(fence[0] * len(fence)) and set(L[j].strip()) == {fence[0]}): code.append(L[j]); j += 1
            return j + 1, {'type': 'codeBlock', 'props': {'language': m.group(2) or 'text'}, 'content': [{'type': 'text', 'text': '\n'.join(code), 'styles': {}}]}
        if s.startswith('<details'):
            depth, j = 0, i
            while j < len(L):
                depth += L[j].count('<details') - L[j].count('</details>'); j += 1
                if depth <= 0: break
            inner = '\n'.join(L[i:j])
            sm = re.search(r'<summary>(.*?)</summary>', inner, re.S)
            summ = (sm.group(1) if sm else '').strip()
            body = inner[sm.end():] if sm else inner[inner.find('>') + 1:]
            body = re.sub(r'</details>\s*$', '', body.strip())
            kids = [b for b, _ in self._lines(body.split('\n'))]
            hm = re.match(r'^<h([1-6])>(.*)</h\1>$', summ, re.S)
            text = re.sub(r'&lt;', '<', re.sub(r'&gt;', '>', re.sub(r'&amp;', '&', hm.group(2) if hm else summ)))
            if hm: return j, {'type': 'heading', 'props': {'level': min(3, int(hm.group(1))), 'isToggleable': True}, 'content': inline(text), 'children': kids}
            return j, {'type': 'toggleListItem', 'content': inline(text), 'children': kids}
        m = _HEAD.match(ln)
        if m and not ln.startswith(' ' * 4):
            return i + 1, {'type': 'heading', 'props': {'level': min(3, len(m.group(1)))}, 'content': inline(m.group(2))}
        if _HR.match(ln) and not _LIST.match(ln.replace('* * *', 'x')) or s in ('---', '***', '___'):
            return i + 1, {'type': 'divider'}
        if s.startswith('|') and i + 1 < len(L) and re.match(r'^\s*\|?\s*:?-{2,}', L[i + 1] or ''):
            rows, j = [], i
            while j < len(L) and L[j].strip().startswith('|'):
                if j != i + 1: rows.append(L[j])
                j += 1
            cells = []
            for r in rows:
                t = r.strip()
                if t.startswith('|'): t = t[1:]
                if t.endswith('|') and not t.endswith('\\|'): t = t[:-1]
                parts = re.split(r'(?<!\\)\|', t)
                cells.append({'cells': [inline(c.strip().replace('\\|', '|').replace('<br>', '\n')) for c in parts]})
            return j, {'type': 'table', 'content': {'type': 'tableContent', 'rows': cells}}
        if s.startswith('>'):
            j = i; q = []
            while j < len(L) and L[j].strip().startswith('>'): q.append(re.sub(r'^\s*>\s?', '', L[j])); j += 1
            cm = _CALLOUT.match(q[0].strip()) if q else None
            if cm:
                icon = (cm.group(3) or '').strip()
                rest = ([cm.group(4)] if cm.group(4) else []) + q[1:]
                parsed = self._lines(rest)
                first = parsed[0][0] if parsed and parsed[0][0].get('type') == 'paragraph' else None
                kids = [b for b, _ in (parsed[1:] if first else parsed)]
                blk = {'type': 'callout', 'props': ({'emoji': icon} if icon else {}), 'content': (first or {}).get('content') or []}
                if kids: blk['children'] = kids
                return j, blk
            return j, {'type': 'quote', 'content': inline('\n'.join(q).strip())}
        m = _LIST.match(ln)
        if m: return self._list(L, i)
        m = _EMBED.match(ln)
        if m:
            r = self.ctx.resolve_page(m.group(1))
            if r and r[0] == 'db': return i + 1, {'type': 'database', 'props': {'dbId': r[1]}}
            if r: return i + 1, {'type': 'pageLink', 'props': {'docId': r[1]}}
            got = self.ctx.media(m.group(1))
            if got: return i + 1, self._media(got, '')
            return i + 1, {'type': 'paragraph', 'content': inline(s)}
        m = _WIKILINE.match(ln)
        if m:
            r = self.ctx.resolve_page(m.group(1))
            if r and r[0] == 'page': return i + 1, {'type': 'pageLink', 'props': {'docId': r[1]}}
            if r and r[0] == 'db': return i + 1, {'type': 'database', 'props': {'dbId': r[1]}}
        m = _IMGLINE.match(ln)
        if m:
            got = self.ctx.media(m.group(2).strip('<>'))
            if got: return i + 1, self._media(got, _unesc(m.group(1)))
        m = _LINKLINE.match(ln)
        if m and not re.match(r'^[a-z]+:', m.group(2).strip('<>'), re.I):
            got = self.ctx.media(m.group(2).strip('<>'))
            if got and got[0] != 'image': return i + 1, self._media(got, _unesc(m.group(1)))
        j = self._para_end(L, i)
        return j, {'type': 'paragraph', 'content': inline('\n'.join(x.strip() for x in L[i:j]))}

    @staticmethod
    def _media(got, cap):
        typ, url, name = got
        p = {'url': url, 'name': name or ''}
        if cap and cap != name: p['caption'] = cap
        if typ in ('image', 'video'): p['previewWidth'] = 640
        return {'type': typ, 'props': p}

    def _list(self, L, i):
        """one list item (with what is under it) → (next line, block)"""
        m = _LIST.match(L[i]); ind = len(m.group(1)); mark = m.group(2); box = m.group(3)
        width = ind + len(mark) + 1
        j = i + 1; kids = []
        while j < len(L):
            ln = L[j]
            if not ln.strip():
                k = j + 1
                while k < len(L) and not L[k].strip(): k += 1
                if k < len(L) and _ind(L[k]) > ind and not (_LIST.match(L[k]) and _ind(L[k]) <= ind): kids.append(''); j += 1; continue
                break
            if _ind(ln) <= ind: break
            kids.append(ln); j += 1
        base = min((_ind(x) for x in kids if x.strip()), default=width)
        children = [b for b, _ in self._lines([x[base:] if x.strip() else '' for x in kids])]
        text = m.group(4)
        if box is not None: blk = {'type': 'checkListItem', 'props': {'checked': box.lower() == 'x'}, 'content': inline(text)}
        elif mark[0].isdigit(): blk = {'type': 'numberedListItem', 'content': inline(text)}
        else: blk = {'type': 'bulletListItem', 'content': inline(text)}
        if children: blk['children'] = children
        return j, blk


# ───────────────────────── the two-way sync ─────────────────────────
def _norm(s): return '\n'.join(x.rstrip() for x in (s or '').replace('\r\n', '\n').split('\n')).strip('\n')


def _words(blocks):
    return len(re.findall(r'\w+', json.dumps(blocks, ensure_ascii=False)))


def _file_url(p):
    s = Path(p).resolve().as_posix()
    return 'file:///' + s.lstrip('/')


class Sync:
    def __init__(self, vault_root, pages_db, files_dir, state_path, connect=None, docs_stamp=None, mirror_cls=None):
        self.vault, self.db, self.files, self.state_path = Path(vault_root), Path(pages_db), Path(files_dir), Path(state_path)
        # 10.69: Curio Web runs the same sync on its own database (connect), with its own change stamp and file links (mirror_cls)
        self.connect, self.docs_stamp, self.mirror_cls = connect, docs_stamp, mirror_cls

    def _stamp(self): return self.docs_stamp() if self.docs_stamp else _docs_mtime(self.db)

    def _mirror(self, known):
        import docs_mirror
        cls = self.mirror_cls or docs_mirror.Mirror
        return cls(self.db, self.files, self.vault, known=known, con=self.connect().raw if self.connect else None)

    # ── state ──
    def load(self):
        try: st = json.loads(self.state_path.read_text(encoding='utf-8'))
        except Exception: st = {}
        if st.get('vault') != str(self.vault): st = {'vault': str(self.vault), 'files': {}, 'att': {}}
        st.setdefault('files', {}); st.setdefault('att', {})
        return st

    def save(self, st):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix('.tmp'); tmp.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8'); os.replace(tmp, self.state_path)

    # ── the vault ──
    def _skip(self, rel):
        parts = rel.split('/')
        if any(p.startswith('.') for p in parts): return True
        if any(p.lower() == 'attachments' for p in parts[:-1]): return True
        top = parts[0][:-3] if len(parts) == 1 and parts[0].lower().endswith('.md') else parts[0]
        return top.lower() in MORROW_ONLY or top == OLD_ROOT

    def files_now(self):
        out = {}
        for dp, dns, fns in os.walk(self.vault):
            d = Path(dp); rd = d.relative_to(self.vault).as_posix()
            dns[:] = [x for x in dns if not x.startswith('.') and x.lower() != 'attachments' and '.morrow-tmp-' not in x]
            for fn in fns:
                if not fn.lower().endswith('.md') or '.morrow-tmp-' in fn: continue
                rel = fn if rd == '.' else f'{rd}/{fn}'
                if not self._skip(rel): out[rel] = d / fn
        return out

    def signature(self):
        n, m = 0, 0.0
        for rel, p in self.files_now().items():
            try: st = p.stat(); n += 1; m = max(m, st.st_mtime) + st.st_size * 1e-12
            except OSError: pass
        return f'{n}:{m:.6f}'

    # ── Docs ──
    def _con(self):
        if self.connect: return self.connect()
        import pages_ui as PU                                            # through Curio, so the change goes to Curio Web too
        return PU.connect()

    def _trash_has(self, cid, h=None):
        if not cid: return False
        for p in [*(self.vault / '.trash').rglob('*.md'), *(self.vault / '.morrow' / 'deleted').rglob('*.md')]:
            try:
                with open(p, encoding='utf-8') as f: head = f.read(600)
                if f'curio_id: {cid}' in head or f'curio_id: "{cid}"' in head: return True
                if h and sha(p.read_text(encoding='utf-8')) == h: return True
            except OSError: pass
        return False

    # ── Morrow → Docs ──
    def pull_in(self, st):
        """files changed in Morrow → Docs. → number of things changed in Docs"""
        mp = st['files']; now = self.files_now(); texts = {}

        def text(rel):
            if rel not in texts:
                try: texts[rel] = now[rel].read_text(encoding='utf-8')
                except (OSError, UnicodeDecodeError): texts[rel] = None
            return texts[rel]
        missing = {rel: v for rel, v in mp.items() if rel not in now}
        by_id = {v['id']: rel for rel, v in missing.items()}
        moved = set()
        for rel in sorted(set(now) - set(mp)):                          # renamed or moved in Morrow: the file still knows its page
            t = text(rel)
            if t is None: continue
            cid = str(split_front(t)[0].get('curio_id') or '')
            if not (cid and cid in by_id):                              # made in Morrow (no curio_id yet): the same text = the same page
                h = sha(t); cid = next((v['id'] for v in missing.values() if v.get('h') == h and v['id'] in by_id), '')
            if cid and cid in by_id:
                old = by_id.pop(cid); mp[rel] = mp.pop(old); missing.pop(old, None); moved.add(rel)
        changed = 0; self.mp = mp
        todo = [rel for rel in now if rel in mp and (rel in moved or (text(rel) is not None and sha(text(rel)) != mp[rel].get('h')))]
        new = sorted((rel for rel in now if rel not in mp), key=lambda r: (r.count('/'), r))
        if not todo and not new and not missing: return 0
        c = self._con()
        try:
            self.c = c
            for rel in todo:
                try: changed += self._update(rel, text(rel), moved=rel in moved)
                except Exception: logging.exception('morrow → docs: %s', rel)
            for rel in new:
                t = text(rel)
                if t is None: continue
                try: changed += self._create(rel, t)
                except Exception: logging.exception('morrow → docs (new): %s', rel)
            if missing:
                if len(missing) > MAX_REMOVE:
                    _status['err'] = f'{len(missing)} pages went missing from Morrow at once — not passed on to Docs (they stay in Docs).'
                    logging.warning('morrow sync: %s', _status['err'])
                    for rel in missing: mp.pop(rel, None)
                else:
                    for rel, v in missing.items():
                        try: changed += self._remove(rel, v)
                        except Exception: logging.exception('morrow → docs (removed): %s', rel)
                        mp.pop(rel, None)
            c.commit()
        finally: c.close(); self.c = None
        return changed

    def _resolve(self, target, from_dir=''):
        t = _unesc(target).strip().strip('/')
        if t.lower().endswith('.md'): t = t[:-3]
        for cand in ((from_dir + '/' + t) if from_dir else t, t):
            v = self.mp.get(cand + '.md')
            if v: return v['kind'] if v['kind'] in ('db',) else 'page', v['id']
        low = t.split('/')[-1].lower()
        for rel, v in self.mp.items():
            if rel[:-3].split('/')[-1].lower() == low: return ('db' if v['kind'] == 'db' else 'page'), v['id']
        return None

    def _media_for(self, page_dir, st):
        def media(src):
            src = (src or '').strip()
            if not src: return None
            if re.match(r'^https?://', src, re.I):
                ext = Path(src.split('?')[0]).suffix.lower()
                return ('video' if ext in VIDEO else 'audio' if ext in AUDIO else 'image' if ext in IMAGE else 'file'), src, ''
            from urllib.parse import unquote
            s = unquote(src.split('#')[0].split('?')[0])
            cands = [self.vault / page_dir / s, self.vault / s, self.vault / 'attachments' / Path(s).name, self.vault / page_dir / 'attachments' / Path(s).name]
            p = next((x for x in cands if x.is_file()), None)
            if p is None:
                hits = list(self.vault.rglob(Path(s).name))
                p = next((x for x in hits if x.is_file() and '.trash' not in x.parts), None)
            if p is None: return None
            ext = p.suffix.lower(); typ = 'video' if ext in VIDEO else 'audio' if ext in AUDIO else 'image' if ext in IMAGE else 'file'
            return typ, self._docs_url(p, st), p.name
        return media

    def _docs_url(self, p, st): return _file_url(self._to_docs_file(p, st))

    def _to_docs_file(self, p, st):
        """a picture in the vault → its copy in Docs' files (which go to Curio Web). Docs' own pictures are the same file."""
        mine = self.files / p.name
        try:
            if mine.is_file() and mine.stat().st_size == p.stat().st_size: return mine
        except OSError: pass
        rel = p.relative_to(self.vault).as_posix(); key = f'{rel}|{p.stat().st_size}'
        fid = st['att'].get(key)
        if fid and (self.files / fid).is_file(): return self.files / fid
        self.files.mkdir(parents=True, exist_ok=True)
        fid = f'{uuid.uuid4().hex[:12]}{p.suffix.lower()}'; shutil.copy2(p, self.files / fid); st['att'][key] = fid
        return self.files / fid

    def _blocks(self, rel, body, old_raw=None):
        """Morrow's text → Docs blocks; blocks Morrow did not touch keep everything Docs had (colours, embeds, columns…)"""
        st = self._st; page_dir = rel.rsplit('/', 1)[0] if '/' in rel else ''

        class Ctx: pass
        ctx = Ctx(); ctx.resolve_page = lambda t: self._resolve(t, page_dir); ctx.media = self._media_for(page_dir, st)
        parsed = Md(ctx).parse(body)
        try: old = json.loads(old_raw or '[]')
        except (TypeError, ValueError): old = []
        if not isinstance(old, list) or not old or self.mirror is None: return [b for b, _ in parsed]
        pool, silent = {}, {}
        prev = None
        for b in old:
            try: md = _norm(self.mirror.blocks([b]))
            except Exception: md = None
            if md: pool.setdefault(md, []).append(b); prev = b
            else: silent.setdefault(id(prev) if prev is not None else 0, []).append(b)   # things with no text (a bookmark, an embed…) ride along
        out = list(silent.get(0, []))
        for blk, src in parsed:
            hit = pool.get(_norm(src)); reused = bool(hit)
            b = hit.pop(0) if reused else blk
            out.append(b)
            if reused: out += silent.pop(id(b), [])
        return out

    def _save_version(self, did):
        r = self.c.execute('SELECT title, icon, content FROM docs WHERE id=?', (did,)).fetchone()
        if not r or not r['content']: return
        try:
            self.c.execute('INSERT INTO page_versions (doc, title, icon, content, words, ts, label) VALUES (?,?,?,?,?,?,?)',
                           (did, r['title'], r['icon'], r['content'], _words(r['content']), time.time(), 'Before a Morrow edit'))
        except Exception: logging.debug('version', exc_info=True)

    def _parent_of(self, rel):
        """→ ('root', None) | ('page', id) | ('db', id) | None (not ours)"""
        if '/' not in rel: return 'root', None
        v = self.mp.get(rel.rsplit('/', 1)[0] + '.md')
        if not v: return None
        return ('db', v['id']) if v['kind'] == 'db' else ('page', v['id'])

    def _props_back(self, dbid, fm):
        """a row's values in Morrow (by property name) → Docs values (option ids…); new options are added to the database"""
        r = self.c.execute('SELECT props FROM dbs WHERE id=?', (dbid,)).fetchone()
        if not r: return {}
        props = json.loads(r['props'] or '[]') or []; out = {}; grew = False
        low = {str(k).lower(): k for k in fm}
        for p in props:
            if p.get('type') in ('title', 'relation', 'created_time', 'rollup', 'formula', 'files', 'person', 'last_edited_time'): continue
            k = low.get(str(p.get('name') or '').lower())
            if k is None: continue
            v = fm[k]; t = p.get('type')
            if t in ('select', 'status', 'multi_select', 'multiselect', 'multi-select'):
                names = v if isinstance(v, list) else ([v] if v not in (None, '') else [])
                ids = []
                for n in names:
                    n = str(n); opt = next((o for o in p.setdefault('options', []) if str(o.get('name')) == n or str(o.get('id')) == n), None)
                    if not opt:
                        opt = {'id': uuid.uuid4().hex[:8], 'name': n, 'color': 'gray'}; p['options'].append(opt); grew = True
                    ids.append(opt['id'])
                out[p['id']] = ids if t not in ('select', 'status') else (ids[0] if ids else None)
            elif t == 'checkbox': out[p['id']] = bool(v)
            elif t == 'number':
                try: out[p['id']] = None if v in (None, '') else (float(v) if '.' in str(v) else int(v))
                except (TypeError, ValueError): pass
            elif t == 'date': out[p['id']] = {'start': str(v)[:10]} if v else None
            else: out[p['id']] = '' if v is None else (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
        if grew: self.c.execute('UPDATE dbs SET props=?, updated=? WHERE id=?', (json.dumps(props), time.time(), dbid))
        return out

    def _db_def_back(self, dbid, fm):
        """new properties / options made in Morrow → the Docs database"""
        d = fm.get('database') if isinstance(fm.get('database'), dict) else {}
        r = self.c.execute('SELECT props FROM dbs WHERE id=?', (dbid,)).fetchone()
        props = json.loads((r and r['props']) or '[]') or []
        if not any(p.get('type') == 'title' for p in props): props.insert(0, {'id': 'title', 'name': 'Name', 'type': 'title'})
        byid = {re.sub(r'[^A-Za-z0-9_-]', '', str(p.get('id') or ''))[:60]: p for p in props}
        byname = {str(p.get('name') or '').lower(): p for p in props}
        for mp in d.get('properties') or []:
            if not isinstance(mp, dict): continue
            t = BACK_TYPES.get(mp.get('type'))
            p = byid.get(str(mp.get('id') or '')) or byname.get(str(mp.get('name') or '').lower())
            if p is None:
                if not t: continue
                p = {'id': str(mp.get('id') or uuid.uuid4().hex[:8]), 'name': str(mp.get('name') or 'Property'), 'type': t}; props.append(p)
            elif mp.get('name') and p.get('type') != 'title': p['name'] = str(mp['name'])
            for o in mp.get('options') or []:
                if not isinstance(o, dict): continue
                ops = p.setdefault('options', [])
                if not any(str(x.get('id')) == str(o.get('id')) or str(x.get('name')) == str(o.get('name')) for x in ops):
                    ops.append({'id': str(o.get('id') or uuid.uuid4().hex[:8]), 'name': str(o.get('name') or ''), 'color': o.get('color') or 'gray'})
        return props

    def _title(self, rel, fm):
        t = fm.get('title')
        return str(t) if t not in (None, '') else rel.rsplit('/', 1)[-1][:-3]

    def _icon(self, fm):
        i = fm.get('icon'); return str(i) if i not in (None, '') else None

    def _update(self, rel, text, moved=False):
        v = self.mp[rel]; fm, body = split_front(text); title = self._title(rel, fm); icon = self._icon(fm); now = time.time()
        par = self._parent_of(rel)
        if v['kind'] == 'db':
            props = self._db_def_back(v['id'], fm)
            self.c.execute('UPDATE dbs SET title=?, icon=?, props=?, updated=? WHERE id=?', (title, icon, json.dumps(props), now, v['id']))
            if v.get('wrap'):
                self.c.execute('UPDATE docs SET title=?, icon=?, updated=? WHERE id=?', (title, icon, now, v['wrap']))
                if moved and par: self.c.execute('UPDATE docs SET parent=? WHERE id=?', (par[1] if par[0] == 'page' else None, v['wrap']))
            elif moved and par and par[0] in ('page', 'root'): self.c.execute('UPDATE dbs SET parent=? WHERE id=?', (par[1], v['id']))
        else:
            r = self.c.execute('SELECT content, db FROM docs WHERE id=?', (v['id'],)).fetchone()
            if not r: return 0
            blocks = self._blocks(rel, body, r['content'])
            raw = json.dumps(blocks, ensure_ascii=False)
            if raw != (r['content'] or ''): self._save_version(v['id'])
            sets, vals = ['title=?', 'icon=?', 'content=?'], [title, icon, raw]
            if r['db']:
                pr = self.c.execute('SELECT props FROM docs WHERE id=?', (v['id'],)).fetchone()
                cur = json.loads((pr and pr['props']) or '{}') or {}; cur.update(self._props_back(r['db'], fm))
                sets.append('props=?'); vals.append(json.dumps(cur))
                if moved and par and par[0] == 'db' and par[1] != r['db']: sets.append('db=?'); vals.append(par[1])
            elif moved and par and par[0] in ('page', 'root'): sets.append('parent=?'); vals.append(par[1])
            self.c.execute(f'UPDATE docs SET {", ".join(sets)}, updated=? WHERE id=?', (*vals, now, v['id']))
        self._mark(rel, text); return 1

    def _create(self, rel, text):
        par = self._parent_of(rel)
        if par is None: return 0
        fm, body = split_front(text); title = self._title(rel, fm); icon = self._icon(fm); now = time.time()
        if str(fm.get('kind') or 'page') not in ('page', 'database', 'None'): return 0     # Morrow's own kinds (Journal…) stay in Morrow
        new = lambda: uuid.uuid4().hex[:16]
        if str(fm.get('kind') or '') == 'database':
            dbid = new(); wrap = None
            props = []; self.c.execute('INSERT INTO dbs (id, title, icon, props, views, parent, created, updated) VALUES (?,?,?,?,?,?,?,?)',
                                       (dbid, title, icon, '[]', json.dumps([{'id': 'v' + uuid.uuid4().hex[:6], 'name': 'Table', 'type': 'table'}]), None, now, now))
            props = self._db_def_back(dbid, fm)
            if par[0] == 'db': return 0
            if par[0] == 'root':                                        # a database on its own → a Docs page that is the database (full page)
                wrap = new()
                self.c.execute('INSERT INTO docs (id, title, content, icon, cover, parent, created, updated) VALUES (?,?,?,?,?,?,?,?)',
                               (wrap, title, json.dumps([{'type': 'database', 'props': {'dbId': dbid}}, {'type': 'paragraph', 'content': []}]), icon, None, None, now, now))
                self.c.execute('UPDATE dbs SET props=?, parent=? WHERE id=?', (json.dumps(props), wrap, dbid))
            else:
                self.c.execute('UPDATE dbs SET props=?, parent=? WHERE id=?', (json.dumps(props), par[1], dbid))
                self._embed(par[1], dbid)
            self.mp[rel] = {'id': dbid, 'kind': 'db', **({'wrap': wrap} if wrap else {})}
        elif par[0] == 'db':
            rid = new(); self.mp[rel] = {'id': rid, 'kind': 'row'}
            blocks = self._blocks(rel, body)
            self.c.execute('INSERT INTO docs (id, title, content, icon, cover, parent, created, updated, db, props, sort) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                           (rid, title, json.dumps(blocks, ensure_ascii=False), icon, None, None, now, now, par[1], json.dumps(self._props_back(par[1], fm)), now))
        else:
            pid = new(); self.mp[rel] = {'id': pid, 'kind': 'page'}
            blocks = self._blocks(rel, body)
            self.c.execute('INSERT INTO docs (id, title, content, icon, cover, parent, created, updated) VALUES (?,?,?,?,?,?,?,?)',
                           (pid, title, json.dumps(blocks, ensure_ascii=False), icon, None, par[1], now, now))
        self._mark(rel, text); return 1

    def _embed(self, page_id, dbid):
        """a database made inside a page in Morrow shows on that page in Docs too"""
        r = self.c.execute('SELECT content FROM docs WHERE id=?', (page_id,)).fetchone()
        if not r: return
        try: blocks = json.loads(r['content'] or '[]')
        except ValueError: blocks = []
        if dbid in json.dumps(blocks): return
        blocks.append({'type': 'database', 'props': {'dbId': dbid}})
        self.c.execute('UPDATE docs SET content=?, updated=? WHERE id=?', (json.dumps(blocks, ensure_ascii=False), time.time(), page_id))

    def _remove(self, rel, v):
        """gone from Morrow: a page → Docs › Trash; a row or database only when Morrow's trash has it (so the text is kept there)"""
        import pages_ui as PU
        if v['kind'] == 'page':
            r = self.c.execute('SELECT archived FROM docs WHERE id=?', (v['id'],)).fetchone()
            if r and not r['archived']:
                ids = [v['id']]; k = 0
                while k < len(ids):
                    ids += [x['id'] for x in self.c.execute('SELECT id FROM docs WHERE parent=?', (ids[k],)).fetchall()]; k += 1
                self.c.executemany('UPDATE docs SET archived=1, updated=? WHERE id=?', [(time.time(), x) for x in ids]); return 1
            return 0
        if not self._trash_has(v['id'], v.get('h')): return 0
        if v['kind'] == 'row':
            self.c.execute('DELETE FROM docs WHERE id=? AND db IS NOT NULL', (v['id'],)); return 1
        if v['kind'] == 'db':
            if v.get('wrap'): self.c.execute('UPDATE docs SET archived=1, updated=? WHERE id=?', (time.time(), v['wrap']))
            else:
                self.c.execute('DELETE FROM docs WHERE db=?', (v['id'],)); self.c.execute('DELETE FROM dbs WHERE id=?', (v['id'],))
            return 1
        return 0

    def _mark(self, rel, text):
        v = self.mp[rel]; v['h'] = sha(text)
        v['du'] = self._du(v)

    def _du(self, v):
        c = self.c
        if v['kind'] == 'db':
            a = c.execute('SELECT updated FROM dbs WHERE id=?', (v['id'],)).fetchone()
            b = c.execute('SELECT updated FROM docs WHERE id=?', (v['wrap'],)).fetchone() if v.get('wrap') else None
            return max(float((a and a[0]) or 0), float((b and b[0]) or 0))
        a = c.execute('SELECT updated FROM docs WHERE id=?', (v['id'],)).fetchone()
        return float((a and a[0]) or 0)

    # ── once, when 10.68 starts: the copy leaves its folder ──
    def migrate(self, st):
        """10.68: Docs pages now sit at the top of Morrow (no 'From Curio Docs' folder). Pages made in Morrow next to it stay;
        when Docs has a page of the same name, the one with more in it is kept and the other goes to its trash."""
        import docs_mirror
        tr = self.vault / '.trash'; tr.mkdir(parents=True, exist_ok=True)
        for p in (self.vault / OLD_ROOT, self.vault / f'{OLD_ROOT}.md'):
            if p.exists():
                try: shutil.move(str(p), str(docs_mirror._free(tr / p.name)))
                except OSError: logging.exception('morrow sync: old folder')
        c = self._con()
        try:
            docs = [dict(r) for r in c.execute('SELECT id, title, parent, db, archived FROM docs')]
            dbs = [dict(r) for r in c.execute('SELECT id, title, parent FROM dbs')]
            kids = {}
            for d in docs:
                if not d['archived'] and not d['db']: kids.setdefault(d['parent'], []).append(d['id'])

            def amount(pid):
                n, todo = 0, [pid]
                while todo:
                    x = todo.pop(); n += 1; todo += kids.get(x, [])
                    for b in dbs:
                        if b['parent'] == x:
                            n += 1 + sum(1 for r in docs if r['db'] == b['id'] and (r['title'] or '').strip() and r['title'] != 'Untitled')
                return n
            roots = {(d['title'] or 'Untitled').strip().lower(): d for d in docs if not d['parent'] and not d['db'] and not d['archived']}
            for p in sorted(self.vault.iterdir()):
                name = p.name[:-3] if p.is_file() and p.name.lower().endswith('.md') else p.name if p.is_dir() else None
                if not name or name.startswith('.') or name.lower() in MORROW_ONLY or name.lower() == 'attachments': continue
                if p.is_dir() and (self.vault / f'{name}.md').exists(): continue          # counted with its page
                cands = [name, re.sub(r'\s+\(?\d+\)?$', '', name)]                 # "Personal Media Manage 2" is the same page
                if p.is_file():
                    try: cands.insert(0, str(split_front(p.read_text(encoding='utf-8'))[0].get('title') or ''))
                    except (OSError, UnicodeDecodeError): pass
                d = next((roots[k.strip().lower()] for k in cands if k and k.strip().lower() in roots), None)
                if not d: continue
                folder = self.vault / name
                mine = (1 if (self.vault / f'{name}.md').exists() else 0) + (sum(1 for _ in folder.rglob('*.md')) if folder.is_dir() else 0)
                if mine > amount(d['id']):                                  # Morrow's has more → Docs' goes to Docs › Trash
                    import pages_ui as PU
                    ids, k = [d['id']], 0
                    while k < len(ids): ids += kids.get(ids[k], []); k += 1
                    c.executemany('UPDATE docs SET archived=1, updated=? WHERE id=?', [(time.time(), x) for x in ids])
                    logging.info('morrow sync: kept Morrow\'s "%s" (Docs had less) — Docs copy in Docs › Trash', name)
                else:                                                       # Docs has more → Morrow's copy goes to Morrow's trash
                    for q in (self.vault / f'{name}.md', folder):
                        if q.exists():
                            try: shutil.move(str(q), str(docs_mirror._free(tr / q.name)))
                            except OSError: pass
                    logging.info('morrow sync: "%s" is in Docs already — Morrow\'s copy in Morrow › Trash', name)
            c.commit()
        finally: c.close()
        st['v'] = 1

    # ── one round ──
    def run(self, force=False):
        import docs_mirror
        with _lock:
            st = self.load(); self._st = st
            self.mirror = self._mirror(st['files'])
            try: self.mirror.load(); self.mirror.plan_paths()
            except Exception: self.mirror = None
            if st.get('v') != 1: self.migrate(st); force = True
            got = self.pull_in(st)
            dm = self._stamp()
            res = {}
            if force or got or dm > float(st.get('docs_mtime') or 0) + 0.2:
                m = self._mirror(st['files'])
                res = m.run(); st['files'] = m.known; st['docs_mtime'] = self._stamp()
            st['sig'] = self.signature(); self.save(st)
            _status.update(last=time.time(), msg=f'{len(st["files"])} pages', err=_status.get('err') if got == 0 else '')
            return got, res


def _docs_mtime(db):
    return max((f.stat().st_mtime for f in (Path(db), Path(str(db) + '-wal')) if f.exists()), default=0.0)


# ───────────────────────── running by itself ─────────────────────────
_thread = None
_listeners = []                          # fn(result) — the Morrow page shows what happened


def poke(): _wake.set()


def start(get_vault, on_docs_changed=None):
    """a background helper that keeps Morrow and Docs the same (every few seconds, and right after Morrow saves)"""
    global _thread
    if _thread and _thread.is_alive(): return
    import pages_ui as PU
    from morrow_page import HOME

    def loop():
        last_sig = None; forced = True
        while True:
            _wake.wait(4); _wake.clear(); forced = forced or bool(_status.pop('force', False))
            try:
                root = get_vault()
                if root is None or not (Path(root) / '.morrow' / 'workspace.json').exists(): continue
                s = Sync(root, PU.DB, PU.FILES, HOME / 'docs_sync.json')
                sig = s.signature(); st = s.load()
                if not forced and sig == st.get('sig') and _docs_mtime(PU.DB) <= float(st.get('docs_mtime') or 0) + 0.2: continue
                got, res = s.run(force=forced); forced = False
                if got and on_docs_changed: on_docs_changed()
                for fn in list(_listeners):
                    try: fn(got, res)
                    except Exception: pass
            except Exception as e:
                _status['err'] = f'{type(e).__name__}: {e}'; logging.exception('morrow sync')
    _thread = threading.Thread(target=loop, name='morrow-sync', daemon=True); _thread.start()


def force():
    """“Sync now” — the next round writes everything again"""
    _status['force'] = True; _wake.set()
