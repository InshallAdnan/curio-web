"""Curio 10.65 — Lend & Borrow. Same file on the desktop and on Curio Web.
No account per person. Every entry is a transfer between one of MY accounts and one hidden book account
("Lend & Borrow", archived so it never shows in account lists). The person's name lives in the transfer's title:
  "Lent to X" · "Got back from X" · "Borrowed from X" · "Paid back to X"
So: the account balance changes, the entry shows in Transfers, it is never income or spent, and sync needs nothing new.
Older 10.65 data (one "Person (loan)" account per person) is moved into this on first use — nothing is lost."""
import json, re
from . import ledger, currency
from .util import iso, today

WHAT = [('lent', 'They owe me'), ('got_back', 'They paid me back'), ('borrowed', 'I owe them'), ('paid_back', 'I paid them back')]
WHAT_SHORT = {'lent': 'To get', 'got_back': 'Got back', 'borrowed': 'To pay', 'paid_back': 'Paid back'}
NO_ACCOUNT = 'No account — just a record'
OUT = ('lent', 'paid_back')                     # money leaves my account
BOOK = 'Lend & Borrow'
_FMT = {'lent': 'Lent to {}', 'got_back': 'Got back from {}', 'borrowed': 'Borrowed from {}', 'paid_back': 'Paid back to {}'}
_RX = [(k, re.compile('^' + re.escape(v).replace(r'\{\}', '(.+)') + '$', re.I)) for k, v in _FMT.items()]


def title_of(what, name): return _FMT.get(what, 'Lent to {}').format((name or '').strip())


def parse(title):
    for k, rx in _RX:
        m = rx.match((title or '').strip())
        if m: return k, m.group(1).strip()
    return None, None


def _meta(a):
    try: m = json.loads(a['note'] or '{}'); return m if isinstance(m, dict) else {}
    except ValueError: return {}


def _books(con):
    return [a for a in ledger.accounts(con, True) if a['kind'] == 'person' and _meta(a).get('system') == 'lend']


def book(con, cur=None):
    """the hidden account for this currency (made when first needed)"""
    cur = (cur or currency.base(con)).upper()
    for a in _books(con):
        if a['currency'] == cur: return a['id']
    name = BOOK if cur == currency.base(con) else f'{BOOK} · {cur}'
    while con.execute('SELECT 1 FROM accounts WHERE name=?', (name,)).fetchone(): name += ' '
    aid = ledger.add_account(con, name, cur, 'person', 0, '#C2417A', json.dumps({'system': 'lend', 'events': []}))
    con.execute('UPDATE accounts SET archived=1 WHERE id=?', (aid,)); con.commit(); return aid


def migrate(con):
    """10.65 first version made an account per person → move their entries into the hidden book account."""
    old = [a for a in ledger.accounts(con, True) if a['kind'] == 'person' and _meta(a).get('system') != 'lend']
    if not old: return
    for p in old:
        m = _meta(p); bk = book(con, p['currency']); name = p['name'].replace(' (loan)', '')
        for f in con.execute('SELECT * FROM transfers WHERE from_account_id=? OR to_account_id=?', (p['id'], p['id'])).fetchall():
            to_person = f['to_account_id'] == p['id']; t = f['title'] if 'title' in f.keys() else ''
            what = ('paid_back' if (t or '').startswith('Paid back to') else 'lent') if to_person else ('got_back' if (t or '').startswith('Paid back by') else 'borrowed')
            col = 'to_account_id' if to_person else 'from_account_id'
            con.execute(f'UPDATE transfers SET {col}=?, title=? WHERE id=?', (bk, title_of(what, name), f['id']))
        ev = m.get('events') if 'events' in m else ([{'id': 0, 'date': (m.get('since') or p['created'] or iso(today()))[:10], 'what': 'lent' if p['opening'] > 0 else 'borrowed',
                                                     'amount': abs(p['opening']), 'note': m.get('note') or ''}] if p['opening'] else [])
        if ev:
            b = ledger.account(con, bk); bm = _meta(b); lst = bm.get('events') or []
            for e in ev: lst.append(dict(e, id=len(lst) + 1, person=name))
            bm['events'] = lst; con.execute('UPDATE accounts SET opening=opening+?, note=? WHERE id=?', (p['opening'], json.dumps(bm), bk))
        con.execute('DELETE FROM accounts WHERE id=?', (p['id'],))
    con.commit()


def _ready(con):
    try: migrate(con)
    except Exception: __import__('logging').exception('lend & borrow: moving old entries')


