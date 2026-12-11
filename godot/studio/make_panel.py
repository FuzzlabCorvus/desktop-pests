# Builds the Desktop Pests copy of the AMELIA panel from the firmware zip's panel.
# Run: python3 godot/studio/make_panel.py <AmbientAMY_Panel.html from the firmware zip> godot/studio/AMELIA_Studio.html
import sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding='utf-8').read()
def rep(a, b, count=1):
    global s
    if a not in s: raise SystemExit('not found: ' + a[:90])
    s = s.replace(a, b, count)

rep('<title>AMELIA · Control panel</title>', '<title>AMELIA · Sound studio for Desktop Pests</title>')
rep('<small>Control panel · AmbientAMY firmware</small>', '<small>Sound studio · Desktop Pests</small>')
rep('''    <button class="btn primary" id="connBtn" type="button">Connect</button>''',
    '''    <button class="btn primary" id="connBtn" type="button">Connect</button>
    <button class="btn small" id="usbBtn" type="button" title="Control an AMELIA board over USB instead (Chrome or Edge)">USB…</button>''')
# the Desktop Pests box, under the connection banner
rep('''    <div class="banner" id="siteBanner" hidden></div>''', '''    <div class="banner" id="siteBanner" hidden></div>
    <section class="desk" id="desk" hidden>
      <div class="desk-row">
        <b>Desktop Pests palettes</b>
        <label class="sr" for="deskSel">Palette</label><select id="deskSel"></select>
        <button class="btn small" id="deskUse" type="button" title="Play this palette as the app has it">Play</button>
        <button class="btn small" id="deskDel" type="button" title="Remove it from the app's palettes">Delete</button>
        <span class="spacer"></span>
        <label class="sr" for="deskName">Name</label><input id="deskName" type="text" placeholder="Name for what's playing" autocomplete="off" spellcheck="false">
        <button class="btn small primary" id="deskSave" type="button" title="Saves the palette underneath and every setting you changed from it. Same name: replaces it.">Save to Desktop Pests</button>
      </div>
      <div class="desk-row desk-note"><span id="deskFile"></span><span class="spacer"></span>
        <button class="btn small" id="deskRevert" type="button" title="Set your saved palettes aside (kept as palettes.old.json) and use the ones the app ships">Use the app's own palettes</button></div>
    </section>''')
rep('''.banner b { font-weight: 600; }''', '''.banner b { font-weight: 600; }
.desk { border: 1px solid var(--line); background: var(--panel); border-radius: 8px; padding: 9px 12px; margin: 0 0 14px; font-size: 13px; display: grid; gap: 8px; }
.desk-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.desk-row .spacer { flex: 1 1 auto; }
.desk select, .desk input { border: 1px solid var(--line); background: var(--panel); color: var(--ink); border-radius: 6px; padding: 5px 8px; min-height: 30px; font: inherit; }
.desk input { min-width: 200px; }
.desk-note { color: var(--ink2); font-size: 12px; }''')

# the link
rep("const link = { mode: 'none', port: null, writer: null, reader: null, demo: null, rxCount: 0, lastRx: 0 };",
    "const link = { mode: 'none', port: null, writer: null, reader: null, demo: null, rxCount: 0, lastRx: 0, ws: null, wantDesk: true };")
rep('''  if (link.mode === 'serial' && link.writer) {''', '''  if (link.mode === 'desk' && link.ws) {
    // the app keeps its palettes itself: the device's own save slot means nothing here
    if (/^(save|load|forget|reboot)\\b/.test(line)) { toast('In Desktop Pests, name the sound and press Save to Desktop Pests'); return; }
    try { link.ws.send(line); } catch (e) { /* closing */ }
    return;
  }
  if (link.mode === 'serial' && link.writer) {''')
