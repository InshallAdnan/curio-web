"""Curio Web — every /api/* call (and published pages /p/<slug>) lands here. Plain WSGI, Python standard library only."""
import json, os, sys, time, traceback, urllib.parse
from http.cookies import SimpleCookie

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, '..', 'server'), os.path.join(os.getcwd(), 'server')):
    if os.path.isdir(p) and p not in sys.path: sys.path.insert(0, os.path.abspath(p))

# "today" is your day, not the server's. 10.69: the server already has TZ=:UTC set, so setdefault never changed it (reminders
# came 5 hours late) — set it for real; without the zone files, a fixed +05:00 does the same for Pakistan.
_tz = os.environ.get('CURIO_TZ', 'Asia/Karachi')
os.environ['TZ'] = _tz if os.path.exists('/usr/share/zoneinfo/' + _tz) else {'Asia/Karachi': 'PKT-5'}.get(_tz, _tz)
try: time.tzset()
except AttributeError: pass

import auth, tdb  # noqa: E402

MAX_BODY = 4_400_000


class Req:
    def __init__(self, env):
        self.env = env; self.method = env.get('REQUEST_METHOD', 'GET')
        self.q = {k: v[0] for k, v in urllib.parse.parse_qs(env.get('QUERY_STRING', ''), keep_blank_values=True).items()}
        p = self.q.pop('__p', None)
        self.path = ('/' + p.lstrip('/')) if p is not None else env.get('PATH_INFO', '/')
        if self.path.startswith('/api/'): self.path = self.path[4:]
        c = SimpleCookie(); c.load(env.get('HTTP_COOKIE', '') or '')
        self.cookies = {k: m.value for k, m in c.items()}
        host = env.get('HTTP_X_FORWARDED_HOST') or env.get('HTTP_HOST') or 'localhost'
        proto = env.get('HTTP_X_FORWARDED_PROTO') or ('http' if host.startswith(('localhost', '127.')) else 'https')
        self.origin = f'{proto}://{host}'

    def body(self):
        n = int(self.env.get('CONTENT_LENGTH') or 0)
        if n > MAX_BODY: raise ValueError('That is too big to send in one go.')
        return self.env['wsgi.input'].read(n) if n else b''

    def json(self):
        b = self.body(); return json.loads(b or b'{}')


def _cookie(name, value, max_age, secure):
    return ('Set-Cookie', f'{name}={value}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax' + ('; Secure' if secure else ''))


def app(env, start):
    """10.86: every request is timed; a slow one (or one with many database trips) leaves one line in the log"""
    t0 = time.time(); rt0, ms0 = tdb.STATS['rt'], tdb.STATS['ms']
    try: return _app(env, start)
    finally:
        ms = (time.time() - t0) * 1000; rt = tdb.STATS['rt'] - rt0
        if ms > 900 or rt > 8:
            p = (urllib.parse.parse_qs(env.get('QUERY_STRING', '')).get('__p') or [env.get('PATH_INFO', '')])[0]
            print(f'⏱ slow /{p} {ms:.0f} ms · db {rt} trips {tdb.STATS["ms"] - ms0:.0f} ms', flush=True)