def entries(con, month=None, search='', person=None, account=None):
    """every lend / borrow entry, newest first. delta = what it did to MY money (− left me, + came back)."""
    _ready(con); bks = {a['id']: a for a in _books(con)}; out = []
    if not bks: return out
    accs = {a['id']: a for a in ledger.accounts(con, True)}; ids = list(bks); q = ','.join('?' * len(ids))
    for f in con.execute(f'SELECT * FROM transfers WHERE from_account_id IN ({q}) OR to_account_id IN ({q})', ids + ids).fetchall():
        to_book = f['to_account_id'] in bks; mine = f['from_account_id'] if to_book else f['to_account_id']
        what, name = parse(f['title'] if 'title' in f.keys() else '')
        if not what: what, name = ('lent' if to_book else 'borrowed'), (f['title'] or '?')
        if (what in OUT) != to_book: what = {'lent': 'borrowed', 'borrowed': 'lent', 'got_back': 'paid_back', 'paid_back': 'got_back'}[what]
        acc = accs.get(mine); amt = f['amount_out'] if to_book else f['amount_in']
        out.append(dict(key=f"t{f['id']}", transfer=f['id'], event=None, book=None, date=f['date'], person=name, what=what, label=WHAT_SHORT[what], title=title_of(what, name),
                        note=f['note'] or '', account_id=mine, account=acc['name'] if acc else '?', account_color=acc['color'] if acc else None,
                        currency=acc['currency'] if acc else 'PKR', amount=amt, delta=-amt if to_book else amt))
    for b in bks.values():
        for e in _meta(b).get('events') or []:
            w = e.get('what') if e.get('what') in WHAT_SHORT else 'lent'; a = e.get('amount') or 0
            out.append(dict(key=f"e{b['id']}_{e.get('id')}", transfer=None, event=e.get('id'), book=b['id'], date=e.get('date') or '', person=e.get('person') or '?', what=w,
                            label=WHAT_SHORT[w], title=title_of(w, e.get('person')), note=e.get('note') or '', account_id=None, account='No account',
                            account_color=None, currency=b['currency'], amount=a, delta=-a if w in OUT else a))
    if person: out = [r for r in out if r['person'].lower() == person.lower()]
    if month: out = [r for r in out if r['date'][:7] == month]
    if account: out = [r for r in out if r['account_id'] == account]
    if search:
        s = search.lower(); out = [r for r in out if s in (r['title'] + ' ' + r['note'] + ' ' + r['account']).lower()]
    out.sort(key=lambda r: (r['date'], r['key']), reverse=True)
    return out


def people(con):
    """one line per person: balance + = they owe me, − = I owe them; last account used"""
    by = {}
    for r in sorted(entries(con), key=lambda r: (r['date'], r['key'])):
        k = (r['person'].lower(), r['currency'])
        p = by.setdefault(k, dict(name=r['person'], currency=r['currency'], balance=0, since=r['date'], last=r['date'], account_id=None, count=0))
        p['balance'] -= r['delta']; p['last'] = r['date']; p['count'] += 1
        if r['account_id']: p['account_id'] = r['account_id']
    out = list(by.values()); out.sort(key=lambda x: (x['balance'] == 0, -abs(x['balance'])))
    return out


def names(con): return sorted({p['name'] for p in people(con)}, key=str.lower)


def _check(con, person, amount, account):
    name = (person or '').strip()
    if not name: raise ValueError('Write the person’s name')
    if not amount or amount <= 0: raise ValueError('Write the amount')
    a = ledger.account(con, account) if account else None
    if a and a['kind'] == 'person': raise ValueError('Choose one of your accounts')
    return name, a                                                  # a None = no account: just a record


def add(con, person, what, amount, account=None, date=None, note=''):
    """amount in minor units. account = one of my accounts (its balance changes) or None = just a record (no account changes)"""
    name, a = _check(con, person, amount, account); _ready(con)
    what = what if what in WHAT_SHORT else 'lent'; date = date or iso(today())
    if a:
        bk = book(con, a['currency']); src, dst = (a['id'], bk) if what in OUT else (bk, a['id'])
        return ledger.add_transfer(con, date, src, dst, amount, None, 0, note=note or '', title=title_of(what, name))
    bk = book(con); b = ledger.account(con, bk); m = _meta(b); ev = m.get('events') or []
    eid = max([int(e.get('id') or 0) for e in ev] + [0]) + 1
    ev.append({'id': eid, 'date': date, 'what': what, 'amount': amount, 'note': note or '', 'person': name}); m['events'] = ev
    con.execute('UPDATE accounts SET opening=opening+?, note=? WHERE id=?', (amount if what in OUT else -amount, json.dumps(m), bk)); con.commit()
    return None


def update(con, transfer_id=None, person='', what='lent', amount=0, account=None, date=None, note='', book_id=None, event_id=None):
    """change one entry (it may move between 'an account' and 'no account')"""
    _check(con, person, amount, account)
    if transfer_id and account:
        name, a = _check(con, person, amount, account); what = what if what in WHAT_SHORT else 'lent'; bk = book(con, a['currency'])
        src, dst = (a['id'], bk) if what in OUT else (bk, a['id'])
        ledger.update_transfer(con, transfer_id, date, src, dst, amount, None, 0, note or '', title_of(what, name)); return True
    delete(con, transfer_id, book_id, event_id); add(con, person, what, amount, account, date, note); return True


def delete(con, transfer_id=None, book_id=None, event_id=None):
    if transfer_id: ledger.delete_transfer(con, transfer_id); return True
    b = ledger.account(con, book_id)
    if not b: raise ValueError('Not found')
    m = _meta(b); ev = m.get('events') or []; hit = next((e for e in ev if e.get('id') == event_id), None)
    if hit is None: raise ValueError('Not found')
    a = hit.get('amount') or 0; m['events'] = [e for e in ev if e is not hit]
    con.execute('UPDATE accounts SET opening=opening-?, note=? WHERE id=?', (a if hit.get('what') in OUT else -a, json.dumps(m), book_id)); con.commit(); return True


def entry_of_transfer(con, transfer_id):
    return next((r for r in entries(con) if r['transfer'] == transfer_id), None)
