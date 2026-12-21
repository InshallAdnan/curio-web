"""Bank alerts → Finance (web 10.85).

The user's Gmail (a small Apps Script in his own Google account, every minute) posts new bank alert emails to
POST /api/bank/hook. The script signs in with its Google identity token; only the Google account saved in Curio
(bank_cfg.email) is accepted.

For each email:
  • noise (login alerts, card authorizations, failed payments, statements, promos) → ignored
  • money between his own accounts ("Inshall UBL-9908", "Inshall EASYPAISA-…", "paid to INSHALL via Raast") → ONE transfer;
    the second email about the same money is linked to it, never booked twice
  • something he already typed in Finance himself (same account, amount, ±2 days) → linked, nothing new
  • anything else → an income / expense, marked "not confirmed" in its note. A known shop (learned from his answers)
    gets its category at once; an unknown one is asked on WhatsApp ("kis cheez ka tha?").
Nothing is ever deleted here. Full account numbers are never stored (the emails only carry masked ones)."""
import json, re, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

import tdb

PK = timezone(timedelta(hours=5))
NOTE_NEW = '🏦 Auto from bank email · not confirmed'
NOTE_OK = '🏦 From bank email'
HOLD_MIN = 15          # an Easypaisa receipt waits this long for the other side (it may be his own transfer)
WAIT_MIN = 30          # his own transfer with one side unknown: ask after this long

# bank → words that point to that bank in a name like "Inshall UBL-9908"
BANK_WORDS = {'ubl': ['ubl'], 'meezan': ['meezan', 'mbl'], 'nayapay': ['nayapay', 'naya pay'], 'easypaisa': ['easypaisa', 'telenor'],
              'jazzcash': ['jazzcash', 'jazz cash', 'jazz'], 'sadapay': ['sadapay', 'sada pay'], 'hbl': ['hbl'], 'upaisa': ['upaisa']}
# bank → words in the Finance account's name (first match that is not "old" / archived)
ACCOUNT_WORDS = {'meezan': ['meezan'], 'nayapay': ['nayapay'], 'ubl': ['ubl'], 'easypaisa': ['easypaisa'], 'jazzcash': ['jazz'],
                 'sadapay': ['sada'], 'hbl': ['hbl'], 'upaisa': ['upaisa']}
BANK_LABEL = {'meezan': 'Meezan', 'nayapay': 'NayaPay', 'ubl': 'UBL', 'easypaisa': 'Easypaisa', 'jazzcash': 'JazzCash',
              'sadapay': 'SadaPay', 'hbl': 'HBL', 'upaisa': 'Upaisa'}
# shops the user is very likely to mean — his own answers (cfg.rules) win over these
SEED_RULES = {'facebk': ('Business', 'Meta Ads'), 'facebook': ('Business', 'Meta Ads'), 'anthropic': ('Subscriptions', 'Claude'),
              'claude': ('Subscriptions', 'Claude'), 'adobe': ('Subscriptions', 'Adobe'), 'mobile bundle': ('Bills', 'Mobile bundle'),
              'hostinger': ('Business', 'Hosting'), 'openai': ('Subscriptions', 'ChatGPT'), 'chatgpt': ('Subscriptions', 'ChatGPT')}


# ───────────────────────── storage ─────────────────────────
_READY = [False]


def _db(stmts):
    r = tdb.remote()
    if not _READY[0]:
        r.run([('CREATE TABLE IF NOT EXISTS bank_mail (id TEXT PRIMARY KEY, ts REAL, at TEXT, bank TEXT, subject TEXT, text TEXT, '
                'dir TEXT, own INTEGER, amount REAL, party TEXT, acc_id INTEGER, other_id INTEGER, status TEXT, tx_id INTEGER, tf_id INTEGER, '
                'category TEXT, title TEXT, asked INTEGER DEFAULT 0, info TEXT)', ())])
        _READY[0] = True
    return r.run(stmts)


COLS = ['id', 'ts', 'at', 'bank', 'subject', 'text', 'dir', 'own', 'amount', 'party', 'acc_id', 'other_id', 'status', 'tx_id', 'tf_id',
        'category', 'title', 'asked', 'info']


