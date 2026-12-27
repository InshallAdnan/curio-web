"""Home — the dashboard (web 10.86).

One call gives everything the Home page shows, read at the same time (threads), so the page needs a single round trip:
  today   – what is left today, what comes next, top 3, check-ins, sleep, streaks, this week (from the Tracker)
  money   – spent today / this month, the same days last month, money in, upcoming charges, total (hidden unless shown)
  inbox   – things that need you: bank-email questions (nothing is booked before he answers), overdue tasks
  docs    – recently changed pages, and today's dated rows from Docs calendars
The page keeps the last answer in the browser and shows it at once; this call only refreshes it."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta


def _today_part():
    import tracker
    M = tracker.M

    def go(c):
        d = tracker.home(c, {})
        t = M.today(); b = M.task_buckets(c)
        d['overdue'] = [dict(id=x['id'], title=x['title'], day=x['day']) for x in b['overdue'][:99]]
        # the last 7 days: how much of each day got done (tasks + check-ins) — a small strip, like closing rings
        strip = []
        for i in range(6, -1, -1):
            day = t - timedelta(days=i); D = M.iso(day)
            hs = [h for h in M.habits(c, 'build') if M.due_on(h, day)]
            hd = c.execute("SELECT COUNT(*) FROM habit_log WHERE day=? AND state='done'", (D,)).fetchone()[0]
            td = c.execute('SELECT COUNT(*) FROM tasks WHERE substr(done_at,1,10)=?', (D,)).fetchone()[0]
            tt = c.execute('SELECT COUNT(*) FROM tasks WHERE day=?', (D,)).fetchone()[0]
            strip.append(dict(day=D, done=hd + td, total=max(len(hs) + tt, hd + td)))
        d['strip'] = strip
        try:
            goal = int(M.setting(c, 'sleep_goal') or 450)
        except (TypeError, ValueError): goal = 450
        d['sleep_goal'] = goal
        for x in d.get('timeline') or []: x.pop('at', None)
        return d
    return tracker._j(tracker.run(go))


def _period(con, d0, d1):
    """income / expense (with fees) between two days, in the main currency, in paisa"""
    from finance import reports
    miss = set(); inc = exp = 0
    for r in con.execute("SELECT a.currency AS cur, t.kind AS kind, SUM(t.amount) AS amt, SUM(t.fee) AS fee FROM transactions t JOIN accounts a ON a.id=t.account_id "
                         "WHERE t.date BETWEEN ? AND ? GROUP BY a.currency, t.kind", (d0, d1)):
        if r['kind'] == 'income': inc += reports._conv(con, r['amt'] - r['fee'], r['cur'], miss)
        else: exp += reports._conv(con, r['amt'] + r['fee'], r['cur'], miss)
    return inc, exp


def _money_part():
    import fin
    from finance import ledger, reports, subs, currency

    def go(con):
        accs = ledger.accounts(con, True)
        if not accs: return dict(empty=True)
        t = date.today(); T = t.isoformat(); m0 = t.replace(day=1)
        lm_end = m0 - timedelta(days=1); lm0 = lm_end.replace(day=1)
        same = lm0 + timedelta(days=min(t.day, lm_end.day) - 1)              # last month up to the same day
        inc, exp = _period(con, m0.isoformat(), T)
        linc, lexp = _period(con, lm0.isoformat(), same.isoformat())
        _, today_exp = _period(con, T, T)
        lm_inc, lm_exp = _period(con, lm0.isoformat(), lm_end.isoformat())
        ups = []
        for s in subs.list_subscriptions(con):
            try:
                if subs.effective_state(con, s) != 'active': continue
                n = subs.next_charge(con, s)
                if n and n[1] <= t + timedelta(days=7): ups.append(dict(name=s['name'], date=n[1].isoformat(), cost=s['cost'], currency=s['currency']))
            except Exception: continue
        ups.sort(key=lambda x: x['date'])
        rec = [dict(id=r['id'], date=r['date'], title=r['title'] or '', kind=r['kind'], amount=r['amount'], currency=r['currency'], account=r['account_name'],
                    category=r['category_name'] or '') for r in ledger.list_transactions(con, limit=6)]
        nw = reports.net_worth(con)
        return dict(base=currency.base(con), hide=fin.setting(con, 'hide_total', '1') != '0', total=nw['accounts'],
                    month=dict(income=inc, expense=exp), last_same=dict(income=linc, expense=lexp), last_month=dict(income=lm_inc, expense=lm_exp),
                    today=today_exp, day=t.day, upcoming=ups, recent=rec,
                    accounts=[dict(id=a['id'], name=a['name']) for a in accs if not a['archived'] and a['kind'] != 'person'],
                    categories=[dict(id=c['id'], name=c['name'], kind=c['kind']) for c in ledger.categories(con)])
    return fin.run(go)


def _bank_part():
    """10.87: the open bank-email questions (nothing is booked before he answers)"""
    import bank
    rows = bank.pending()
    if not rows: return []
    names = bank._acc_names()
    return [dict(n=r['num'], bank=bank.BANK_LABEL.get(r['bank'], r['bank']), at=r['at'], amount=r['amount'], dir=r['dir'], party=bank.pretty(r['party'] or ''),
                 guess=bank.guess_text(r, names), sugg=bank._sg(r)) for r in rows][-15:][::-1]


def _docs_part():
    import pages, vault
    if vault.cut():                                    # 10.96: recent Morrow pages (Docs is a separate app after the cut)
        ps = [p for p in vault.pages() if p['kind'] != 'database' and not p['path'].startswith(('Curio Changes/', 'Curio Database', 'Welcome to Morrow', 'Templates/'))]
        ps.sort(key=lambda p: p['mtime'], reverse=True)
        return [dict(id=p['id'], title=p['title'], icon=p['icon'] or ('📔' if p['journal'] else '')) for p in ps[:6]]
    docs = pages.run(pages.list_docs)
    docs = [d for d in docs if not d.get('isArchived')]
    docs.sort(key=lambda d: d.get('updatedAt') or 0, reverse=True)
    return [dict(id=d['id'], title=d.get('title') or 'Untitled', icon=d.get('icon') or '') for d in docs[:6]]


def _wa_part():
    import wa
    st = wa._st(); c = wa._cloud()
    if not c or not st.get('owner'): return dict(on=False)
    return dict(on=True, free_until=(st.get('last_in_ts') or 0) + 24 * 3600)


def summary(a=None):
    jobs = {'today': _today_part, 'money': _money_part, 'bank': _bank_part, 'docs': _docs_part, 'wa': _wa_part}
    out, errs = {}, {}
    t0 = time.time()
    with ThreadPoolExecutor(len(jobs)) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
        for k, f in futs.items():
            try: out[k] = f.result()
            except Exception as e: out[k] = None; errs[k] = str(e)[:200]
    out['errors'] = errs; out['ms'] = int((time.time() - t0) * 1000); out['at'] = time.time()
    return out


# ───────────────────────── actions from the Home page ─────────────────────────
def confirm(a):
    """10.87: his answer to one bank-email question on Home → booked now (or skipped)"""
    import bank
    return bank.answer(a)


def quick(a):
    """+ Task / + Money from Home"""
    kind = a.get('kind')
    if kind == 'task':
        import tracker
        t = {'title': (a.get('title') or '').strip(), 'day': a.get('day') or date.today().isoformat(), 'time': a.get('time') or None}
        return tracker.call('task_save', {'task': t})
    if kind in ('expense', 'income'):
        import fin
        args = {'date': a.get('date') or date.today().isoformat(), 'account': int(a['account']), 'kind': kind, 'amount': str(a['amount']), 'fee': 0,
                'title': (a.get('title') or '').strip(), 'note': ''}
        if a.get('category'): args['category'] = int(a['category'])
        return fin.run(lambda con: fin.tx_save(con, args))
    if kind == 'done':                                   # tick a task / check-in on the Today list
        import tracker
        if a.get('what') == 'task': return tracker.call('task_done', {'id': int(a['id']), 'on': bool(a.get('on', True))})
        if a.get('what') == 'habit': return tracker.call('habit_log', {'id': int(a['id']), 'day': date.today().isoformat(), 'state': 'done' if a.get('on', True) else None})
    raise ValueError('Unknown action')


def call(op, a):
    a = a or {}
    if op == 'summary': return summary(a)
    if op == 'confirm': return confirm(a)
    if op == 'quick': return quick(a)
    raise ValueError('unknown op')
