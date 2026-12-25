"""Personal Media Manage → like Notion: Personal Media Manage › Media Manager (gallery of dashboards) › <dashboard> › its database."""
import json, re
P = 'Personal Media Manage'
DASH = [  # (dashboard title, file name of the existing database, icon, cover)
    ('Media Database - Main', 'Media Database - Main', '🎬', 'gradient-11'),
    ('Book Database', 'Book Database', '📚', 'gradient-3'),
    ('Artical Database', 'Artical Database', '📰', 'gradient-6'),
    ('Web Resources / BookMark', 'Web Resources BookMark', '🔖', 'gradient-9'),
    ('Grammari', 'Grammari', '📘', 'gradient-2'),
    ('Free Resources', 'Free Resources', '🎁', 'gradient-5'),
    ('My Own Case Studies', 'My Own Case Studies', '🧠', 'gradient-8'),
]
MM = f'{P}/Media Manager'


def plan(paths):
    """→ (moves [(old, new)], writes {path: text}) — old paths must exist"""
    moves, writes = [], {}
    for title, db, icon, cover in DASH:
        fname = re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|]', ' ', title)).strip()
        old_db = f'{P}/{db}.md'
        if old_db not in paths: raise SystemExit(f'missing {old_db}')
        new_db = f'{MM}/{fname}/{db}.md'
        moves.append((old_db, new_db))
        for p in paths:
            if p.startswith(f'{P}/{db}/'): moves.append((p, f'{MM}/{fname}/{db}/' + p[len(f"{P}/{db}/"):]))
        fm = {'icon': icon, 'cover': cover}
        if fname != title: fm['title'] = title
        writes[f'{MM}/{fname}.md'] = '---\n' + ''.join(f'{k}: {json.dumps(v, ensure_ascii=False)}\n' for k, v in fm.items()) + '---\n\n' + f'![[{new_db[:-3]}]]\n'
    ddef = {'properties': [{'id': 'mmtext', 'name': 'Text', 'type': 'text'}], 'views': [{'id': 'vmmgallery', 'name': 'Gallery view', 'type': 'gallery'}]}
    writes[f'{MM}.md'] = '---\nkind: "database"\nicon: "🗂️"\ndatabase: ' + json.dumps(ddef, ensure_ascii=False) + '\n---\n'
    return moves, writes


def top(old_text):
    """Personal Media Manage page: its front matter kept, the body like Notion (Media + the Media Manager gallery)"""
    fm = old_text.split('\n---', 1)[0] + '\n---\n' if old_text.startswith('---\n') else ''
    fm = '\n'.join(l for l in fm.split('\n') if not l.startswith('curio_id:'))
    return fm + '\n**Media**\n\n' + f'![[{MM}]]\n'


def run_once():
    """25 Dec 2026, once, after the cut: Personal Media Manage laid out like Notion (Inshall: "jis tarike se andar pages bane
    hue, structure bana hua hai… ye sab cheezein mujhe wahan chahiye"). Pages are moved, never removed."""
    import ai, time, morrow_web as MW, vault_web
    if not vault_web.cut_done() or ai.kv_get('pmm_notion_done'): return None
    with MW._lock:
        rows = MW._db([("SELECT path, data, mtime, size FROM morrow_fs WHERE path LIKE 'Personal Media Manage%'", ())])[0].rows
        paths = {r[0]: r for r in rows}
        if f'{MM}.md' in paths: ai.kv_set('pmm_notion_done', {'at': time.time(), 'skipped': 'already there'}); return None
        moves, writes = plan(paths)
        top_old = paths.get(f'{P}.md'); t = top_old[1] if top_old else b''
        writes[f'{P}.md'] = top(t if isinstance(t, str) else (t or b'').decode('utf-8', 'replace'))
        st, now = [], time.time()
        for o, n in moves:
            d = paths[o]; st.append(('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', (n, d[1], d[2], d[3])))
            st.append(('DELETE FROM morrow_fs WHERE path=?', (o,)))
        for p, txt in writes.items():
            b = txt.encode('utf-8'); st.append(('INSERT OR REPLACE INTO morrow_fs (path, data, mtime, size) VALUES (?,?,?,?)', (p, b, now, len(b))))
        for i in range(0, len(st), 40): MW._db(st[i:i + 40])
    res = {'at': time.time(), 'moved': len(moves), 'written': len(writes)}
    ai.kv_set('pmm_notion_done', res)
    return res



_URL = re.compile(r'(!\[[^\]\n]*\]\()(?:https?://[^)\s/]+)?/api/file/([0-9a-f]{12}\.[A-Za-z0-9]{2,5})\)')


def bare_pictures_once():
    """25 Dec 2026, once: pictures in Morrow's pages point at the vault (attachments/<id>, served from Curio's file
    store) instead of a web link — so they show at once (no "Load image") and galleries get their cover pictures."""
    import ai, time, morrow_web as MW, vault_web
    if not vault_web.cut_done() or ai.kv_get('bare_pictures_done'): return None
    with MW._lock:
        rows = MW._db([("SELECT path, data FROM morrow_fs WHERE CAST(data AS TEXT) LIKE '%/api/file/%'", ())])[0].rows
        st, n = [], 0
        for p, d in rows:
            if not vault_web.ok_path(p): continue
            t = d.decode('utf-8', 'replace') if isinstance(d, (bytes, bytearray)) else (d or '')
            new = _URL.sub(lambda m: m.group(1) + m.group(2) + ')', t)
            if new != t:
                b = new.encode('utf-8'); st.append(('UPDATE morrow_fs SET data=?, mtime=?, size=? WHERE path=?', (b, time.time(), len(b), p))); n += 1
        for i in range(0, len(st), 40): MW._db(st[i:i + 40])
    ai.kv_set('bare_pictures_done', {'at': time.time(), 'pages': n})
    return {'pages': n}