def _save_row(r):
    _db([(f'INSERT OR REPLACE INTO bank_mail ({",".join(COLS)}) VALUES ({",".join("?" * len(COLS))})', tuple(r.get(c) for c in COLS))])


def _rows(where='1=1', args=()):
    return _db([(f'SELECT {",".join(COLS)} FROM bank_mail WHERE {where} ORDER BY at', args)])[0].dicts()


def cfg():
    import ai
    c = ai.kv_get('bank_cfg') or {}
    c.setdefault('rules', {}); c.setdefault('accounts', {}); c.setdefault('ask', True)
    return c


def set_cfg(c):
    import ai
    ai.kv_set('bank_cfg', c)


# ───────────────────────── reading one email ─────────────────────────
def _num(s):
    s = (s or '').replace(',', '').strip().rstrip('.')
    try: return round(float(s), 2)
    except ValueError: return 0.0


AMT = r'(?:PKR|Rs)\.?\s*([\d,]+(?:\.\d+)?)'


def _clean(s, n=60):
    s = re.sub(r'\s+', ' ', s or '').strip(' :.-')
    return s[:n]


def bank_of(sender):
    s = (sender or '').lower()
    if 'meezanbank' in s: return 'meezan'
    if 'nayapay' in s: return 'nayapay'
    if 'ubl.com.pk' in s: return 'ubl'
    if 'telenorbank' in s or 'easypaisa' in s: return 'easypaisa'
    if 'jazzcash' in s: return 'jazzcash'
    return ''


