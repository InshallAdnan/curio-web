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
    ('10.96d', 'Web 10.96d + Desktop 10.87b — Docs cut done, Personal Media Manage like Notion', 'In progress', """Asked on 25 Dec 2026 (12:11): remove My Diary (it is in the Journal now); lay out Personal Media Manage like Notion's Media Manager (not Inspo, not Tasking; add YouTube Database = notes and My Project); every entry exactly as in Notion.

Done
- The Docs cut ran (Inshall said yes at 12:2x): Morrow no longer talks to Docs. Docs was copied to an archive (1021 pages, 40 databases, 59 page settings) and emptied. 133 pages that were only in Docs are in Morrow › From Docs. The "curio_id" property is gone from 406 Morrow pages.
- Personal Media Manage: the page now shows "Media" and the Media Manager gallery, like Notion. Media Manager holds 7 dashboards — Media Database - Main, Book Database, Artical Database, Web Resources / BookMark, Grammari, Free Resources, My Own Case Studies — and each dashboard holds its database with every entry (242 pages moved, none removed or changed).
- Desktop 10.87 installed on the home PC (backup before_10.87_20261225-071428); 10.87b: after the cut, old Docs copies are tidied into Morrow's trash on a PC's first meeting with Curio Web.
- Notion's Tasking is not brought into Morrow (it lives in the Tracker).

Waiting
- My Diary: it goes to Morrow's Trash by itself once Curio is opened on the home PC — the Journal (124 entries, 64 pictures, with their labels) first goes to Curio Web, then My Diary is moved. Until then the Journal on the web has only the empty December notes.
- Office PC: still on the old version — install Curio-10.87-Update.zip there before using Morrow (its old copy would put its Morrow pages in the trash; 10.87 brings them all back from Curio Web).

Not done yet
- My Project (3 databases: Work, My, My + 7 brand template pages) and YouTube Database = notes — not brought from Notion yet.
- The 5 pages under Personal Media Manage in Notion (What is Dynamic Range…, Part 2: Designing a Perfume Bottle…, Character Introduction FREEZE EFFECT…, Designing a Brand for a REAL Client!, A Conversation with Kanwal Cheema) — not brought yet.
- Dashboard covers: Notion's pictures are not copied; the gallery cards show no cover. Order of the cards is A–Z, not Notion's order.

Tested
- On a copy of the data first (cut + layout), then live: the cut and the layout ran on Curio Web with no errors; checked in Chrome: Personal Media Manage › Media Manager with the 7 dashboards, no curio_id.
- Not tested: Morrow on the desktop after the change (Curio was closed), the office PC."""),
    ('10.96f', 'Web 10.96f + Desktop 10.87c — Morrow pictures show (galleries with covers), "On this page" fixed', 'Done', """Asked on 25 Dec 2026 (12:40): "On this page" was covering the text of wide pages; the pictures from Notion (movies, books, articles…) were not showing.

Done
- Pictures: Morrow's pages on Curio Web now point at their pictures as files (attachments/<id>, served from Curio's own file store) instead of a web link. They show at once — no "Load image" — and gallery cards get their cover picture. 173 pages changed. Checked live: Media Database - Main 92 of 100 cards with a picture (the other 8 have no picture in Notion's copy either), Book Database 12 of 12; pictures inside articles load.
- "On this page": full-width pages keep room on the right for it, so it no longer sits on the text (web; desktop in 10.87c).
- Desktop 10.87c: pictures stay "![x](id.jpg)" both ways; a picture a page needs is fetched into the vault's attachments folder. Put on the home PC (Curio was closed); the office zip has it too.

Note
- If Morrow is already open in a browser tab, reload the tab once (F5) to see the pictures.

Not tested
- Desktop Morrow with the new pictures (Curio was closed on the home PC), the office PC."""),
    ('10.96h', 'Web 10.96h + Desktop 10.87d — My Diary removed, new Accounts & IDs database', 'Done', """Asked on 26 Dec 2026 (00:35): My Diary was still on the home PC. Asked at 00:46: make a Morrow database of all my IDs from Notion's two Accounts databases, arranged properly.

My Diary
- Why it stayed: 5 diary entries have a video. The video link was written in two ways (desktop and web), so the check thought those 5 were not on Curio Web yet and kept My Diary every minute.
- Fixed (desktop 10.87d, home PC; old file kept in _updates): the check now reads video links too. After Curio restarted, My Diary went to Morrow's Trash on the PC and on Curio Web. Two empty leftover pages on the web ("My Diary", "My Journal 22-24") were moved to Trash too. Nothing was deleted for good — empty the Trash yourself if you want.
- Web 10.96h: videos and other files in Morrow pages open from Curio's own file store, like pictures.

Accounts & IDs (new database under Pages)
- 78 accounts from Notion › Personal Accounts › Accounts (63) and Home Accounts (15). 5 completely empty Notion rows were left out.
- Columns: Category, Owner, Login, Status, Website, Password in Notion, Backup codes in Notion, Notion (link), Note, Created.
- Views: All accounts (table), By category (board), By owner (board).
- Categories: Email, Social Media, Bank & Wallets, Investments, Crypto, Freelance, Design & Stock, Work & Business, Other, Notes & Docs. Owners: Me, Mama, Baba, Fatima, Zunair, Aish, Family.
- Tidied: names spelled right (Fiverr, Freepik, Microsoft, Pinterest, LinkedIn, Lensequee, EyeWink…); untitled Notion rows are "Untitled account" with a note; Notion's "ALL OK - UPDATED" is Status "OK - Updated"; Binance "disabled" is Status "Disabled".
- Not copied on purpose: passwords, backup codes, card PINs and AI keys stay in Notion only (each row has a tick and an "Open in Notion" link). Wallet phone numbers show only the last 4 digits; the CNIC and investment account numbers used as logins (CDC Access, Al Meezan, JS Global) stay in Notion.
- The Notion pages with details inside (Office Acc, Client Acc, Lensequee, EyeWink, ID docs…) were not opened; open them from the Notion link.

Tested
- Morrow on the web: the database opens with all 78 rows, table and board views show right. The home PC has the same 78 rows (vault sync).
- My Diary is gone from Curio Web's Morrow and from the home PC's Morrow (it is in the Trash).

Not tested
- The office PC (needs Curio-10.87-Update.zip)."""),
    ('10.96i', 'Web 10.96i + Desktop 10.87e — no floating AI button, database pages use the full width', 'Done', """Asked on 26 Dec 2026 (01:14): remove the floating AI (✦) button in the corner; database tables (e.g. Accounts & IDs) left a big empty space on the right.

Done
- The floating ✦ Ask AI button is gone on Curio Web and on the desktop (home PC). Ask AI is still in the menu; Ctrl+Space no longer opens the small box.
- Morrow full-width pages: the extra right space (262 px, kept for "On this page") is now used only when the page really shows "On this page". Database pages and pages without headings use the full width, with the same margin on both sides.

Tested
- Curio Web in Chrome: the Accounts & IDs table now reaches the right side; no ✦ button.

Not tested
- Desktop: needs Curio closed and opened again (home PC). The office PC needs the new update zip."""),
    ('10.96j', 'Accounts & IDs — two tables (My Accounts, Family Accounts), sorted like Notion', 'Done', """Asked on 26 Dec 2026 (01:25): family IDs and my own IDs were separate tables in Notion; keep them separate, and keep the order (Google accounts first, then Snapchat etc., banks last).

Done
- Accounts & IDs is now a page with two databases: My Accounts (63, from Notion's Accounts) and Family Accounts (15, from Notion's Home Accounts). Nothing removed: the 78 pages were moved, not copied.
- Order (a hidden Order column, sorted): My Accounts — Email (Google first) → Social Media (Instagram, Snapchat, Facebook, LinkedIn, Pinterest, Discord) → Freelance → Design & Stock → Work & Business → Other → Notes & Docs → Crypto → Investments → Bank & Wallets last. Family Accounts — by person (Mama, Baba, Fatima, Zunair, Aish, then others).
- Views: My Accounts — All accounts, By category. Family Accounts — All accounts, By person.
- The home PC got the same change directly (Curio was closed), checked byte for byte against Curio Web, so the sync sees no removals.

Not done (on purpose)
- Passwords, backup codes, PINs, keys and account numbers are still not copied (Claude may not enter or move them). Inshall can bring them himself with Notion's export → Morrow › Import, or type them in.

Tested
- Curio Web: both tables show, sorted as above (63 + 15 rows). Home PC folder has the same 63 + 15 files.

Not tested
- Desktop Morrow view until Curio is opened; office PC."""),
    ('10.96k', 'Coach + WhatsApp — tap buttons, link buttons, a different format each time, coach voice for reminders', 'Done', """Asked on 26 Dec 2026 (01:56): make the coach simpler and more effective, with WhatsApp; buttons under the messages like Jazz's "Claim Now!"; every WhatsApp message should come in a different way and talk like the coach.

Done (Curio Web, no desktop change needed)
- Tracker reminders (tasks, check-ins) now come with two tap buttons — e.g. "✅ Ho gaya" / "Aaj nahi" (the words change each time). A tap marks exactly that task or check-in, same as typing "done".
- Reminders are written in the coach's voice (honest, warm, a bit playful; sometimes why it matters for his goals).
- Coach check-ins can now carry up to 3 tap answers (the coach writes them for its own question, e.g. "Client ka kaam" / "Curio" / "Abhi socha nahi") or one link button that opens a Curio page (Tracker, Morrow, Journal, Finance, Calendar). With a journal/goal picture, the picture sits on top of the buttons.
- Formats rotate: the coach sees its last formats (buttons / link / picture / plain) and does not use the same one 3 times in a row; the message styles (question, scoreboard, progress bar, checklist, challenge, 1–5 scale, lesson…) already rotate.
- A tapped coach button goes to the coach like a normal reply, with the message it answers.

Tested
- On a copy: the button and link messages are built the way WhatsApp's Cloud API expects; tapping "Ho gaya" marks the task done, "Aaj nahi" skips it; a coach check-in with buttons and one with a link button; formats recorded for rotation.

Not tested
- On the real WhatsApp (the PC is off, so no live test was sent). The first reminder or check-in that comes will show it. Buttons only work inside WhatsApp's free 24-hour window (after your last message) — same as all Curio messages now."""),
    ('10.96l', 'Tracker calendar details no longer cover the calendar; tasks can repeat (e.g. every day except Sunday) from WhatsApp', 'Done', """Asked on 26 Dec 2026 (10:11): in Tracker › Tasks the side panel of a task sat on top of the calendar and would not close; on WhatsApp the AI said a task can't repeat daily except Sunday (for the Office task).

Done
- Tracker › Tasks (calendar): the task details now open BESIDE the calendar (the calendar gets narrower), not on top of it. A ✕ is always there; a click anywhere outside the details, or Esc, closes them. On the phone it stays a sheet from the bottom.
- Repeating tasks: since 10.40 repeats were off for all tasks. Now a task repeats when you ask for it (WhatsApp / Ask AI): "har roz", "Sunday ke ilawa roz", weekdays, weekly, monthly — and "repeat band karo" stops it. Old tasks that had a repeat rule stay off, as before.
- The next day's copy is made right away (e.g. Saturday's Office → Monday's Office; Sunday is skipped).

Tested
- On a copy: a task made with "every day except Sunday" on Sat 26 Dec → next copy on Mon 28 Dec; stopping the repeat works; the calendar file loads.

Not tested
- In the browser (the calendar panel) and on the real WhatsApp."""),
    ('10.96m', 'WhatsApp bank questions with tap buttons; a skipped task moves to tomorrow; tasks without a board shown as "No board"', 'Done', """Asked on 26 Dec 2026 (19:25): the done/skip buttons work well; bank email questions should have buttons too (the "Jawab: sab theek · #12 haan · …" line made no sense); "Aaj nahi" on a one-off task (Learn about wudu and ghusl) only said "khali chhor diya" — it should move it to tomorrow ("kal lazmi karna hai") or offer another time today; Responsibilities looked like two boards (grey and yellow).

Done
- Bank emails on WhatsApp: one message per payment. When Curio has a guess: "✅ Haan, sahi" / "✏️ Kuch aur" / "🚫 Mera nahi". When it has none: a "Chuno" list with your most used expense categories (or Income), "Kuch aur / transfer / udhaar" and "Mera nahi". "Kuch aur" asks you to just write what it was. The old "Jawab: …" line is gone. Questions already asked are asked once more with the buttons.
- "Aaj nahi" on a one-off task now moves it to tomorrow (same time) and says so — "kal lazmi". If you then write a time ("9 baje", "9:30"), it goes back to today at that time with a reminder. Check-ins, habits and repeating tasks are skipped for the day as before.
- Boards: tasks made on WhatsApp had NO board; the calendar showed them grey and the details said "Responsibilities" (only because it was the first in the list). Now: the details say "— No board —", the Calendar has a "No board" switch to hide them, and the WhatsApp AI puts every new task on a fitting board (it can also move a task to a board).

Not done
- Facebook reels / an Instagram collection online with their videos — needs a desktop update (see chat).

Tested
- On a copy: both bank messages (guess → 3 buttons, no guess → list) are built right; a tap books it; "Aaj nahi" moved a task to tomorrow and "9 baje" put it at 9 PM today.

Not tested
- On the real WhatsApp."""),
    ('10.97', 'Calendar in a Google-Calendar look', 'Done', """Asked on 26 Dec 2026 (19:38): the web and desktop calendars don't make things stand out; make them look like the two Google-Calendar-style calendars he sent (google-calendar-clone-vanilla, kalendar).

Done (Curio Web — Calendar page and Tracker › Tasks calendar)
- Events are solid colour blocks with white (or dark, on light colours) bold words — not pale tints.
- Week / day header: small weekday on top, big day number below; today is a blue circle. Month: day numbers centred, today in a blue circle, "+N more" clearer.
- Quieter grid lines, no weekend shading, red now-line. Things that are over are lighter; a selected block gets a clear ring.
- Nothing moved or changed in the data; only the look.

Not done
- The desktop calendar (needs a desktop update).

Tested
- Curio Web in Chrome: month and week views."""),
    ('10.98', 'Skipped tasks move to the next day by themselves; the AI no longer counts leftover tasks', 'Done', """Asked on 27 Dec 2026 (23:04): a skipped task should move forward by itself in the backend (he often does it by hand), and the AI keeps reminding him that so many old tasks are left.

Done (Curio Web)
- Every morning at 4 AM, a task that was not done moves to the new day at the same time, with its reminder. 4 AM, not midnight, so a task finished late at night still counts for that evening.
- Check-ins, namaz and habits do not move; they belong to their own day.
- A repeating task (e.g. Office) is not copied twice: when its next copy already exists, the old day is closed, as repeating tasks already do.
- If the same task is already open on the new day, the old one is closed instead of showing twice.
- WhatsApp, Ask AI and the Coach no longer count or list leftover tasks unless he asks. The Coach warning "N old tasks still open" is gone.
- "Left today" on Home and in the Tracker counts only today's tasks and check-ins, not old ones.

Not done
- Tasks more than 3 days old when this went live (24 Nov - 19 Dec, 9 tasks) were not moved. He decides on them, so they do not all land on one day.
- The desktop app has no change; it takes the moved tasks from Curio Web.

Tested
- On a test copy with a set clock: nothing moves before 4 AM, moves once at 4 AM, moves again the next day, the reminder comes once on the new day, no doubles, done tasks stay.

Not tested
- On his real tasks (first run: 28 Dec, 4 AM), on the real WhatsApp, and on the desktop."""),
    ('10.98', 'Moodboard on the web: Reels view, faster videos', 'Done', """Asked on 27 Dec 2026 (23:29): Instagram and Facebook videos are online now but take very long to load, and the web Moodboard does not feel like reels.

Done (Curio Web › Moodboard / My Boards)
- Reels: tap a video save (or "▶ Reels" at the top) → full screen, one video at a time, swipe / scroll up and down (or ↑ ↓ keys). The one on screen plays by itself (loops), the others stop; tap to pause; 🔊 / 🔇; creator, title and caption on the video; ↗ opens the original post; ⓘ opens the details (boards, note).
- Faster: videos now load straight from Cloudflare R2 with a signed link (no stop at Curio Web for every piece); while you watch one, the next one starts loading; videos far away are let go.
- The grid no longer loads every video at once: a save with a picture shows the picture; a video-only save loads only when it scrolls into view.
- Desktop 10.87f: "Upload this online" now shows on Moodboard collections (it never showed — the file list was read wrongly).

Not done
- Smaller copies of big videos before upload (a 30 MB Facebook video is still 30 MB) — a next step for the desktop upload.

Tested
- Curio Web in Chrome (see chat)."""),
    ('10.87f-kit', 'Office PC update kit brought up to date (desktop 10.87f)', 'Done', """Asked on 2 Jan 2027 (13:50-13:58): the office PC still runs Curio 10.68 (title bar), so the floating orange AI button still shows there; bring the office version fully up to date.

Done
- The one update zip (Curio-10.87-Update.zip, same file for both PCs) now also carries the 10.87f fix: Moodboard collections show "Upload this online" again.
- It takes any Curio from 10.48 to 10.87 in one go (office 10.68 included), with backup, ROLLBACK.bat and the "UPDATE RUKA" check. It already carries: no floating Ask AI button, the My Diary fix, Morrow full width.

Not done
- The orange "Ask AI" button on the Home page (next to the search box) is still there; it needs the app's main file, which needs the PC connected.
- The built-in browser rework (tabs, saved logins, downloads in their own tab, drag to resize) and the offline collection editor with Run: not started, the PC was not connected.
- The home PC already has 10.87f; its cloud_upload.py may differ in wording from the kit's copy (same fix).

Tested
- The new file check on sample saves (paths, (path, kind) pairs, dicts, the media list, none). The zip opens and has all 103 files.
- Not tested: running UPDATE.bat on the office PC (the PC was not connected)."""),
    ('10.88', "Desktop 10.88: Curio's browser runs the Instagram / Pinterest scans; no Ask AI button on Home", 'Done', """Asked on 2 Jan 2027 (13:50-19:44): the built-in browser is not useful: logins must stay, downloads must use the same browser in their own tab while he works in his own tab, the middle line must be draggable; remove the orange AI button everywhere; replace the old version with the new one on the home PC.

Done (desktop 10.88, home PC)
- Home: the orange "Ask AI" button next to the search box is gone (the floating one went in 10.87e).
- Curio's browser (right side, Ctrl+Shift+B): Instagram and Pinterest scans and downloads now run in a "Scan" tab there, with the same sign-in as your own tabs. No separate browser window any more.
- The Scan tab keeps working while you use your own tab or close the browser pane, and it does not pull you away from the tab you are using. If you are not signed in yet, it shows itself so you can sign in there once.
- The middle line is wider, lights up when you point at it, and can be dragged; the width is remembered.
- Office PC: one zip, Curio-10.88-Update.zip, takes any Curio from 10.48 (office 10.68 too) to 10.88, with backup and ROLLBACK.bat.

Not done
- Offline collection editing with a Run button (move / remove saves, then apply to Instagram / Pinterest / Facebook) - next.
- Facebook, LinkedIn, X and Behance already used this browser; YouTube still uses real Chrome (Google blocks sign-in in built-in browsers).
- The first Instagram / Pinterest scan needs one sign-in inside Curio's browser (the old separate window had its own sign-in).

Tested
- The new browser parts in an offscreen Qt test: page links, picture size, click by exact text, a request sent with the page's sign-in cookie, the Scan tab stays 'visible' to the site after switching tabs and after closing the pane, no focus steal.
- The office update on a copy of the home PC's 10.87f app: "HO GAYA - Curio 10.88".
- Not tested: real Instagram / Pinterest scans, the look after restarting Curio, the office PC."""),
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