rep('''let lastPort = null;                    // the port to reopen by itself if it disappears and comes back''',
'''let lastPort = null;                    // the port to reopen by itself if it disappears and comes back

// ----------------------------------------------------------------------- Desktop Pests (the app, on this computer)
// The app listens on 127.0.0.1:47800 while Sound studio is on in the Pest Den, and answers only a page it opened. This page keeps knocking every few
// seconds, so it connects by itself whenever the app is ready.
const DESK_URL = 'ws://127.0.0.1:47800';
// the app fills this in when it opens this page (Pest Den: Open the sound studio): any other page can't use the link
const DESK_TOKEN = '__DESK_TOKEN__';
const desk = { list: [], listIn: null, file: '', pick: null };
function connectDesk(loud) {
  if (link.mode === 'desk' || link.mode === 'serial' || (link.ws && link.ws.readyState === 0)) return;
  let ws;
  try { ws = new WebSocket(DESK_URL); } catch (e) { return; }
  link.ws = ws;
  let buf = '';
  ws.onopen = () => {
    if (link.ws !== ws) { ws.close(); return; }
    stopDemo();
    link.mode = 'desk';
    M.palettes = []; palIn = null;
    logLine('connected to Desktop Pests', 'me');
    updateLink();
    sendLine('desk hello ' + DESK_TOKEN);
    handshake();
    sendLine('desk list');
  };
  ws.onmessage = ev => {
    buf += typeof ev.data === 'string' ? ev.data : '';
    let i;
    while ((i = buf.indexOf('\\n')) >= 0) { const ln = buf.slice(0, i).replace(/\\r$/, ''); buf = buf.slice(i + 1); onLine(ln); }
  };
  ws.onclose = () => {
    if (link.ws !== ws) return;
    link.ws = null;
    if (link.mode === 'desk') {
      link.mode = 'none';
      logLine('Desktop Pests closed the connection (Sound studio switched off, or the app quit)', 'err');
      startDemo();
    } else if (loud) toast('Desktop Pests is not listening. Turn on Sound studio in the Pest Den (Music, Voices).');
  };
}
function disconnectDesk() {
  link.wantDesk = false;
  const ws = link.ws; link.ws = null;
  if (link.mode === 'desk') link.mode = 'none';
  try { if (ws) ws.close(); } catch (e) { /* closing anyway */ }
  logLine('disconnected from Desktop Pests', 'err');
  startDemo();
}
setInterval(() => { if (link.wantDesk && link.mode !== 'desk' && link.mode !== 'serial') connectDesk(false); }, 3000);
function onDeskLine(ln) {
  if (ln === '@D end') { desk.list = desk.listIn || []; desk.listIn = null; fillDesk(); return; }
  if (ln.startsWith('@D file ')) { desk.file = ln.slice(8); return; }
  try { (desk.listIn || (desk.listIn = [])).push(JSON.parse(ln.slice(3))); } catch (e) { /* ignore */ }
}
function fillDesk() {
  const sel = $('#deskSel'), keep = sel.value;
  sel.replaceChildren(...desk.list.map(p => h('option', { value: String(p.i) }, p.name + (p.n ? '  (' + p.n + ' changes)' : ''))));
  const picked = desk.pick && desk.list.find(p => p.name.toLowerCase() === desk.pick.toLowerCase());
  if (picked) sel.value = String(picked.i);
  else if (keep !== '' && desk.list.some(p => String(p.i) === keep)) sel.value = keep;
  desk.pick = null;
  $('#deskFile').textContent = desk.file.startsWith('(') ? 'Saved palettes: none yet. The app plays the ones it ships.' : 'Saved in ' + desk.file;
  $('#deskRevert').hidden = desk.file.startsWith('(');
}
function deskName() { const p = desk.list.find(p => String(p.i) === $('#deskSel').value); return p ? p.name : null; }''')
rep('''  if (ln.startsWith('@S ')) {''', '''  if (ln.startsWith('@D ')) { onDeskLine(ln); return; }
  if (link.mode === 'desk' && /^(ok (saved|deleted|back to)|\\? (desk|no palette|that's))/.test(ln)) toast(ln.replace(/^ok /, '').replace(/ -> .*/, ''));
  if (ln.startsWith('@S ')) {''')