def parse(sender, subject, body):
    """→ dict(dir='in'|'out', amount, party, own, other_bank, hold) or dict(ignore=reason)"""
    bank = bank_of(sender); sub = subject or ''; txt = re.sub(r'\s+', ' ', body or '')
    both = sub + ' ' + txt; low = both.lower()
    if not bank: return {'ignore': 'not a bank we read'}
    # 10.85b: only the subject and the start of the text decide "not a payment" (bank footers mention OTP / login / statements)
    head = (sub + ' ' + txt[:160]).lower()
    if re.search(r'log(ged)?[ -]?in|login alert|statement|authori[sz]|failed|declined|limit exceeded|add funds|realization certificate|schedule of charges|\botp\b|one time password', head):
        return {'ignore': 'not a payment'}
    if 'sender:' in low and 'curio' in low: return {'ignore': 'test'}
    out = None
    if bank == 'meezan':
        m = re.search(AMT + r'\s+sent(?:\s+to\s+(.+?))?\s+from your account', txt, re.I)
        if m:
            party = m.group(2) or ''
            if not party:
                b = re.search(r'Beneficiary Account(?: Title)?\s*:?\s*:\s*(.+?)\s+(?:Branch|Mode|Transaction|Date|Reference|Channel|$)', txt, re.I)
                party = b.group(1) if b else ''
            out = {'dir': 'out', 'amount': _num(m.group(1)), 'party': _clean(party)}
        m = m or re.search(AMT + r'\s+(?:has been\s+)?received (?:to|in) your (?:MBL\s+)?account', txt, re.I)
        if m and not out:
            b = (re.search(r'received from\s+(.+?)\s*(?:\(MBL AC|\(\w+ AC x|Transaction Date|TID|$)', txt, re.I) or
                 re.search(r'(?:Beneficiary Account|Remitter(?: Name)?|Sender(?: Name)?|From)(?: Title)?\s*:?\s*:\s*(.+?)\s+(?:Branch|Mode|Transaction|Date|Reference|Channel|$)', txt, re.I))
            out = {'dir': 'in', 'amount': _num(m.group(1)), 'party': _clean(b.group(1) if b else '')}
    elif bank == 'nayapay':
        if re.search(r'online transaction of', sub, re.I): return {'ignore': 'NayaPay notice (the real spend comes as "You spent")'}
        m = re.search(r'You spent ' + AMT + r'\s+at\s+(.+)', sub, re.I) or re.search(r'You spent ' + AMT + r'\s+at\s+(.+?)(?:\s+Your|\s+Online|$)', txt, re.I)
        if m: out = {'dir': 'out', 'amount': _num(m.group(1)), 'party': _clean(re.sub(r'\*.*', '', m.group(2)))}
        m = re.search(r'You (?:got|received) ' + AMT + r'\s+from\s+(.+)', sub, re.I)
        if m and not out:
            p = m.group(2)
            d = re.search(r'Cha-Ching!?\s+(.+?)\s+\d{1,2} \w{3} \d{4}', txt)
            out = {'dir': 'in', 'amount': _num(m.group(1)), 'party': _clean(d.group(1) if d else p)}
        m = re.search(r'You sent ' + AMT + r'\s+to\s+(.+)', sub, re.I)
        if m and not out: out = {'dir': 'out', 'amount': _num(m.group(1)), 'party': _clean(m.group(2))}
        m = re.search(r'subscribed to (?:a )?(.+?) of ' + AMT, sub, re.I)
        if m and not out:
            net = re.search(r'(\w+) Bundle subscribed', txt)
            out = {'dir': 'out', 'amount': _num(m.group(2)), 'party': 'Mobile bundle' + (f' ({net.group(1)})' if net else '')}
    elif bank == 'ubl':
        m = re.search(r'You paid PKR\.?\s*([\d,]+(?:\.\d+)?)\s+to\s+(.+?)(?:\s+via\s+(\w+))?\s*\.', txt, re.I)
        if m: out = {'dir': 'out', 'amount': _num(m.group(1)), 'party': _clean(m.group(2))}
        m = m or re.search(r'(?:received|credited)\D{0,30}PKR\.?\s*([\d,]+(?:\.\d+)?)', txt, re.I)
        if m and not out: out = {'dir': 'in', 'amount': _num(m.group(1)), 'party': ''}
    elif bank == 'easypaisa':
        if re.search(r'money transfer receipt', sub, re.I):
            m = re.search(r'(?:Money Transfer of|Amount)\s*:?\s*' + AMT, txt, re.I) or re.search(AMT, txt, re.I)
            ti = re.search(r'Account Title\s*:?\s*(.+?)\s+Bank Name\s*:?\s*(.+?)\s+(?:Send|Sender|Amount|Fee|Transaction|Total|$)', txt, re.I)
            if m and ti: out = {'dir': 'out', 'amount': _num(m.group(1)), 'party': _clean(f'{ti.group(1)} {ti.group(2)}')}
            elif m:
                to = re.search(r'\bto\s+(.+?)(?:\s+(?:was|on|at|Transaction|TID|Date|Fee|Charges)\b|\.|$)', txt[m.end():], re.I)
                out = {'dir': 'out', 'amount': _num(m.group(1)), 'party': _clean(to.group(1) if to else 'Money transfer'), 'hold': True}
    if not out or not out['amount']: return {'ignore': 'no amount found'}
    pl = out['party'].lower()
    out['own'] = bool(re.search(r'\binshall\b', pl))
    out['other_bank'] = next((b for b, ws in BANK_WORDS.items() if any(re.search(r'\b' + re.escape(w) + r'\b', pl) for w in ws)), '') if out['own'] else ''
    out['bank'] = bank
    return out


def pretty(party):
    """'EARNIFY STORE HBL-xxxNECT' → 'Earnify Store', 'AFSHEEN ADNAN (ASAAN AC) (MBL AC' → 'Afsheen Adnan'"""
    s = re.sub(r'\(.*', '', party or '')
    s = re.sub(r'\s+[A-Za-z/]+-x+\w*', '', s)
    s = re.sub(r'\s+', ' ', s).strip(' -.')
    return (s.title() if s.isupper() or s.islower() else s)[:60] or (party or '')[:60]


def key_of(party):
    """a shop / person name → the key its category is learned under ("FACEBK *X8B Dublin" → "facebk")"""
    s = re.sub(r'\*.*', '', (party or '').lower())
    s = re.sub(r'[^a-z ]+', ' ', s)
    s = ' '.join(w for w in s.split() if len(w) > 1)[:40]
    return ' '.join(s.split()[:3])


