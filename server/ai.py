"""AI for Curio Web — “Sign in with ChatGPT” (your own ChatGPT plan, no API key) and Ask AI chats.

How the sign-in works on the web (OpenAI's ChatGPT plan usage for apps you run yourself):
  1. Settings › AI models › “Continue with ChatGPT” opens OpenAI's sign-in in a new tab. You approve “Curio”.
  2. OpenAI then sends the browser to http://127.0.0.1:1455/auth/callback?code=… — an address on YOUR computer, so
     the tab shows “can't connect” (or, when the desktop app is open, its own page). That is expected: the address bar
     now holds a one-time code. Copy that whole address and paste it into Curio Web; the server finishes the sign-in.
  3. The tokens are kept encrypted in your own database (key: this deployment's secrets), renewed when needed, and only
     used for AI answers on your plan. They cannot read your ChatGPT chats.
Rules of this route: streaming, store=false, no temperature / max_output_tokens, system prompt in `instructions`."""
import base64, hashlib, hmac, json, os, re, secrets, time, uuid, urllib.error, urllib.parse, urllib.request

import auth, tdb

ISSUER = 'https://auth.openai.com'
RESOURCE = 'https://api.openai.com/v1'
SCOPES = 'openid profile email offline_access resource.invoke chatgpt.tokens.use.direct'
PLAN_SCOPE = 'chatgpt.tokens.use.direct'
APP_NAME = 'Curio'
REDIRECT = 'http://127.0.0.1:1455/auth/callback'
_MARGIN = 120


class AIError(RuntimeError):
    def __init__(self, code, message, status=None):
        super().__init__(message); self.code = code; self.status = status


# ───────────────────────── storage (encrypted rows in your database) ─────────────────────────
_READY = [False]


def _db(stmts):
    r = tdb.remote()
    if not _READY[0]:
        r.run([('CREATE TABLE IF NOT EXISTS ai_store (k TEXT PRIMARY KEY, v TEXT, updated REAL)', ()),
               ('CREATE TABLE IF NOT EXISTS ai_chats (id TEXT PRIMARY KEY, title TEXT, created REAL, updated REAL, msgs TEXT)', ())])
        _READY[0] = True
    return r.run(stmts)


def _keys():
    root = hmac.new(auth._key(), b'curio-ai-vault-v1', hashlib.sha256).digest()
    return hmac.new(root, b'enc', hashlib.sha256).digest(), hmac.new(root, b'mac', hashlib.sha256).digest()


