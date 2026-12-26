"""Bank alerts → Finance (web 10.85, confirm-first since 10.87).

The user's Gmail (a small Apps Script in his own Google account, every minute) posts new bank alert emails to
POST /api/bank/hook. The script signs in with its Google identity token; only the Google account saved in Curio
(bank_cfg.email) is accepted.

10.87 — NOTHING is written to Finance by itself any more. Every money email becomes a numbered question (#12) on
WhatsApp and on Home › Needs you, with Curio's guess ("Meta Ads → Business?", "your own transfer UBL → NayaPay?",
"looks like a reversal — skip?"). Only after the user answers (WhatsApp @@BANK line, or the Home card) is anything
booked. Reasons: reversals, cash handed on for someone else, etc. made automatic entries wrong.

For each email:
  • noise (login alerts, card authorizations, failed payments, statements, promos) → ignored
  • the second email about the same money (both sides of his own transfer) → 'dup', folded into the first question
  • something he already typed in Finance himself (same account, amount, ±2 days) → 'linked', only mentioned
  • a refund / reversal → asked with "skip both?" as the guess
  • anything else → 'pending' with a guess from his earlier answers (cfg.rules)
Nothing is ever deleted here. Full account numbers are never stored (the emails only carry masked ones)."""
import json, re, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

import tdb

PK = timezone(timedelta(hours=5))
NOTE_NEW = '🏦 Auto from bank email · not confirmed'   # only on entries made before 10.87
NOTE_OK = '🏦 From bank email · you confirmed'
HOLD_MIN = 8           # an Easypaisa receipt waits this long for the other side (it may be his own transfer)
WAIT_MIN = 8           # his own transfer with one side unknown: ask after this long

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
                'category TEXT, title TEXT, asked INTEGER DEFAULT 0, info TEXT, sugg TEXT, pair TEXT, num INTEGER)', ())])
        for col in ('sugg TEXT', 'pair TEXT', 'num INTEGER'):                       # 10.87: added to the existing table
            try: r.run([(f'ALTER TABLE bank_mail ADD COLUMN {col}', ())])
            except Exception: pass
        _READY[0] = True
    return r.run(stmts)


COLS = ['id', 'ts', 'at', 'bank', 'subject', 'text', 'dir', 'own', 'amount', 'party', 'acc_id', 'other_id', 'status', 'tx_id', 'tf_id',
        'category', 'title', 'asked', 'info', 'sugg', 'pair', 'num']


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
    if re.search(r'\brevers(?:al|ed)\b|\brefund', head):                       # 10.87: money coming back — asked as "skip?"
        m = re.search(AMT, txt, re.I) or re.search(AMT, sub, re.I)
        if m:
            w = re.search(r'(?:from|at|by|of)\s+([A-Za-z][\w .*&-]{2,40}?)(?:\s+(?:on|has|was|for|dated|Rs|PKR)\b|\.|$)', txt[m.end():], re.I)
            out = {'dir': 'in', 'amount': _num(m.group(1)), 'party': _clean(w.group(1) if w else 'Refund'), 'reversal': True}
    if out: pass
    elif bank == 'meezan':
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


# ───────────────────────── reading → a question (10.87: nothing is booked here) ─────────────────────────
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


def _add_tx(con, row, kind, category, title, note=NOTE_OK):
    import fin
    a = {'date': row['at'][:10], 'account': row['acc_id'], 'kind': kind, 'amount': f"{row['amount']:.2f}", 'fee': 0,
         'title': title or pretty(row['party']) or BANK_LABEL.get(row['bank'], ''), 'note': note, 'time': row['at'][11:16]}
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


def _sg(row):
    try: return json.loads(row.get('sugg') or '{}')
    except ValueError: return {}


def _own_ends(row):
    """(from, to) account ids of one side of his own transfer — None where this email cannot tell"""
    return (row['acc_id'], row['other_id']) if row['dir'] == 'out' else (row['other_id'], row['acc_id'])


