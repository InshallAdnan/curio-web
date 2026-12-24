"""Curio Web 10.96 — entries for Morrow › Curio Changes that Claude writes with an update (Inshall, 25 Dec 2026:
"jab bhi koi update ho raha hai… us ke andar mention karo, details bhi likho kya update kiya, kya nahi").
Each entry is written once (kv 'changes_written'), into Morrow's Curio Changes database (before the cut it goes on
into Docs too, so the PCs see it at once)."""
import time

ENTRIES = [
    ('10.96', 'Web 10.96 + Desktop 10.87 — Morrow is the main app (no Docs in between)', 'In progress', """Asked on 25 Dec 2026 (02:08–02:18): check that the old diary is in the Journal on the web and the desktop, then remove My Diary for good; Docs and Morrow must stop sharing data (Morrow is the main app, Docs an empty separate app); Welcome to Morrow, Curio Changes and Curio Database in a closed list above Import; bring the Notion entries (daily tasks etc.) in; write every update here with details.

What I found
- The 124 My Diary entries and their 64 pictures are in the Journal on the home PC only. Journal notes never travelled to Curio Web or the office PC.
- The diary labels (Good DAY, Bad DAY, Sukoon, Type, Tag, Date) were not copied into the Journal notes.
- So My Diary was NOT removed yet — on the web and the office PC it was the only copy.

Done (live on Curio Web now)
- Morrow sidebar: "System pages" — a closed list above Import with Welcome to Morrow, Curio Changes and Curio Database. They no longer show under Pages. Click "System pages" to open it (it remembers open / closed).
- Curio Web can now meet each PC's Morrow directly (for desktop 10.87).
- Ask AI, WhatsApp, the Coach, Home and Tracker › Inspo are ready to read and write Morrow instead of Docs (they switch at the cut, below).

Done (desktop 10.87 — install it on both PCs: Curio-10.87-Update.zip → UPDATE.bat)
- Morrow is the same on this PC, the other PC and Curio Web, straight — about once a minute and soon after you write. The Journal travels too. Docs is no longer used by Morrow.
- Home PC, once: the diary labels go into the Journal notes (a backup of the Journal is kept first). When Curio Web has every diary entry, My Diary goes to Morrow's Trash here and on the web. Empty the Trash yourself to remove it for good.
- Once: Notion's Daily Task Board (about 800 tasks, Aug 2024 – Nov 2026) and My Tasks come into Morrow › From Notion — if Notion shares them with the Curio integration.

The cut (happens by itself)
- When both PCs run 10.87, Docs becomes its own separate app and is emptied. Nothing is lost: all of Docs is kept in an archive, and any page that was only in Docs goes to Morrow › From Docs first. The old "curio_id" property leaves Morrow's pages.

Tested
- Morrow sync between two PCs and the web, the diary labels and My Diary → Trash, the cut, WhatsApp adding a row to Curio Changes after the cut — all on copies (a local copy of your data: 1029 Docs rows archived, 133 pages brought to Morrow).
- The System pages list in Chrome (local copy).

Not tested yet
- On your real PCs and the live data: both PCs were off tonight, so 10.87 is not installed anywhere yet and the cut has not happened.
- The Notion copy (it runs on the PC with the saved Notion token).
- Opening a Morrow page from an Ask AI source on the desktop opens Morrow on the Journal, not on that page."""),
]


def write_once():
    import ai, vault
    done = ai.kv_get('changes_written') or {}
    todo = [e for e in ENTRIES if e[0] not in done]
    if not todo: return None
    db = vault.databases().get('curio changes')
    if not db: return {'error': 'no Curio Changes database in Morrow'}
    out = []
    for key, title, status, body in todo:
        out.append(vault.add_row(db, title, {'Status': status}, body)); done[key] = time.time()
    ai.kv_set('changes_written', done)
    return out
