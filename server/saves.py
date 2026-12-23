"""10.90: the saves library's TEXT, online — so the AI (web, desktop, WhatsApp) can find any save.

The desktop keeps the files (videos, pictures) on the PC; it sends each save's words here: title, caption, author, link,
collection, the date it was first seen, what is said in it (transcript), text on the picture (OCR), summary, steps, tags,
your own note. Rows are keyed 'platform:item_id'. A row the desktop no longer has is marked gone (never deleted here).

Search: SQLite FTS5 when the database has it (Turso does), otherwise plain LIKE over the same text."""
import json, re, time

import tdb

_READY = [False]
_FTS = [None]
FIELDS = ('platform', 'item_id', 'url', 'collection', 'title', 'caption', 'author', 'published', 'updated', 'transcript', 'ocr',
          'summary', 'steps', 'tags', 'note', 'boards')
TEXT = ('title', 'caption', 'author', 'collection', 'tags', 'transcript', 'ocr', 'summary', 'note', 'boards')


def _db(stmts, transaction=False):
    r = tdb.remote()
    if not _READY[0]:
        r.run([('CREATE TABLE IF NOT EXISTS lib_text (pk TEXT PRIMARY KEY, platform TEXT, item_id TEXT, url TEXT, collection TEXT, title TEXT, '
                'caption TEXT, author TEXT, published TEXT, updated TEXT, transcript TEXT, ocr TEXT, summary TEXT, steps TEXT, tags TEXT, '
                'note TEXT, boards TEXT, saved REAL, hash TEXT, gone INTEGER DEFAULT 0)', ()),
               ('CREATE INDEX IF NOT EXISTS lib_text_saved ON lib_text(saved)', ())])
        try: cols = {x[1] for x in r.run([('PRAGMA table_info(lib_text)', ())])[0].rows}
        except Exception: cols = {'kind', 'coll_n'}
        for col in ('kind', 'coll_n'):                                 # 10.92: video / image, and the collection without accents or emoji
            if col not in cols:
                try: r.run([(f'ALTER TABLE lib_text ADD COLUMN {col} TEXT', ())])
                except Exception: pass
        _READY.append('backfill')                                      # rows still without coll_n get it (once; cheap when none)
        if _FTS[0] is None:
            try:
                r.run([('CREATE VIRTUAL TABLE IF NOT EXISTS lib_fts USING fts5(pk UNINDEXED, ' + ', '.join(TEXT) +
                        ", tokenize='unicode61 remove_diacritics 2')", ())])
                _FTS[0] = True
            except Exception: _FTS[0] = False
        _READY[0] = True
        if 'backfill' in _READY:
            _READY.remove('backfill')
            try: _backfill(r)
            except Exception as e: print('saves backfill', str(e)[:160], flush=True)
    return r.run(stmts, transaction=transaction)


def norm(s):
    """'Sĕlf Ľove' → 'self love', 'Lite Life💖' → 'lite life' (accents, emoji and signs away)"""
    import unicodedata
    t = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def _kind(x):
    k = str(x.get('kind') or '').lower()
    if k in ('video', 'image'): return k
    if x.get('platform') == 'youtube' or len(str(x.get('transcript') or '')) > 40: return 'video'
    return ''


def _backfill(r):
    rows = r.run([('SELECT pk, collection, platform, transcript, kind FROM lib_text WHERE coll_n IS NULL', ())])[0].rows
    st = [('UPDATE lib_text SET coll_n=?, kind=COALESCE(NULLIF(kind, \'\'), ?) WHERE pk=?', (norm(c), _kind({'platform': p, 'transcript': t, 'kind': k}), pk))
          for pk, c, p, t, k in rows]
    for i in range(0, len(st), 200): r.run(st[i:i + 200], transaction=True)


def _when(s):
    """'2026-12-23T00:53:50' → epoch seconds (local time); '' → now"""
    from datetime import datetime
    try: return datetime.fromisoformat(str(s)[:19]).timestamp()
    except ValueError: return time.time()