def _pair(row, recent):
    """the other email about the same own transfer (still a question, waiting, or already booked)"""
    f, t = _own_ends(row)
    for o in recent:
        if o.get('status') not in ('waiting', 'hold', 'pending', 'booked') or not o.get('amount') or o.get('pair'): continue
        if o['id'] == row['id'] or o.get('bank') == row['bank'] or abs(o['amount'] - row['amount']) > 1 or _days(o.get('at') or '', row['at']) > 2: continue
        if o.get('dir') == row['dir']: continue
        if o['status'] == 'booked' and not o.get('tf_id'): continue
        if o['status'] == 'pending' and _sg(o).get('as') not in ('transfer', None, 'expense', 'income'): continue
        if not o.get('own') and o['status'] != 'hold' and not (o['status'] == 'booked' and o.get('tf_id')): continue
        of, ot = _own_ends(o) if o.get('own') else (o['acc_id'], None)
        if (f and of and f != of) or (t and ot and t != ot): continue
        if o['status'] == 'hold' and o['acc_id'] != f: continue
        if any(x.get('pair') == o['id'] for x in recent): continue                     # both sides already here
        return o
    return None


def _number(c, row):
    """every question gets a short stable number (#12) — WhatsApp and Home both use it"""
    c['seq'] = int(c.get('seq') or 0) + 1; row['num'] = c['seq']


def _guess(con, c, row, recent, linked_tx):
    """an income / expense email → 'linked' (he wrote it already) or a 'pending' question with a guess"""
    kind = 'expense' if row['dir'] == 'out' else 'income'
    mine = _manual_tx(con, linked_tx, row['acc_id'], kind, row['amount'], row['at'][:10])
    if mine:
        row.update(status='linked', tx_id=mine, info='you had already written this one'); return row
    s = {'as': kind}
    r = rule_for(c, row['party'])
    if r: s.update(category=r.get('category'), title=r.get('title') or pretty(row['party']))
    # money back of the same size soon after a payment = probably a reversal of it
    if kind == 'income':
        for o in recent[::-1]:
            if o.get('dir') == 'out' and o.get('bank') == row['bank'] and o.get('amount') and abs(o['amount'] - row['amount']) <= 1 \
                    and _days(o.get('at') or '', row['at']) <= 10 and o['id'] != row['id'] and o.get('status') in ('pending', 'booked', 'old'):
                s = {'as': 'reversal', 'of': o['id'], 'of_num': o.get('num')}; break
    row.update(status='pending', sugg=json.dumps(s)); _number(c, row); return row


def record(con, c, mail, recent):
    """one email → its bank_mail row. 10.87: never writes to Finance — it only prepares the question"""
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
    if p.get('reversal'):
        o = next((o for o in recent[::-1] if o.get('dir') == 'out' and o.get('bank') == row['bank'] and o.get('amount') and abs(o['amount'] - row['amount']) <= 1
                  and _days(o.get('at') or '', at) <= 30 and o.get('status') in ('pending', 'booked', 'old', 'skipped')), None)
        row.update(status='pending', sugg=json.dumps({'as': 'reversal', **({'of': o['id'], 'of_num': o.get('num')} if o else {})})); _number(c, row); return row
    if p['own']:
        row['other_id'] = account_for(con, c, p['other_bank']) if p['other_bank'] else None
        if row['other_id'] == row['acc_id']: row['other_id'] = None
        o = _pair(row, recent)
        if o:                                                       # the other side's email is already here → fold into its question
            f1, t1 = _own_ends(row); f2, t2 = _own_ends(o) if o.get('own') else (o['acc_id'], None)
            frm, to = f1 or f2, t1 or t2
            row.update(status='dup', pair=o['id'], tf_id=o.get('tf_id'), info='other side of the same transfer')
            if o['status'] != 'booked':
                if o['status'] in ('waiting', 'hold') or not o.get('num'): _number(c, o)
                o.update(status='pending', info='', sugg=json.dumps({'as': 'transfer', 'from': frm, 'to': to}))
                _save_row(o)
            return row
        f, t = _own_ends(row)
        if f and t:
            tf = _manual_tf(con, linked_tf, f, t, row['amount'], at[:10])
            if tf: row.update(status='linked', tf_id=tf, info='you had booked this transfer'); return row
            row.update(status='pending', sugg=json.dumps({'as': 'transfer', 'from': f, 'to': t})); _number(c, row); return row
        row.update(status='waiting', info='own transfer — waiting a few minutes for the other bank’s email'); return row
    if p.get('hold'):
        o = _pair_hold(row, recent)
        if o: row.update(status='dup', pair=o['id'], tf_id=o.get('tf_id'), info='other side of the same transfer'); return row
        row.update(status='hold', info='waiting a few minutes — may be your own transfer'); return row
    return _guess(con, c, row, recent, linked_tx)