def rule_for(c, party):
    k = key_of(party)
    if not k: return None
    rules = c.get('rules') or {}
    for rk, v in rules.items():
        if rk and (k == rk or k.startswith(rk + ' ')): return v
    for rk, (cat, title) in SEED_RULES.items():
        if rk in k: return {'category': cat, 'title': title}
    return None


# ───────────────────────── accounts ─────────────────────────
def account_for(con, c, bank):
    from finance import ledger
    if not bank: return None
    a = (c.get('accounts') or {}).get(bank)
    if a: return int(a)
    accs = [dict(x) for x in ledger.accounts(con, False)]
    ws = ACCOUNT_WORDS.get(bank, [bank])
    cand = [x for x in accs if any(w in x['name'].lower().replace(' ', '') for w in ws)]
    cand.sort(key=lambda x: ('old' in x['name'].lower(), x['id']))
    return cand[0]['id'] if cand else None


# ───────────────────────── recording ─────────────────────────
def _days(a, b):
    try: return abs((datetime.fromisoformat(a[:10]) - datetime.fromisoformat(b[:10])).days)
    except ValueError: return 99


def _manual_tx(con, linked, acc, kind, amount, day):
    """an entry he typed himself for the same money"""
    lo = (datetime.fromisoformat(day) - timedelta(days=2)).date().isoformat(); hi = (datetime.fromisoformat(day) + timedelta(days=2)).date().isoformat()
    for r in con.execute('SELECT id, amount, date FROM transactions WHERE account_id=? AND kind=? AND date BETWEEN ? AND ?', (acc, kind, lo, hi)).fetchall():
        if r['id'] not in linked and abs(r['amount'] - round(amount * 100)) <= 100: return r['id']
    return None


def _manual_tf(con, linked, frm, to, amount, day):
    lo = (datetime.fromisoformat(day) - timedelta(days=2)).date().isoformat(); hi = (datetime.fromisoformat(day) + timedelta(days=2)).date().isoformat()
    q = 'SELECT id, from_account_id, to_account_id, amount_out FROM transfers WHERE date BETWEEN ? AND ?'
    for r in con.execute(q, (lo, hi)).fetchall():
        if r['id'] in linked or abs(r['amount_out'] - round(amount * 100)) > 100: continue
        if (frm and r['from_account_id'] != frm) or (to and r['to_account_id'] != to): continue
        return r['id']
    return None


def _add_tx(con, row, kind, category, title, note=NOTE_NEW):
    import fin
    a = {'date': row['at'][:10], 'account': row['acc_id'], 'kind': kind, 'amount': f"{row['amount']:.2f}", 'fee': 0,
         'title': title or row['party'] or BANK_LABEL.get(row['bank'], ''), 'note': note, 'time': row['at'][11:16]}
    if category:
        from finance import ledger
        m = [x for x in ledger.categories(con, kind) if x['name'].lower() == category.lower()]
        if m: a['category'] = m[0]['id']
        else: a['category_name'] = category
    return fin.tx_save(con, a)


def _add_tf(con, row, frm, to):
    import fin
    return fin.tf_save(con, {'date': row['at'][:10], 'from': frm, 'to': to, 'amount_out': f"{row['amount']:.2f}", 'amount_in': '', 'fee': 0,
                             'note': NOTE_OK, 'title': 'Own transfer', 'time': row['at'][11:16]})


def _own_ends(row):
    """(from, to) account ids of one side of his own transfer — None where this email cannot tell"""
    return (row['acc_id'], row['other_id']) if row['dir'] == 'out' else (row['other_id'], row['acc_id'])


