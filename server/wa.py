"""WhatsApp ↔ Ask AI (10.61) — talk to Curio's Ask AI from your own WhatsApp.

How it connects (Meta's official WhatsApp "Agents", personal — your own number, no business account):
  1. On the phone: WhatsApp › Settings › Agents › Add an agent ("Curio"). WhatsApp shows an API key in that chat.
  2. Curio Web › Settings › AI models › WhatsApp: paste the key (kept encrypted in your database, like the ChatGPT sign-in).
  3. Send the Curio chat a message. The minute clock (Cloudflare Worker → /api/tracker/tick) checks for new messages;
     after a message it stays listening for a few minutes, so a conversation feels live.
What it does: every message goes to Ask AI (same as the web: Finance book, Pages, Tracker, your recording rules).
Finance cards come back as a numbered list — reply "save" (or "save 1 3") / "cancel". Nothing is saved without that,
unless "Save right away" is on in Settings › AI models (then it says what it saved).
Voice notes: not understood yet — use the keyboard's mic (voice typing) in WhatsApp, it sends text.
API: https://api.whatsapp.com/agent/v1 — GET /updates (long poll ≤ 25 s, 15 a minute), POST /messages (12 a minute)."""
import json, random, re, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

import ai

API = 'https://api.whatsapp.com/agent/v1'
PK = timezone(timedelta(hours=5))
ACTIVE_FOR = 240            # after a message: keep listening this long (seconds)
RUN_LIMIT = 270             # one tick never runs longer (the function may run 300 s)


class WAError(RuntimeError):
    def __init__(self, msg, status=None, code=None): super().__init__(msg); self.status = status; self.code = code


# ───────────────────────── key + state ─────────────────────────
def _key(): return ai.kv_get('wa_key', secret=True)
def _st(): return ai.kv_get('wa_state') or {}
def _save(st): ai.kv_set('wa_state', st)