# ───────────────────────── from the desktop ─────────────────────────
def hashes(a=None):
    """{pk: hash} of what is online — the desktop sends only what differs"""
    rows = _db([('SELECT pk, hash FROM lib_text WHERE gone=0', ())])[0].rows
    return {pk: h for pk, h in rows}


def push(a):
    """{rows:[{platform, item_id, …, hash}], gone:[pk]} → stored (and indexed)"""
    rows = (a.get('rows') or [])[:300]; gone = [str(x) for x in (a.get('gone') or [])][:2000]
    _db([('SELECT 1', ())])
    stmts = []
    for x in rows:
        pk = f"{x.get('platform')}:{x.get('item_id')}"
        if not x.get('platform') or not x.get('item_id'): continue
        v = {k: str(x.get(k) or '')[:60000 if k == 'transcript' else 20000] for k in FIELDS}
        saved = _when(x.get('first_seen') or x.get('updated'))
        stmts.append(('INSERT INTO lib_text (pk, ' + ', '.join(FIELDS) + ', saved, hash, gone, kind, coll_n) VALUES (?,' + ','.join('?' * len(FIELDS)) + ',?,?,0,?,?) '
                      'ON CONFLICT(pk) DO UPDATE SET ' + ', '.join(f'{k}=excluded.{k}' for k in FIELDS) +
                      ', saved=MIN(lib_text.saved, excluded.saved), hash=excluded.hash, gone=0, kind=excluded.kind, coll_n=excluded.coll_n',
                      (pk, *[v[k] for k in FIELDS], saved, str(x.get('hash') or ''), _kind(x), norm(x.get('collection')))))
        if _FTS[0]:
            stmts.append(('DELETE FROM lib_fts WHERE pk=?', (pk,)))
            stmts.append(('INSERT INTO lib_fts (pk, ' + ', '.join(TEXT) + ') VALUES (?,' + ','.join('?' * len(TEXT)) + ')', (pk, *[v[k] for k in TEXT])))
    for pk in gone:
        stmts.append(('UPDATE lib_text SET gone=1 WHERE pk=?', (pk,)))
        if _FTS[0]: stmts.append(('DELETE FROM lib_fts WHERE pk=?', (pk,)))
    for i in range(0, len(stmts), 150): _db(stmts[i:i + 150], transaction=True)
    return {'n': len(rows), 'gone': len(gone), 'fts': bool(_FTS[0])}


# ───────────────────────── for the AI and the app ─────────────────────────
_STOP = set('the a an is are was were be to of in on for and or with my me i you it this that what how kya hai hain ka ki ke ko se mein me main '
            'mera meri mujhe aur ya bhi tha thi kar karo kaise kitna kitne wo woh yeh ye jo koi kuch reel reels save saves saved post posts '
            'video videos maine mene kia kiya ki thi tha do dedo de dena nikal nikaal ke wali wala about on'.split())


def _words(q):
    return [w for w in re.findall(r"[\w']+", (q or '').lower()) if len(w) > 1 and w not in _STOP][:8]


def _card(r, snip=''):
    d = dict(r)
    for k in ('transcript', 'ocr', 'steps'): d.pop(k, None)
    d['snippet'] = snip or (d.get('summary') or d.get('caption') or d.get('title') or '')[:240]
    d['saved_day'] = time.strftime('%Y-%m-%d', time.localtime(d.get('saved') or 0))
    return d



COLS = 'pk, platform, item_id, url, collection, title, caption, author, published, summary, tags, note, boards, saved, kind'
_SYN = {'reel': 'video', 'reels': 'video', 'videos': 'video', 'video': 'video', 'tutorial': 'video', 'tutorials': 'video',
        'pic': 'image', 'pics': 'image', 'picture': 'image', 'pictures': 'image', 'image': 'image', 'images': 'image', 'pin': 'image', 'pins': 'image'}


