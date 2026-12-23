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
        if _FTS[0] is None:
            try:
                r.run([('CREATE VIRTUAL TABLE IF NOT EXISTS lib_fts USING fts5(pk UNINDEXED, ' + ', '.join(TEXT) +
                        ", tokenize='unicode61 remove_diacritics 2')", ())])
                _FTS[0] = True
            except Exception: _FTS[0] = False
        _READY[0] = True
    return r.run(stmts, transaction=transaction)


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
        stmts.append(('INSERT INTO lib_text (pk, ' + ', '.join(FIELDS) + ', saved, hash, gone) VALUES (?,' + ','.join('?' * len(FIELDS)) + ',?,?,0) '
                      'ON CONFLICT(pk) DO UPDATE SET ' + ', '.join(f'{k}=excluded.{k}' for k in FIELDS) +
                      ', saved=MIN(lib_text.saved, excluded.saved), hash=excluded.hash, gone=0',
                      (pk, *[v[k] for k in FIELDS], saved, str(x.get('hash') or ''))))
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


COLS = 'pk, platform, item_id, url, collection, title, caption, author, published, summary, tags, note, boards, saved'


def search(a):
    """{q, limit?, since?, until?, collection?, platform?} → best matching saves (newest first when there is no text)"""
    q = str(a.get('q') or ''); n = max(1, min(int(a.get('limit') or 8), 30))
    where, args = ['l.gone=0'], []
    if a.get('since'): where.append('l.saved >= ?'); args.append(_when(a['since']))
    if a.get('until'): where.append('l.saved < ?'); args.append(_when(a['until']) + 86400)
    if a.get('collection'): where.append('LOWER(l.collection) LIKE ?'); args.append('%' + str(a['collection']).lower() + '%')
    if a.get('platform'): where.append('l.platform = ?'); args.append(str(a['platform']).lower())
    ws = _words(q)
    _db([('SELECT 1', ())])
    if not ws:
        rows = _db([(f'SELECT {", ".join("l." + c for c in COLS.split(", "))} FROM lib_text l WHERE {" AND ".join(where)} ORDER BY l.saved DESC LIMIT ?',
                     (*args, n))])[0].dicts()
        return [_card(r) for r in rows]
    if _FTS[0]:
        fq = ' OR '.join('"' + w.replace('"', '') + '"*' for w in ws)
        try:
            rows = _db([(f'SELECT {", ".join("l." + c for c in COLS.split(", "))}, snippet(lib_fts, -1, "⟦", "⟧", "…", 16) AS snip '
                         f'FROM lib_fts f JOIN lib_text l ON l.pk=f.pk WHERE lib_fts MATCH ? AND {" AND ".join(where)} '
                         f'ORDER BY bm25(lib_fts, 6, 3, 2, 3, 3, 1, 1, 2, 4, 2) LIMIT ?', (fq, *args, n))])[0].dicts()
            return [_card(r, r.pop('snip', '')) for r in rows]
        except Exception: pass
    hay = "LOWER(COALESCE(l.title,'')||' '||COALESCE(l.caption,'')||' '||COALESCE(l.collection,'')||' '||COALESCE(l.tags,'')||' '||" \
          "COALESCE(l.summary,'')||' '||COALESCE(l.note,'')||' '||COALESCE(l.transcript,'')||' '||COALESCE(l.ocr,'')||' '||COALESCE(l.author,''))"
    score = ' + '.join(f'(CASE WHEN {hay} LIKE ? THEN 1 ELSE 0 END)' for _ in ws)
    rows = _db([(f'SELECT {", ".join("l." + c for c in COLS.split(", "))}, ({score}) AS sc FROM lib_text l WHERE {" AND ".join(where)} '
                 f'AND ({score}) > 0 ORDER BY sc DESC, l.saved DESC LIMIT ?', (*['%' + w + '%' for w in ws], *args, *['%' + w + '%' for w in ws], n))])[0].dicts()
    return [_card(r) for r in rows]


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


OPS = {'search': search, 'get': get, 'stats': stats}


def call(op, args):
    f = OPS.get(op)
    if not f: raise ValueError('unknown op')
    return f(args or {})
