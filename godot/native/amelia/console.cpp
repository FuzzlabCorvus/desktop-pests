// console.cpp - serial command line and status stream (see console.h)
#include "console.h"
#include "config.h"
#include "params.h"
#include "modulation.h"
#include "sound.h"
#include "conductor.h"
#include "platform.h"
#include "room.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <stdarg.h>
#include <strings.h>
extern "C" {
#include "amy.h"
}

static char sLine[300];
static int  sLen = 0;
static bool sStream = false;
static uint32_t sLastStatus = 0, sLastValues = 0, sValStamp = 0;
static float sLiveSent[P_COUNT];
static volatile float sPeak = 0, sSumSq = 0;
static volatile uint32_t sMeterFrames = 0;
static bool sQuiet = false;          // while applying saved settings

static void reply(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void reply(const char *fmt, ...) {
  if (sQuiet) return;
  char buf[200];
  va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof(buf), fmt, ap); va_end(ap);
  plat_out(buf);
}

static const char *HELP =
  "commands:\n"
  "  set NAME VALUE | NAME=VALUE    change a setting (see 'params' or 'list')\n"
  "  get NAME                       show a setting\n"
  "  list [GROUP]                   settings with their values (groups: mix sound music space auto room)\n"
  "  route N SRC DEST LO HI         drive DEST from SRC (driftA-D breath in1-6); 'route N off'; 'routes'\n"
  "  in N VALUE                     set control input N (1-6) to 0..1 - stands in for a knob\n"
  "  chord | bell | next | palette N | palettes | newpiece [SEED] | restart | panic\n"
  "  glitch roll|stutter|chop|tape     an Ambient glitch edit now (the RHYTHM switch turns them on by themselves)\n"
  "  amy WIRE                       send a raw AMY wire message, e.g. amy i3n72l1\n"
  "  room                           the room as the music hears it: readings, ranges, in1-in3\n"
  "  joy                            joystick at rest: centre, noise, how often it counted as moved\n"
  "  status | stream on|off | mem | trace on|off | info\n"
  "  save | load | defaults | forget | reboot\n";

// ---------------------------------------------------------------- settings text
static char *sBuf = nullptr;
static size_t sBufLen = 0, sBufCap = 0;
static void toBuf(const char *line) {
  size_t n = strlen(line);
  if (sBufLen + n + 2 > sBufCap) return;
  memcpy(sBuf + sBufLen, line, n); sBufLen += n; sBuf[sBufLen++] = '\n'; sBuf[sBufLen] = 0;
}
static void toOut(const char *line) { plat_out(line); }
static void toOutR(const char *line) { char b[110]; snprintf(b, sizeof(b), "@R %s", line); plat_out(b); }