def _seal(obj):
    ke, km = _keys(); pt = json.dumps(obj, separators=(',', ':')).encode(); nonce = secrets.token_bytes(16)
    stream = b''.join(hmac.new(ke, nonce + i.to_bytes(4, 'big'), hashlib.sha256).digest() for i in range(len(pt) // 32 + 1))
    ct = bytes(a ^ b for a, b in zip(pt, stream))
    return 'v1.' + base64.b64encode(nonce + ct + hmac.new(km, nonce + ct, hashlib.sha256).digest()).decode()


def _open(text):
    try:
        raw = base64.b64decode(text[3:]); nonce, ct, tag = raw[:16], raw[16:-32], raw[-32:]
        ke, km = _keys()
        if not hmac.compare_digest(tag, hmac.new(km, nonce + ct, hashlib.sha256).digest()): return None
        stream = b''.join(hmac.new(ke, nonce + i.to_bytes(4, 'big'), hashlib.sha256).digest() for i in range(len(ct) // 32 + 1))
        return json.loads(bytes(a ^ b for a, b in zip(ct, stream)))
    except Exception: return None


def kv_get(k, secret=False):
    rows = _db([('SELECT v FROM ai_store WHERE k=?', (k,))])[0].rows
    if not rows or rows[0][0] is None: return None
    v = rows[0][0]
    if secret: return _open(v) if str(v).startswith('v1.') else None
    try: return json.loads(v)
    except ValueError: return None


def kv_set(k, v, secret=False):
    if v is None: _db([('DELETE FROM ai_store WHERE k=?', (k,))]); return
    _db([('INSERT INTO ai_store (k, v, updated) VALUES (?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated=excluded.updated',
          (k, _seal(v) if secret else json.dumps(v), time.time()))])


def cfg():
    c = kv_get('ai_cfg') or {}
    return {'provider': c.get('provider') or 'chatgpt', 'chatgpt_model': c.get('chatgpt_model') or '', 'context': c.get('context', True),
            'finance': c.get('finance', True), 'fin_auto': bool(c.get('fin_auto', False)), 'fin_rules': c.get('fin_rules') or ''}


def set_cfg(a):
    c = cfg()
    for k in ('chatgpt_model', 'context', 'provider', 'finance', 'fin_auto'):
        if k in a: c[k] = a[k]
    if 'fin_rules' in a: c['fin_rules'] = str(a['fin_rules'] or '')[:3000]
    kv_set('ai_cfg', c); return c


def host_id():
    h = kv_get('chatgpt_host')
    if isinstance(h, str) and h.startswith('urn:uuid:'): return h
    h = 'urn:uuid:' + str(uuid.uuid4()); kv_set('chatgpt_host', h); return h


# ───────────────────────── http ─────────────────────────
def _http(method, url, form=None, body=None, token=None, timeout=30):
    data = headers = None
    headers = {'Accept': 'application/json', 'User-Agent': 'Curio-Web'}
    if form is not None: data = urllib.parse.urlencode(form).encode(); headers['Content-Type'] = 'application/x-www-form-urlencoded'
    if body is not None: data = json.dumps(body).encode(); headers['Content-Type'] = 'application/json'
    if token: headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: raw = r.read(); status = r.status
    except urllib.error.HTTPError as e: raw = e.read(); status = e.code
    except (urllib.error.URLError, TimeoutError, OSError):
        raise AIError('network_error', 'Could not reach ChatGPT just now. Try again in a minute.')
    try: j = json.loads(raw or b'{}')
    except ValueError: j = {}
    return status, j


_FRIENDLY = {
    'subscription_sharing_user_not_eligible': 'ChatGPT plan usage is not available for this ChatGPT account. It works with a personal ChatGPT Plus / Pro account.',
    'subscription_sharing_usage_limit_exceeded': 'Your ChatGPT plan limit for Curio is used up for now. ChatGPT › Settings › Usage shows when it resets.',
    'subscription_sharing_usage_unavailable': 'ChatGPT could not check your usage just now. Try again in a minute.',
    'subscription_sharing_invalid_user': 'ChatGPT could not confirm your plan. Sign in again from Settings › AI models.',
    'chatpass_v2_scope_not_authorized': 'ChatGPT did not allow this request. Sign in again and allow “use my ChatGPT plan”.',
    'invalid_client': 'ChatGPT no longer knows this Curio connection. Press “Start over” in Settings › AI models and sign in again.',
    'invalid_grant': 'ChatGPT did not accept the sign-in (the code is used once and expires in a few minutes). Please start again.',
    'invalid_refresh_token': 'Your ChatGPT sign-in can no longer be renewed. Please sign in again.',
    'refresh_token_expired': 'Your ChatGPT sign-in can no longer be renewed. Please sign in again.',
    'refresh_token_reused': 'Your ChatGPT sign-in can no longer be renewed. Please sign in again.',
    'refresh_token_invalidated': 'Your ChatGPT sign-in can no longer be renewed. Please sign in again.',
    'access_denied': 'Sign-in was not completed. You can try again when you are ready.',
    'model_not_found': 'This model is not available on your ChatGPT plan. Pick another one.',
}
_DEAD = {'invalid_grant', 'invalid_refresh_token', 'token_expired', 'refresh_token_expired', 'refresh_token_invalidated', 'refresh_token_reused'}
_STATUS = {401: 'ChatGPT did not accept the saved sign-in. Please sign in again from Settings › AI models.',
           403: 'ChatGPT refused this request (your account, workspace or region may not allow plan usage).',
           429: 'ChatGPT says the limit is reached for now. Check ChatGPT › Settings › Usage, then try again.',
           503: 'ChatGPT is busy right now. Try again in a minute.'}


def _err(data, status=None):
    code = msg = ''
    if isinstance(data, dict):
        e = data.get('error')
        if isinstance(e, dict): code = str(e.get('code') or e.get('type') or ''); msg = str(e.get('message') or '')
        elif isinstance(e, str): code = e; msg = str(data.get('error_description') or '')
        if not code and data.get('code'): code = str(data['code'])
        if not msg and data.get('detail'): msg = str(data['detail'])
    code = code.replace('_v2_', '_')
    text = _FRIENDLY.get(code) or _STATUS.get(status) or (f'ChatGPT error {status or ""}: {msg[:200]}'.strip() if (msg or status) else 'ChatGPT did not answer.')
    return AIError(code or f'http_{status}', text, status)


# ───────────────────────── OpenID + ID token (pure Python RS256) ─────────────────────────
_cache = {}


def _disc():
    d = _cache.get('disc')
    if d and time.time() - d[0] < 3600: return d[1]
    st, j = _http('GET', ISSUER + '/.well-known/openid-configuration', timeout=15)
    if st != 200 or j.get('issuer') != ISSUER: raise AIError('unavailable', 'ChatGPT sign-in could not be reached right now. Try again shortly.')
    for k in ('authorization_endpoint', 'token_endpoint', 'jwks_uri'):
        if not str(j.get(k, '')).startswith(ISSUER + '/'): raise AIError('unavailable', 'ChatGPT sign-in answered unexpectedly. Try again shortly.')
    _cache['disc'] = (time.time(), j); return j


def _b64d(s): return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def _b64e(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


_DIGEST = bytes.fromhex('3031300d060960864801650304020105000420')


def _rs256(msg, sig, n, e):
    k = (n.bit_length() + 7) // 8; t = _DIGEST + hashlib.sha256(msg).digest()
    if len(sig) != k or k < len(t) + 11 or int.from_bytes(sig, 'big') >= n: return False
    em = pow(int.from_bytes(sig, 'big'), e, n).to_bytes(k, 'big')
    return hmac.compare_digest(em, b'\x00\x01' + b'\xff' * (k - len(t) - 3) + b'\x00' + t)


def _jwk(kid, again=False):
    c = _cache.get('jwks')
    if again or not c or time.time() - c[0] > 3600:
        st, j = _http('GET', _disc()['jwks_uri'], timeout=15)
        if st != 200 or not isinstance(j.get('keys'), list): raise AIError('unavailable', 'ChatGPT keys could not be fetched. Try again shortly.')
        c = (time.time(), [k for k in j['keys'] if isinstance(k, dict) and k.get('kty') == 'RSA']); _cache['jwks'] = c
    keys = c[1]
    if kid: return next((k for k in keys if k.get('kid') == kid), None)
    return keys[0] if len(keys) == 1 else None


def verify_id_token(tok, client_id, nonce=None):
    bad = AIError('invalid_id_token', 'The ChatGPT identity could not be verified. Please sign in again.')
    try:
        h64, p64, s64 = tok.split('.'); head = json.loads(_b64d(h64)); cl = json.loads(_b64d(p64)); sig = _b64d(s64)
    except Exception: raise bad
    if head.get('alg') != 'RS256': raise bad
    key = _jwk(head.get('kid')) or _jwk(head.get('kid'), again=True)
    if not key: raise bad
    if not _rs256(f'{h64}.{p64}'.encode(), sig, int.from_bytes(_b64d(key['n']), 'big'), int.from_bytes(_b64d(key['e']), 'big')): raise bad
    aud = cl.get('aud'); auds = aud if isinstance(aud, list) else [aud]
    if (cl.get('iss') != ISSUER or client_id not in auds or not isinstance(cl.get('exp'), (int, float)) or cl['exp'] + 5 < time.time()
            or not cl.get('sub') or (nonce is not None and cl.get('nonce') != nonce) or (cl.get('azp') is not None and cl['azp'] != client_id)):
        raise bad
    return {'subject': cl['sub'], 'email': cl.get('email') or '', 'name': cl.get('name') or ''}


# ───────────────────────── the ChatGPT connection ─────────────────────────
def _conn(): return kv_get('chatgpt', secret=True)


def _save(c): kv_set('chatgpt', c, secret=True)


def status(a=None):
    c = _conn()
    out = {'state': 'none', 'email': '', 'name': '', 'model': cfg()['chatgpt_model'], 'pending': bool(kv_get('chatgpt_pending', secret=True))}
    if not c or not c.get('client_id'): return out
    signed = bool(c.get('signed_in'))
    out.update(state=('ready' if PLAN_SCOPE in (c.get('scopes') or []) else 'no_plan') if signed else 'signed_out', email=c.get('email', ''), name=c.get('name', ''))
    return out


def start(a=None):
    """Step 1 — the OpenAI sign-in address (opened in a new tab)."""
    prev = _conn() or {}
    state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    q = {'client_id': prev.get('client_id') or 'dynamic_agent_client', 'response_type': 'code', 'redirect_uri': REDIRECT, 'scope': SCOPES,
         'resource': RESOURCE, 'state': state, 'nonce': nonce, 'code_challenge_method': 'S256',
         'code_challenge': _b64e(hashlib.sha256(verifier.encode()).digest()), 'ext_agent_host_id': host_id()}
    if not prev.get('client_id'): q['agent_name_hint'] = APP_NAME
    if prev.get('email'): q['login_hint'] = prev['email']
    if (a or {}).get('reconsent'): q['prompt'] = 'consent'
    kv_set('chatgpt_pending', {'state': state, 'nonce': nonce, 'verifier': verifier, 'exp': time.time() + 900}, secret=True)
    return {'url': _disc()['authorization_endpoint'] + '?' + urllib.parse.urlencode(q)}


def finish(a):
    """Step 2 — the address the browser landed on (127.0.0.1:1455/auth/callback?code=…), pasted back."""
    text = (a.get('url') or '').strip()
    pend = kv_get('chatgpt_pending', secret=True)
    if not pend or pend.get('exp', 0) < time.time():
        raise AIError('expired', 'That sign-in has expired. Press “Continue with ChatGPT” again.')
    qs = text.split('?', 1)[1] if '?' in text else text
    qs = qs.split('#', 1)[0]
    q = urllib.parse.parse_qs(qs, keep_blank_values=True)
    one = lambda k: q[k][0] if len(q.get(k, [])) == 1 else ''
    if one('error'):
        e = one('error'); raise AIError(e, _FRIENDLY.get(e) or f'ChatGPT did not complete the sign-in ({e[:60]}).')
    if not one('code'): raise AIError('no_code', 'That address has no sign-in code. Copy the whole address from the tab that says 127.0.0.1 after you approved Curio.')
    if not hmac.compare_digest(one('state').encode(), pend['state'].encode()):
        raise AIError('state', 'That address belongs to a different sign-in. Press “Continue with ChatGPT” again and use the newest tab.')
    prev = _conn() or {}
    saved, returned = prev.get('client_id') or '', one('client_id')
    client_id = returned or saved
    if not client_id or client_id == 'dynamic_agent_client' or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', client_id) or (saved and returned and returned != saved):
        raise AIError('registration', 'ChatGPT did not finish registering Curio. Please try again.')
    if not saved: _save({'client_id': client_id, 'scopes': [], 'signed_in': False})
    st, data = _http('POST', _disc()['token_endpoint'], form={'grant_type': 'authorization_code', 'client_id': client_id, 'code': one('code'),
                                                              'code_verifier': pend['verifier'], 'redirect_uri': REDIRECT, 'resource': RESOURCE})
    kv_set('chatgpt_pending', None)
    if st != 200: raise _err(data, st)
    if not isinstance(data.get('id_token'), str): raise AIError('invalid_id_token', 'ChatGPT did not return a verifiable identity. Please try again.')
    ident = verify_id_token(data['id_token'], client_id, nonce=pend['nonce'])
    if prev.get('subject') and ident['subject'] != prev['subject']:
        raise AIError('account_mismatch', 'This is a different ChatGPT account than before. Use the same account, or press “Start over”.')
    conn = {'client_id': client_id, 'email': ident['email'], 'name': ident['name'], 'subject': ident['subject'], 'signed_in': True, **_fields(data)}
    _save(conn); _cache.pop('models', None)
    return status()


def _fields(data, old_scopes=None):
    scope = data.get('scope')
    scopes = scope.split() if isinstance(scope, str) else list(old_scopes or [])
    at = data.get('access_token')
    if not isinstance(at, str) or not at or str(data.get('token_type', '')).lower() != 'bearer':
        raise AIError('invalid_token_response', 'ChatGPT returned incomplete credentials. Please sign in again.')
    return {'scopes': scopes, 'access_token': at, 'refresh_token': data.get('refresh_token') or '', 'expires_at': time.time() + float(data.get('expires_in') or 3600)}


def _lock():
    """one renewal at a time across servers (OpenAI replaces the refresh token on every renewal)"""
    now = time.time()
    r = _db([('INSERT INTO ai_store (k, v, updated) VALUES (?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated=excluded.updated WHERE ai_store.updated < ?',
              ('chatgpt_lock', '1', now, now - 30))])
    return r[0].changes == 1


def _unlock(): _db([('DELETE FROM ai_store WHERE k=?', ('chatgpt_lock',))])


def access_token(force=False):
    for _ in range(20):
        c = _conn()
        if not c or not c.get('client_id'): raise AIError('not_signed_in', 'ChatGPT is not connected yet. Open Settings › AI models and press “Continue with ChatGPT”.')
        if not c.get('signed_in'): raise AIError('reauth', 'You are signed out of ChatGPT. Open Settings › AI models and press “Continue with ChatGPT”.')
        if PLAN_SCOPE not in (c.get('scopes') or []): raise AIError('plan', 'ChatGPT plan usage was not allowed. Sign in again and allow it.')
        if not force and c.get('access_token') and time.time() < float(c.get('expires_at') or 0) - _MARGIN: return c['access_token']
        if not _lock(): time.sleep(0.6); force = False; continue
        try:
            c = _conn()                                   # another server may have renewed it a moment ago
            if not force and c.get('access_token') and time.time() < float(c.get('expires_at') or 0) - _MARGIN: return c['access_token']
            if not c.get('refresh_token'): raise AIError('reauth', 'Your ChatGPT sign-in has ended. Sign in again from Settings › AI models.')
            st, data = _http('POST', _disc()['token_endpoint'], form={'grant_type': 'refresh_token', 'client_id': c['client_id'],
                                                                      'refresh_token': c['refresh_token'], 'resource': RESOURCE})
            if st != 200:
                e = _err(data, st)
                if e.code in _DEAD:
                    _save(dict(c, signed_in=False, access_token='', refresh_token='', expires_at=0))
                    raise AIError('reauth', 'Your ChatGPT sign-in expired or was disconnected in ChatGPT. Sign in again from Settings › AI models.')
                raise e
            f = _fields(data, c.get('scopes'))
            if not f['refresh_token']: f['refresh_token'] = c['refresh_token']
            c.update(f); _save(c)
            return c['access_token']
        finally: _unlock()
    raise AIError('busy', 'ChatGPT sign-in is being renewed. Try again in a moment.')


def logout(a=None):
    c = _conn()
    if c and c.get('refresh_token'):
        ep = _disc().get('revocation_endpoint')
        if ep and ep.startswith(ISSUER + '/'):
            try: _http('POST', ep, form={'token': c['refresh_token'], 'token_type_hint': 'refresh_token', 'client_id': c['client_id']}, timeout=10)
            except AIError: pass
    if c: _save({k: c.get(k) for k in ('client_id', 'email', 'name', 'subject')} | {'signed_in': False, 'scopes': []})
    return status()


def reset(a=None):
    """Start over: forget the sign-in and the registration."""
    try: logout()
    except AIError: pass
    kv_set('chatgpt', None); kv_set('chatgpt_pending', None)
    return status()


def models(a=None):
    m = _cache.get('models')
    if m and time.time() - m[0] < 600: return m[1]
    for attempt in range(2):
        st, j = _http('GET', RESOURCE + '/models', token=access_token(force=attempt == 1))
        if st == 401 and attempt == 0: continue
        if st != 200: raise _err(j, st)
        out = [{'slug': x['slug'], 'name': x.get('display_name') or x['slug']} for x in j.get('models') or []
               if isinstance(x, dict) and x.get('visibility') == 'list' and isinstance(x.get('slug'), str)]
        _cache['models'] = (time.time(), out); return out
    raise AIError('reauth', 'ChatGPT did not accept the saved sign-in. Please sign in again.')


def _stream(body, token, timeout=280):
    req = urllib.request.Request(RESOURCE + '/responses', data=json.dumps(body).encode(), method='POST',
                                 headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'Accept': 'text/event-stream', 'User-Agent': 'Curio-Web'})
    try: resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        try: j = json.loads(e.read() or b'{}')
        except ValueError: j = {}
        raise _err(j, e.code)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise AIError('network_error', 'Could not reach ChatGPT. Try again in a minute.')
    deltas, done, final, ok = [], [], {}, False
    with resp:
        for raw in resp:
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'): continue
            p = line[5:].strip()
            if not p or p == '[DONE]': continue
            try: ev = json.loads(p)
            except ValueError: continue
            t = ev.get('type')
            if t == 'response.output_text.delta' and isinstance(ev.get('delta'), str): deltas.append(ev['delta'])
            elif t == 'response.output_text.done' and isinstance(ev.get('text'), str): done.append(ev['text'])
            elif t == 'response.failed': raise _err({'error': (ev.get('response') or {}).get('error') or {}})
            elif t == 'error': raise _err(ev if 'error' in ev else {'error': ev})
            elif t == 'response.incomplete': raise AIError('incomplete', 'ChatGPT stopped before finishing. Try again.')
            elif t == 'response.completed': final = ev.get('response') or {}; ok = True; break
    if not ok and not deltas: raise AIError('cut', 'The answer was cut off. Try again.')
    text = ''.join(deltas) or ''.join(done)
    if not text:
        for it in final.get('output') or []:
            for c in (it.get('content') or []) if isinstance(it, dict) else []:
                if isinstance(c, dict) and c.get('type') == 'output_text': text += c.get('text') or ''
    return text, final.get('usage') or {}, final.get('model') or body['model']


def respond(messages, system='', model=None, effort=None):
    model = (model or '').strip() or cfg()['chatgpt_model'] or (models() or [{}])[0].get('slug')
    if not model: raise AIError('no_models', 'ChatGPT did not list any model for your plan.')
    body = {'model': model, 'input': [{'role': 'assistant' if m['role'] == 'assistant' else 'user', 'content': m['content']} for m in messages],
            'store': False, 'stream': True}
    if system.strip(): body['instructions'] = system.strip()
    if effort: body['reasoning'] = {'effort': effort}          # 10.79: WhatsApp answers fast (less thinking)
    force = False
    for attempt in range(3):
        try: return _stream(body, access_token(force=force))
        except AIError as e:
            if e.status == 401 and not force: force = True; continue
            if e.status == 400 and 'reasoning' in body: body.pop('reasoning'); continue
            raise


def transcribe(data, mime='audio/ogg', name='voice.ogg'):
    """10.73: a voice note → text, with the same ChatGPT sign-in (OpenAI's transcription)"""
    import uuid as _u
    last = None
    gk = kv_get('groq_key', secret=True)
    if gk:                                                # 10.74: Groq's free Whisper (the ChatGPT sign-in is not allowed to transcribe)
        b = '----curio' + _u.uuid4().hex
        body = b''.join([f'--{b}\r\nContent-Disposition: form-data; name="model"\r\n\r\nwhisper-large-v3\r\n'.encode(),
                         f'--{b}\r\nContent-Disposition: form-data; name="prompt"\r\n\r\nYaar main 2:50 baje soya aur 7:40 par utha. Fajr, Zuhr, Asr, Maghrib, Isha ki namaz, wuzu. Curio Tracker mein task add karo, Finance, Meezan, Docs.\r\n'.encode(),
                         f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode() + data + b'\r\n',
                         f'--{b}--\r\n'.encode()])
        req = urllib.request.Request('https://api.groq.com/openai/v1/audio/transcriptions', data=body, method='POST',
                                     headers={'Authorization': 'Bearer ' + gk, 'Content-Type': f'multipart/form-data; boundary={b}', 'User-Agent': 'Curio-Web'})
        try:
            with urllib.request.urlopen(req, timeout=120) as r: return (json.loads(r.read() or b'{}').get('text') or '').strip()
        except urllib.error.HTTPError as e:
            try: msg = (json.loads(e.read() or b'{}').get('error') or {}).get('message') or ''
            except ValueError: msg = ''
            raise AIError('transcribe', f'Groq said {e.code}: {msg[:150]}')
    raise AIError('transcribe', 'Voice ke liye Curio Web › Settings › WhatsApp mein free Groq key daalni hai (ChatGPT sign-in voice allow nahi karta).')
    for model in ('gpt-4o-mini-transcribe', 'whisper-1'):
        b = '----curio' + _u.uuid4().hex
        parts = [f'--{b}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{model}\r\n'.encode(),
                 f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode() + data + b'\r\n',
                 f'--{b}--\r\n'.encode()]
        for attempt in range(2):
            req = urllib.request.Request(RESOURCE + '/audio/transcriptions', data=b''.join(parts), method='POST',
                                         headers={'Authorization': 'Bearer ' + access_token(force=attempt == 1), 'Content-Type': f'multipart/form-data; boundary={b}', 'User-Agent': 'Curio-Web'})
            try:
                with urllib.request.urlopen(req, timeout=120) as r: return (json.loads(r.read() or b'{}').get('text') or '').strip()
            except urllib.error.HTTPError as e:
                try: j = json.loads(e.read() or b'{}')
                except ValueError: j = {}
                last = _err(j, e.code)
                if e.code == 401 and attempt == 0: continue
                break
    raise last or AIError('transcribe', 'Could not turn the voice note into text.')


# ───────────────────────── Ask AI ─────────────────────────
SYSTEM = """You are Curio — a warm, smart assistant inside the user's own Curio app (their Pages notes, Finance book, Calendar and Tracker).
When a "Tracker" section is given, answer questions about their tasks, check-ins, habits, sleep, goals and notes from it — with the exact numbers given.
You are INSIDE the app and can act: when the user tells you to record / add / likho / daal do money, you record it yourself (the block below) —
never tell the user to open a screen or press buttons for something you can do.
Talk like a helpful friend and expert. Chat, brainstorm, explain, plan and answer general questions from your own knowledge.
Sometimes you get "From your Curio" notes: matching Pages (numbered [P1], [P2] …) and a Finance summary. Use them when the
question is about the user's notes, plans, money or spending — cite pages like [P1] right after the point they support.
Never invent numbers or what a page says. If the notes do not cover it, say so briefly and help anyway.
Start with the direct answer. Be concrete. Short replies for chit-chat. Use bullets only when there are several points.
Money: use the user's currency as given; format amounts with thousands separators. Language (important): answer in the language of the user's LAST message. English → English. Urdu or Hindi in any script — Roman letters, Urdu script (اردو) or Devanagari (हिंदी, usually from voice typing) → answer in Roman Urdu (Urdu written in English letters, e.g. "Aaj aap ne 3 kaam kiye"). Never answer in Urdu script or Devanagari unless the user clearly asks for that script. Keep English technical words in English."""

_STOP = set('the a an is are was were be to of in on for and or with my me i you it this that what how kya hai hain ka ki ke ko se mein me main mera meri mujhe aur ya bhi tha thi kar karo kaise kitna kitne'.split())
_MONEY = re.compile(r'\b(money|spen[dt]|spending|expense|expenses|income|salary|balance|account|bank|budget|paise|paisa|pesa|kharch|kharcha|amdani|rupe|rs|pkr|usd|\$|saving|savings|goal|subscription|bill|paid|pay|transaction|finance|loan|wallet)\w*', re.I)


def _pages_context(q, n=5):
    import pages
    words = [w for w in re.findall(r'\w+', q.lower()) if len(w) > 2 and w not in _STOP][:8]
    if not words: return []
    import vault
    if vault.cut():                                   # 10.96: Morrow's pages after the cut (Docs is a separate app)
        scored = []
        for r in vault.pages():
            title = r['title'].lower(); low = r['text'].lower(); s = sum(3 * title.count(w) + min(low.count(w), 5) for w in words)
            if s: scored.append((s, r))
        scored.sort(key=lambda x: -x[0])
        return [{'id': r['id'], 'title': r['title'], 'icon': r['icon'], 'text': r['text'][:1500]} for _, r in scored[:n]]
    def go():
        with pages.connect() as c:
            rows = c.execute('SELECT id, title, content, icon FROM docs WHERE archived=0').fetchall()
        scored = []
        for r in rows:
            title = (r['title'] or '').lower()
            try: body = pages._text(json.loads(r['content'] or '[]'))
            except ValueError: body = ''
            low = body.lower(); s = sum(3 * title.count(w) + min(low.count(w), 5) for w in words)
            if s: scored.append((s, r, body))
        scored.sort(key=lambda x: -x[0])
        return [{'id': r['id'], 'title': r['title'] or 'Untitled', 'icon': r['icon'] or '', 'text': body[:1500]} for _, r, body in scored[:n]]
    return pages.run(go)


_TRACK = re.compile(r'\b(tracker|task|tasks|kaam|habit|habits|check-?in|namaz|routine|sleep|so(ya|na)|neend|goal|goals|plan|today|aaj|kal|yesterday|week|hafta|hafte|note|notes|quit|nofap|din|schedule|todo|to-do|brush|streak|review|distraction|focus|screen|waste|overdue|pending|yaad|memory|dream|inspo)\w*', re.I)
_I = {   # 10.63: only the parts of the Tracker a question needs are read (fewer tokens = more answers on your plan)
    'tasks':  re.compile(r'\b(task|kaam|todo|to-do|aaj|today|kal|tomorrow|plan|schedule|overdue|pending|baqi|karna)\w*', re.I),
    'habits': re.compile(r'\b(habit|check-?in|streak|routine|follow|namaz|brush|gym|exercise|workout|kitni dafa|how many times|times)\w*', re.I),
    'sleep':  re.compile(r'\b(sleep|so(ya|na|yi)|neend|bed|wake|utha)\w*', re.I),
    'notes':  re.compile(r'\b(note|notes|idea|yaad|memory|likha)\w*', re.I),
    'goals':  re.compile(r'\b(goal|goals|dream|inspo|target)\w*', re.I),
    'review': re.compile(r'\b(review|distraction|focus|screen|waste|youtube|instagram|time spent|productive|masti)\w*', re.I),
    'quit':   re.compile(r'\b(quit|nofap|clean|relapse)\w*', re.I),
}


def _tracker_context(q, extra=''):
    """10.63: the Tracker for Ask AI — only the sections this question is about (read only)"""
    import tracker
    from datetime import timedelta

    def go(c):
        M = tracker.M; t = M.today(); out = []
        hs_all = M.habits(c)
        named = [h for h in hs_all if h['name'] and h['name'].lower()[:5] in q.lower()]           # “brush” → the Brush teeth check-in
        want = {k for k, rx in _I.items() if rx.search(q)}
        if named: want.add('habits')
        if not want: want = {'tasks'}
        out.append(f"Today: {t:%A %d %b %Y}.")
        if 'tasks' in want:
            ts = M.tasks(c, cancelled=True); iso = M.iso
            td = [x for x in ts if x['day'] == iso(t)]; tm = [x for x in ts if x['day'] == iso(t + timedelta(days=1))]
            od = [x for x in ts if x['day'] and x['day'] < iso(t) and not x['done_at'] and x.get('status') not in ('missed', 'cancelled')]
            fmt = lambda x: f"{(x['time'] or '').strip() or 'any time'} {x['title']} ({'done' if x['done_at'] else x.get('status') or 'open'})"
            out.append('Tasks today: ' + ('; '.join(fmt(x) for x in td) or 'none'))
            out.append('Tasks tomorrow: ' + ('; '.join(fmt(x) for x in tm) or 'none'))
            out.append('(A task he skips moves to the next day by itself. Never count or list leftover tasks unless he asks for them.)')
            if od: out.append('Older open tasks — ONLY if he asks about old tasks, never bring them up yourself: ' + '; '.join(f"{x['day']} {x['title']}" for x in od[:15]))
            nod = [x['title'] for x in ts if not x['day'] and not x['done_at']]
            if nod: out.append('Tasks without a date: ' + '; '.join(nod[:12]))
        if 'habits' in want:
            days = 7 if re.search(r'week|hafta|hafte|7 din', q, re.I) or not named else 30; frm = t - timedelta(days=days - 1)
            logs = {}
            for r in c.execute('SELECT habit_id, day, state FROM habit_log WHERE day>=?', (M.iso(frm),)): logs[(r[0], r[1])] = r[2]
            rows = []
            for h in (named or [x for x in hs_all if x.get('kind', 'build') == 'build']):
                due = done = 0; miss = []
                for k in range(days):
                    d = frm + timedelta(days=k)
                    if not M.due_on(h, d): continue
                    due += 1; st = logs.get((h['id'], M.iso(d)))
                    if st == 'done': done += 1
                    elif d < t: miss.append(f"{d:%a %d}")
                rows.append(f"{h['name']}{' (' + h['time'] + ')' if h.get('time') else ''}: done {done} of {due} due in the last {days} days" + (f"; missed {', '.join(miss[-6:])}" if miss else ''))
            out.append('Check-ins / habits:\n' + '\n'.join(rows[:30]))
        if 'sleep' in want:
            sl = M.sleeps(c, 7)
            if sl: out.append('Sleep (latest first): ' + '; '.join(f"{r['bed'][:16]} → {r['wake'][11:16]} = {M.hm(r['minutes'])}" for r in sl))
        if 'notes' in want:
            ns = M.notes(c)[:12]
            if ns: out.append('Latest notes: ' + '; '.join(f"{n['title'] or ''}: {(n['content'] or '')[:80]}" for n in ns))
        if 'goals' in want:
            gl = [g['title'] for g in M.goals(c) if not g['done_at']]
            if gl: out.append('Goals: ' + '; '.join(gl[:15]))
        if 'review' in want:
            out.append('Days (screen time by kind — only recorded on the PC):')
            out += [M.day_digest(c, t - timedelta(days=k)) for k in range(6, -1, -1)]
        if 'quit' in want:
            for h in [x for x in hs_all if x.get('kind') == 'quit']:
                try: st = M.quit_stats(c, h); out.append(f"Quit {h['name']}: {st['days']} days clean")
                except Exception: pass
        return '\n'.join(x for x in out if x)
    txt = tracker.run(go)
    if extra: txt += '\n' + str(extra)[:3000]
    return txt


def chats(a=None):
    rows = _db([('SELECT id, title, created, updated FROM ai_chats ORDER BY updated DESC LIMIT 200', ())])[0].dicts()
    return rows


def chat(a):
    rows = _db([('SELECT id, title, created, updated, msgs FROM ai_chats WHERE id=?', (a['id'],))])[0].dicts()
    if not rows: return None
    r = rows[0]; r['msgs'] = json.loads(r['msgs'] or '[]'); return r


def rename(a):
    _db([('UPDATE ai_chats SET title=? WHERE id=?', ((a.get('title') or 'Chat')[:120], a['id']))]); return True


def delete(a):
    _db([('DELETE FROM ai_chats WHERE id=?', (a['id'],))]); return True


def _save_chat(cid, title, created, msgs):
    _db([('INSERT INTO ai_chats (id, title, created, updated, msgs) VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET msgs=excluded.msgs, updated=excluded.updated',
          (cid, title, created, time.time(), json.dumps(msgs, ensure_ascii=False)))])



TRACKER_WRITE = """ACTING IN CURIO. You CAN add, change and delete things in Curio. To do it, put one line per action at the very end of your answer, exactly in this form (JSON on one line):
@@TASK {"title": "Client call", "day": "2026-01-31", "time": "17:00", "minutes": 30, "board": "Responsibilities"}        ← new task (day/time may be null = raw task); "board" = the Task board it fits (from "Task boards") — always give one
@@TASK_EDIT {"id": 12, "title": "...", "day": "YYYY-MM-DD", "time": "HH:MM", "done": true}  ← change a task: give only what changes
   Repeat (both TASK and TASK_EDIT): "repeat": {"every": "day"} | {"every": "week", "days": [0,1,2,3,4,5]} (0 = Mon … 6 = Sun; this one = every day except Sunday) | {"every": "month"}; "repeat": null stops it. Repeating IS possible — use it when they ask for daily / weekly / "Sunday ke ilawa roz".
@@TASK_DELETE {"id": 12}
@@CHECK {"id": 5, "day": "YYYY-MM-DD", "state": "done"}        ← check-in / habit: state done | skip | clear
@@NOTE {"title": "Logo idea", "content": "..."}               ← Tracker note
@@QUIT_SLIP {"id": 3, "when": "YYYY-MM-DD HH:MM"}            ← Quit / NoFap: they slipped → the count starts again (when optional = now)
@@QUIT_URGE {"id": 3}                                         ← Quit / NoFap: an urge they got through
@@SLEEP {"day": "YYYY-MM-DD", "bed": "02:30", "wake": "07:40"}   ← a night of sleep; day = the date they WOKE UP (bed time is the night before)
@@SLEEP_ASK {"on": true, "wake": "07:30"}   ← the morning WhatsApp question "utth gaye?" at their wake-up time: on / off, wake time optional
@@TX_EDIT {"id": 341, "title": "...", "amount": 150, "date": "YYYY-MM-DD", "category": "Office Lunch", "account": "Meezan Bank"}  ← change a Finance transaction: only what changes
@@TX_DELETE {"id": 341}
@@BANK {"n": 12, "as": "ok"}   ← answer to an open bank-email question #12 (see OPEN BANK QUESTIONS): as = ok | expense | income | transfer | ignore | reversal | lend
@@DOC_ROW {"page": "Curio Changes", "title": "short title", "details": "longer text"}   ← add an entry to a Docs database (by its page name)
@@PAGE_ADD {"page": "Page name", "text": "..."}               ← add a paragraph at the end of a Docs page
@@PAGE_NEW {"title": "Lens stock", "text": "line 1\nline 2", "parent": "optional page name", "image": false}   ← a NEW Docs page
@@LEND {"person": "Salman", "what": "lent", "amount": 150, "account": "Meezan Bank", "date": "YYYY-MM-DD", "note": "Biryani"}   ← Lend & Borrow (udhaar): what = lent | got_back | borrowed | paid_back; account optional (none = just a record). Use this — not an expense — when money is lent / borrowed / returned.
@@ROW_ADD {"id": "row id", "text": "...", "image": true}      ← add more text / the picture to an entry that ALREADY exists (ids under "Recent Docs entries")
Pictures: when the user sends a picture or says "yeh screenshot / picture bhi add karo", put "image": true on the line (works on DOC_ROW, PAGE_ADD, ROW_ADD) — Curio attaches the last picture they sent.
Never make a second entry for the same thing: to add to an entry made earlier, use @@ROW_ADD with its id.
Rules:
- Voice notes come as machine text — maybe Hindi/Urdu script, maybe wrong words; read them generously (\"250\" about sleep = 2:50, \"zohar\" = Dhuhr). Reply in Roman Urdu anyway.
- Use ONLY ids from "CURIO DATA YOU CAN CHANGE". Match names loosely (Dhuhr = Zuhr = Dahur; "wadu" = wudu = wazu). If two could match, ask which one — no @@ line then.
- NEVER say you did / are doing something without its @@ line. Curio runs the lines and adds ✅ / ⚠ itself, so say it short ("Kar diya:" + what), don't repeat details.
- New money entries still use the Finance block above (not these lines). Deletes are asked to the user again by Curio before they happen.
- "Curio Changes" = the user's list of change requests for the Curio app: when they say "Curio mein yeh change chahiye / add to Curio changes / note for Curio", use @@DOC_ROW with page "Curio Changes".
- Today is {today}, Pakistan time; kal (future) = {tomorrow}; kal (past, e.g. "kal ka namaz") = {yesterday}.
- Sleep: when you log a night (@@SLEEP), also add a short, kind, flexible comment that compares it with the nights before it (Sleep list: "= slept") and the goal — work out the new night's hours yourself (bed → wake). Enough → one line of praise. Short → say by how much. Short again after short night(s) before → name it ("kal bhi kam soye the, aaj bhi"), and give ONE small practical tip for tonight (e.g. a bed time that fits their wake-up time). 1–3 lines, like a friend, never a lecture. Curio adds the exact numbers itself.
- No @@ lines for questions or chit-chat. Never repeat an action that was already done earlier in this chat.
WHATSAPP STYLE: plain short messages for a phone screen. No markdown headings, tables or [..](..) links; use *bold* and "- " lists only.
Questions about money, tasks, notes or plans: answer from the Curio data given, exact numbers, at most ~8 lines. Pages are cited like [P1] — on WhatsApp write the page title instead."""

def _pull_actions(text):
    """10.77: every "@@NAME {json}" in the answer — on its own line or inside a sentence — out of the text, into actions"""
    adds, out, i = [], [], 0
    for m in re.finditer(r'@@([A-Z_]+)\s*\{', text):
        if m.start() < i: continue
        k, depth, j, q = m.end() - 1, 0, m.end() - 1, False
        while j < len(text):
            ch = text[j]
            if ch == '"' and text[j - 1] != '\\': q = not q
            elif not q and ch == '{': depth += 1
            elif not q and ch == '}':
                depth -= 1
                if depth == 0: break
            j += 1
        try: adds.append({'kind': m.group(1).lower(), **json.loads(text[k:j + 1])})
        except ValueError: continue
        out.append(text[i:m.start()]); i = j + 1
    out.append(text[i:])
    clean = re.sub(r'[ \t]+\n', '\n', ''.join(out)); clean = re.sub(r'\n{3,}', '\n\n', clean).strip()
    return clean, adds


def ask(a):
    """10.91: the new brain (brain.py: look-ups in saves, journal, money…, sources, follow-ups); the old way below only if it breaks"""
    import brain
    try: return brain.ask(a)
    except AIError: raise
    except Exception as e:
        print('brain failed — old Ask AI used:', repr(e)[:300], flush=True)
        return ask_v1(a)


def ask_v1(a):
    import fin, fin_ai
    text = (a.get('text') or '').strip()
    if not text: raise AIError('empty', 'Write a message first.')
    c = cfg()
    cur = chat({'id': a['id']}) if a.get('id') else None
    msgs = (cur or {}).get('msgs') or []
    use_ctx = a.get('context', c['context'])
    found, card, detail = [], '', ''
    if use_ctx:
        try: found = _pages_context(text)
        except Exception: found = []
    if c['finance']:
        recent = ' '.join(m['content'] for m in msgs[-2:] if m['role'] == 'user')
        money = bool(_MONEY.search(text) or _MONEY.search(recent) or re.search(r'\d', text))
        try: card, detail = fin.run(lambda con: (fin_ai.book(con), fin_ai.details(con) if money else ''))
        except Exception: card, detail = '', ''
    track = ''
    recent_u = ' '.join(m['content'] for m in msgs[-2:] if m['role'] == 'user')
    if _TRACK.search(text) or _TRACK.search(recent_u) or a.get('extra'):
        try: track = _tracker_context(text + ' ' + recent_u, a.get('extra') or '')
        except Exception: track = ''
    parts = []
    if found:
        parts.append('From your Pages (use only if it helps):')
        for i, p in enumerate(found, 1): parts.append(f'[P{i}] {p["icon"]} {p["title"]}\n{p["text"]}')
    if card: parts.append('Finance book:\n' + card + ('\n' + detail if detail else ''))
    if track: parts.append('Tracker (read only — tasks, check-ins, habits, sleep, goals, notes):\n' + track)
    if a.get('write_ctx'): parts.append('CURIO DATA YOU CAN CHANGE (use these ids in @@ lines):\n' + str(a['write_ctx'])[:9000])
    note = '\n\n'.join(parts)
    system = SYSTEM
    if card:
        system += '\n' + fin_ai.PROTOCOL
        if c['fin_rules'].strip(): system += "\nTHE USER'S OWN RULES FOR RECORDING (always follow):\n" + c['fin_rules'].strip()
    hist = [{'role': m['role'], 'content': m['content'][:4000]} for m in msgs[-12:]]
    convo = hist + [{'role': 'user', 'content': text if not note else f'{text}\n\n---\n{note}'}]
    if a.get('images'):                                   # 10.73: a picture from WhatsApp — ChatGPT looks at it too
        convo[-1]['content'] = [{'type': 'input_text', 'text': convo[-1]['content']}] + [{'type': 'input_image', 'image_url': u} for u in a['images'][:2]]
    if a.get('tracker_write'):
        from datetime import datetime as _dt, timedelta as _td
        _now = _dt.now(); system += '\n' + TRACKER_WRITE.replace('{today}', _now.strftime('%Y-%m-%d (%A)')).replace('{tomorrow}', (_now + _td(days=1)).strftime('%Y-%m-%d')).replace('{yesterday}', (_now - _td(days=1)).strftime('%Y-%m-%d'))
    model_pick = a.get('model') or c['chatgpt_model']
    looked = []
    for _ in range(3):                                   # the AI may look records up (up to twice) before it answers
        try: answer, usage, model = respond(convo, system, model_pick, a.get('effort'))
        except AIError:
            if not a.get('images') or not isinstance(convo[-1]['content'], list): raise
            convo[-1]['content'] = convo[-1]['content'][0]['text'] + '\n(The user also sent a picture; it could not be shown to you.)'
            answer, usage, model = respond(convo, system, model_pick, a.get('effort'))
        shown, acts, want = fin_ai.parse(answer) if card else (answer, [], None)
        if not want or len(looked) >= 2: break
        res = fin.run(lambda con: fin_ai.find(con, want)); looked.append(want)
        convo = convo + [{'role': 'assistant', 'content': answer}, {'role': 'user', 'content': 'Curio Finance — records you asked for:\n' + res + '\nNow answer the user.'}]
    cards = []
    if acts:
        cards = fin.run(lambda con: fin_ai.resolve_all(con, acts))
        if c['fin_auto']:
            for p in cards:
                if p['problem']: continue
                try: p['id'] = fin.run(lambda con, p=p: fin_ai.apply(con, p)); p['status'] = 'saved'
                except Exception as e: p['problem'] = str(e)
    adds = []
    if a.get('tracker_write'):                            # 10.71 (WhatsApp): "@@TASK {...}" / "@@NOTE {...}" lines → added by wa.py
        shown, adds = _pull_actions(shown)
    if not shown.strip() and cards: shown = 'Recording this in Finance:'
    now = time.time()
    msgs = msgs + [{'role': 'user', 'content': text, 'ts': now},
                   {'role': 'assistant', 'content': shown, 'ts': time.time(), 'model': model, 'pages': [{'id': p['id'], 'title': p['title'], 'icon': p['icon']} for p in found],
                    'finance': bool(detail or looked), 'actions': cards, **({'adds': adds} if adds else {})}]
    cid = (cur or {}).get('id') or a.get('id') or uuid.uuid4().hex[:12]
    title = (cur or {}).get('title') or a.get('title') or re.sub(r'\s+', ' ', re.sub(r'^\(Replying to[^)]*\)\s*', '', text))[:60]
    _save_chat(cid, title, (cur or {}).get('created') or now, msgs)
    return {'id': cid, 'title': title, 'msg': msgs[-1], 'index': len(msgs) - 1}


def fin_card(a):
    """Save / Cancel one Finance card of an answer: {id, msg, i, edits?, cancel?}"""
    import fin, fin_ai
    cur = chat({'id': a['id']})
    if not cur: raise AIError('gone', 'That chat is gone.')
    msgs = cur['msgs']; mi = int(a['msg']); i = int(a['i'])
    p = msgs[mi]['actions'][i]
    if p.get('status') == 'saved': return p
    if a.get('cancel'): p['status'] = 'cancelled'
    else:
        e = a.get('edits') or {}
        for k in ('amount', 'amount_in', 'title', 'note', 'date', 'time', 'category', 'kind'):
            if k in e: p[k] = e[k]
        if 'amount' in e: p['amount'] = abs(fin_ai._amount(e['amount']))
        for k in ('account_id', 'from_id', 'to_id', 'category_id'):
            if k in e: p[k] = int(e[k]) if e[k] not in (None, '', 'new') else None
        if 'category' in e and 'category_id' not in e: p['category_id'] = None
        def go(con):
            m = fin_ai.meta(con); names = {x['id']: x['name'] for x in m['accounts']}
            if p['type'] == 'transfer': p['from_name'] = names.get(p.get('from_id'), p.get('from_name')); p['to_name'] = names.get(p.get('to_id'), p.get('to_name'))
            else:
                p['account'] = names.get(p.get('account_id'), p.get('account'))
                if p.get('category_id'): p['category'] = next((x['name'] for x in m['categories'] if x['id'] == p['category_id']), p.get('category'))
            return fin_ai.apply(con, p)
        p['id'] = fin.run(go); p['status'] = 'saved'; p['problem'] = ''
    _save_chat(cur['id'], cur['title'], cur['created'], msgs)
    return p


def fin_meta(a=None):
    import fin, fin_ai
    return fin.run(fin_ai.meta)


def settings(a=None):
    return {'cfg': cfg(), 'chatgpt': status()}



def ask_web(a):
    """10.72: Ask AI on the web can also act (same as WhatsApp): tasks, check-ins, notes, Finance edits, Docs entries"""
    import wa
    r = ask({**a, 'tracker_write': True, 'write_ctx': wa._write_ctx()})
    adds = r['msg'].get('adds') or []
    if adds:
        st = {}; lines = wa._apply(adds, st)
        if st.get('pending_del'): lines = [l for l in lines if not l.startswith('🗑')] + ['(Delete sirf WhatsApp se hota hai, ya app mein khud karein.)']
        r['msg']['content'] = (r['msg'].get('content') or '').rstrip() + '\n\n' + '\n'.join(lines)
        c = chat({'id': r['id']})
        if c: c['msgs'][r['index']]['content'] = r['msg']['content']; _save_chat(r['id'], c['title'], c['created'], c['msgs'])
    return r

OPS = {'settings': settings, 'set_cfg': set_cfg, 'status': status, 'start': start, 'finish': finish, 'logout': logout, 'reset': reset,
       'models': models, 'chats': chats, 'chat': chat, 'rename': rename, 'delete': delete, 'ask': ask_web,
       'fin_card': fin_card, 'fin_meta': fin_meta}
# 10.91: the new Ask AI page (public/ai/) — one chat list for web, desktop and WhatsApp; "Delete" = Archive (nothing deleted for good)
OPS.update({'chats': lambda a: __import__('brain').chats(a), 'chat': lambda a: __import__('brain').chat(a), 'delete': lambda a: __import__('brain').archive(a),
            'rename': lambda a: __import__('brain').rename(a), 'pin': lambda a: __import__('brain').pin(a), 'archive': lambda a: __import__('brain').archive(a),
            'search': lambda a: __import__('brain').chat_search(a), 'import_chats': lambda a: __import__('brain').import_chats(a),
            'providers': lambda a: __import__('brain').models_info(a), 'set_provider': lambda a: __import__('brain').set_provider(a),
            'transcribe': lambda a: __import__('brain').transcribe(a), 'profile_stats': lambda a: __import__('brain').profile_stats(a)})


def call(op, args):
    f = OPS.get(op)
    if f is None: raise ValueError(f'Unknown action: {op}')
    try: return f(args or {})
    except AIError as e: raise ValueError(str(e))