def _pair(row, recent):
    """the other email about the same own transfer"""
    f, t = _own_ends(row)
    best = None
    pairs = {}
    for o in recent:
        if o.get('tf_id'): pairs[o['tf_id']] = pairs.get(o['tf_id'], 0) + 1
    for o in recent:
        if o.get('tf_id') and pairs.get(o['tf_id'], 0) >= 2: continue                 # both sides of that transfer are already here
        if o.get('status') not in ('waiting', 'transfer', 'hold', 'asked_tf') or not o.get('amount'): continue
        if o['id'] == row['id'] or o.get('bank') == row['bank'] or abs(o['amount'] - row['amount']) > 1 or _days(o.get('at') or '', row['at']) > 2: continue
        if o.get('dir') == row['dir']: continue
        of, ot = _own_ends(o) if o['own'] else (o['acc_id'], None)
        if (f and of and f != of) or (t and ot and t != ot): continue
        if o['status'] == 'hold' and o['acc_id'] != f: continue
        best = o; break
    return best


def record(con, c, mail, recent):
    """one email → its bank_mail row (also written to Finance when it is money)"""
    from finance import ledger
    at = (mail.get('date') or datetime.now(PK).isoformat())
    try: at = datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone(PK).strftime('%Y-%m-%dT%H:%M')
    except ValueError: at = datetime.now(PK).strftime('%Y-%m-%dT%H:%M')
    p = parse(mail.get('from'), mail.get('subject'), mail.get('body'))
    row = {'id': str(mail['id']), 'ts': time.time(), 'at': at, 'bank': bank_of(mail.get('from')), 'subject': (mail.get('subject') or '')[:150],
           'text': re.sub(r'\s+', ' ', mail.get('body') or '')[:400], 'asked': 0}
    if p.get('ignore'):
        row.update(status='ignored', info=p['ignore']); return row
    row.update(dir=p['dir'], own=1 if p['own'] else 0, amount=p['amount'], party=p['party'])
    row['acc_id'] = account_for(con, c, p['bank'])
    if not row['acc_id']:
        row.update(status='error', info=f"No Finance account for {BANK_LABEL.get(p['bank'], p['bank'])} — pick one in Finance › Bank emails"); return row
    linked_tx = {o['tx_id'] for o in recent if o.get('tx_id')}; linked_tf = {o['tf_id'] for o in recent if o.get('tf_id')}
    if p['own']:
        row['other_id'] = account_for(con, c, p['other_bank']) if p['other_bank'] else None
        if row['other_id'] == row['acc_id']: row['other_id'] = None
        o = _pair(row, recent)
        if o:
            f1, t1 = _own_ends(row); f2, t2 = _own_ends(o) if o['own'] else (o['acc_id'], None)
            frm, to = f1 or f2, t1 or t2
            if o.get('tf_id'):
                row.update(status='linked', tf_id=o['tf_id'], info='other side of a transfer already booked'); return row
            if frm and to and frm != to:
                tf = _manual_tf(con, linked_tf, frm, to, row['amount'], at[:10]) or _add_tf(con, row, frm, to)
                row.update(status='linked', tf_id=tf); o.update(status='transfer', tf_id=tf, other_id=(to if o['acc_id'] == frm else frm), info='')
                _save_row(o); return row
        f, t = _own_ends(row)
        if f and t:
            tf = _manual_tf(con, linked_tf, f, t, row['amount'], at[:10])
            if tf: row.update(status='linked', tf_id=tf, info='you had booked this transfer'); return row
            row.update(status='transfer', tf_id=_add_tf(con, row, f, t)); return row
        row.update(status='waiting', info='own transfer — waiting for the other side'); return row
    if p.get('hold'):
        o = _pair_hold(row, recent)
        if o: row.update(status='linked', tf_id=o['tf_id'], info='other side of a transfer already booked'); return row
        row.update(status='hold', info='waiting a few minutes — may be your own transfer'); return row
    return _book(con, c, row, recent, linked_tx)


def _pair_hold(row, recent):
    """a receipt ("money transfer of Rs X") whose own-transfer was already booked from the other bank's email"""
    for o in recent:
        if not o.get('own') or not o.get('tf_id') or not o.get('amount') or o.get('bank') == row['bank'] or abs(o['amount'] - row['amount']) > 1 or _days(o.get('at') or '', row['at']) > 2: continue
        if _own_ends(o)[0] == row['acc_id'] or (o['status'] == 'transfer' and o.get('other_id') == row['acc_id'] and o['dir'] == 'in'): return o
    return None