def _pair_hold(row, recent):
    """a receipt ("money transfer of Rs X") whose own transfer is already a question / booked from the other bank's email"""
    for o in recent:
        if not o.get('own') or o.get('status') not in ('pending', 'booked') or not o.get('amount') or o.get('bank') == row['bank'] \
                or abs(o['amount'] - row['amount']) > 1 or _days(o.get('at') or '', row['at']) > 2: continue
        if _own_ends(o)[0] == row['acc_id'] or (o.get('other_id') == row['acc_id'] and o['dir'] == 'in'): return o
    return None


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


def _migrate(c):
    """10.87, once: everything read before the confirm-first flow is closed as 'old'. Its Finance ids are dropped from this
    log (the user deleted those entries; the ids may now belong to other entries) — kept in the info text only."""
    if c.get('flow') == 'confirm': return c
    _db([("UPDATE bank_mail SET info = COALESCE(info,'') || ' · before 10.87' || COALESCE(' tx ' || tx_id, '') || COALESCE(' tf ' || tf_id, ''), "
          "status='old', asked=1, tx_id=NULL, tf_id=NULL WHERE status NOT IN ('ignored','error','old')", ())])
    c['flow'] = 'confirm'; set_cfg(c); return c


def hook(body):
    import fin
    mails = [m for m in (body.get('messages') or []) if isinstance(m, dict) and m.get('id')][:40]
    if not mails: return {'ok': True, 'done': []}
    ids = [str(m['id']) for m in mails]
    seen = {r['id'] for r in _db([("SELECT id FROM bank_mail WHERE status != 'error' AND id IN (%s)" % ','.join('?' * len(ids)), tuple(ids))])[0].dicts()}
    new = sorted([m for m in mails if str(m['id']) not in seen], key=lambda m: m.get('date') or '')
    out = [{'id': i, 'status': 'seen'} for i in seen]
    if not new: return {'ok': True, 'done': out}
    c = _migrate(cfg())
    since = (datetime.now(PK) - timedelta(days=30)).strftime('%Y-%m-%d')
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
    if any(r['status'] in ('pending', 'linked') for r in rows):
        try: flush()
        except Exception as e: print('bank flush', e, flush=True)
    return {'ok': True, 'done': out}


# ───────────────────────── every minute ─────────────────────────
def tick():
    """held receipts and half-known own transfers become questions, then the WhatsApp message"""
    import fin
    rows = _rows("status IN ('hold','waiting') OR (asked=0 AND status IN ('pending','linked','dup','ask','known','transfer','asked_tf'))")
    if not rows: return {'bank': 0}
    if any(r['status'] in ('ask', 'known', 'transfer', 'asked_tf') for r in rows):   # rows from before 10.87 → close them first
        _migrate(cfg()); return {'bank': 'old rows closed'}
    rows = [r for r in rows if r['status'] in ('hold', 'waiting') and (time.time() - (r['ts'] or 0)) / 60 >= min(HOLD_MIN, WAIT_MIN)]
    if rows:
        c = _migrate(cfg()); recent = _rows('at >= ?', ((datetime.now(PK) - timedelta(days=30)).strftime('%Y-%m-%d'),))
        linked_tx = {o['tx_id'] for o in recent if o.get('tx_id')}
        def go(con):
            ch = []
            for r in rows:
                age = (time.time() - (r['ts'] or 0)) / 60
                if r['status'] == 'hold':
                    o = _pair_hold(r, recent)
                    if o: r.update(status='dup', pair=o['id'], tf_id=o.get('tf_id'), info='other side of the same transfer'); ch.append(r)
                    elif age >= HOLD_MIN: _guess(con, c, r, recent, linked_tx); r['info'] = ''; ch.append(r)
                elif r['status'] == 'waiting' and age >= WAIT_MIN:
                    f, t = _own_ends(r)
                    r.update(status='pending', info='', sugg=json.dumps({'as': 'transfer', 'from': f, 'to': t})); _number(c, r); ch.append(r)
            return ch
        for r in fin.run(go): _save_row(r)
        set_cfg(c)
    return flush()


