"""Curio 10.65 — Lend & Borrow: people you gave money to or took money from. Same file on the desktop and on Curio Web.
Each person is an account of kind "person": balance + = they owe you, − = you owe them.
• From / to one of my accounts → a transfer between my account and theirs (balances, net worth and sync stay right).
• Cash outside my accounts → their opening balance changes, and the entry is kept in their note (meta 'events')
  so it still shows in the history and in Transactions."""
import json, time
from . import ledger, currency
from .util import iso, today

WHAT = [('lent', 'I lent money'), ('got_back', 'They paid me back'), ('borrowed', 'I borrowed money'), ('paid_back', 'I paid it back')]
WHAT_SHORT = {'lent': 'Lent', 'got_back': 'Got back', 'borrowed': 'Borrowed', 'paid_back': 'Paid back'}
OUTSIDE = 'Cash outside my accounts'


def meta(a):
    try: m = json.loads(a['note'] or '{}'); return m if isinstance(m, dict) else {'note': str(a['note'])}
    except ValueError: return {'note': a['note'] or ''}


def _save_meta(con, pid, m): con.execute('UPDATE accounts SET note=? WHERE id=?', (json.dumps(m), pid)); con.commit()


def title_of(what, name):
    return {'lent': f'Loan given — {name}', 'got_back': f'Paid back by {name}', 'borrowed': f'Loan from {name}', 'paid_back': f'Paid back to {name}'}.get(what, name)


def people(con, archived=False):
    bal = ledger.balances(con); out = []
    for a in ledger.accounts(con, True):
        if a['kind'] != 'person' or (a['archived'] and not archived): continue
        m = meta(a)
        last = con.execute('SELECT MAX(date) FROM transfers WHERE from_account_id=? OR to_account_id=?', (a['id'], a['id'])).fetchone()[0]
        out.append(dict(id=a['id'], name=a['name'], currency=a['currency'], balance=bal.get(a['id'], 0), due=m.get('due') or '', note=m.get('note') or '',
                        since=m.get('since') or a['created'][:10], last=last or m.get('since') or a['created'][:10], archived=a['archived'], demo=bool(m.get('demo'))))
    out.sort(key=lambda x: (x['balance'] == 0, x['due'] or '9999', -abs(x['balance'])))
    return out


def add(con, person, what, amount, account=None, date=None, due='', note='', demo=False):
    """amount in minor units; account None = cash outside my accounts"""
    name = (person or '').strip()
    if not name: raise ValueError('Write the person’s name')
    if not amount or amount <= 0: raise ValueError('Write the amount')
    date = date or iso(today()); what = what if what in WHAT_SHORT else 'lent'
    p = con.execute("SELECT * FROM accounts WHERE name=? COLLATE NOCASE AND kind='person'", (name,)).fetchone()
    if p is None:
        if con.execute('SELECT 1 FROM accounts WHERE name=? COLLATE NOCASE', (name,)).fetchone(): name += ' (loan)'
        cur = ledger.account(con, account)['currency'] if account else currency.base(con)
        m = {'since': date, 'due': due or '', 'note': note or '', 'events': []}
        if demo: m['demo'] = True
        pid = ledger.add_account(con, name, cur, 'person', 0, '#C2417A', json.dumps(m))
    else:
        pid = p['id']; m = meta(p)
        if due: m['due'] = due
        if note and not m.get('note'): m['note'] = note
        con.execute('UPDATE accounts SET archived=0 WHERE id=?', (pid,)); _save_meta(con, pid, m)
    name = ledger.account(con, pid)['name']; out_to = what in ('lent', 'paid_back')          # money leaves me → to them
    if account:
        src, dst = (account, pid) if out_to else (pid, account)
        return dict(person=pid, transfer=ledger.add_transfer(con, date, src, dst, amount, None, 0, note=note or '', title=title_of(what, name)))
    m = meta(ledger.account(con, pid)); ev = list(m.get('events') or []) if 'events' in m else _backfill(con, ledger.account(con, pid))
    ev.append({'id': int(time.time() * 1000), 'date': date, 'what': what, 'amount': amount, 'note': note or ''}); m['events'] = ev
    con.execute('UPDATE accounts SET opening=opening+? WHERE id=?', (amount if out_to else -amount, pid)); _save_meta(con, pid, m)
    return dict(person=pid, transfer=None)