namespace Console {

static void (*sJoyReport)(char *, size_t) = nullptr;
void setJoyReport(void (*fn)(char *, size_t)) { sJoyReport = fn; }


bool saveSettings() {
  static char text[3600];
  sBuf = text; sBufLen = 0; sBufCap = sizeof(text); text[0] = 0;
  Params::writeChanged(toBuf);
  Mod::writeRoutes(toBuf, true);
  bool ok = plat_store(text);
  plat_logf("saved %u bytes of settings%s", (unsigned)sBufLen, ok ? "" : " - FAILED");
  return ok;
}

bool loadSettings() {
  static char text[3600];
  if (!plat_fetch(text, sizeof(text))) return false;
  Params::resetAll();
  Mod::defaultRoutes();
  sQuiet = true;
  char *p = text;
  int n = 0;
  while (*p) {
    char *e = strchr(p, '\n');
    if (e) *e = 0;
    if (*p) { exec(p); n++; }
    if (!e) break;
    p = e + 1;
  }
  sQuiet = false;
  plat_logf("loaded %d saved settings", n);
  return true;
}

// ---------------------------------------------------------------- output level from the rendered audio
void meter(const int16_t *b, int frames) {
  float pk = sPeak, ss = 0;
  for (int i = 0; i < frames * 2; i += 2) {
    float x = (float)b[i] * (1.0f / 32768.0f);
    float ax = fabsf(x);
    if (ax > pk) pk = ax;
    ss += x * x;
  }
  sPeak = pk; sSumSq = sSumSq + ss; sMeterFrames = sMeterFrames + frames;
}

static float dbOf(float a) { return a > 1e-5f ? 20.0f * log10f(a) : -100.0f; }

// ---------------------------------------------------------------- status
static float sLimDb = 0;   // limiter gain reduction, read by the status stream

static void statusJson() {
  static char s[1700];
  const Conductor::State &c = Conductor::state();
  uint32_t now = plat_ms();
  float rms = sMeterFrames ? sqrtf(sSumSq / sMeterFrames) : 0;
  float peak = sPeak;
  sPeak = 0; sSumSq = 0; sMeterFrames = 0;
  int n = snprintf(s, sizeof(s),
    "@S {\"t\":%lu,\"key\":%d,\"mode\":%d,\"chord\":%d,\"bpm\":%.2f,\"step\":%lu,\"pad\":[",
    (unsigned long)now, c.root, c.mode, c.chordDeg, (double)c.bpm, (unsigned long)c.step);
  for (int i = 0; i < c.nPad; i++) n += snprintf(s + n, sizeof(s) - n, "%s%d", i ? "," : "", c.padNotes[i]);
  n += snprintf(s + n, sizeof(s) - n, "],\"drone\":%d,\"load\":%.3f,\"heap\":%u,\"heapMin\":%u,\"bps\":%.0f,\"lim\":%.1f,\"peak\":%.1f,\"rms\":%.1f,\"src\":[",
                Sound::droneRoot(), (double)amy_get_render_load(), (unsigned)(plat_free_heap() / 1024), (unsigned)(plat_min_free_heap() / 1024),
                (double)plat_block_rate(), (double)(sLimDb = Sound::limiterDb()), (double)dbOf(peak), (double)dbOf(rms));
  for (int i = 1; i < S_COUNT; i++) n += snprintf(s + n, sizeof(s) - n, "%s%.3f", i > 1 ? "," : "", (double)Mod::source(i));
  n += snprintf(s + n, sizeof(s) - n, "],\"gain\":[");
  for (int p = 0; p < PART_COUNT; p++) n += snprintf(s + n, sizeof(s) - n, "%s%.3f", p ? "," : "", (double)Sound::partGain(p));
  n += snprintf(s + n, sizeof(s) - n, "],\"style\":%d,\"bar\":%d,\"bass\":\"%s\"", c.style, c.bar, Conductor::bassName());
  n += snprintf(s + n, sizeof(s) - n, ",\"ev\":\"%s\",\"evAge\":%lu,\"next\":%ld,\"rest\":%d,\"lite\":%d,\"echo\":%d,\"msgs\":%lu,\"n\":[",
                c.lastEvent, (unsigned long)((now - c.lastEventMs) / 1000), (long)((int32_t)(c.nextEventMs - now) / 1000),
                c.restingPart, Sound::lite() ? 1 : 0, Sound::echoState(), (unsigned long)Sound::messagesSent());
  NoteEv ev[24];
  int k = Conductor::takeNotes(ev, 24);
  for (int i = 0; i < k && n < (int)sizeof(s) - 40; i++)
    n += snprintf(s + n, sizeof(s) - n, "%s[%lu,%d,%d,%d,%u]", i ? "," : "", (unsigned long)ev[i].t, ev[i].part, ev[i].note, ev[i].vel, ev[i].lenMs);
  snprintf(s + n, sizeof(s) - n, "]}");
  plat_out(s);
}

static void valuesIfChanged(bool force) {
  bool changed = Params::anyBaseChangedSince(sValStamp) || force;
  for (int i = 0; i < P_COUNT && !changed; i++) if (Params::live(i) != sLiveSent[i]) changed = true;
  if (!changed) return;
  for (int i = 0; i < P_COUNT; i++) sLiveSent[i] = Params::live(i);
  Params::writeValues(toOut);
}

void printStatus() {
  const Conductor::State &c = Conductor::state();
  char key[8], mode[16];
  Params::label(P_KEY, c.root, key, sizeof(key));
  Params::label(P_MODE, c.mode, mode, sizeof(mode));
  static const char *RN[7] = { "I", "ii", "iii", "IV", "V", "vi", "vii" };
  reply("%s %s, chord %s, %.1f BPM, step %lu | load %.0f %% | audio %.0f blocks/s (want %.0f) | limiter %.1f dB | heap %u KB (min %u) | reverb %s | echo %d | lite %d",
        key, mode, c.chordDeg >= 0 ? RN[c.chordDeg % 7] : "-", (double)c.bpm, (unsigned long)c.step,
        (double)(amy_get_render_load() * 100.0f), (double)plat_block_rate(), (double)AMY_SAMPLE_RATE / AMY_BLOCK_SIZE,
        (double)(sStream ? sLimDb : Sound::limiterDb()),
        (unsigned)(plat_free_heap() / 1024), (unsigned)(plat_min_free_heap() / 1024),
        Sound::reverbState() > 0 ? "on" : Sound::reverbState() < 0 ? "OFF (no memory)" : "-",
        Sound::echoState(), Sound::lite() ? 1 : 0);
  char parts[160]; int pn = 0;
  for (int p = 0; p < PART_COUNT; p++) pn += snprintf(parts + pn, sizeof(parts) - pn, "%s%s %.2f", p ? " " : "", Sound::partName(p), (double)Sound::partGain(p));
  char st[16]; Params::label(P_STYLE, c.style, st, sizeof(st));
  reply("style %s%s%s | parts: %s", st, c.bar >= 0 ? ", bass " : "", Conductor::bassName(), parts);
  reply("last event: %s (%lus ago), next in %lds",
        c.lastEvent, (unsigned long)((plat_ms() - c.lastEventMs) / 1000), (long)((int32_t)(c.nextEventMs - plat_ms()) / 1000));
}

void tick(uint32_t now) {
  if (!sStream) return;
  if (now - sLastStatus >= STATUS_MS) { sLastStatus = now; statusJson(); }
  if (now - sLastValues >= 1000) { sLastValues = now; valuesIfChanged(false); }
}

void begin() { for (int i = 0; i < P_COUNT; i++) sLiveSent[i] = NAN; }

void feed(char ch) {
  if (ch == '\r') return;
  if (ch == '\n') { sLine[sLen] = 0; if (sLen) exec(sLine); sLen = 0; return; }
  if (sLen < (int)sizeof(sLine) - 1) sLine[sLen++] = ch;
}

// ---------------------------------------------------------------- commands
static void showParam(int id) {
  char lab[24] = "", route[64] = "";
  const ParamDef &d = PDEF[id];
  if (d.type == PT_E) Params::label(id, Params::ilive(id), lab, sizeof(lab));
  int r = Mod::routedBy(id);
  if (r >= 0) snprintf(route, sizeof(route), "  [route %d from %s, live %.4g]", r + 1, Mod::srcName(Mod::route(r).src), (double)Params::live(id));
  reply("%-12s %8.4g %-5s %s%s", d.name, (double)Params::base(id), d.unit, lab, route);
}

void exec(const char *raw) {
  char line[300];
  strncpy(line, raw, sizeof(line) - 1); line[sizeof(line) - 1] = 0;
  // trim
  char *p = line; while (*p == ' ' || *p == '\t') p++;
  int L = strlen(p); while (L && (p[L - 1] == ' ' || p[L - 1] == '\t')) p[--L] = 0;
  if (!*p || *p == '#') return;

  // NAME=VALUE shorthand
  char *eq = strchr(p, '=');
  if (eq && !strchr(p, ' ')) {
    *eq = 0;
    int id = Params::find(p);
    if (id < 0) { reply("? unknown setting '%s'", p); return; }
    Params::set(id, atof(eq + 1));
    reply("%s = %.4g", PDEF[id].name, (double)Params::base(id));
    return;
  }

  char *cmd = strtok(p, " ");
  char *a1 = strtok(nullptr, " ");
  char *a2 = strtok(nullptr, " ");
  char *a3 = strtok(nullptr, " ");
  char *a4 = strtok(nullptr, " ");
  char *a5 = strtok(nullptr, " ");
  for (char *c = cmd; *c; c++) *c = tolower(*c);

  if (!strcmp(cmd, "help") || !strcmp(cmd, "h") || !strcmp(cmd, "?")) { if (!sQuiet) { const char *s = HELP; char b[120]; while (*s) { const char *e = strchr(s, '\n'); int n = e ? (int)(e - s) : (int)strlen(s); if (n > 119) n = 119; memcpy(b, s, n); b[n] = 0; plat_out(b); s += n + (e ? 1 : 0); } } return; }

  if (!strcmp(cmd, "set")) {
    if (!a1 || !a2) { reply("? set NAME VALUE"); return; }
    int id = Params::find(a1);
    if (id < 0) { reply("? unknown setting '%s'", a1); return; }
    float v;
    if (PDEF[id].type == PT_E && !isdigit((unsigned char)a2[0]) && a2[0] != '-') {   // a label: "set key Eb"
      char lab[24]; v = -1;
      for (int k = 0; k <= (int)PDEF[id].max; k++) { Params::label(id, k, lab, sizeof(lab)); if (!strcasecmp(lab, a2)) { v = k; break; } }
      if (v < 0) { reply("? '%s' is not a choice for %s", a2, a1); return; }
    } else v = atof(a2);
    Params::set(id, v);
    reply("%s = %.4g", PDEF[id].name, (double)Params::base(id));
    if (Mod::routedBy(id) >= 0) reply("  (route %d drives %s; 'route %d off' to set it by hand)", Mod::routedBy(id) + 1, a1, Mod::routedBy(id) + 1);
    return;
  }
  if (!strcmp(cmd, "get")) {
    int id = a1 ? Params::find(a1) : -1;
    if (id < 0) { reply("? get NAME"); return; }
    showParam(id);
    return;
  }
  if (!strcmp(cmd, "list")) {
    for (int i = 0; i < P_COUNT; i++) if (!a1 || !strcmp(a1, PDEF[i].group)) showParam(i);
    return;
  }
  if (!strcmp(cmd, "params")) { Params::writeDefs(toOut); plat_out("@P end"); return; }
  if (!strcmp(cmd, "values")) { valuesIfChanged(true); return; }
  if (!strcmp(cmd, "routes")) { Mod::writeRoutes(toOutR, false); plat_out("@R end"); return; }
  if (!strcmp(cmd, "route")) {
    int slot = a1 ? atoi(a1) - 1 : -1;
    if (slot < 0 || slot >= NUM_ROUTES || !a2) { reply("? route N SRC DEST LO HI   (N 1-%d)", NUM_ROUTES); return; }
    int src = Mod::srcFind(a2);
    if (src < 0) { reply("? source must be off driftA driftB driftC driftD breath in1..in6"); return; }
    bool ok;
    if (src == S_OFF) ok = Mod::setRoute(slot, S_OFF, -1, 0, 0);
    else {
      int dest = a3 ? Params::find(a3) : -1;
      if (dest < 0) { reply("? unknown destination '%s'", a3 ? a3 : ""); return; }
      const ParamDef &d = PDEF[dest];
      ok = Mod::setRoute(slot, src, dest, a4 ? atof(a4) : d.min, a5 ? atof(a5) : d.max);
    }
    if (!ok) { reply("? that route is not possible (on/off settings cannot be routed)"); return; }
    char b[96];
    const Route &r = Mod::route(slot);
    if (r.src == S_OFF) snprintf(b, sizeof(b), "route %d off", slot + 1);
    else snprintf(b, sizeof(b), "route %d %s %s %.5g %.5g", slot + 1, Mod::srcName(r.src), PDEF[r.dest].name, (double)r.lo, (double)r.hi);
    if (!sQuiet) toOutR(b);
    return;
  }
  if (!strcmp(cmd, "in")) {
    int n = a1 ? atoi(a1) - 1 : -1;
    if (n < 0 || n >= NUM_INPUTS || !a2) { reply("? in N VALUE   (N 1-6, VALUE 0..1)"); return; }
    Mod::setInput(n, atof(a2));
    return;   // silent: the panel sends these continuously
  }
  if (!strcmp(cmd, "chord") || !strcmp(cmd, "bell") || !strcmp(cmd, "panic") || !strcmp(cmd, "restart")) { Conductor::act(cmd, 0); reply("ok %s", cmd); return; }
  if (!strcmp(cmd, "next")) { Conductor::act("event", 0); reply("ok next: %s", Conductor::state().lastEvent); return; }
  if (!strcmp(cmd, "glitch")) {   // try an Ambient glitch edit now: roll, stutter, chop or tape
    static const char *const K[4] = { "roll", "stutter", "chop", "tape" };
    int k = -1;
    for (int i = 0; i < 4 && a1; i++) if (!strcmp(a1, K[i])) k = i;
    if (k < 0) { reply("? glitch roll | stutter | chop | tape"); return; }
    if (!Conductor::act("glitch", k)) { reply("? glitch edits are for the Ambient style"); return; }
    reply("ok glitch %s", K[k]);
    return;
  }
  if (!strcmp(cmd, "newpiece")) { Conductor::act("newpiece", a1 ? atoi(a1) : 0); reply("ok new piece, seed %lu", (unsigned long)Conductor::state().seed); return; }
  if (!strcmp(cmd, "palettes")) {
    char b[640];
    for (int i = 0; i < Conductor::paletteCount(); i++) {
      snprintf(b, sizeof(b), "@L {\"i\":%d,\"name\":\"%s\",\"set\":\"%s\"}", i, Conductor::paletteName(i), Conductor::paletteSettings(i));
      plat_out(b);
    }
    int n = snprintf(b, sizeof(b), "@L owned ");
    for (int i = 0; i < Conductor::paletteOwnedCount(); i++) n += snprintf(b + n, sizeof(b) - n, "%s%s", i ? "," : "", PDEF[Conductor::paletteOwned(i)].name);
    plat_out(b);
    plat_out("@L end");
    return;
  }
  if (!strcmp(cmd, "palette")) {
    int n = a1 ? atoi(a1) : -1;
    if (!a1 || !Conductor::act("palette", n)) {
      reply("? palette N:");
      for (int i = 0; i < Conductor::paletteCount(); i++) reply("  %d %s", i, Conductor::paletteName(i));
      return;
    }
    reply("ok palette %s", Conductor::paletteName(n));
    return;
  }
  if (!strcmp(cmd, "act")) { if (a1 && Conductor::act(a1, a2 ? atoi(a2) : 0)) reply("ok %s", a1); else reply("? act chord|bell|event|palette N|newpiece|restart|panic"); return; }
  if (!strcmp(cmd, "amy")) {
    const char *w = raw; while (*w == ' ') w++; w += 3; while (*w == ' ') w++;
    if (!*w) { reply("? amy WIRE (see shorepine.github.io/amy)"); return; }
    Sound::send(w);
    reply("ok amy %s", w);
    return;
  }
  if (!strcmp(cmd, "stream")) { sStream = !(a1 && !strcmp(a1, "off")); if (sStream) { valuesIfChanged(true); statusJson(); } return; }
  if (!strcmp(cmd, "joy")) {
    char b[400];
    if (sJoyReport) { sJoyReport(b, sizeof b); reply("%s", b); } else reply("? no joystick");
    return;
  }
  if (!strcmp(cmd, "room")) {
    if (!Room::present()) { reply("? no SHT45: the drifts stay in charge (check SDA %d / SCL %d)", PIN_I2C_SDA, PIN_I2C_SCL); return; }
    float ct = Room::centreT(), ch = Room::centreH(), ts = Params::base(P_ROOM_TSPAN), hs = Params::base(P_ROOM_HSPAN);
    reply("room %.1f C %.0f %%RH | warmth (in1) %.0f %% over %.1f-%.1f C | damp (in2) %.0f %% over %.0f-%.0f %%RH | stir (in3) %.0f %%",
          Room::tempC(), Room::rh(), 100 * Room::warmth(), ct - ts / 2, ct + ts / 2, 100 * Room::damp(), ch - hs / 2, ch + hs / 2, 100 * Room::stir());
    return;
  }
  if (!strcmp(cmd, "status")) { printStatus(); statusJson(); return; }
  if (!strcmp(cmd, "trace")) { Sound::setTrace(a1 && !strcmp(a1, "on")); reply("trace %s", (a1 && !strcmp(a1, "on")) ? "on" : "off"); return; }
  if (!strcmp(cmd, "mem")) {
    reply("heap free %u KB, largest block %u KB, lowest since boot %u KB | delay memory free %u KB | AMY render load %.0f %%",
          (unsigned)(plat_free_heap() / 1024), (unsigned)(plat_largest_block() / 1024), (unsigned)(plat_min_free_heap() / 1024),
          (unsigned)(plat_delay_free() / 1024), (double)(amy_get_render_load() * 100.0f));
    return;
  }
  if (!strcmp(cmd, "info")) {
    char b[400];
    int n = snprintf(b, sizeof(b), "@I {\"name\":\"%s\",\"ver\":\"%s\",\"sr\":%d,\"block\":%d,\"oscs\":%d,\"echoMax\":%d,\"params\":%d,\"routes\":%d,\"inputs\":%d,\"mono\":%d,\"palettes\":[",
                     AM_NAME, AM_VERSION, AMY_SAMPLE_RATE, AMY_BLOCK_SIZE, AMY_OSC_POOL, ECHO_MAX_MS, P_COUNT, NUM_ROUTES, NUM_INPUTS, MONO_OUT);
    for (int i = 0; i < Conductor::paletteCount(); i++) n += snprintf(b + n, sizeof(b) - n, "%s\"%s\"", i ? "," : "", Conductor::paletteName(i));
    snprintf(b + n, sizeof(b) - n, "]}");
    plat_out(b);
    return;
  }
  if (!strcmp(cmd, "save")) { reply(saveSettings() ? "ok saved" : "? save failed"); return; }
  if (!strcmp(cmd, "load")) { reply(loadSettings() ? "ok loaded" : "? nothing saved"); return; }
  if (!strcmp(cmd, "defaults")) { Params::resetAll(); Mod::defaultRoutes(); reply("ok every setting back to default (not saved yet: 'save' keeps it)"); return; }
  if (!strcmp(cmd, "forget")) { plat_store(""); reply("ok saved settings erased (current sound unchanged)"); return; }
  if (!strcmp(cmd, "reboot")) { reply("rebooting"); plat_reboot(); return; }

  // bare "NAME VALUE" also works
  int id = Params::find(cmd);
  if (id >= 0) {
    if (a1) { char tmp[64]; snprintf(tmp, sizeof(tmp), "set %s %s", cmd, a1); exec(tmp); }
    else showParam(id);
    return;
  }
  reply("? unknown command '%s' - try help", cmd);
}

}  // namespace Console