def _m(v): return f'{v:,.2f}'.rstrip('0').rstrip('.')


def _acc_names():
    import fin
    from finance import ledger
    return fin.run(lambda con: {a['id']: a['name'] for a in ledger.accounts(con, True)})


def guess_text(r, names=None):
    """Curio's guess for one question, in plain words (WhatsApp and Home)"""
    s = _sg(r); names = names or {}
    a = s.get('as')
    if a == 'transfer':
        f, t = names.get(s.get('from')), names.get(s.get('to'))
        if f and t: return f'your own transfer {f} → {t}'
        return f"your own transfer {'from ' + f if f else ''}{'to ' + t if t else ''} — which account on the other side?"
    if a == 'reversal': return 'looks like a refund / reversal' + (f" of #{s['of_num']}" if s.get('of_num') else '') + ' — don’t record'
    if s.get('category'): return f"{s['category']} ({s.get('title') or pretty(r.get('party'))})"
    return 'what was it?'


def resend_once():
    """10.96m: questions asked before the buttons came → asked again once, now with buttons"""
    import ai
    if ai.kv_get('bank_btn_resend'): return 0
    ai.kv_set('bank_btn_resend', 1)
    rows = _rows("status='pending' AND asked=1")
    for r in rows: r['asked'] = 0; _save_row(r)
    return len(rows)


def flush():
    """new questions → one WhatsApp message (only inside WhatsApp's free 24-hour window; otherwise they wait on Home)"""
    import wa
    c = cfg()
    rows = _rows("asked=0 AND status IN ('pending','linked','dup')")
    quiet = [r for r in rows if r['status'] == 'dup']
    if quiet: _db([('UPDATE bank_mail SET asked=1 WHERE id IN (%s)' % ','.join('?' * len(quiet)), tuple(r['id'] for r in quiet))])
    rows = [r for r in rows if r['status'] != 'dup']
    if not rows: return {'bank': 0}
    if not c.get('ask', True): return {'bank': f'{len(rows)} waiting on Home (WhatsApp asking is off)'}
    cl = wa._cloud(); st = wa._st()
    if not cl or not st.get('owner') or time.time() - (st.get('last_in_ts') or 0) > 23.5 * 3600: return {'bank': f'{len(rows)} waiting for WhatsApp'}
    names = _acc_names(); sent = 0; cats = _top_cats()
    for r in rows[:12]:                                             # 10.96m: one message per payment, with tap buttons — no "Jawab: …" list
        acc = BANK_LABEL.get(r['bank'], r['bank']); sign = '−' if r['dir'] == 'out' else '+'
        try: day = datetime.strptime((r['at'] or '')[:10], '%Y-%m-%d').strftime('%-d %b')
        except ValueError: day = ''
        head = f"🏦 {acc} {sign}{_m(r['amount'])} · {pretty(r['party']) or '—'} ({day})  *#{r['num']}*"
        try:
            if r['status'] == 'linked':
                wa.cloud_send(cl, st['owner'], head + '\n☑ Ye aap pehle hi likh chuke ho — kuch nahi kiya.', st)
            elif (_sg(r).get('as') or _sg(r).get('category')):
                g = guess_text(r, names)
                wa.cloud_interactive(cl, st['owner'], head + f'\nCurio ka andaza: *{g}*\nSahi hai?', st=st,
                                     buttons=[(f"bank:{r['num']}:ok", '✅ Haan, sahi'), (f"bank:{r['num']}:other", '✏️ Kuch aur'), (f"bank:{r['num']}:ignore", '🚫 Mera nahi')])
            else:
                rows_ = ([(f"bank:{r['num']}:cat:{c_}", c_[:24]) for c_ in cats[:6]] if r['dir'] == 'out' else [(f"bank:{r['num']}:income", 'Income')]) + \
                        [(f"bank:{r['num']}:other", 'Kuch aur / transfer / udhaar'), (f"bank:{r['num']}:ignore", 'Mera nahi — chhor do')]
                wa.cloud_list(cl, st['owner'], head + ('\nYe kis cheez ka kharcha tha?' if r['dir'] == 'out' else '\nYe paise kis cheez ke aaye?'), 'Chuno', rows_, st=st)
        except Exception as e:
            print('bank ask', str(e)[:160], flush=True)
            if not sent: return {'bank': f'send failed: {str(e)[:120]}'}
            break
        r['asked'] = 1; _save_row(r); sent += 1
    st['last_event'] = 'bank'; wa._save(st)
    return {'bank': sent}