def _book(con, c, row, recent, linked_tx):
    kind = 'expense' if row['dir'] == 'out' else 'income'
    mine = _manual_tx(con, linked_tx, row['acc_id'], kind, row['amount'], row['at'][:10])
    if mine:
        row.update(status='linked', tx_id=mine, info='you had already written this one'); return row
    r = rule_for(c, row['party'])
    if r:
        row.update(category=r.get('category'), title=r.get('title') or pretty(row['party']))
        row['tx_id'] = _add_tx(con, row, kind, row['category'], row['title'], NOTE_OK)
        row['status'] = 'known'; return row
    row['tx_id'] = _add_tx(con, row, kind, 'Other income' if kind == 'income' else None, pretty(row['party']))
    row['status'] = 'ask'; return row


# ───────────────────────── the hook ─────────────────────────
_OK_TOKENS = {}       # 10.86: sha256(token) → expiry; the same Google token comes every minute for an hour — check it with Google once


def check_identity(token):
    """the Apps Script's Google identity token → True when it is the Google account saved in Curio"""
    import hashlib
    if not token: return False
    h = hashlib.sha256(token.encode()).hexdigest()
    if _OK_TOKENS.get(h, 0) > time.time() + 30: return True
    want = (cfg().get('email') or '').strip().lower()
    if not want: return False
    try:
        with urllib.request.urlopen('https://oauth2.googleapis.com/tokeninfo?' + urllib.parse.urlencode({'id_token': token}), timeout=15) as r:
            info = json.loads(r.read())
    except Exception: return False
    ok = str(info.get('email', '')).lower() == want and str(info.get('email_verified')).lower() == 'true' and int(info.get('exp', 0)) > time.time()
    if ok:
        if len(_OK_TOKENS) > 50: _OK_TOKENS.clear()
        _OK_TOKENS[h] = int(info.get('exp', 0))
    return ok


def hook(body):
    import fin
    mails = [m for m in (body.get('messages') or []) if isinstance(m, dict) and m.get('id')][:40]
    if not mails: return {'ok': True, 'done': []}
    ids = [str(m['id']) for m in mails]
    seen = {r['id'] for r in _db([("SELECT id FROM bank_mail WHERE status != 'error' AND id IN (%s)" % ','.join('?' * len(ids)), tuple(ids))])[0].dicts()}
    new = sorted([m for m in mails if str(m['id']) not in seen], key=lambda m: m.get('date') or '')
    c = cfg(); out = [{'id': i, 'status': 'seen'} for i in seen]
    if not new: return {'ok': True, 'done': out}
    since = (datetime.now(PK) - timedelta(days=5)).strftime('%Y-%m-%d')
    recent = _rows('at >= ?', (since,))

    def go(con):
        res = []
        for m in new:
            try: row = record(con, c, m, recent)
            except Exception as e: row = {'id': str(m['id']), 'ts': time.time(), 'at': datetime.now(PK).strftime('%Y-%m-%dT%H:%M'), 'bank': bank_of(m.get('from')),
                                          'subject': (m.get('subject') or '')[:150], 'status': 'error', 'info': str(e)[:200]}
            recent.append(row); res.append(row)
        return res
    rows = fin.run(go)
    for r in rows: _save_row(r); out.append({'id': r['id'], 'status': r['status']})
    c['last_hook'] = time.time(); set_cfg(c)                       # only when something new came (the script repeats the last email for 10 minutes)
    if any(r['status'] not in ('ignored', 'error') for r in rows):
        try: flush()
        except Exception as e: print('bank flush', e, flush=True)
    return {'ok': True, 'done': out}