def _http(method, path, key, params=None, body=None, timeout=40):
    url = API + path + ('?' + urllib.parse.urlencode(params) if params else '')
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={'Authorization': f'Bearer {key}', 'User-Agent': 'Curio-Web',
                                                                         **({'Content-Type': 'application/json'} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(); return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read() or b'{}')
        except ValueError: j = {}
        err = (j.get('error') or {}) if isinstance(j, dict) else {}
        raise WAError(err.get('message') or f'WhatsApp said {e.code}', e.code, err.get('code')) from None


def _updates(key, offset, wait):
    p = {'timeout': max(0, min(25, int(wait))), 'limit': 50}
    if offset is not None: p['offset'] = offset
    status, j = _http('GET', '/updates', key, p, timeout=wait + 15)
    if status == 204 or not j: return None, []
    msgs = []
    for e in j.get('entry') or []:
        for ch in (e.get('changes') or []) if isinstance(e, dict) else []:
            v = ch.get('value') if isinstance(ch, dict) and ch.get('field') == 'messages' else None
            if isinstance(v, dict): msgs += [m for m in (v.get('messages') or []) if isinstance(m, dict)]
    return j.get('next_offset'), msgs


def send(key, to, text):
    for i in range(0, max(1, len(text)), 3900):                     # WhatsApp: 4,096 characters a message
        _http('POST', '/messages', key, body={'messaging_product': 'whatsapp', 'to': to, 'type': 'text', 'text': {'body': text[i:i + 3900]}})


def _typing(key, wamid):
    try: _http('POST', '/statuses', key, body={'messaging_product': 'whatsapp', 'status': 'read', 'message_id': wamid, 'typing_indicator': {'type': 'text'}}, timeout=10)
    except Exception: pass


# ───────────────────────── settings (Curio Web › Settings › AI models › WhatsApp) ─────────────────────────
def status(a=None):
    st = _st(); k = _key()
    c = _cloud()
    return {'connected': bool(k), 'chatting': bool(st.get('to')), 'last_in': st.get('last_in'), 'last_error': st.get('last_error') or '',
            'listening': (st.get('busy_until') or 0) > time.time(),
            'voice': bool(ai.kv_get('groq_key', secret=True)), 'cloud': bool(c), 'number': (c or {}).get('number') or '', 'owner': bool(st.get('owner')), 'verify': _verify_token(),
            'free_until': ((st.get('last_in_ts') or 0) + 24 * 3600) if c else 0}


def set_key(a):
    k = str(a.get('key') or '').strip()
    if not k: raise ValueError('Paste the API key from WhatsApp (Agents › your agent › API key).')
    try: off, _ = _updates(k, None, 0)                                 # checks the key; starts after old messages
    except WAError as e:
        if e.status in (401, 403) or e.code in (190, 100): raise ValueError('WhatsApp did not accept this key. Copy it again from the agent chat (Chat info › API key).')
        raise ValueError(f'Could not reach WhatsApp: {e}')
    ai.kv_set('wa_key', k, secret=True)
    _save({'offset': off, 'seen': [], 'last_error': ''})
    return status()


def forget(a=None):
    ai.kv_set('wa_key', None); _save({}); return status()


# ───────────────────────── one message ─────────────────────────
_SAVE = re.compile(r'^\s*(save|saved|ok save|haan|han|yes|save all|sab save)\b([\d ,]*)$', re.I)
_CANCEL = re.compile(r'^\s*(cancel|no|nahi|nahin|mat karo|chhor do|chor do)\s*$', re.I)
_DONE = re.compile(r'^\s*(done|dine|dn|don|ho gaya|hogaya|ho gya|kar liya|kr liya|kar li|kr li|parh li|padh li|parh liya|perh li|yes done|ok done|completed?|✅|✔️|👍)\s*[.!]*\s*$', re.I)
_NOPE = re.compile(r'^\s*(no|nahi|nhi|nahin|nai|skip|nahi kiya|nhi kiya)\s*[.!]*\s*$', re.I)
_HELP = re.compile(r'^\s*(help|madad|menu|\?|kya kar sakte ho\??|kya kya kar sakte ho\??)\s*$', re.I)
HELP = """*Curio — WhatsApp* 🤖
*Tasks:* "kal 5 baje client call" · "logo revise karna hai" (bina date = raw task)
*Notes:* "note: brand idea — …" · "yaad rakhna …"
*Paise:* "aaj 1200 lunch Meezan se" → list aayegi → *save* / *save 1 3* / *cancel*
*NoFap:* "main fail ho gaya" → reset · "urge aayi thi, bach gaya"
*Neend:* "2:30 soya, 7:40 utha" · "roz subah 7:30 pe poochna" (Curio subah khud poochega)
*Badlein:* "kal ka Dhuhr wudu done karo" · "Biryani wali entry ka title Office Lunch: Biryani karo" · "client call ko 6 baje karo" · "woh task delete karo"
*Curio Changes:* "Curio change: editor mein columns chahiye" → Docs › Curio Changes mein entry (screenshot bhi bhej sakte hain)
*Voice note:* bol kar bhejein — Curio sun kar likh leta hai
*Poochein:* "aaj kya karna hai?" · "is mahine kitna kharch hua?" · "Meezan mein kitna hai?" · "meri goals?"
*Reminders:* Tracker ke reminders yahan bhi aate hain (din mein ek message zaroor karein)
*new chat* = naya chat · *help* = yeh list"""
_NEW = re.compile(r'^\s*(/new|new chat|naya chat|nayi chat)\s*$', re.I)


def _m(v):
    try: return f'{float(v):,.0f}'
    except (TypeError, ValueError): return str(v)


def _card_line(i, p):
    if p['type'] == 'transfer': s = f"{i}. ↔ {_m(p['amount'])} {p.get('currency', '')} · {p.get('from_name')} → {p.get('to_name')} · {p['date']}"
    else:
        sign = '+' if p.get('kind') == 'income' else '−'
        s = f"{i}. {sign}{_m(p['amount'])} {p.get('currency', '')} · {p.get('category') or ''} · {p.get('account') or '?'} · {p['date']}"
        if p.get('title') and p['title'] != p.get('category'): s += f" · {p['title']}"
    if p.get('status') == 'saved': s += '  ✅'
    elif p.get('problem'): s += f"  ⚠ {p['problem']}"
    return s


def _chat_id(st, now):
    day = now.strftime('%Y-%m-%d')
    if st.get('chat_day') != day: st['chat_id'] = None; st['chat_day'] = day     # a new Ask AI chat every day
    return st.get('chat_id')


_CLAIM = re.compile(r'(kar diya|kar di\b|kar raha hoon|kar rahi hoon|kar dunga|mark kar|add kar|update kar|record kar|reset kar|save kar diya|delete kar|done mark|marked|added|updated|recorded)', re.I)


def _ask(st, now, text, ctx, images):
    """Ask AI for WhatsApp — fast; if ChatGPT's filter refuses (it sometimes flags Tracker words), once more without the extras"""
    a = {'id': _chat_id(st, now), 'title': 'WhatsApp · ' + now.strftime('%d %b'), 'text': text, 'tracker_write': True, 'write_ctx': ctx, 'effort': 'low', **({'images': images} if images else {})}
    try: return ai.ask(a)
    except Exception as e:
        if 'flagged' not in str(e).lower() and 'policy' not in str(e).lower(): raise
        safe = '\n'.join(l for l in ctx.split('\n') if not l.startswith('Quit'))
        return ai.ask({**a, 'write_ctx': safe, 'effort': None, 'images': None})


def _reminder_answer(st, text, ctx_id):
    """10.80: "done" / "no" right after a check-in or task reminder → that exact one, no AI guessing"""
    lines = [l for l in re.split(r'[\n]+', text) if l.strip()]
    if not lines: return None
    yes = all(_DONE.match(l) for l in lines); no = all(_NOPE.match(l) for l in lines)
    if not (yes or no): return None
    r = st.get('sent_meta', {}).get(ctx_id) if ctx_id else None
    if not r:
        if st.get('last_event') != 'reminder': return None                       # the last thing was a chat, not a reminder → let the AI read it
        open_ = [x for x in st.get('reminders', []) if not x.get('answered') and time.time() - x['ts'] < 5 * 3600]
        if not open_: return None
        r = open_[-1]
    import tracker
    r['answered'] = True; st['last_event'] = 'chat'
    for x in st.get('reminders', []):
        if x.get('id') == r['id'] and x.get('day') == r['day']: x['answered'] = True
    if no and r['kind'] == 'task':                                   # 10.96m: a one-off task is not "left empty" — it moves to tomorrow
        try:
            t = tracker.call('task', {'id': int(r['id'])}) or {}
            if not t.get('repeat') and not t.get('done_at'):
                nd = (datetime.now(PK) + timedelta(days=1)).strftime('%Y-%m-%d')
                tracker.call('task_save', {'task': {'id': int(r['id']), 'day': nd}})
                st['moved_task'] = {'id': int(r['id']), 'title': r['title'], 'ts': time.time()}
                when = datetime.strptime(nd, '%Y-%m-%d').strftime('%a %-d %b') + (f" · {datetime.strptime(t['time'], '%H:%M').strftime('%-I:%M %p')}" if t.get('time') else '')
                return random.choice([
                    f"Theek hai — *{r['title']}* kal ({when}) pe move kar diya. Kal ye *lazmi* karna hai 💪\nYa aaj hi thori der baad? Time likh do (jaise \"9 baje\"), main wahan rakh dunga.",
                    f"Koi baat nahi, *{r['title']}* kal ({when}) pe chala gaya — kal isay chhorna nahi 🙂\nAaj hi karna ho to bas time likh do, jaise \"10 baje\".",
                    f"Done, *{r['title']}* → kal ({when}). Ye task hai, habit nahi — kal pakka. Ya aaj ka koi aur time? Likh do (\"9:30\")."])
        except Exception as e: print('task move', str(e)[:160], flush=True)
    if no: return f"Theek hai — *{r['title']}* aaj khali chhor diya."
    try:
        if r['kind'] == 'habit': tracker.call('habit_log', {'id': int(r['id']), 'day': r['day'], 'state': 'done'})
        else: tracker.call('task_done', {'id': int(r['id']), 'on': True})
        return f"✅ {r['title']} · {r['day']} → done"
    except Exception as e: return f"⚠ {r['title']} mark nahi hua: {str(e)[:140]}"


_BANK_ONE = re.compile(r'^\s*#?(\d{1,4})\s*[:.-]?\s*(haan|han|ha|ok|theek|thik|sahi|yes|ignore|skip|chhor do|chor do|reversal|refund|reverse)\s*[.!]*\s*$', re.I)
_BANK_ALL = re.compile(r'^\s*((sab|all)\s*(theek|thik|ok|sahi|haan|han|done)|(haan|ok|theek)\s+sab)\b[\s.!a-z]*$', re.I)


def _bank_quick(text):
    """'#12 haan' / '12 ignore' / 'sab theek' → booked (or skipped) at once; anything longer goes to the AI"""
    m1, m2 = _BANK_ONE.match(text or ''), _BANK_ALL.match(text or '')
    if not m1 and not m2: return None
    import bank
    try:
        if not bank.pending(): return None
        if m2: return bank.answer({'n': 'all', 'as': 'ok'})
        w = m1.group(2).lower()
        how = 'ignore' if w in ('ignore', 'skip', 'chhor do', 'chor do') else 'reversal' if w in ('reversal', 'refund', 'reverse') else 'ok'
        return bank.answer({'n': m1.group(1), 'as': how})
    except ValueError as e: return f'⚠ {e}'
    except Exception as e: print('bank quick', e, flush=True); return None


_UP = re.compile(r'^\s*(haan|han|haa|ha|ji|jee|yes|yup|ya|yeah|ok|g|uth gaya|utth gaya|uth gya|utth gya|uth gayi|utth gayi|uth gai|jaag gaya|jag gaya|utha hua hoon|uth chuka|good morning|gm)\b[\s!.,a-z]*$', re.I)
_NOT_UP = re.compile(r'^\s*(nahi|nhi|nahin|nai|no|abhi nahi|abhi nhi|so raha|so rha|thori der|5 min|10 min|baad mein)\b', re.I)


def _sleep_answer(st, sa, text, now):
    """→ a reply (str), a hint for the AI '(Curio: …)', or None (not about sleep)"""
    import tracker
    has_time = bool(re.search(r'\b\d{1,2}[:.]\d{2}\b|\b\d{1,2}\s*(baje|bje|am|pm)\b|\bso(ya|yi|ye|\s*ga)|\butt?h[ae]|usual|wahi|same|roz wal', text, re.I))
    if time.time() - sa['ts'] > (5 if sa['stage'] == 'up' else 2) * 3600: sa['stage'] = None; return None
    if sa['stage'] == 'up' and not has_time:
        if _NOT_UP.match(text): return 'Theek hai 😴 thori der baad phir poochunga.'
        if not _UP.match(text): return None
        sa['stage'] = 'times'; sa['ts'] = time.time(); st['last_event'] = 'sleep_ask'
        try: tracker.run(tracker.sleep_ask_done)
        except Exception: pass
        try: u = tracker.call('sleep', {'mode': 'week'}); bed = u.get('bed') or ''
        except Exception: bed = ''
        return (f"Good morning! 🌞 Raat kitne baje soye the, aur utthe kab — abhi ({now:%-I:%M})?\n"
                f"Jaise: \"1:15 soya, 7:35 utha\"" + (f" · ya \"usual\" ({bed})" if bed else ''))
    if not has_time: return None
    sa['stage'] = None
    u = {}
    try: u = tracker.call('sleep', {'mode': 'week'})
    except Exception: pass
    return (f"(Curio: this answers the morning sleep question. Log the night with @@SLEEP, day {now:%Y-%m-%d}. If only one time is given it is the bed time "
            f"and wake = {now:%H:%M}. \"usual / wahi\" = bed {u.get('bed', '?')}, wake {u.get('wake', '?')}. Then compare it as the sleep rule says. If the message is clearly about something else, ignore this note.)")


def _pending(st):
    """the cards of the last WhatsApp answer that still wait for Save"""
    cid, mi = st.get('chat_id'), st.get('cards_msg')
    if not cid or mi is None: return None, []
    c = ai.chat({'id': cid})
    if not c or mi >= len(c['msgs']): return None, []
    acts = c['msgs'][mi].get('actions') or []
    return c, [(i, p) for i, p in enumerate(acts) if p.get('status') == 'pending']


def _media(c, mid):
    """a WhatsApp picture / voice note / file → (bytes, mime)"""
    info = _g('GET', f'/{mid}', c['token'])
    req = urllib.request.Request(info['url'], headers={'Authorization': f"Bearer {c['token']}", 'User-Agent': 'Curio-Web'})
    with urllib.request.urlopen(req, timeout=60) as r: return r.read(), (info.get('mime_type') or r.headers.get('Content-Type') or 'application/octet-stream').split(';')[0]


def handle(key, st, m, c=None):
    """→ the reply text"""
    import base64, r2
    now = datetime.now(PK); text = ''; images = []; heard = ''
    t = m.get('type')
    if t == 'text': text = ((m.get('text') or {}).get('body') or '').strip()
    btn = str(m.get('btn') or '')
    mv = st.get('moved_task')
    if mv and text and time.time() - mv.get('ts', 0) < 3 * 3600:      # 10.96m: "9 baje" right after a task was moved → today at that time
        tm = re.fullmatch(r'\s*(?:aaj\s*)?(\d{1,2})(?:[:.](\d{2}))?\s*(baje|bje|am|pm)?\s*(?:pe|par|ko|kar lunga|karunga)?\s*[.!]*\s*', text, re.I)
        if tm:
            hh, mm, ap = int(tm.group(1)), int(tm.group(2) or 0), (tm.group(3) or '').lower()
            if ap == 'pm' and hh < 12: hh += 12
            elif ap != 'am' and hh < 12 and hh + 12 > now.hour and hh <= now.hour: hh += 12
            if 0 <= hh < 24 and 0 <= mm < 60:
                import tracker
                tracker.call('task_save', {'task': {'id': mv['id'], 'day': now.strftime('%Y-%m-%d'), 'time': f'{hh:02d}:{mm:02d}', 'remind': 10}})
                st.pop('moved_task', None)
                return f"✅ *{mv['title']}* aaj {datetime(2000, 1, 1, hh, mm):%-I:%M %p} pe rakh diya — 10 minute pehle yaad dilaunga."
    if btn.startswith('bank:'):                                       # 10.96m: a tap under a bank email question
        import bank
        try: return bank.tap(btn)
        except ValueError as e: return f'⚠ {e}'
    if btn == 'rem:done': text = 'done'                                # 10.96k: the Done / Not today buttons under a reminder
    elif btn == 'rem:skip': text = 'skip'
    elif t in ('audio', 'voice'):
        if not c: return 'Voice note yahan abhi nahi samajh sakta — likh kar bhejein.'
        try:
            data, mime = _media(c, (m.get(t) or {}).get('id'))
            text = heard = ai.transcribe(data, mime, 'voice.' + (mime.split('/')[-1].split(';')[0] or 'ogg'))
        except Exception as e: return f'⚠ Voice note text mein nahi badal saka: {str(e)[:160]}'
        if not text: return 'Voice note mein kuch samajh nahi aaya — dobara bolein ya likh dein.'
    elif t in ('image', 'document', 'video', 'sticker'):
        o = m.get(t) or {}; text = (o.get('caption') or '').strip()
        if c and t in ('image', 'document'):
            try:
                data, mime = _media(c, o.get('id'))
                name = o.get('filename') or f"whatsapp-{now:%Y%m%d-%H%M%S}.{(mime.split('/')[-1] or 'jpg').replace('jpeg', 'jpg')}"
                f = r2.put_bytes(name, mime, data)
                st['last_media'] = {'url': f['url'], 'mime': mime, 'name': name, 'ts': time.time(), 'kind': 'image' if mime.startswith('image/') else 'file'}
                if mime.startswith('image/') and len(data) < 3_500_000: images = ['data:' + mime + ';base64,' + base64.b64encode(data).decode()]
            except Exception as e: return f'⚠ Picture save nahi ho saki: {str(e)[:160]}'
        if not text:
            if st.get('last_media') and time.time() - st['last_media']['ts'] < 60: text = '(Main ne ek picture bheji hai, bina text ke. Agar pichli baat se saaf hai ke kahan lagani hai to wahan "image": true ke saath add karo, warna mujh se poocho kahan add karun.)'
            else: return 'Yeh cheez abhi nahi samajhta — likh kar bhejein.'
    ctx_id = (m.get('context') or {}).get('id')
    hint = ''
    sa = st.get('sleep_ask')
    if sa and sa.get('stage') and time.time() - sa['ts'] < 8 * 3600 and text:           # 10.82: the morning sleep question
        r_ = _sleep_answer(st, sa, text, now)
        if isinstance(r_, str) and not r_.startswith('('): return r_
        hint = r_ or ''
    if t == 'text' and not _pending(st)[1]:
        quick = _reminder_answer(st, text, ctx_id)
        if quick: return quick
    q = st.get('sent_ids', {}).get(ctx_id)
    if _NEW.match(text): st['chat_id'] = None; st['cards_msg'] = None; return 'Naya chat shuru ✨'
    if _HELP.match(text): return HELP
    bq = _bank_quick(text)                                         # 10.87: short answers to the bank questions, no AI needed
    if bq: return bq
    if q and text: text = f'(Replying to your message: "{q[:200]}") {text}'
    sv, cn = _SAVE.match(text), _CANCEL.match(text)
    if sv or cn:
        c, pend = _pending(st)
        if pend:
            nums = [int(x) for x in re.findall(r'\d+', sv.group(2))] if sv else []
            out = []
            for n, (i, p) in enumerate(pend, 1):
                if nums and n not in nums: continue
                try:
                    r = ai.fin_card({'id': c['id'], 'msg': st['cards_msg'], 'i': i, **({'cancel': True} if cn else {})})
                    out.append(_card_line(n, r) if not cn else f'{n}. ✖ cancel')
                except Exception as e: out.append(f'{n}. ⚠ {e}')
            return ('Save ho gaya:\n' if sv else 'Theek hai, chhor diya:\n') + '\n'.join(out)
    if st.get('pending_del') and (sv or cn or re.match(r'^\s*(haan|han|ji|jee|yes|ok)\s*$', text, re.I)):
        return _do_deletes(st, not cn)
    ctx = _write_ctx(st)
    if hint: text = hint + ' ' + text
    r = _ask(st, now, text, ctx, images)
    st['chat_id'] = r['id']; msg = r['msg']; acts = msg.get('actions') or []
    reply = (msg.get('content') or '').strip()
    if not msg.get('adds') and not acts and _CLAIM.search(reply) and not reply.rstrip().endswith('?'):
        try:                                                  # 10.80: it said "kar diya" but sent no action → ask once more for the lines
            r2 = _ask(st, now, '(Curio: you said you did / are doing something but gave no @@ line, so NOTHING happened. Now give only the @@ lines '
                                'for what the user asked — or say in one line why it cannot be done.)', ctx, [])
            m2 = r2['msg']
            if m2.get('adds') or m2.get('actions'):
                msg = {**m2, 'content': reply}; acts = m2.get('actions') or []; r = r2
            else: reply = (m2.get('content') or reply).strip()
        except Exception: pass
    st['last_event'] = 'chat'
    done = _apply(msg.get('adds') or [], st)
    if done: reply = (reply + '\n\n' if reply else '') + '\n'.join(done)
    if heard: reply = f'🎤 _{heard[:300]}_\n\n' + reply
    if acts:
        st['cards_msg'] = r['index']
        lines = [_card_line(n, p) for n, p in enumerate(acts, 1)]
        reply += ('\n\n' if reply else '') + '\n'.join(lines)
        if any(p.get('status') == 'pending' and not p.get('problem') for p in acts):
            reply += '\n\nSave karna hai? "save" likhein (ya "save 1 3"), chhorna ho to "cancel".'
    return reply or '…'


def _write_ctx(st=None):
    """10.72: what the WhatsApp AI may change — with ids (check-ins, tasks, recent money, Docs databases).
    10.86: Docs, Tracker and Finance are read at the same time (three threads), not one after another — a faster reply."""
    import tracker, fin, pages
    from concurrent.futures import ThreadPoolExecutor
    dbs_box = {}

    def dbs():
        if 'v' not in dbs_box: dbs_box['v'] = _doc_dbs()
        return dbs_box['v']

    def docs_part():
        rec = list((st or {}).get('recent_rows') or [])
        dbid = dbs().get('curio changes')
        import vault
        if dbid and vault.cut():
            rows = [{'id': r['path'], 'title': r['title']} for r in vault.rows(dbid)[-8:]]
            rec += [{'id': r['id'], 'title': r['title'], 'page': 'Curio Changes'} for r in rows if r['id'] not in {x['id'] for x in rec}]
        elif dbid:
            rows = pages.run(lambda: pages.db_get(dbid))['rows'][-8:]
            rec += [{'id': r['id'], 'title': r['title'], 'page': 'Curio Changes'} for r in rows if r['id'] not in {x['id'] for x in rec}]
        return ('Recent Docs entries (row id: page › title): ' + '; '.join(f"{r['id']}: {r['page']} › {r['title']}" for r in rec[-14:])) if rec else ''

    def tk(c):
        M = tracker.M; t = M.today(); y = t - timedelta(days=1); o = []
        logs = {(r[0], r[1]): r[2] for r in c.execute('SELECT habit_id, day, state FROM habit_log WHERE day>=?', (M.iso(y),))}
        hs = [h for h in M.habits(c) if h.get('kind', 'build') == 'build']
        o.append('Check-ins (id: name time — yesterday / today): ' + '; '.join(
            f"{h['id']}: {h['name']}{' ' + h['time'] if h.get('time') else ''} — {logs.get((h['id'], M.iso(y))) or '-'} / {logs.get((h['id'], M.iso(t))) or '-'}" for h in hs[:60]))
        lo, hi = M.iso(t - timedelta(days=7)), M.iso(t + timedelta(days=14))
        ts = [x for x in M.tasks(c) if (not x['day'] and not x['done_at']) or (x['day'] and lo <= x['day'] <= hi)]
        an = {a['id']: a['name'] for a in M.areas(c)}
        o.append('Task boards: ' + ', '.join(an.values()))
        o.append('Tasks (#id day time title [state] board): ' + '; '.join(
            f"#{x['id']} {x['day'] or 'no-date'} {x['time'] or ''} {x['title']} [{'done' if x['done_at'] else 'open'}] {an.get(x.get('area_id'), 'no board')}" for x in ts[:80]))
        qs = M.habits(c, 'quit')
        if qs: o.append('Quit / NoFap (id: name — days clean): ' + '; '.join(f"{q['id']}: {q['name']} — {M.quit_stats(c, q)['days']} days" for q in qs))
        sl = M.sleep_nights(c, t - timedelta(days=8), t)
        o.append('Sleep (woke-up day: bed → wake = slept, sleep id): ' + '; '.join(
            f"{M.iso(n + timedelta(days=1))}: {r['bed'][11:16]} → {r['wake'][11:16]} = {M.hm(r['minutes'])}{' (guessed from usual times — not real, do not compare)' if r.get('auto') else ''} (id {r['id']})" for n, r in sorted(sl.items())))
        o.append(f"Sleep goal {M.hm(int(M.setting(c, 'sleep_goal') or 450))} a night · usual bed {M.setting(c, 'sleep_usual_bed') or '?'}, wake {M.setting(c, 'sleep_usual_wake') or '?'}"
                 f" · morning WhatsApp sleep question: {'on' if M.setting(c, 'sleep_ask') == '1' else 'off'}")
        return '\n'.join(o)

    def fx(con):
        from finance import ledger
        rows = ledger.list_transactions(con, limit=30)
        o = ['Recent Finance transactions (#id date amount title | category | account): ' + '; '.join(
            f"#{r['id']} {r['date']} {'+' if r['kind'] == 'income' else '-'}{r['amount'] / 100:g} {r['currency']} {r['title'] or ''} | {r['category_name'] or '-'} | {r['account_name']}" for r in rows)]
        o.append('Accounts: ' + ', '.join(a['name'] for a in ledger.accounts(con, True) if a.get('kind') != 'person'))
        try:
            from finance import udhaar as UD
            pp = UD.people(con)
            if pp: o.append('Lend & Borrow (person: balance; + they owe you): ' + '; '.join(f"{p['name']}: {p['balance'] / 100:g}" for p in pp[:30]))
        except Exception: pass
        o.append('Categories: ' + ', '.join(f"{c['name']} ({c['kind']})" for c in ledger.categories(con)))
        return '\n'.join(o)

    def bank_part():
        import bank
        return bank.ctx()

    jobs = {'docs': docs_part, 'tracker': lambda: tracker.run(tk), 'fin': lambda: fin.run(fx), 'bank': bank_part,
            'dbs': lambda: 'Docs pages with a database: ' + ', '.join(sorted(dbs().keys())[:40])}
    res = {}
    with ThreadPoolExecutor(5) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
        for k, f in futs.items():
            try: res[k] = f.result() or ''
            except Exception as e: res[k] = {'tracker': f'(Tracker not readable: {e})', 'fin': f'(Finance not readable: {e})'}.get(k, '')
    out = []
    # 10.88: what Curio itself said last — the user's message is almost always an answer to it ("reverse hui hai" after a bank question)
    said = [v for v in list(((st or {}).get('sent_ids') or {}).values())[-4:] if v]
    if said: out.append('WHAT CURIO LAST SENT THE USER ON WHATSAPP (newest last) — read the user\'s message as a reply to the newest one first: ' +
                        ' ||| '.join(x.replace('\n', ' / ')[:260] for x in said) +
                        '. Example: after a bank question, "reverse ho gaya / reverse hui hai / refund aa gaya" means that payment was reversed → @@BANK with "as": "reversal". '
                        '"tension not" = "no tension", not stress. Answer the actual point; do not ask how they feel unless they talk about feelings.')
    if res['bank']: out.append(res['bank'])
    out.append('WHATSAPP STYLE: reply like a friend in chat — 1 to 4 short lines, easy words, English + Roman Urdu mix; vary how you start and phrase things '
               '(never the same opening twice in a row); no long lists unless asked.')
    if res['docs']: out.append(res['docs'])
    rem = [x for x in (st or {}).get('reminders', []) if time.time() - x['ts'] < 6 * 3600]
    if rem: out.append('Reminders Curio sent on WhatsApp lately (newest last; a short "done"/"yes" usually means the newest one): ' +
                       '; '.join(f"{x['title']} ({x['kind']} id {x['id']}, {datetime.fromtimestamp(x['ts'], PK):%H:%M}{', answered' if x.get('answered') else ''})" for x in rem[-6:]))
    m = (st or {}).get('last_media')
    if m and time.time() - m['ts'] < 7200: out.append(f"Last picture/file the user sent: {m['name']} ({int((time.time() - m['ts']) / 60)} min ago) — attach it with \"image\": true")
    out += [x for x in (res['tracker'], res['fin'], res['dbs']) if x]
    return '\n'.join(out)


def _doc_dbs():
    """page title (lower) → database id, for pages that hold a database (10.96: after the cut, Morrow's databases → path)"""
    import pages, vault
    if vault.cut(): return vault.databases()
    return pages.run(_doc_dbs_in)


def _doc_dbs_in():
    import pages
    found = {}
    with pages.connect() as c:
        for r in c.execute("SELECT title, content FROM docs WHERE archived=0 AND db IS NULL AND content LIKE '%\"dbId\"%'"):
            m = re.search(r'"dbId"\s*:\s*"([0-9a-f]+)"', r['content'] or '')
            if m and r['title']: found.setdefault(r['title'].strip().lower(), m.group(1))
        for r in c.execute('SELECT id, title FROM dbs'):
            if (r['title'] or '').strip() and r['title'] != 'Untitled': found.setdefault(r['title'].strip().lower(), r['id'])
    return found


def _para(text):
    import uuid
    return {'id': str(uuid.uuid4()), 'type': 'paragraph', 'props': {'textColor': 'default', 'backgroundColor': 'default', 'textAlignment': 'left'},
            'content': [{'type': 'text', 'text': text, 'styles': {}}], 'children': []}


def _find_page(name):
    import pages, vault
    if vault.cut(): return vault.find_page(name)                       # 10.96: a Morrow page's path after the cut
    return pages.run(_find_page_in, name)


def _find_page_in(name):
    import pages
    n = (name or '').strip().lower()
    with pages.connect() as c:
        rows = c.execute('SELECT id, title FROM docs WHERE archived=0 AND db IS NULL').fetchall()
    for r in rows:
        if (r['title'] or '').strip().lower() == n: return r['id']
    for r in rows:
        if n and n in (r['title'] or '').lower(): return r['id']
    return None


def _img_block(st):
    import uuid
    m = st.get('last_media')
    if not m or time.time() - m['ts'] > 7200: raise ValueError('koi picture nahi mili — pehle picture bhejein')
    if m['kind'] == 'image':
        return {'id': str(uuid.uuid4()), 'type': 'image', 'props': {'url': m['url'], 'name': m['name'], 'caption': '', 'showPreview': True, 'previewWidth': 640, 'textAlignment': 'left', 'backgroundColor': 'default'}, 'children': []}
    return {'id': str(uuid.uuid4()), 'type': 'file', 'props': {'url': m['url'], 'name': m['name'], 'caption': '', 'backgroundColor': 'default'}, 'children': []}


def _append(pages, pid, blocks):
    doc = pages.get_doc(pid); old = json.loads(doc.get('content') or '[]') if doc else []
    old = [b for b in old if not (b.get('type') == 'paragraph' and not b.get('content') and not b.get('children'))] if len(old) <= 1 else old
    pages.update(pid, {'content': json.dumps(old + blocks)}); return (doc or {}).get('title') or ''


def _V():
    import vault
    return vault.cut()


def _board(name):
    """10.96m: a board name from the AI → its id (None when there is no such board)"""
    if not name: return None
    import tracker
    n = str(name).strip().lower()
    bs = tracker.call('areas', {})
    m = [b for b in bs if b['name'].lower() == n] or [b for b in bs if n in b['name'].lower() or b['name'].lower() in n]
    return m[0]['id'] if m else None


_WD = {'mon': 0, 'tue': 1, 'wed': 2, 'thu': 3, 'fri': 4, 'sat': 5, 'sun': 6}


def _rule(v):
    """10.96l: a repeat from the AI → Tracker's rule (with "keep": he asked for it). None = no repeat / stop it."""
    if not v: return None
    if isinstance(v, str):
        t = v.lower().strip()
        if t in ('daily', 'day', 'every day', 'har roz', 'roz'): return {'every': 'day', 'n': 1, 'keep': True}
        if t in ('weekdays', 'mon-fri'): return {'every': 'week', 'n': 1, 'days': [0, 1, 2, 3, 4], 'keep': True}
        if t in ('mon-sat', 'except sunday', 'sunday ke ilawa'): return {'every': 'week', 'n': 1, 'days': [0, 1, 2, 3, 4, 5], 'keep': True}
        if t in ('weekly', 'every week'): return {'every': 'week', 'n': 1, 'keep': True}
        if t in ('monthly', 'every month'): return {'every': 'month', 'n': 1, 'keep': True}
        raise ValueError(f'repeat samajh nahi aaya: {v}')
    ev = str(v.get('every') or 'day'); n = max(1, int(v.get('n') or 1))
    if ev not in ('day', 'week', 'month'): raise ValueError(f'repeat samajh nahi aaya: {v}')
    r = {'every': ev, 'n': n, 'keep': True}
    if ev == 'week' and v.get('days'):
        r['days'] = sorted({_WD.get(str(d).lower()[:3], d) if not isinstance(d, int) else d for d in v['days']} & set(range(7)))
    return r


def _apply(adds, st):
    """10.71/10.72: run the AI's @@ lines (Tracker, Finance, Docs). Deletes wait for "haan" / "save". → lines for the reply"""
    import tracker, fin, pages, vault
    out = []
    for x in adds[:10]:
        k = x.get('kind'); name = x.get('title') or x.get('id') or k
        try:
            if k == 'task':
                day = x.get('day') if re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(x.get('day') or '')) else None
                tm = x.get('time') if day and re.fullmatch(r'\d{2}:\d{2}', str(x.get('time') or '')) else None
                rule = _rule(x.get('repeat')) if x.get('repeat') else None
                aid = _board(x.get('board'))
                nid = tracker.call('task_save', {'task': {**({'area_id': aid} if aid else {}), 'title': str(x.get('title') or '').strip()[:200], 'day': day or (datetime.now(PK).strftime('%Y-%m-%d') if rule else None), 'time': tm,
                                                    'minutes': int(x.get('minutes') or 30), 'remind': 10 if tm else -1, **({'repeat': rule} if rule else {})}})
                if rule and nid:
                    try: tracker.call('task_next', {'id': int(nid)})
                    except Exception as e: print('task_next', str(e)[:120], flush=True)
                out.append('✅ Task: ' + str(x.get('title')) + (f' · {day}' if day else ' · raw (bina date)') + (f' {tm}' if tm else '') + (f" · 🔁 {__import__('myday').repeat_text(rule)}" if rule else ''))
            elif k == 'task_edit':
                tid = int(x['id']); old = tracker.call('task', {'id': tid})
                if not old: raise ValueError('task nahi mila')
                t = {'id': tid}
                for f in ('title', 'day', 'time', 'minutes'):
                    if f in x and f != 'id': t[f] = x[f]
                if 'time' in t: t['remind'] = 10 if t['time'] else -1
                if 'repeat' in x: t['repeat'] = _rule(x['repeat'])                 # 10.96l: repeat / stop repeating
                if x.get('board'): t['area_id'] = _board(x['board']) or t.get('area_id')   # 10.96m: move it to a board
                if len(t) > 1: tracker.call('task_save', {'task': t})
                if 'done' in x: tracker.call('task_done', {'id': tid, 'on': bool(x['done'])})
                if t.get('repeat'):
                    try: tracker.call('task_next', {'id': tid})                    # 10.96l: the next day's copy right away
                    except Exception as e: print('task_next', str(e)[:120], flush=True)
                new = tracker.call('task', {'id': tid})
                rp = new.get('repeat'); rp = json.loads(rp) if isinstance(rp, str) else rp
                out.append(f"✅ Task badla: {new['title']} · {new['day'] or 'bina date'} {new['time'] or ''}" + (' · done ✔' if new.get('done_at') else '')
                           + (f" · 🔁 {__import__('myday').repeat_text(rp)}" if rp else (' · repeat band' if 'repeat' in x else '')))
            elif k == 'check':
                hid = int(x['id']); day = str(x.get('day') or '')[:10]; state = {'clear': None, 'undo': None}.get(x.get('state'), x.get('state') or 'done')
                if state not in ('done', 'skip', None): raise ValueError('state done/skip/clear')
                tracker.call('habit_log', {'id': hid, 'day': day or None, 'state': state})
                h = tracker.call('habit', {'id': hid})
                out.append(f"✅ Check-in: {h['name']} · {day or 'aaj'} → {state or 'khali'}")
            elif k == 'sleep':
                day = str(x.get('day') or '')[:10]
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day): raise ValueError('kis din utthe?')
                if not all(re.fullmatch(r'\d{1,2}:\d{2}', str(x.get(f) or '')) for f in ('bed', 'wake')): raise ValueError('sone aur uthne ke dono time chahiye (jaise 02:30 aur 07:40)')
                x['bed'], x['wake'] = (str(x[f]).zfill(5) for f in ('bed', 'wake'))
                def fsl(c, day=day):
                    from datetime import date as _date
                    n = _date.fromisoformat(day) - timedelta(days=1); r = tracker.M.sleep_nights(c, n, n).get(n)
                    return r['id'] if r else None
                sid = tracker.run(fsl)
                tracker.call('sleep_save', {'day': day, 'bed': x['bed'], 'wake': x['wake'], **({'id': sid} if sid else {})})
                line = f"✅ Neend: {x['bed']} → {x['wake']} (utthe {day})"
                try:
                    z = tracker.call('sleep_summary', {'day': day}); M_ = tracker.M
                    if z.get('mins'):
                        line += f" = *{M_.hm(z['mins'])}*"
                        bits = ([f"kal {M_.hm(z['yesterday'])}"] if z.get('yesterday') else []) + ([f"{z['n']} din avg {M_.hm(z['avg'])}"] if z.get('avg') else []) + [f"goal {M_.hm(z['goal'])}"]
                        line += '\n📊 ' + ' · '.join(bits)
                except Exception: pass
                if st is not None and st.get('sleep_ask'): st['sleep_ask']['stage'] = None
                try: tracker.run(tracker.sleep_ask_done) if day == datetime.now(PK).strftime('%Y-%m-%d') else None
                except Exception: pass
                out.append(line)
            elif k == 'sleep_ask':
                w = str(x.get('wake') or '').strip()
                if w and not re.fullmatch(r'\d{1,2}:\d{2}', w): raise ValueError('uthne ka time jaise 07:30')
                on = x.get('on', True) not in (False, 'false', 0, 'off')
                tracker.call('sleep_usual', {'ask': on, **({'wake': w.zfill(5)} if w else {})})
                u = tracker.call('sleep', {'mode': 'week'})
                out.append(f"✅ Subah neend ka sawal: {'on — roz ' + u['wake'] + ' baje poochunga' if on else 'band'}")
            elif k in ('quit_slip', 'quit_urge'):
                qid = int(x['id']); when = str(x.get('when') or '')[:16].replace(' ', 'T') or None
                tracker.call('quit_log', {'id': qid, 'kind': 'relapse' if k == 'quit_slip' else 'urge', 'note': 'WhatsApp', **({'when': when} if when else {})})
                q = tracker.call('quit', {}); q = next((z for z in q if z['id'] == qid), {}) if isinstance(q, list) else {}
                out.append(f"✅ {q.get('name', 'Quit')}: " + ('reset — count phir se shuru, history mehfooz' if k == 'quit_slip' else 'urge beaten 💪'))
            elif k == 'lend':
                def ld(con, x=x):
                    from finance import ledger
                    acc = None
                    if x.get('account'):
                        m = [a for a in ledger.accounts(con, True) if str(x['account']).lower() in a['name'].lower() and a.get('kind') != 'person']
                        if not m: raise ValueError(f"account '{x['account']}' nahi mila")
                        acc = m[0]['id']
                    return acc
                acc = fin.run(ld)
                what = {'lend': 'lent', 'lent': 'lent', 'got_back': 'got_back', 'borrow': 'borrowed', 'borrowed': 'borrowed', 'paid_back': 'paid_back'}.get(str(x.get('what') or 'lent'), 'lent')
                fin.call('udhaar_add', {'person': x['person'], 'what': what, 'amount': x['amount'], 'account': acc, 'date': x.get('date'), 'note': x.get('note') or ''})
                out.append(f"✅ Lend & Borrow: {x['person']} · {what.replace('_', ' ')} · {float(x['amount']):g}" + (f" · {x['account']}" if acc else ''))
            elif k == 'page_new' and _V():                              # 10.96: Morrow after the cut
                parent = _find_page(x.get('parent')) if x.get('parent') else None
                body = str(x.get('text') or '') + ('\n\n' + vault.blocks_md([_img_block(st)]) if x.get('image') else '')
                vault.create_page(parent, str(x.get('title') or 'Untitled')[:200], body)
                out.append(f"✅ Naya Morrow page: {x.get('title')}" + (f" (andar: {x.get('parent')})" if parent else ''))
            elif k == 'page_new':
                parent = _find_page(x.get('parent')) if x.get('parent') else None
                def mkp(x=x, parent=parent):
                    d = pages.create(parent, str(x.get('title') or 'Untitled')[:200])
                    blocks = [_para(l) for l in str(x.get('text') or '').split('\n') if l.strip()] + ([_img_block(st)] if x.get('image') else [])
                    if blocks: pages.update(d['id'] if isinstance(d, dict) else d, {'content': json.dumps(blocks)})
                    return d['id'] if isinstance(d, dict) else d
                pid = pages.run(mkp)
                out.append(f"✅ Naya Docs page: {x.get('title')}" + (f" (andar: {x.get('parent')})" if parent else ''))
            elif k == 'note':
                tracker.call('notes_save', {'note': {'title': str(x.get('title') or '')[:200], 'content': str(x.get('content') or ''), 'tags': []}})
                out.append('📝 Note: ' + str(x.get('title') or x.get('content') or '')[:80])
            elif k == 'bank':                                           # 10.87: his answer to a bank-email question → only now booked
                import bank
                out.append(bank.answer(x))
            elif k == 'tx_edit':
                def ed(con, x=x):
                    from finance import ledger
                    tid = int(x['id']); r = ledger.transaction(con, tid)
                    if not r: raise ValueError('transaction nahi mili')
                    acc, cat = r['account_id'], r['category_id']
                    if x.get('account'):
                        m = [a for a in ledger.accounts(con, True) if str(x['account']).lower() in a['name'].lower()]
                        if not m: raise ValueError(f"account '{x['account']}' nahi mila")
                        acc = m[0]['id']
                    if x.get('category'):
                        m = [c for c in ledger.categories(con, r['kind']) if c['name'].lower() == str(x['category']).lower()]
                        cat = m[0]['id'] if m else ledger.add_category(con, str(x['category']), r['kind'])
                    amt = round(float(x['amount']) * 100) if x.get('amount') not in (None, '') else r['amount']   # 10.85: rupees → paisa (was saved 100× too small)
                    ledger.update_transaction(con, tid, x.get('date') or r['date'], acc, r['kind'], amt, r['fee'], x.get('title', r['title']) or '', cat, r['note'], r['attachment'])
                    try:                                              # 10.85: an entry booked from a bank email → confirmed + learned
                        import bank
                        cn = con.execute('SELECT name FROM categories WHERE id=?', (cat,)).fetchone() if cat else None
                        bank.confirmed(con, tid, cn['name'] if cn else None, x.get('title'))
                    except Exception as e: print('bank confirm', e, flush=True)
                    n = ledger.transaction(con, tid)
                    return f"✅ Finance badla: {n['date']} · {n['amount'] / 100:,.2f}".rstrip('0').rstrip('.') + f" · {n['title'] or ''}"
                out.append(fin.run(ed))
            elif k in ('tx_delete', 'task_delete'):
                st.setdefault('pending_del', []).append({'kind': k, 'id': int(x['id'])})
                out.append(f"🗑 Delete #{x['id']} ({'Finance' if k == 'tx_delete' else 'Task'}) — pakka? *haan* likhein, warna *cancel*")
            elif k == 'doc_row':
                dbs = _doc_dbs(); pg = str(x.get('page') or 'Curio Changes').strip().lower()
                dbid = dbs.get(pg) or next((v for kk, v in dbs.items() if pg in kk), None)
                if not dbid: raise ValueError(f"'{x.get('page')}' database nahi mila")
                if _V():                                                # 10.96: a row of a Morrow database after the cut
                    fm = vault.front(vault.split(vault.read(dbid) or '')[0]); props = {}
                    for pr in ((fm.get('database') or {}).get('properties') or []) if isinstance(fm.get('database'), dict) else []:
                        if pr.get('type') in ('status', 'select') and pr.get('name', '').lower() == 'status' and pr.get('options'): props[pr['name']] = pr['options'][0]['name']
                        if pr.get('type') == 'date': props[pr['name']] = datetime.now(PK).strftime('%Y-%m-%d')
                    body = str(x.get('details') or '')[:4000] + ('\n\n' + vault.blocks_md([_img_block(st)]) if x.get('image') else '')
                    rid = vault.add_row(dbid, str(x.get('title') or '')[:200], props, body)
                    st.setdefault('recent_rows', []).append({'id': rid, 'title': str(x.get('title') or ''), 'page': x.get('page') or 'Curio Changes'}); del st['recent_rows'][:-10]
                    out.append(f"✅ {x.get('page') or 'Curio Changes'}: {x.get('title')}" + (' 🖼' if x.get('image') else '')); continue
                def add_row(x=x, dbid=dbid):
                    d = pages.db_get(dbid); props = {}
                    for pr in d['db']['props']:
                        if pr.get('type') == 'status' and pr.get('options'): props[pr['id']] = pr['options'][0]['id']
                        if pr.get('type') == 'date': props[pr['id']] = datetime.now(PK).strftime('%Y-%m-%d')
                    row = pages.row_create(dbid, {'title': str(x.get('title') or '')[:200], 'props': props})
                    blocks = ([_para(str(x['details'])[:4000])] if x.get('details') else []) + ([_img_block(st)] if x.get('image') else [])
                    if blocks: pages.update(row['id'], {'content': json.dumps(blocks)})
                    return row['id']
                rid = pages.run(add_row)
                st.setdefault('recent_rows', []).append({'id': rid, 'title': str(x.get('title') or ''), 'page': x.get('page') or 'Curio Changes'}); del st['recent_rows'][:-10]
                out.append(f"✅ {x.get('page') or 'Curio Changes'}: {x.get('title')}" + (' 🖼' if x.get('image') else ''))
            elif k in ('row_add', 'page_add') and _V():                 # 10.96: add to a Morrow page / row after the cut
                path = str(x.get('id') or '') if k == 'row_add' else _find_page(x.get('page'))
                if not path or vault.read(path) is None: raise ValueError('entry nahi mili' if k == 'row_add' else f"page '{x.get('page')}' nahi mila")
                md = str(x.get('text') or '')[:4000] + ('\n\n' + vault.blocks_md([_img_block(st)]) if x.get('image') else '')
                if not md.strip(): raise ValueError('kya add karna hai?')
                vault.update(path, append=md); title = (vault.front(vault.split(vault.read(path))[0]).get('title') or path.rsplit('/', 1)[-1][:-3])
                out.append(f"✅ '{title}' mein add kiya" + (' 🖼' if x.get('image') else ''))
            elif k == 'row_add':
                rid = str(x.get('id') or '')
                def addr(x=x, rid=rid):
                    blocks = ([_para(str(x['text'])[:4000])] if x.get('text') else []) + ([_img_block(st)] if x.get('image') else [])
                    if not blocks: raise ValueError('kya add karna hai?')
                    if not pages.get_doc(rid): raise ValueError('entry nahi mili')
                    return _append(pages, rid, blocks)
                out.append(f"✅ '{pages.run(addr) or 'entry'}' mein add kiya" + (' 🖼' if x.get('image') else ''))
            elif k == 'page_add':
                pid = _find_page(x.get('page'))
                if not pid: raise ValueError(f"page '{x.get('page')}' nahi mila")
                def addp(x=x, pid=pid):
                    blocks = ([_para(str(x['text'])[:4000])] if x.get('text') else []) + ([_img_block(st)] if x.get('image') else [])
                    return _append(pages, pid, blocks)
                out.append(f"✅ Page '{pages.run(addp)}' mein add kiya" + (' 🖼' if x.get('image') else ''))
            else: out.append(f'⚠ {k}: yeh kaam abhi nahi hota')
        except Exception as e: out.append(f'⚠ Nahi hua ({name}): {str(e)[:140]}')
    return out


