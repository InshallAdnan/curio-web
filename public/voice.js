/* Curio voice typing (Ask AI on the web, Tracker › Ask AI about today).
   The browser turns speech into text. 10.69:
   • English by default (en-IN): English stays English, and Urdu you speak comes out in Roman letters — the AI then answers
     in Roman Urdu. (Urdu script only if you pick “Urdu (اردو)” yourself: right-click / long-press the mic.)
   • The mic never stays on: it stops after a few quiet seconds, when you press ■, when you send, or when you leave the page.
     If the browser does not end it by itself, Curio switches it off (no more refreshing the page). */
(function () {
  'use strict';
  const LANGS = [['en-IN', 'English + Roman Urdu (recommended)'], ['en-US', 'English (US)'], ['ur-PK', 'Urdu (اردو script)'], ['hi-IN', 'Hindi (हिंदी)']];
  const lang = (v) => {
    try {
      if (v) { localStorage.setItem('curio-voice-lang', v); localStorage.setItem('curio-voice-lang3', '1'); return v; }
      if (!localStorage.getItem('curio-voice-lang3')) { localStorage.setItem('curio-voice-lang3', '1'); localStorage.setItem('curio-voice-lang', 'en-IN'); }
      return localStorage.getItem('curio-voice-lang') || 'en-IN';
    } catch (e) { return 'en-IN'; }
  };
  const mobile = /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent);
  let live = null;                                   // the one mic that is on (only one at a time)

  function stopAll(send) { if (live) live(send); }
  document.addEventListener('visibilitychange', () => { if (document.hidden) stopAll(false); });
  window.addEventListener('pagehide', () => stopAll(false));

  function mic(input, onDone, opt) {
    const h = opt.h, toast = opt.toast || (() => {});
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    const b = h('button', { class: 'btn mic', type: 'button', title: 'Speak instead of typing — press ■ to stop (right-click / long-press: language)' }, '🎙');
    if (!SR) { b.onclick = () => toast('Speaking works in Chrome or Edge. In this browser, type instead.'); return b; }
    let rec = null, base = '', fin = '', quiet = null, guard = null, send = true, ended = true;
    const off = () => {
      clearTimeout(quiet); clearTimeout(guard); rec = null; ended = true; if (live === finish) live = null;
      b.classList.remove('on'); b.textContent = '🎙';
    };
    const finish = (doSend) => {                     // stop now; if the browser does not say “ended” within 1.5 s, cut it off
      if (!rec) return; send = doSend !== false; const r = rec;
      try { r.stop(); } catch (e) { /* already stopping */ }
      clearTimeout(guard); guard = setTimeout(() => { if (rec === r) { try { r.abort(); } catch (e) { /* gone */ } const go = send && input.value.trim(); off(); if (go) onDone && onDone(); } }, 1500);
    };
    const hush = () => { clearTimeout(quiet); quiet = setTimeout(() => finish(true), mobile ? 2500 : 4000); };
    b.onclick = () => {
      if (rec) { finish(true); return; }
      stopAll(false);
      rec = new SR(); rec.lang = lang(); rec.interimResults = true; rec.continuous = !mobile; rec.maxAlternatives = 1;
      base = input.value ? input.value.trim() + ' ' : ''; fin = ''; send = true; ended = false; live = finish;
      rec.onresult = (e) => {
        let mid = ''; for (let i = e.resultIndex; i < e.results.length; i++) { const t = e.results[i][0].transcript; if (e.results[i].isFinal) fin += t + ' '; else mid += t; }
        input.value = (base + fin + mid).trimStart(); input.dispatchEvent(new Event('input')); hush();
      };
      rec.onerror = (e) => {
        const m = { 'not-allowed': 'The browser is blocking the microphone: tap the lock next to the address › Microphone › Allow, then press 🎙 again.',
          'service-not-allowed': 'The browser is blocking the microphone: tap the lock next to the address › Microphone › Allow, then press 🎙 again.',
          'no-speech': 'No speech heard — press 🎙 and speak.', 'audio-capture': 'No microphone was found on this device.', 'network': 'Speech needs the internet — check the connection.' }[e.error];
        if (m) toast(m); if (e.error !== 'no-speech' && e.error !== 'aborted') send = false;
      };
      rec.onend = () => { const go = send && input.value.trim(); off(); if (go) onDone && onDone(); };
      try { rec.start(); b.classList.add('on'); b.textContent = '■'; toast('Listening… it stops by itself when you pause (or press ■)'); hush(); clearTimeout(quiet); quiet = setTimeout(() => finish(true), 8000); }
      catch (e) { off(); toast('The microphone could not start: ' + e.message); }
    };
    const pickLang = (e) => { e.preventDefault(); const cur = lang();
      const pick = prompt('Speaking language:\n' + LANGS.map(([k, t], i) => `${i + 1}. ${t}${k === cur ? '  ✓' : ''}`).join('\n') + '\n\nType 1–' + LANGS.length, '');
      const i = parseInt(pick, 10) - 1; if (LANGS[i]) { lang(LANGS[i][0]); toast('Speaking language: ' + LANGS[i][1]); } };
    b.oncontextmenu = pickLang;
    return b;
  }
  window.CurioVoice = { mic, stopAll, lang, LANGS };
})();