def _top_cats():
    """the expense categories he uses most (for the tap list)"""
    import fin
    try:
        out = fin.run(lambda con: [x[0] for x in con.execute(
            "SELECT c.name FROM transactions t JOIN categories c ON c.id=t.category_id WHERE t.kind='expense' AND t.date >= date('now','-120 day') "
            "GROUP BY c.name ORDER BY COUNT(*) DESC LIMIT 6").fetchall()])
    except Exception as e: print('top cats', e, flush=True); out = []
    for d in ('Food', 'Transport', 'Shopping', 'Bills'):
        if len(out) >= 6: break
        if d.lower() not in [o.lower() for o in out]: out.append(d)
    return out


def tap(btn):
    """10.96m: a tap under a bank question → booked, or a short question back"""
    _, n, how, *rest = btn.split(':', 3)
    if how == 'other':
        return (f"Theek hai — #{n} kya tha? Bas likh do, jaise:\n• \"Food, lunch\"\n• \"transfer NayaPay\" (apne doosre account mein)\n"
                f"• \"Ali ko udhaar diya\"\n• \"refund\" (paise wapas aaye)")
    if how == 'cat': return answer({'n': n, 'as': 'expense', 'category': rest[0] if rest else 'Other'})
    if how == 'income': return answer({'n': n, 'as': 'income', 'category': 'Other income'})
    return answer({'n': n, 'as': how})


# ───────────────────────── after he answers ─────────────────────────
def pending(days=21):
    return [r for r in _rows("status='pending' AND at >= ?", ((datetime.now(PK) - timedelta(days=days)).strftime('%Y-%m-%d'),)) if r.get('num')]


def _acc_by_name(con, c, name):
    from finance import ledger
    if not name: return None
    if str(name).isdigit(): return int(name)
    n = str(name).lower().replace(' ', '')
    accs = [dict(a) for a in ledger.accounts(con, True) if a['kind'] != 'person']
    m = [a for a in accs if n in a['name'].lower().replace(' ', '')]
    if m: return sorted(m, key=lambda a: ('old' in a['name'].lower(), a['id']))[0]['id']
    b = next((b for b, ws in BANK_WORDS.items() if any(w.replace(' ', '') in n for w in ws)), None)
    return account_for(con, c, b) if b else None