# connection status
rep('''  b.textContent = link.mode === 'serial' ? 'Disconnect' : 'Connect';
  b.disabled = !hasSerial;
  b.title = hasSerial ? 'Connect to the ESP32 over USB' : 'Web Serial needs Chrome or Edge on a computer';''',
'''  const isDesk = link.mode === 'desk';
  b.textContent = isDesk || link.mode === 'serial' ? 'Disconnect' : 'Connect';
  b.title = isDesk ? 'Let Desktop Pests play its own music again' : link.mode === 'serial' ? 'Close the USB connection' : 'Connect to Desktop Pests on this computer';
  $('#usbBtn').hidden = isDesk || link.mode === 'serial' || !hasSerial;
  $('#desk').hidden = !isDesk;''')
rep('''  pill.className = 'pill ' + (silent ? 'off' : link.mode === 'serial' ? 'live' : link.mode === 'demo' ? 'demo' : 'off');
  txt.textContent = silent ? 'No answer' : link.mode === 'serial' ? 'Live' : link.mode === 'demo' ? 'Demo' : 'Offline';
  ban.hidden = link.mode === 'serial' && !silent;''',
'''  pill.className = 'pill ' + (silent ? 'off' : link.mode === 'serial' || isDesk ? 'live' : link.mode === 'demo' ? 'demo' : 'off');
  txt.textContent = silent ? 'No answer' : isDesk ? 'Desktop Pests' : link.mode === 'serial' ? 'Live' : link.mode === 'demo' ? 'Demo' : 'Offline';
  ban.hidden = (link.mode === 'serial' && !silent) || isDesk;''')
rep('''  } else if (link.mode !== 'serial') {
    ban.replaceChildren(h('span', null, h('b', null, link.mode === 'demo' ? 'Demo device. ' : 'Not connected. '),
      hasSerial ? 'Plug in the ESP32 and press Connect to control the real machine (and hear it). Until then a silent simulation answers.'
        : 'This browser cannot open serial ports, so only the silent demo runs. Open this file in Chrome or Edge on a computer to connect the ESP32.'),''',
'''  } else if (link.mode !== 'serial' && !isDesk) {
    ban.replaceChildren(h('span', null, h('b', null, 'Not connected to Desktop Pests. '),
      'In the Pest Den, open Music, then Voices, and turn on Sound studio: this page connects by itself and you hear every change through the app. Until then a silent simulation answers.'),''')
rep('''  $('#connBtn').addEventListener('click', () => link.mode === 'serial' ? disconnect(false) : connectSerial());''',
'''  $('#connBtn').addEventListener('click', () => link.mode === 'desk' ? disconnectDesk() : link.mode === 'serial' ? disconnect(false) : (link.wantDesk = true, connectDesk(true)));
  $('#usbBtn').addEventListener('click', () => { link.wantDesk = false; connectSerial(); });
  $('#deskUse').addEventListener('click', () => { const n = deskName(); if (n) { flushPending(); sendLine('desk use ' + n); setTimeout(() => sendLine('values'), 300); } });
  $('#deskDel').addEventListener('click', () => { const n = deskName(); if (n && confirm('Remove “' + n + '” from Desktop Pests\\' palettes?')) sendLine('desk delete ' + n); });
  $('#deskSave').addEventListener('click', () => {
    const inp = $('#deskName'), n = inp.value.trim().replace(/\\s+/g, ' ');
    if (!n) { inp.focus(); toast('Give the sound a name first'); return; }
    if (desk.list.some(p => p.name.toLowerCase() === n.toLowerCase()) && !confirm('Replace the palette “' + n + '”?')) return;
    flushPending(); desk.pick = n; sendLine('desk save ' + n);
  });
  $('#deskName').addEventListener('keydown', e => { if (e.key === 'Enter') $('#deskSave').click(); });
  $('#deskSel').addEventListener('change', () => { const n = deskName(); if (n) $('#deskName').value = n; });
  $('#deskRevert').addEventListener('click', () => { if (confirm('Use the palettes Desktop Pests ships with? Yours are kept as palettes.old.json next to them.')) sendLine('desk revert'); });''')
rep('''  startDemo();
  // last session's settings go to the demo''', '''  startDemo();
  connectDesk(false);
  // last session's settings go to the demo''')
rep("p', null, link.mode === 'serial' ? 'Connected' :", "p', null, link.mode === 'desk' ? 'Desktop Pests' : link.mode === 'serial' ? 'Connected' :")
open(dst, 'w', encoding='utf-8').write(s)
print('ok', len(s))