# ───────────────────────── every minute ─────────────────────────
def tick():
    """held receipts and half-known own transfers, then the WhatsApp message"""
    import fin
    now = datetime.now(PK)
    # 10.86: one look at the table each minute — nothing waiting and nothing to tell → done (no more database trips)
    rows = _rows("status IN ('hold','waiting') OR (asked=0 AND status IN ('known','ask','transfer','asked_tf','linked'))")
    if not rows: return {'bank': 0}
    rows = [r for r in rows if r['status'] in ('hold', 'waiting')]
    if rows:
        c = cfg(); since = (now - timedelta(days=5)).strftime('%Y-%m-%d'); recent = _rows('at >= ?', (since,))
        linked_tx = {o['tx_id'] for o in recent if o.get('tx_id')}
        def go(con):
            ch = []
            for r in rows:
                age = (time.time() - (r['ts'] or 0)) / 60
                if r['status'] == 'hold':
                    o = _pair_hold(r, recent)
                    if o: r.update(status='linked', tf_id=o['tf_id'], info='other side of a transfer already booked'); ch.append(r)
                    elif age >= HOLD_MIN: _book(con, c, r, recent, linked_tx); ch.append(r)
                elif r['status'] == 'waiting' and age >= WAIT_MIN:
                    r['status'] = 'asked_tf'; ch.append(r)
            return ch
        for r in fin.run(go): _save_row(r)
    return flush()


def _m(v): return f'{v:,.2f}'.rstrip('0').rstrip('.')


def flush():
    """new bank entries → one WhatsApp message (only inside WhatsApp's free 24-hour window; otherwise they wait)"""
    import wa
    c = cfg()
    rows = _rows("asked=0 AND status IN ('known','ask','transfer','asked_tf','linked')")
    if not c.get('ask', True):                                   # asking is off: nothing will be sent — stop looking at them every minute
        if rows: _db([('UPDATE bank_mail SET asked=1 WHERE id IN (%s)' % ','.join('?' * len(rows)), tuple(r['id'] for r in rows))])
        return {'bank': 'quiet'}
    quiet = [r for r in rows if r['status'] == 'linked' and r.get('tf_id')]               # the second email of a transfer: nothing new
    if quiet: _db([('UPDATE bank_mail SET asked=1 WHERE id IN (%s)' % ','.join('?' * len(quiet)), tuple(r['id'] for r in quiet))])
    rows = [r for r in rows if not (r['status'] == 'linked' and r.get('tf_id'))]
    if not rows: return {'bank': 0}
    cl = wa._cloud(); st = wa._st()
    if not cl or not st.get('owner') or time.time() - (st.get('last_in_ts') or 0) > 23.5 * 3600: return {'bank': f'{len(rows)} waiting for WhatsApp'}
    lines, ask_map = [], {}
    n = 0
    for r in rows[:12]:
        acc = BANK_LABEL.get(r['bank'], r['bank']); sign = '−' if r['dir'] == 'out' else '+'
        if r['status'] == 'transfer':
            lines.append(f"🔁 {_m(r['amount'])} — your own transfer, booked ✅")
        elif r['status'] == 'linked':
            lines.append(f"☑ {acc} {sign}{_m(r['amount'])} · {r['party'] or ''} — you had already written it")
        elif r['status'] == 'known':
            lines.append(f"✅ {acc} {sign}{_m(r['amount'])} · {r['party']} → {r['category']} ({r['title']})")
        elif r['status'] == 'asked_tf':
            n += 1; ask_map[str(n)] = {'kind': 'own_transfer', 'bank': acc, 'amount': r['amount'], 'id': r['id']}
            lines.append(f"{n}. 🔁 {acc} se {_m(r['amount'])} aapke apne naam gaye — kis account mein? (e.g. \"{n} NayaPay\")")
        else:
            n += 1; ask_map[str(n)] = {'kind': 'tx', 'tx': r['tx_id'], 'bank': acc, 'amount': r['amount'], 'party': r['party'], 'dir': r['dir']}
            what = 'kis cheez ka tha?' if r['dir'] == 'out' else 'kis cheez ke aaye?'
            lines.append(f"{n}. {'💳' if r['dir'] == 'out' else '💰'} {acc} {sign}{_m(r['amount'])} · {r['party'] or '—'} — {what} (#{r['tx_id']})")
    msg = '🏦 Bank se:\n' + '\n'.join(lines)
    if ask_map: msg += '\n\nJawab aise: "1 Food, lunch" ya "2 client payment". Main yaad rakhunga.'
    try: wa.cloud_send(cl, st['owner'], msg, st)
    except Exception as e: return {'bank': f'send failed: {str(e)[:120]}'}
    st['bank_ask'] = {'ts': time.time(), 'map': ask_map}; st['last_event'] = 'bank'
    wa._save(st)
    for r in rows[:12]:
        r['asked'] = 1; _save_row(r)
    return {'bank': len(rows[:12])}