def _do(con, c, r, how, x, rows):
    """book (or skip) one question the way he said"""
    s = _sg(r); kind = 'expense' if r['dir'] == 'out' else 'income'
    tag = f"#{r['num']}"
    if how in ('ok', 'haan', 'yes', ''): how = s.get('as') or kind
    if how in ('ignore', 'skip', 'no'):
        r.update(status='skipped', info='you said: don’t record'); return f'⏭ {tag} chhor diya'
    if how == 'reversal':
        r.update(status='skipped', info='reversal / refund — not recorded')
        o = next((o for o in rows if o['id'] == s.get('of')), None) or next((o for o in rows if o['id'] != r['id'] and o.get('status') == 'pending'
                  and o.get('bank') == r['bank'] and o.get('dir') != r['dir'] and abs((o.get('amount') or 0) - r['amount']) <= 1), None)
        if o and o.get('status') == 'pending':
            o.update(status='skipped', info='reversed — not recorded'); _save_row(o); return f'⏭ {tag} + #{o["num"]} reversal — dono record nahi kiye'
        if o and o.get('status') == 'booked' and o.get('tx_id') and r['dir'] == 'in':
            r.update(status='booked', tx_id=_add_tx(con, r, 'income', 'Refunds', 'Refund · ' + (pretty(o.get('party')) or '')), info='refund of a booked payment')
            return f'✅ {tag} refund ke taur pe income likha (pehli payment #{o.get("num")} book thi)'
        return f'⏭ {tag} reversal — record nahi kiya'
    if how == 'transfer':
        frm, to = s.get('from'), s.get('to')
        other = _acc_by_name(con, c, x.get('to') or x.get('from') or x.get('account'))
        if r['dir'] == 'out': frm, to = r['acc_id'], other or to
        else: frm, to = other or frm, r['acc_id']
        if not frm or not to or frm == to: raise ValueError(f'{tag}: doosra account batayen (jaise "{tag} transfer NayaPay")')
        tf = _manual_tf(con, set(), frm, to, r['amount'], r['at'][:10])
        if tf: r.update(status='linked', tf_id=tf, info='you had booked this transfer'); return f'☑ {tag} yeh transfer pehle se likha tha — kuch nahi kiya'
        tf = _add_tf(con, r, frm, to); r.update(status='booked', tf_id=tf)
        for o in rows:
            if o.get('pair') == r['id']: o['tf_id'] = tf; _save_row(o)
        return f'✅ {tag} transfer likha: {_m(r["amount"])}'
    if how in ('expense', 'income'):
        kind = how if how in ('expense', 'income') else kind
        cat = x.get('category') or s.get('category'); title = x.get('title') or s.get('title') or pretty(r['party'])
        if not cat and kind == 'expense': raise ValueError(f'{tag}: kis cheez ka tha? (category batayen)')
        mine = _manual_tx(con, set(), r['acc_id'], kind, r['amount'], r['at'][:10])
        if mine: r.update(status='linked', tx_id=mine, info='you had already written this one'); return f'☑ {tag} pehle se likha tha — kuch nahi kiya'
        r.update(status='booked', tx_id=_add_tx(con, r, kind, cat or 'Other income', title), category=cat, title=title)
        k = key_of(r['party'])
        if k and cat: c['rules'][k] = {'category': cat, 'title': title if title != pretty(r['party']) else ''}
        return f"✅ {tag} {'kharcha' if kind == 'expense' else 'income'}: {_m(r['amount'])} · {title} · {cat or 'Other income'}"
    raise ValueError(f'{tag}: samjha nahi — haan / ignore / reversal / transfer / category')


def answer(x):
    """@@BANK {"n": 12 | "all", "as": "ok|expense|income|transfer|ignore|reversal|lend", ...} — from WhatsApp, Ask AI or Home"""
    import fin
    c = cfg(); rows = _rows('at >= ?', ((datetime.now(PK) - timedelta(days=40)).strftime('%Y-%m-%d'),))
    n = str(x.get('n') if x.get('n') is not None else x.get('id') or '').lstrip('#').strip().lower()
    how = str(x.get('as') or 'ok').strip().lower()
    if n in ('all', 'sab', '*'):
        todo = [r for r in rows if r['status'] == 'pending' and r.get('num')]
        if how not in ('ok', 'haan', 'yes', 'ignore', 'skip'): raise ValueError('"sab" ke saath sirf "theek" ya "ignore"')
    else:
        todo = [r for r in rows if str(r.get('num') or '') == n and r['status'] == 'pending']
    if not todo:
        done = [r for r in rows if str(r.get('num') or '') == n]
        raise ValueError(f'#{n} pehle hi ho chuka hai' if done else f'#{n} nahi mila')
    if how == 'lend':
        r = todo[0]
        acc_name = _acc_names().get(r['acc_id'])
        what = x.get('what') or ('lent' if r['dir'] == 'out' else 'got_back')
        fin.call('udhaar_add', {'person': x['person'], 'what': what, 'amount': r['amount'], 'account': r['acc_id'], 'date': r['at'][:10], 'note': x.get('note') or 'from bank email'})
        r.update(status='booked', info=f"Lend & Borrow: {x['person']} · {what}"); _save_row(r)
        return f"✅ #{r['num']} Lend & Borrow: {x['person']} · {what.replace('_', ' ')} · {_m(r['amount'])} · {acc_name or ''}"
    out = []
    def go(con):
        for r in todo:
            if r['status'] != 'pending': continue                      # already closed by a reversal of another one
            try: out.append(_do(con, c, r, how, x, rows))
            except ValueError as e:
                if len(todo) == 1: raise
                out.append(f'⚠ {e}'); continue
            _save_row(r)
    fin.run(go); set_cfg(c)
    return '\n'.join(out)