def _app(env, start):
    r = Req(env); secure = r.origin.startswith('https')
    headers = [('Cache-Control', 'no-store')]

    def send(status, body, ctype='application/json; charset=utf-8', extra=()):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str): body = body.encode('utf-8')
        start(status, headers + [('Content-Type', ctype), ('Content-Length', str(len(body)))] + list(extra))
        return [body]

    def redirect(to, extra=()):
        start('302 Found', headers + [('Location', to), ('Content-Length', '0')] + list(extra)); return [b'']

    try:
        path = r.path.rstrip('/') or '/'
        # ── public ──
        if path == '/health': return send('200 OK', {'ok': True, 'db': 'turso' if isinstance(tdb.remote(), tdb.Turso) else 'local', 'auth': auth.configured()})
        if path.startswith('/file/'):
            import r2
            fid = path[6:]
            if r.q.get('w', '').isdigit():                                   # 10.76: small pictures for boards and grids
                try: fid = r2.thumb(fid, int(r.q['w'])) or fid
                except Exception as e: print('thumb failed', fid, str(e)[:160], flush=True)
            mime, data, rkey = r2.lookup(fid)
            if rkey and r2.on(): return redirect(r2.read_url(rkey), [('Cache-Control', 'private, max-age=3600')])     # 10.52: big files live on R2
            if data is None: return send('404 Not Found', {'error': 'not found'})
            start('200 OK', [('Content-Type', mime), ('Content-Length', str(len(data))), ('Cache-Control', 'private, max-age=31536000, immutable')]); return [bytes(data)]
        if path.startswith('/p/'):
            import pages
            h = pages.published(path[3:])
            return send('200 OK', h, 'text/html; charset=utf-8') if h else send('404 Not Found', '<h1>Not published</h1>', 'text/html; charset=utf-8')
        if path == '/auth/login':
            if auth.dev_user() or not auth.configured(): return redirect('/')
            url, st = auth.login_url(r.origin, r.q.get('next', '/'))
            return redirect(url, [_cookie(auth.STATE, st, 600, secure)])
        if path == '/auth/callback':
            if r.q.get('error'): return redirect('/login.html?e=' + urllib.parse.quote('Google sign-in was cancelled.'))
            try: sess, nxt = auth.finish(r.origin, r.q.get('code', ''), r.q.get('state', ''), r.cookies.get(auth.STATE))
            except ValueError as e: return redirect('/login.html?e=' + urllib.parse.quote(str(e)))
            return redirect(nxt, [_cookie(auth.COOKIE, sess, auth.DAYS * 86400, secure), _cookie(auth.STATE, '', 0, secure)])
        if path == '/auth/logout': return redirect('/login.html?out=1', [_cookie(auth.COOKIE, '', 0, secure)])

        if path in ('/desktop/status', '/desktop/pull'):
            # the desktop app's "Update from web": a desktop key (Settings › Connect desktop), read-only
            import desktop
            if not desktop.check(env): return send('401 Unauthorized', {'error': 'This desktop key is not valid any more. Make a new one in Curio Web › Settings › Connect desktop.'})
            if path == '/desktop/status': return send('200 OK', desktop.status())
            data = desktop.pull(r.q.get('part', ''))
            start('200 OK', headers + [('Content-Type', 'application/json; charset=utf-8'), ('Content-Encoding', 'gzip'), ('Content-Length', str(len(data)))])
            return [data]

        if path == '/files/key':
            import r2
            return send('200 OK', r2.public_jwk())                   # the Worker checks tickets with this (public, not a secret)
        if path == '/desktop/session':
            # 10.91: the desktop app shows the web's Ask AI page — its desktop key signs that page in (it can already do the same with the key)
            import desktop
            if not desktop.check(env): return send('401 Unauthorized', {'error': 'This desktop key is not valid any more. Make a new one in Curio Web › Settings › Connect desktop.'})
            nxt = r.q.get('next') or '/ai/index.html?desk=1'
            if not nxt.startswith('/') or nxt.startswith('//') or '\\' in nxt: nxt = '/ai/index.html?desk=1'
            al = sorted(auth.allowed())
            sess = auth.sign({'email': al[0] if al else 'desktop@local', 'name': 'Inshall', 'pic': '', 'desk': 1, 'exp': time.time() + auth.DAYS * 86400})
            return redirect(nxt, [_cookie(auth.COOKIE, sess, auth.DAYS * 86400, secure)])
        if path == '/desktop/do':
            # 10.52: the desktop's live sync and uploads (desktop key)
            import desktop
            if not desktop.check(env): return send('401 Unauthorized', {'error': 'This desktop key is not valid any more. Make a new one in Curio Web › Settings › Connect desktop.'})
            if r.method != 'POST': return send('405 Method Not Allowed', {'error': 'POST only'})
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': desktop.key_call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})

        if path == '/bank/hook':
            # 10.85: bank alert emails from the Apps Script in the user's own Gmail (signed with its Google identity token)
            import bank
            if r.method != 'POST': return send('405 Method Not Allowed', {'error': 'POST only'})
            auth_h = env.get('HTTP_AUTHORIZATION') or ''
            if not bank.check_identity(auth_h[7:] if auth_h.lower().startswith('bearer ') else ''): return send('403 Forbidden', {'error': 'not the Google account saved in Curio'})
            try: return send('200 OK', bank.hook(r.json()))
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e)})
        if path == '/wa/hook':
            # 10.71: Meta's WhatsApp Cloud API webhook (checked with the app secret)
            import wa
            if r.method == 'GET':
                ch = wa.hook_verify(r.q)
                return send('200 OK', ch, 'text/plain; charset=utf-8') if ch is not None else send('403 Forbidden', {'error': 'wrong verify token'})
            raw = r.body()
            res = wa.hook(raw, env.get('HTTP_X_HUB_SIGNATURE_256'))
            print('wa hook', res, flush=True)
            return send('200 OK', {'ok': True})
        if path == '/tracker/tick':
            # the free cron service (cron-job.org) calls this every minute: due Tracker reminders → your phone
            import push, tracker
            if not r.q.get('key') or r.q.get('key') != push.tick_key(): return send('403 Forbidden', {'error': 'wrong key'})
            out = tracker.tick()
            print('tick', json.dumps({k: out.get(k) for k in ('due', 'sent', 'phones', 'at')}), flush=True)
            try:                                                      # 10.61: WhatsApp → Ask AI (only when a key is saved)
                import wa; out['whatsapp'] = wa.tick()
                if out.get('items'): out['wa_reminders'] = wa.remind(out['items'])        # 10.71
            except Exception as e: out['whatsapp'] = {'error': str(e)[:200]}
            try:                                                      # 10.85: bank emails → WhatsApp questions
                import bank; out['bank'] = bank.tick()
            except Exception as e: out['bank'] = {'error': str(e)[:200]}
            try:                                                      # 10.93: the Coach's check-ins (WhatsApp / Coach panel)
                import coach
                seeded = coach.seed_import()
                if seeded: print('coach seed', json.dumps(seeded), flush=True)
                moved = coach.move_dreams()                            # 10.94: once — About me's dreams → the one goals list (Tracker)
                if moved: print('coach dreams moved', json.dumps(moved), flush=True)
                try:                                                  # 10.96d: 25 Dec — Docs cut now (asked 25 Dec 02:17), then Personal Media Manage like Notion
                    import vault_web, ai as _ai, pmm_notion
                    if not vault_web.cut_done() and time.time() - float((_ai.kv_get('force_cut_1225') or {}).get('at') or 0) > 600:   # (a failed try waits 10 min)
                        _ai.kv_set('force_cut_1225', {'at': time.time()}); print('morrow cut', json.dumps(vault_web.maybe_cut(force=True))[:400], flush=True)
                    r = pmm_notion.run_once()
                    if r: print('personal media manage like notion', json.dumps(r), flush=True)
                    r = pmm_notion.bare_pictures_once()                # 10.96f: pictures as vault files (no "Load image", gallery covers)
                    if r: print('morrow pictures', json.dumps(r), flush=True)
                except Exception as e: print('cut / pmm', e, flush=True)
                try:                                                  # 10.96: Claude's Curio Changes entries, once each
                    import changes_log; w = changes_log.write_once()
                    if w: print('curio changes written', json.dumps(w)[:300], flush=True)
                except Exception as e: print('curio changes', e, flush=True)
                try:                                                  # 10.96m: open bank questions asked again once, with tap buttons
                    import bank as _bank
                    if _bank.resend_once(): print('bank re-ask', json.dumps(_bank.flush()), flush=True)
                except Exception as e: print('bank re-ask', e, flush=True)
                out['coach'] = coach.tick()
                if out['coach'].get('sent') or out['coach'].get('error'): print('coach', json.dumps(out['coach'])[:300], flush=True)
            except Exception as e: out['coach'] = {'error': str(e)[:200]}
            return send('200 OK', out)

        # ── signed in only ──
        u = auth.user(r.cookies)
        if path == '/me':
            if not u: return send('401 Unauthorized', {'error': 'signin', 'configured': auth.configured()})
            return send('200 OK', {'name': u.get('name'), 'email': u.get('email'), 'pic': u.get('pic', '')})
        anon_import = False
        if not u and path.startswith('/import/'):
            # first move of the desktop data without signing in: only before IMPORT_OPEN_UNTIL (epoch seconds) and only
            # into an empty Curio (begin refuses when data is already there) — remove the variable afterwards
            try: until = float(os.environ.get('IMPORT_OPEN_UNTIL') or 0)
            except ValueError: until = 0
            if time.time() < until: u = {'name': 'import'}; anon_import = True
        if not u: return send('401 Unauthorized', {'error': 'Please sign in again.', 'signin': True})
        if path.startswith('/curio/'):                                 # 10.69: Morrow on the web (public/morrow) — same calls as on the desktop
            import morrow_web
            if path.startswith('/curio/file/'):
                rel = urllib.parse.unquote(path.split('/', 4)[4] if path.count('/') >= 4 else '')
                data, mime = morrow_web.file(rel)
                if data is None: return send('404 Not Found', {'error': 'not found'})
                return send('200 OK', data, mime, [('Cache-Control', 'private, max-age=300')])
            tok = env.get('HTTP_X_CURIO') or ''
            if r.method != 'POST' or not tok: return send('403 Forbidden', {'error': 'bad request'})
            name = path[len('/curio/api/'):]
            if name == 'cx_prefs':                                        # 10.89: Morrow's settings, one copy for desktop + web
                import morrow_prefs
                try: return send('200 OK', {'ok': True, 'value': morrow_prefs.api(r.json())})
                except ValueError as e: return send('200 OK', {'error': str(e)})
            if name == 'cx_journal':                                      # 10.94: Journal settings on the web too (journal_cx.py, same as the desktop)
                import journal_cx
                try: return send('200 OK', {'ok': True, 'value': journal_cx.web_api(r.json())})
                except (ValueError, KeyError) as e: return send('200 OK', {'error': str(e)})
            raw = name in ('vault_read_bytes', 'vault_create_file', 'vault_replace_file')
            try:
                args = {} if raw else r.json()
                val, data, mime = morrow_web.call(name, args, tok, body=r.body() if raw else None, query=r.q)
                if data is not None or name == 'vault_read_bytes':
                    return send('200 OK', data, mime) if data is not None else send('404 Not Found', b'', 'text/plain')
                return send('200 OK', {'ok': True, 'value': val})
            except (ValueError, KeyError, tdb.Conflict) as e:
                return send('400 Bad Request', str(e), 'text/plain') if raw else send('200 OK', {'error': str(e)})
        if r.method != 'POST': return send('405 Method Not Allowed', {'error': 'POST only'})
        if env.get('HTTP_X_CURIO') != '1': return send('403 Forbidden', {'error': 'bad request'})        # only Curio's own pages call these

        if path == '/fin':
            import fin
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': fin.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/home':                                           # 10.86: the dashboard — one call, everything read at the same time
            import home
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': home.call(b.get('op') or 'summary', b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/coach':                                              # 10.93: the Coach panel (About me, access, goals pipeline, check-ins)
            import coach
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': coach.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/saves':                                              # 10.90: the saves library's text (search for the AI and the app)
            import saves
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': saves.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/bank':
            import bank
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': bank.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/cal':
            import cal
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': cal.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/tracker':
            import tracker
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': tracker.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/tracker/import':
            import tracker
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': tracker.import_db(b.get('file') or '', bool(b.get('replace')))})
            except (ValueError, tdb.Conflict) as e: return send('200 OK', {'error': str(e)})
        if path == '/tracker/push':
            import push
            b = r.json(); op = b.get('op'); a = b.get('args') or {}
            try:
                if op == 'key': data = {'key': push.public_key()}
                elif op == 'subscribe': data = push.subscribe(a.get('sub') or {}, a.get('name') or '')
                elif op == 'unsubscribe': data = push.unsubscribe(a.get('endpoint') or '')
                elif op == 'subs': data = push.subs()
                elif op == 'test': data = {'sent': push.notify([('Curio test', 'Phone reminders work.', 'test', '/#/tracker')])}
                elif op == 'tick_url': data = {'url': f"{r.origin}/api/tracker/tick?key={push.tick_key()}"}
                elif op == 'status': data = push.status()                       # 10.43: is the reminder service calling, and which phones are on
                else: raise ValueError(f'Unknown: {op}')
                return send('200 OK', {'ok': True, 'data': data})
            except ValueError as e: return send('200 OK', {'error': str(e)})
        if path == '/tracker/inbox':
            import push
            return send('200 OK', {'ok': True, 'data': push.inbox()})
        if path == '/lib':
            import library
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': library.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/ai':
            import ai
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': ai.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/wa':
            import wa
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': wa.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError, tdb.Conflict) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/files':
            import r2, desktop
            b = r.json(); op = b.get('op'); a = b.get('args') or {}
            try:
                if op == 'start': data = r2.start(a)
                elif op == 'done': data = r2.done(a)
                elif op == 'status': data = r2.status()
                elif op == 'set_worker': data = r2.set_worker_url(a.get('url') or '')
                elif op == 'where': data = desktop.where()
                elif op == 'from_url': data = r2.from_url(a)                  # Notion import: the server copies the file
                elif op == 'tick_url': import push; data = {'url': f"{r.origin}/api/tracker/tick?key={push.tick_key()}"}
                else: raise ValueError(f'Unknown: {op}')
                return send('200 OK', {'ok': True, 'data': data})
            except ValueError as e: return send('200 OK', {'error': str(e)})
        if path == '/desktop':
            import desktop
            b = r.json()
            try: return send('200 OK', {'ok': True, 'data': desktop.call(b.get('op'), b.get('args') or {})})
            except (ValueError, KeyError) as e: return send('200 OK', {'error': str(e) if not isinstance(e, KeyError) else f'Missing: {e}'})
        if path == '/pages/rpc':
            import pages
            pages.USER['name'] = u.get('name') or 'You'
            b = r.json()
            return send('200 OK', pages.rpc(b.get('o'), b.get('m'), b.get('a') or []), 'application/json; charset=utf-8')
        if path.startswith('/import/'):
            import importer
            return send('200 OK', importer.handle(path[8:], r.json(), only_if_empty=anon_import))
        return send('404 Not Found', {'error': 'not found'})
    except Exception as e:
        traceback.print_exc()
        return send('500 Internal Server Error', {'error': f'{type(e).__name__}: {e}'[:300]})
