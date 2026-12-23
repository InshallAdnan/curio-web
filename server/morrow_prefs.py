"""10.89: Morrow's own settings (your name, theme, colours, fonts, journal look…) saved once and shared by the desktop and the web.

Before, each copy of Morrow kept them only in its browser storage — the desktop's storage changed on every start, so the
"Welcome to Morrow" questions came back each time. Now: one copy in the database (ai_store 'morrow_prefs'); every Morrow
page reads it before it starts and saves its changes back. Screen-size things (sidebar width, open folders…) stay per device."""
import time

import ai

LOCAL = {'sidebarWidth', 'assistantWidth', 'splitShare', 'expanded', 'sidebarOpen', 'sidebarPeek', 'canvasSizes',
         'acpFloatingBounds', 'lastColor', 'readingMode'}


def get():
    d = ai.kv_get('morrow_prefs') or {}
    return {'prefs': d.get('prefs') or {}, 'ts': d.get('ts') or 0}


def put(prefs):
    if not isinstance(prefs, dict): raise ValueError('prefs must be an object')
    p = {k: v for k, v in list(prefs.items())[:300] if k not in LOCAL}
    p['onboarded'] = True
    d = {'prefs': p, 'ts': time.time()}
    ai.kv_set('morrow_prefs', d)
    return {'ok': True, 'ts': d['ts']}


def api(a):
    a = a or {}
    if a.get('op') == 'set': return put(a.get('prefs'))
    return get()