def _do_deletes(st, yes):
    import tracker, fin
    pend = st.pop('pending_del', None) or []
    if not yes: return 'Theek hai, kuch delete nahi kiya.'
    out = []
    for p in pend:
        try:
            if p['kind'] == 'tx_delete': fin.call('tx_delete', {'ids': [p['id']]})
            else: tracker.call('task_delete', {'id': p['id']})
            out.append(f"🗑 Delete ho gaya #{p['id']}")
        except Exception as e: out.append(f"⚠ #{p['id']}: {str(e)[:120]}")
    return '\n'.join(out)


# ───────────────────────── the clock ─────────────────────────
def tick():
    """called every minute by the clock: new WhatsApp messages → Ask AI → reply. Stays listening a few minutes after one."""
    key = _key()
    if not key: return {'wa': 'off'}
    st = _st(); now = time.time()
    if (st.get('busy_until') or 0) > now: return {'wa': 'busy'}
    st['busy_until'] = now + RUN_LIMIT + 20; _save(st)
    start, done, wait = now, 0, 0
    active_until = (st.get('last_in_ts') or 0) + ACTIVE_FOR
    try:
        while time.time() - start < RUN_LIMIT - 30:
            try: off, msgs = _updates(key, st.get('offset'), wait)
            except WAError as e:
                if e.status == 409 or e.code == 1752041: break                       # another check is already listening
                raise
            if off is not None: st['offset'] = off
            seen = st.setdefault('seen', [])
            for m in msgs:
                wid, frm = m.get('id'), str(m.get('from') or '')
                if not frm or frm.startswith('agent:') or wid in seen: continue
                seen.append(wid); del seen[:-60]
                st['to'] = frm; st['last_in'] = datetime.now(PK).isoformat(timespec='seconds'); st['last_in_ts'] = time.time()
                _save(st)                                                            # offset kept before the slow AI part
                _typing(key, wid)
                try: reply = handle(key, st, m)
                except Exception as e: reply = f'⚠ Curio ka AI abhi jawab nahi de saka: {str(e)[:200]}'
                try: send(key, frm, reply); done += 1; st['last_error'] = ''
                except WAError as e: st['last_error'] = f'send: {e}'
                active_until = time.time() + ACTIVE_FOR
            _save({**st, 'busy_until': start + RUN_LIMIT + 20})
            if time.time() > active_until: break                                     # quiet: the next minute checks again
            wait = 25
    except Exception as e:
        st['last_error'] = str(e)[:300]
    finally:
        st['busy_until'] = 0; _save(st)
    return {'wa': 'ok', 'answered': done}