def _backfill(con, a):
    """people made before 10.65's events list: their opening balance becomes one entry, so nothing is lost"""
    m = meta(a); op = a['opening'] or 0
    if not op: return []
    return [{'id': 0, 'date': (m.get('since') or a['created'])[:10], 'what': 'lent' if op > 0 else 'borrowed', 'amount': abs(op), 'note': m.get('note') or ''}]


def entries(con, month=None, search='', person=None, account=None):
    """every lend / borrow movement, newest first → dicts. delta = what it did to MY money (− = left me, + = came to me)."""
    accs = {a['id']: a for a in ledger.accounts(con, True)}; ppl = {i: a for i, a in accs.items() if a['kind'] == 'person'}; out = []
    if person: ppl = {i: a for i, a in ppl.items() if i == person}
    if not ppl: return out
    ids = list(ppl); qm = ','.join('?' * len(ids))
    for f in con.execute(f'SELECT * FROM transfers WHERE from_account_id IN ({qm}) OR to_account_id IN ({qm})', ids + ids):
        to_person = f['to_account_id'] in ppl; pid = f['to_account_id'] if to_person else f['from_account_id']; mine = f['from_account_id'] if to_person else f['to_account_id']
        p = ppl[pid]
        what = ('lent' if not (f['title'] or '').startswith('Paid back to') else 'paid_back') if to_person else ('got_back' if (f['title'] or '').startswith('Paid back by') else 'borrowed')
        acc = accs.get(mine); amt = f['amount_out'] if to_person else f['amount_in']
        out.append(dict(key=f"t{f['id']}", transfer=f['id'], event=None, date=f['date'], time=(f['time'] if 'time' in f.keys() else '') or '', person_id=pid, person=p['name'],
                        what=what, label=WHAT_SHORT[what], title=f['title'] or title_of(what, p['name']), note=f['note'] or '',
                        account_id=mine, account=acc['name'] if acc else '?', account_color=acc['color'] if acc else None,
                        currency=(acc['currency'] if acc else p['currency']), amount=amt, delta=-amt if to_person else amt))
    for pid, p in ppl.items():
        m = meta(p); ev = m.get('events') if 'events' in m else _backfill(con, p)
        for e in ev or []:
            out_to = e.get('what') in ('lent', 'paid_back'); w = e.get('what') if e.get('what') in WHAT_SHORT else 'lent'
            out.append(dict(key=f"e{pid}_{e.get('id', 0)}", transfer=None, event=e.get('id', 0), date=e.get('date') or '', time='', person_id=pid, person=p['name'],
                            what=w, label=WHAT_SHORT[w], title=title_of(w, p['name']), note=e.get('note') or '', account_id=None, account=OUTSIDE, account_color=None,
                            currency=p['currency'], amount=e.get('amount') or 0, delta=-(e.get('amount') or 0) if out_to else (e.get('amount') or 0)))
    if month: out = [r for r in out if r['date'][:7] == month]
    if account: out = [r for r in out if r['account_id'] == account]
    if search:
        s = search.lower(); out = [r for r in out if s in (r['title'] + ' ' + r['note'] + ' ' + r['person'] + ' ' + r['account']).lower()]
    out.sort(key=lambda r: (r['date'], r['time'], r['key']), reverse=True)
    return out


def delete_entry(con, person_id, event_id):
    """remove one 'cash outside my accounts' entry and undo what it did to their balance"""
    p = ledger.account(con, person_id)
    if not p or p['kind'] != 'person': raise ValueError('Not found')
    m = meta(p); ev = list(m.get('events') or []) if 'events' in m else _backfill(con, p)
    hit = next((e for e in ev if e.get('id', 0) == event_id), None)
    if hit is None: raise ValueError('Not found')
    out_to = hit.get('what') in ('lent', 'paid_back'); amt = hit.get('amount') or 0
    m['events'] = [e for e in ev if e is not hit]
    con.execute('UPDATE accounts SET opening=opening-? WHERE id=?', (amt if out_to else -amt, person_id)); _save_meta(con, person_id, m)
    return True


def set_due(con, person_id, due, note=None):
    p = ledger.account(con, person_id)
    if not p or p['kind'] != 'person': raise ValueError('Not found')
    m = meta(p); m['due'] = due or ''
    if note is not None: m['note'] = note or ''
    _save_meta(con, person_id, m); return True
