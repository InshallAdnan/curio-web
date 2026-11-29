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
import json, re, time, urllib.error, urllib.parse, urllib.request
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
    return {'connected': bool(k), 'chatting': bool(st.get('to')), 'last_in': st.get('last_in'), 'last_error': st.get('last_error') or '',
            'listening': (st.get('busy_until') or 0) > time.time()}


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


def _pending(st):
    """the cards of the last WhatsApp answer that still wait for Save"""
    cid, mi = st.get('chat_id'), st.get('cards_msg')
    if not cid or mi is None: return None, []
    c = ai.chat({'id': cid})
    if not c or mi >= len(c['msgs']): return None, []
    acts = c['msgs'][mi].get('actions') or []
    return c, [(i, p) for i, p in enumerate(acts) if p.get('status') == 'pending']


def handle(key, st, m):
    """→ the reply text"""
    now = datetime.now(PK); text = ''
    t = m.get('type')
    if t == 'text': text = ((m.get('text') or {}).get('body') or '').strip()
    elif t in ('audio', 'voice'): return 'Voice note abhi main nahi samajh sakta 🙏 Keyboard ka mic (voice typing) use karein — wo text bhejta hai.'
    elif t in ('image', 'video', 'document', 'sticker'): text = ((m.get(t) or {}).get('caption') or '').strip()
    if not text: return 'Abhi sirf text samajhta hoon — likh kar bhejein.'
    if _NEW.match(text): st['chat_id'] = None; st['cards_msg'] = None; return 'Naya chat shuru ✨'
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
    r = ai.ask({'id': _chat_id(st, now), 'text': text})
    st['chat_id'] = r['id']; msg = r['msg']; acts = msg.get('actions') or []
    reply = (msg.get('content') or '').strip()
    if acts:
        st['cards_msg'] = r['index']
        lines = [_card_line(n, p) for n, p in enumerate(acts, 1)]
        reply += ('\n\n' if reply else '') + '\n'.join(lines)
        if any(p.get('status') == 'pending' and not p.get('problem') for p in acts):
            reply += '\n\nSave karna hai? "save" likhein (ya "save 1 3"), chhorna ho to "cancel".'
    return reply or '…'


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


OPS = {'status': status, 'set_key': set_key, 'forget': forget}


def call(op, args):
    f = OPS.get(op)
    if f is None: raise ValueError(f'Unknown action: {op}')
    return f(args or {})