# ═════════════════ 10.71: WhatsApp Cloud API (Meta's free test number, or your own new number) ═════════════════
# For when WhatsApp › Settings › Agents is not on your phone yet. Meta sends every message to /api/wa/hook (a webhook),
# Curio answers right away with the same Ask AI. Free: replies within 24 h of your last message cost nothing.
# Setup (Curio Web › Settings › WhatsApp): Phone number ID + access token + app secret from developers.facebook.com,
# then paste the webhook URL + verify token shown there into Meta (WhatsApp › Configuration › Webhook, field "messages").
import hashlib, hmac, secrets
GRAPH = 'https://graph.facebook.com/v21.0'


def _cloud(): return ai.kv_get('wa_cloud', secret=True) or None


def _verify_token():
    v = ai.kv_get('wa_cloud_verify')
    if not v: v = 'curio-' + secrets.token_hex(8); ai.kv_set('wa_cloud_verify', v)
    return v


def _g(method, path, token, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(GRAPH + path, data=data, method=method, headers={'Authorization': f'Bearer {token}', 'User-Agent': 'Curio-Web',
                                                                                    **({'Content-Type': 'application/json'} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: err = (json.loads(e.read() or b'{}').get('error') or {})
        except ValueError: err = {}
        raise WAError(err.get('message') or f'Meta said {e.code}', e.code, err.get('code')) from None


def cloud_send(c, to, text, st=None):
    for i in range(0, max(1, len(text)), 3900):
        r = _g('POST', f"/{c['phone_id']}/messages", c['token'], {'messaging_product': 'whatsapp', 'to': to, 'type': 'text', 'text': {'body': text[i:i + 3900]}})
        if st is not None:                                   # 10.77: remember what we sent, so a reply to it ("done") knows what it is about
            for mm in (r or {}).get('messages') or []:
                st.setdefault('sent_ids', {})[mm.get('id')] = text[:300]
            if len(st.get('sent_ids', {})) > 40: st['sent_ids'] = dict(list(st['sent_ids'].items())[-40:])


SITE = 'https://curio-web-self.vercel.app'
PAGES = {'tracker': ('Tracker kholo', '/#/tracker'), 'coach': ('Coach kholo', '/#/tracker'), 'morrow': ('Morrow kholo', '/#/morrow'),
         'journal': ('Journal kholo', '/#/morrow'), 'finance': ('Finance kholo', '/#/finance'), 'calendar': ('Calendar kholo', '/#/calendar')}


def cloud_interactive(c, to, body, buttons=None, link=None, image_id=None, st=None):
    """10.96k: a WhatsApp message with tap buttons (up to 3 quick replies) or one link button (like Jazz's "Claim Now!").
    buttons = [(id, title ≤ 20)], link = (label ≤ 20, url). Free inside the 24 h window, like text. → the message ids."""
    body = (body or '').strip()[:1024] or '…'
    it = {'body': {'text': body}}
    if image_id: it['header'] = {'type': 'image', 'image': {'id': image_id}}
    if buttons:
        it['type'] = 'button'
        it['action'] = {'buttons': [{'type': 'reply', 'reply': {'id': str(i)[:256], 'title': str(t)[:20]}} for i, t in buttons[:3]]}
    elif link:
        it['type'] = 'cta_url'
        it['action'] = {'name': 'cta_url', 'parameters': {'display_text': str(link[0])[:20], 'url': link[1]}}
    else: raise ValueError('no buttons')
    r = _g('POST', f"/{c['phone_id']}/messages", c['token'], {'messaging_product': 'whatsapp', 'recipient_type': 'individual', 'to': to, 'type': 'interactive', 'interactive': it})
    ids = [mm.get('id') for mm in (r or {}).get('messages') or []]
    if st is not None:
        for mid in ids: st.setdefault('sent_ids', {})[mid] = body[:300]
        if len(st.get('sent_ids', {})) > 40: st['sent_ids'] = dict(list(st['sent_ids'].items())[-40:])
    return ids


def cloud_list(c, to, body, button, rows, st=None):
    """10.96m: a WhatsApp list (one button that opens up to 10 choices). rows = [(id, title ≤ 24)]"""
    body = (body or '').strip()[:1024] or '…'
    it = {'type': 'list', 'body': {'text': body}, 'action': {'button': str(button)[:20],
          'sections': [{'title': 'Choose', 'rows': [{'id': str(i)[:200], 'title': str(t)[:24]} for i, t in rows[:10]]}]}}
    r = _g('POST', f"/{c['phone_id']}/messages", c['token'], {'messaging_product': 'whatsapp', 'recipient_type': 'individual', 'to': to, 'type': 'interactive', 'interactive': it})
    ids = [mm.get('id') for mm in (r or {}).get('messages') or []]
    if st is not None:
        for mid in ids: st.setdefault('sent_ids', {})[mid] = body[:300]
    return ids


def _tap(m):
    """10.96k: a tap on a button → a normal text message (the button's words); m['btn'] keeps its id"""
    t = m.get('type')
    if t == 'interactive':
        o = m.get('interactive') or {}; r = o.get('button_reply') or o.get('list_reply') or {}
        if r: m = {**m, 'type': 'text', 'text': {'body': r.get('title') or ''}, 'btn': r.get('id') or ''}
    elif t == 'button':
        o = m.get('button') or {}
        m = {**m, 'type': 'text', 'text': {'body': o.get('text') or ''}, 'btn': o.get('payload') or ''}
    return m


def set_cloud(a):
    pid = re.sub(r'\D', '', str(a.get('phone_id') or ''))
    tok = str(a.get('token') or '').strip(); sec = str(a.get('app_secret') or '').strip()
    if not pid: raise ValueError('Paste the Phone number ID (WhatsApp › API Setup).')
    if not tok: raise ValueError('Paste the access token.')
    if not re.fullmatch(r'[0-9a-fA-F]{32}', sec): raise ValueError('Paste the App secret (App settings › Basic › App secret › Show) — 32 letters/numbers.')
    try: info = _g('GET', f'/{pid}?fields=display_phone_number,verified_name', tok)
    except WAError as e:
        if e.status in (400, 401, 403) or e.code in (190, 100): raise ValueError(f'Meta did not accept these: {e}')
        raise ValueError(f'Could not reach Meta: {e}')
    ai.kv_set('wa_cloud', {'phone_id': pid, 'token': tok, 'app_secret': sec, 'number': info.get('display_phone_number') or ''}, secret=True)
    st = _st(); st.update({'owner': None, 'last_error': ''}); _save(st)
    try: subscribe()
    except Exception: pass
    return status()


def subscribe(a=None):
    """the WhatsApp account must be linked to the app, or Meta sends no messages to the webhook: find it from the token, link it"""
    c = _cloud()
    if not c: raise ValueError('Connect first.')
    ids = []
    try:
        d = _g('GET', '/debug_token?input_token=' + urllib.parse.quote(c['token']), c['token']).get('data') or {}
        for sc in d.get('granular_scopes') or []:
            if sc.get('scope') in ('whatsapp_business_management', 'whatsapp_business_messaging'): ids += [str(x) for x in sc.get('target_ids') or []]
    except WAError: pass
    if a and a.get('waba'): ids.append(re.sub(r'\D', '', str(a['waba'])))
    done, errs = [], []
    for w in dict.fromkeys(i for i in ids if i):
        try: _g('POST', f'/{w}/subscribed_apps', c['token'], {}); done.append(w)
        except WAError as e: errs.append(f'{w}: {e}')
    print('wa subscribe', json.dumps({'ids': ids, 'linked': done, 'errors': errs})[:600], flush=True)
    st = _st(); st['linked'] = done; st['last_error'] = '' if done else ('link: ' + ('; '.join(errs) or 'no WhatsApp account found in the token')); _save(st)
    return {**status(), 'linked': done, 'errors': errs}


def hook_verify(q):
    """Meta's first check of the webhook URL → the challenge back, as plain text"""
    if q.get('hub.mode') == 'subscribe' and q.get('hub.verify_token') and q.get('hub.verify_token') == ai.kv_get('wa_cloud_verify'):
        return q.get('hub.challenge') or ''
    return None


def hook(raw, sig):
    """one webhook call from Meta: checks the signature, answers each new message from you"""
    c = _cloud()
    print('wa hook in', len(raw or b''), 'bytes, signed' if sig else 'no signature', flush=True)
    if not c: return 'off'
    good = 'sha256=' + hmac.new(c['app_secret'].encode(), raw, hashlib.sha256).hexdigest()
    if not sig or not hmac.compare_digest(good, sig): return 'bad signature'
    try: j = json.loads(raw or b'{}')
    except ValueError: return 'bad json'
    msgs = []
    for e in j.get('entry') or []:
        for ch in e.get('changes') or []:
            v = ch.get('value') or {}
            if ch.get('field') == 'messages': msgs += [m for m in (v.get('messages') or []) if isinstance(m, dict)]
    if not msgs: return 'nothing'
    st = _st(); seen = st.setdefault('seen', []); fresh = []
    for m in msgs:
        wid, frm = m.get('id'), str(m.get('from') or '')
        if not frm or wid in seen: continue
        if st.get('owner') and frm != st['owner']: continue                 # only you: the first number that writes after Connect
        if time.time() - float(m.get('timestamp') or time.time()) > 3600: seen.append(wid); continue   # old (Meta retrying) — skip
        st['owner'] = frm; seen.append(wid); del seen[:-60]; fresh.append(_tap(m))
        st['to'] = frm; st['last_in'] = datetime.now(PK).isoformat(timespec='seconds'); st['last_in_ts'] = time.time()
    if not fresh: return 'nothing new'
    _save(st)                                                                # kept before the slow AI part, so a retry is not answered twice
    for m in fresh:                                                          # 10.80: one queue — messages are answered one after another, never twice at once
        ai.kv_set('wa_q:%013.3f:%s' % (float(m.get('timestamp') or time.time()), m.get('id')), m)
        try: _g('POST', f"/{c['phone_id']}/messages", c['token'], {'messaging_product': 'whatsapp', 'status': 'read', 'message_id': m.get('id'), 'typing_indicator': {'type': 'text'}}, timeout=10)
        except Exception: pass
    done = 0
    for _ in range(3):
        tok = _lock()
        if not tok: return 'queued'
        try:
            time.sleep(1.5)                                                  # 10.86: 1.5 s (was 2.5) — a second message right behind ("Record karo") joins this one
            while True:
                q = _queue()
                if not q: break
                done += _answer(c, q)
        finally: _unlock(tok)
        if not _queue(): break
    return f'answered {done}'


def _lock():
    """a short lock in the database (one answerer at a time); stale after 4 minutes"""
    import secrets as _s
    tok = _s.token_hex(6); now = time.time()
    ai._db([("INSERT INTO ai_store (k, v, updated) VALUES ('wa_lock', ?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated=excluded.updated "
             "WHERE ai_store.updated < ?", (json.dumps(tok), now, now - 240))])
    return tok if ai.kv_get('wa_lock') == tok else None


def _unlock(tok):
    if ai.kv_get('wa_lock') == tok: ai.kv_set('wa_lock', None)


def _queue():
    rows = ai._db([("SELECT k, v FROM ai_store WHERE k LIKE 'wa_q:%' ORDER BY k", ())])[0].rows
    return [(r[0], json.loads(r[1])) for r in rows]


def _answer(c, q):
    """answer the waiting messages: text messages sent close together are read as one"""
    st = _st(); groups = []
    for k, m in q:
        if groups and m.get('type') == 'text' and groups[-1][-1][1].get('type') == 'text' and not (m.get('context') or {}).get('id') \
                and float(m.get('timestamp') or 0) - float(groups[-1][-1][1].get('timestamp') or 0) <= 20:
            groups[-1].append((k, m))
        else: groups.append([(k, m)])
    n = 0
    for g in groups:
        for k, _m in g: ai.kv_set(k, None)
        m = dict(g[0][1])
        if len(g) > 1: m['text'] = {'body': '\n'.join(((x.get('text') or {}).get('body') or '') for _, x in g)}
        try: reply = handle(None, st, m, c)
        except Exception as e: reply = f'⚠ Curio ka AI abhi jawab nahi de saka: {str(e)[:200]}'
        try: cloud_send(c, st['owner'], reply, st); n += 1; st['last_error'] = ''
        except WAError as e: st['last_error'] = f'send: {e}'
        _save(st)
    return n


FRESH_SYSTEM = """You are Inshall's coach (his accountability partner in his Curio app) writing his WhatsApp reminders — a close friend who is also
a sharp coach: warm, honest, a little playful, never a robot, never shaming. Sometimes tie the task to why it matters (his goals), sometimes just a quick nudge.
Rules:
- One message per numbered item, 1-2 short lines, easy words. Mix English and Roman Urdu naturally (never Urdu script).
- Every message must feel different: change the opening, the sentence shape and the tone (playful, calm, short, a small question…). Never start two of them the same way, and never repeat the wording of the "recently sent" lines.
- Keep the thing itself clear and exact: the task / check-in / habit name must appear (you may shorten very long names). Keep any time given.
- For a task or check-in, tap buttons (Done / Not today) come under the message — do NOT explain how to reply.
- For a nudge with a brief, follow the brief (when / how to remind, tone). If the brief says it is not the moment now, write SKIP for that number.
- At most one emoji, and not ⏰ every time; sometimes none.
- Never invent facts, numbers or advice that were not given. Never count or mention other tasks that are left over.
Reply ONLY with the numbered lines, like:
1. ...
2. ..."""


def _fresh(items, st):
    """10.88: the AI words each reminder fresh (short, friendly, never the same pattern). {index: text | 'SKIP'}; {} when the AI is off or slow."""
    import threading
    try:
        briefs = {}
        if any(k == 'nudge' for _, _, k, _ in items):
            import tracker
            briefs = {n['id']: (n.get('brief') or '').strip() for n in tracker.call('nudges', {})}
        now = datetime.now(PK)
        lines = []
        for i, (t, b, k, r) in enumerate(items, 1):
            kind = {'habit': 'check-in', 'task': 'task', 'nudge': 'nudge', 'sleep_ask': 'morning sleep question', 'quit': 'quit-habit support'}.get(k, k or 'reminder')
            lines.append(f"{i}. [{kind}] {t}" + (f" — {b}" if b else '') + (f" (brief: {briefs.get(r)[:400]})" if k == 'nudge' and briefs.get(r) else ''))
        recent = (st.get('recent_out') or [])[-8:]
        prompt = (f"Now: {now:%A %H:%M}, Pakistan.\nItems:\n" + '\n'.join(lines) +
                  ('\n\nRecently sent (do not repeat these patterns):\n' + '\n'.join('- ' + x for x in recent) if recent else ''))
    except Exception as e:
        print('fresh prep', e, flush=True); return {}
    box = {}

    def go():
        try: box['t'] = ai.respond([{'role': 'user', 'content': prompt}], FRESH_SYSTEM, effort='low')[0]
        except Exception as e: box['e'] = str(e)[:200]
    th = threading.Thread(target=go, daemon=True); th.start(); th.join(20)
    if 'e' in box: print('fresh', box['e'], flush=True)
    out = {}
    for ln in (box.get('t') or '').splitlines():
        m = re.match(r'^\s*(\d{1,2})[.)]\s*(.+?)\s*$', ln)
        if m and 1 <= int(m.group(1)) <= len(items): out[int(m.group(1))] = m.group(2)
    return out


def remind(items):
    """Tracker reminders → also WhatsApp, while it is free (within 24 h of your last message there).
    10.80: each one is remembered (what / which id), so a plain "done" afterwards marks exactly that one."""
    c = _cloud(); st = _st()
    if not c or not items or not st.get('owner') or time.time() - (st.get('last_in_ts') or 0) > 23.5 * 3600: return 0
    n = 0; day = datetime.now(PK).strftime('%Y-%m-%d')
    items = [(list(it) + [None, None])[:4] for it in items[:5]]
    fresh = _fresh(items, st)                                       # 10.88: worded fresh each time; the plain text if the AI is off
    for i, (t, b, kind, ref) in enumerate(items, 1):
        try:
            msg = fresh.get(i) or ''
            if msg.strip().upper() == 'SKIP' and kind == 'nudge': continue
            if not msg or msg.strip().upper() == 'SKIP': msg = '⏰ ' + t + (f'\n{b}' if b else '')
            before = set(st.get('sent_ids', {}))
            if kind in ('habit', 'task') and ref:                     # 10.96k: tap buttons instead of typing "done"
                import random
                yes, no = random.choice([('✅ Ho gaya', 'Aaj nahi'), ('✅ Done', '⏭ Skip'), ('✅ Kar liya', 'Abhi nahi'), ('👍 Done hai', 'Aaj chhor do')])
                try: cloud_interactive(c, st['owner'], msg, buttons=[('rem:done', yes), ('rem:skip', no)], st=st)
                except WAError as e: print('buttons', str(e)[:160], flush=True); cloud_send(c, st['owner'], msg, st)
            else: cloud_send(c, st['owner'], msg, st)
            n += 1
            st.setdefault('recent_out', []).append(msg[:160]); del st['recent_out'][:-10]
            try: __import__('brain').log_out(st, msg)               # 10.91: the reminder shows in the WhatsApp tab of Ask AI too
            except Exception as e: print('log_out', str(e)[:120], flush=True)
            if kind in ('habit', 'task') and ref:
                meta = {'kind': kind, 'id': ref, 'title': t, 'day': day, 'ts': time.time()}
                st.setdefault('reminders', []).append(meta); del st['reminders'][:-12]
                for wid in set(st.get('sent_ids', {})) - before: st.setdefault('sent_meta', {})[wid] = meta
                if len(st.get('sent_meta', {})) > 30: st['sent_meta'] = dict(list(st['sent_meta'].items())[-30:])
            if kind == 'sleep_ask': st['sleep_ask'] = {'day': day, 'ts': time.time(), 'stage': 'up'}; st['last_event'] = 'sleep_ask'
            else: st['last_event'] = 'reminder' if kind in ('habit', 'task') and ref else st.get('last_event')
            _save(st)
        except WAError as e: st['last_error'] = f'reminder: {e}'; _save(st); break
    return n


def forget_cloud(a=None):
    ai.kv_set('wa_cloud', None); st = _st(); st['owner'] = None; _save(st); return status()


def set_groq(a):
    k = str(a.get('key') or '').strip()
    if k and not k.startswith('gsk_'): raise ValueError('Groq key "gsk_" se shuru hoti hai.')
    ai.kv_set('groq_key', k or None, secret=True); return status()


def set_photo(a):
    """10.88: the WhatsApp number's profile picture (JPEG/PNG, sent from the signed-in page as base64) — Meta's resumable upload, then the business profile"""
    import base64
    c = _cloud()
    if not c: raise ValueError('WhatsApp is not connected.')
    raw = base64.b64decode(str(a.get('b64') or '').split(',')[-1]); mime = a.get('mime') or 'image/jpeg'
    if not raw or len(raw) > 5_000_000: raise ValueError('Picture missing or too big (max 5 MB).')
    app = _g('GET', '/app', c['token']).get('id')
    if not app: raise ValueError('Meta did not tell the app id.')
    up = _g('POST', f'/{app}/uploads?file_length={len(raw)}&file_type={urllib.parse.quote(mime)}', c['token'])
    req = urllib.request.Request(GRAPH + '/' + up['id'], data=raw, method='POST',
                                 headers={'Authorization': f"OAuth {c['token']}", 'file_offset': '0', 'Content-Type': mime, 'User-Agent': 'Curio-Web'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: h = json.loads(r.read() or b'{}').get('h')
    except urllib.error.HTTPError as e: raise ValueError(f'Upload refused: {(e.read() or b"")[:300].decode("utf-8", "replace")}') from None
    body = {'messaging_product': 'whatsapp', 'profile_picture_handle': h}
    if a.get('about'): body['about'] = str(a['about'])[:139]
    _g('POST', f"/{c['phone_id']}/whatsapp_business_profile", c['token'], body)
    return _g('GET', f"/{c['phone_id']}/whatsapp_business_profile?fields=about,profile_picture_url", c['token'])


def test_remind(a):
    """10.88: send a few reminders now (signed-in only) — to see how the AI words them"""
    items = [(str(x[0])[:200], str(x[1] or '')[:200], str(x[2]), x[3]) for x in (a.get('items') or [])[:5]]
    return {'sent': remind(items)}


OPS = {'test_remind': test_remind, 'set_photo': set_photo, 'set_groq': set_groq, 'status': status, 'set_key': set_key, 'forget': forget, 'set_cloud': set_cloud, 'subscribe': subscribe, 'forget_cloud': forget_cloud}


def call(op, args):
    f = OPS.get(op)
    if f is None: raise ValueError(f'Unknown action: {op}')
    return f(args or {})