# ───────────────────────── after he answers ─────────────────────────
def confirmed(con, tid, category=None, title=None):
    """a TX_EDIT on a bank entry: mark it confirmed and learn the shop → category"""
    rows = _rows('tx_id=?', (int(tid),))
    if not rows: return
    r = rows[0]
    con.execute('UPDATE transactions SET note=? WHERE id=? AND note=?', (NOTE_OK, int(tid), NOTE_NEW))
    r['status'] = 'confirmed'
    if category: r['category'] = category
    if title: r['title'] = title
    _save_row(r)
    k = key_of(r['party'])
    if k and category:
        c = cfg(); c['rules'][k] = {'category': category, 'title': ''}; set_cfg(c)        # the shop name stays the title next time


def ctx():
    """for the WhatsApp AI: what the last bank message asked"""
    import wa
    st = wa._st(); b = st.get('bank_ask') or {}
    if not b.get('map') or time.time() - b.get('ts', 0) > 3 * 86400: return ''
    parts = []
    for n, x in b['map'].items():
        if x['kind'] == 'tx': parts.append(f"{n} → Finance transaction #{x['tx']} ({x['bank']} {'−' if x['dir'] == 'out' else '+'}{x['amount']:g} {x.get('party') or ''})")
        else: parts.append(f"{n} → own transfer of {x['amount']:g} from {x['bank']}, destination unknown (record with the Finance block as a transfer from {x['bank']})")
    return ('Bank entries Curio booked from bank emails and asked about (number in the last "🏦 Bank se" message → what it is): ' + '; '.join(parts) +
            '. When the user says what one was for, reply with @@TX_EDIT for that id (category = an existing category if one fits, else a short new one; title = 2-4 words).')


# ───────────────────────── signed-in API (Finance › Bank emails) ─────────────────────────
def status(a=None):
    import fin
    c = cfg()
    def accs(con):
        from finance import ledger
        return {b: account_for(con, c, b) for b in ACCOUNT_WORDS}, [{'id': x['id'], 'name': x['name']} for x in ledger.accounts(con, False)]
    m, all_ = fin.run(accs)
    rows = _rows("at >= ?", ((datetime.now(PK) - timedelta(days=30)).strftime('%Y-%m-%d'),))
    return {'email': c.get('email') or '', 'ids': [r['id'] for r in rows[-60:]][::-1], 'ask': c.get('ask', True), 'last_hook': c.get('last_hook'), 'accounts': m, 'all_accounts': all_,
            'rules': c.get('rules'), 'recent': [{k: r.get(k) for k in ('at', 'bank', 'subject', 'dir', 'amount', 'party', 'status', 'tx_id', 'tf_id', 'info')} for r in rows[-60:]][::-1]}


def call(op, a):
    a = a or {}
    if op == 'status': return status()
    if op == 'set':
        c = cfg()
        if 'email' in a: c['email'] = str(a['email'] or '').strip().lower()
        if 'ask' in a: c['ask'] = bool(a['ask'])
        if isinstance(a.get('accounts'), dict): c['accounts'] = {k: int(v) for k, v in a['accounts'].items() if v}
        if 'forget_rule' in a: c['rules'].pop(str(a['forget_rule']), None)
        set_cfg(c); return status()
    if op == 'redo':                                                        # read these emails again on the next send (only Curio's own log row; Finance is untouched)
        ids = [str(x) for x in a.get('ids') or []][:50]
        if ids: _db([('DELETE FROM bank_mail WHERE id IN (%s) AND tx_id IS NULL' % ','.join('?' * len(ids)), tuple(ids))])
        return len(ids)
    if op == 'test':                                                        # read an email without saving anything
        return parse(a.get('from'), a.get('subject'), a.get('body'))
    raise ValueError('unknown op')