def _stem(w): return w[:-1] if len(w) > 4 and w.endswith('s') and not w.endswith('ss') else w


def search(a):
    """{q, limit?, since?, until?, collection?, platform?, kind?} → best matching saves.
    10.92: ranked by how many of the words it has (title / caption / summary / tags first, then the collection, then what is said
    and the text on the picture), the matching collection counts (accents and emoji ignored: 'self love' finds 'Sĕlf Ľove'),
    'reels' / 'videos' prefer videos. Newest first when there are no words."""
    q = str(a.get('q') or ''); n = max(1, min(int(a.get('limit') or 8), 40))
    where, args = ['l.gone=0'], []
    if a.get('since'): where.append('l.saved >= ?'); args.append(_when(a['since']))
    if a.get('until'): where.append('l.saved < ?'); args.append(_when(a['until']) + 86400)
    if a.get('collection'): where.append('l.coll_n LIKE ?'); args.append('%' + norm(a['collection']) + '%')
    if a.get('platform'): where.append('l.platform = ?'); args.append(str(a['platform']).lower().replace('insta', 'instagram').replace('instagramgram', 'instagram'))
    raw = [w for w in norm(q).split() if len(w) > 1]
    kind = str(a.get('kind') or '').lower() or next((_SYN[w] for w in raw if w in _SYN), '')
    ws = [_stem(w) for w in raw if w not in _STOP and w not in _SYN][:10]
    if kind == 'video' and not a.get('platform') and any(w in ('reel', 'reels') for w in raw): where.append("l.platform IN ('instagram', 'facebook', 'youtube')")
    _db([('SELECT 1', ())])
    cols = ', '.join('l.' + c for c in COLS.split(', '))
    if not ws:
        order = "CASE WHEN l.kind='video' THEN 0 WHEN l.kind='' THEN 1 ELSE 2 END, l.saved DESC" if kind == 'video' else 'l.saved DESC'
        rows = _db([(f'SELECT {cols} FROM lib_text l WHERE {" AND ".join(where)} ORDER BY {order} LIMIT ?', (*args, n))])[0].dicts()
        return [_card(r) for r in rows]
    # candidates: the word search, plus every save in a collection whose name has one of the words
    cand = {}
    if _FTS[0]:
        fq = ' OR '.join('"' + w.replace('"', '') + '"*' for w in ws)
        try:
            for k, r in enumerate(_db([(f'SELECT {cols}, l.transcript, l.ocr, snippet(lib_fts, -1, "⟦", "⟧", "…", 14) AS snip FROM lib_fts f JOIN lib_text l ON l.pk=f.pk '
                                        f'WHERE lib_fts MATCH ? AND {" AND ".join(where)} ORDER BY bm25(lib_fts, 6, 3, 2, 3, 3, 1, 1, 2, 4, 2) LIMIT 400',
                                        (fq, *args))])[0].dicts()):
                r['_rank'] = k; cand[r['pk']] = r
        except Exception as e: print('saves fts', str(e)[:160], flush=True)
    cw = [w for w in ws if len(w) >= 3]
    if cw:
        likes = ' OR '.join('l.coll_n LIKE ?' for _ in cw)
        for r in _db([(f"SELECT {cols}, l.transcript, l.ocr, '' AS snip FROM lib_text l WHERE ({likes}) AND {' AND '.join(where)} LIMIT 400",
                       (*['%' + w + '%' for w in cw], *args))])[0].dicts():
            cand.setdefault(r['pk'], dict(r, _rank=400))
    if not cand and not _FTS[0]:
        hay = "LOWER(COALESCE(l.title,'')||' '||COALESCE(l.caption,'')||' '||COALESCE(l.collection,'')||' '||COALESCE(l.tags,'')||' '||COALESCE(l.summary,''))"
        for r in _db([(f"SELECT {cols}, l.transcript, l.ocr, '' AS snip FROM lib_text l WHERE ({' OR '.join(hay + ' LIKE ?' for _ in ws)}) AND {' AND '.join(where)} LIMIT 400",
                       (*['%' + w + '%' for w in ws], *args))])[0].dicts():
            cand[r['pk']] = dict(r, _rank=200)
    phrase = ' '.join(ws)
    scored = []
    for r in cand.values():
        head = norm(' '.join(str(r.get(k) or '') for k in ('title', 'caption', 'summary', 'tags', 'note', 'boards')))
        coll = norm(r.get('collection')); body = norm(str(r.get('transcript') or '')[:6000] + ' ' + str(r.get('ocr') or '')[:3000])
        hw = {w for w in ws if w in head}; cwh = {w for w in ws if w in coll}; bw = {w for w in ws if w in body} - hw
        sc = 3 * len(hw) + 3 * len(cwh) + 1.2 * len(bw) + (4 if len(ws) > 1 and phrase in head else 0) + (2 if len(ws) > 1 and phrase in coll else 0)
        sc += max(0, (400 - r['_rank'])) / 400
        if len(hw | cwh | bw) == len(ws): sc += 2                       # has every word
        if kind == 'video': sc += {'video': 2.5, '': 0}.get(r.get('kind') or '', -4)
        elif kind == 'image': sc += {'image': 2, '': 0}.get(r.get('kind') or '', -3)
        if len(str(r.get('caption') or '')) > 1500 and not cwh: sc -= 1  # long hashtag captions match everything
        scored.append((sc, r))
    scored.sort(key=lambda x: (-x[0], -(x[1].get('saved') or 0)))
    if not a.get('collection'):                                        # not all from one collection (unless one was asked for)
        cap = max(2, (n + 1) // 2); seen, first, rest = {}, [], []
        for item in scored:
            c = item[1].get('collection') or ''
            if seen.get(c, 0) < cap and len(first) < n: first.append(item); seen[c] = seen.get(c, 0) + 1
            else: rest.append(item)
        scored = first + rest
    out = []
    for sc, r in scored[:n]:
        snip = r.pop('snip', '') or ''
        for k in ('transcript', 'ocr', '_rank'): r.pop(k, None)
        out.append(_card(r, snip))
    return out


def collections(a=None):
    """every collection with how many saves (and how many are videos) — so the AI can pick the right ones"""
    _db([('SELECT 1', ())])
    q = norm((a or {}).get('q'))
    rows = _db([("SELECT COALESCE(NULLIF(collection,''),'(none)'), COUNT(*), SUM(kind='video') FROM lib_text WHERE gone=0 GROUP BY 1 ORDER BY 2 DESC", ())])[0].rows
    out = [[c, n, v or 0] for c, n, v in rows]
    if q: out = [x for x in out if any(w in norm(x[0]) for w in q.split())] or out
    return out


def get(a):
    """one save with everything (transcript, text on picture, steps)"""
    pk = str(a.get('pk') or '')
    rows = _db([('SELECT * FROM lib_text WHERE pk=?', (pk,))])[0].dicts()
    if not rows: return None
    r = rows[0]; r['saved_day'] = time.strftime('%Y-%m-%d', time.localtime(r.get('saved') or 0)); return r


def stats(a=None):
    """how many saves are online, by collection (for the AI's profile and Settings)"""
    _db([('SELECT 1', ())])
    tot = _db([('SELECT COUNT(*), MAX(saved) FROM lib_text WHERE gone=0', ())])[0].rows[0]
    cols = _db([("SELECT COALESCE(NULLIF(collection,''),'(none)'), COUNT(*) FROM lib_text WHERE gone=0 GROUP BY 1 ORDER BY 2 DESC LIMIT 40", ())])[0].rows
    return {'total': tot[0] or 0, 'last': tot[1], 'collections': [[c, n] for c, n in cols], 'fts': bool(_FTS[0])}


OPS = {'search': search, 'get': get, 'stats': stats, 'collections': collections}


def call(op, args):
    f = OPS.get(op)
    if not f: raise ValueError('unknown op')
    return f(args or {})