def confirmed(con, tid, category=None, title=None):
    """a TX_EDIT on an entry booked from a bank email (after 10.87) → learn the shop → category"""
    rows = _rows("tx_id=? AND status='booked'", (int(tid),))
    if not rows or not category: return
    k = key_of(rows[0]['party'])
    if k:
        c = cfg(); c['rules'][k] = {'category': category, 'title': ''}; set_cfg(c)


def ctx():
    """for the WhatsApp / Ask AI: the open bank questions"""
    rows = pending()
    if not rows: return ''
    names = _acc_names()
    parts = [f"#{r['num']} = {BANK_LABEL.get(r['bank'], r['bank'])} {'−' if r['dir'] == 'out' else '+'}{r['amount']:g} · {pretty(r['party'])} · {r['at'][:10]} · Curio's guess: {guess_text(r, names)}"
             for r in rows[-15:]]
    return ('OPEN BANK QUESTIONS (money read from bank emails; NOTHING is recorded until the user answers): ' + '; '.join(parts) +
            '. When the user answers one, reply with a line like @@BANK {"n": 12, "as": "ok"} — as = ok (= Curio\'s guess is right) | expense | income '
            '(+ "category", "title") | transfer (+ "to" or "from" = account name) | ignore (not his / don\'t record) | reversal (refund or reversed payment: '
            'nothing recorded) | lend (+ "person", "what": lent|got_back|borrowed|paid_back). "sab theek / haan sab" → {"n": "all", "as": "ok"}. '
            'Only for numbers listed here, and only when the user clearly says what it is — never guess on their behalf. Use the Finance block / '
            '@@TX_EDIT only for other money, never for these.')


# ───────────────────────── signed-in API (Finance › Bank emails) ─────────────────────────
def status(a=None):
    import fin
    c = _migrate(cfg())
    def accs(con):
        from finance import ledger
        return {b: account_for(con, c, b) for b in ACCOUNT_WORDS}, [{'id': x['id'], 'name': x['name']} for x in ledger.accounts(con, False)]
    m, all_ = fin.run(accs)
    rows = _rows("at >= ?", ((datetime.now(PK) - timedelta(days=30)).strftime('%Y-%m-%d'),))
    return {'email': c.get('email') or '', 'ids': [r['id'] for r in rows[-60:]][::-1], 'ask': c.get('ask', True), 'last_hook': c.get('last_hook'), 'accounts': m, 'all_accounts': all_,
            'rules': c.get('rules'), 'recent': [{k: r.get(k) for k in ('at', 'bank', 'subject', 'dir', 'amount', 'party', 'status', 'tx_id', 'tf_id', 'info', 'num', 'sugg')} for r in rows[-60:]][::-1]}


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
        if ids: _db([("DELETE FROM bank_mail WHERE id IN (%s) AND tx_id IS NULL AND tf_id IS NULL AND status != 'booked'" % ','.join('?' * len(ids)), tuple(ids))])
        return len(ids)
    if op == 'answer': return answer(a)                                    # Home › Needs you
    if op == 'test':                                                        # read an email without saving anything
        return parse(a.get('from'), a.get('subject'), a.get('body'))
    raise ValueError('unknown op')
