// amelia_desk.cpp - AMELIA's music engine (the AmbientAMY firmware's portable code on the AMY synthesizer) as a
// small library for Desktop Pests. Same loop as the firmware and its desktop test (hosttest/main_host.cpp):
// render one AMY block, then advance the modulation, the conductor and the sound. The clock is the audio played.
//
// C interface (see Music.cs):
//   amelia_start(seed, settings)   settings: "set NAME VALUE" lines (may be empty); returns 0 on success
//   amelia_render(out, frames)     interleaved stereo int16; frames is rounded down to whole 256-frame blocks
//   amelia_exec(line)              a console command: "set key 7", "palette 9", "newpiece", "bell", ...
//   amelia_room(tempC, rh)         a room reading (the weather stands in for AMELIA's SHT45)
//   amelia_input(n, v)             control input n (1-6) to 0..1
//   amelia_state(...)              what is playing
//   amelia_param(name)             a setting's live value (NaN if unknown)
//   amelia_output()                console replies since the last call
//   amelia_stop()
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>
#include <time.h>
#include <string>
#include "amelia/config.h"
#include "amelia/platform.h"
#include "amelia/params.h"
#include "amelia/modulation.h"
#include "amelia/sound.h"
#include "amelia/conductor.h"
#include "amelia/console.h"
#include "amelia/room.h"
extern "C" {
#include "amy.h"
}

#if defined(_WIN32)
#define AMELIA_API extern "C" __declspec(dllexport)
#else
#define AMELIA_API extern "C" __attribute__((visibility("default")))
#endif

static std::string gOut, gSaved;
static bool gStream = false;                      // the Sound studio panel is listening: pass its status stream too
static bool gRunning = false;
static uint32_t gLastMod = 0, gLastRoom = 0;
static bool gRoomSeen = false;

// ---- the platform layer the portable code expects
uint32_t plat_ms() { return amy_sysclock(); }
void plat_out(const char *line) {
  if (line[0] == '@' && !gStream) return;         // the panel's status stream: only for the Sound studio
  if (gOut.size() < (gStream ? 400000u : 16000u)) { gOut += line; gOut += '\n'; }
}
void plat_logf(const char *fmt, ...) {
  char b[300];
  va_list ap; va_start(ap, fmt); vsnprintf(b, sizeof b, fmt, ap); va_end(ap);
  if (gOut.size() < 16000) { gOut += "# "; gOut += b; gOut += '\n'; }
}
uint32_t plat_entropy() { return (uint32_t)time(nullptr) * 2654435761u; }
bool plat_store(const char *t) { gSaved = t; return true; }
bool plat_fetch(char *b, size_t n) {
  if (gSaved.empty()) return false;
  strncpy(b, gSaved.c_str(), n - 1); b[n - 1] = 0;
  return true;
}
size_t plat_free_heap() { return 4u << 20; }      // a desktop: plenty (the firmware only checks it for safety)
size_t plat_largest_block() { return 4u << 20; }
size_t plat_min_free_heap() { return 4u << 20; }
size_t plat_delay_free() { return 64u << 20; }
size_t plat_delay_largest() { return 64u << 20; }
float plat_block_rate() { return (float)AMY_SAMPLE_RATE / AMY_BLOCK_SIZE; }
void plat_reboot() {}

static void busHook(uint16_t bus, SAMPLE *buf, uint16_t len) { Sound::postBus(bus, buf, len); }

AMELIA_API int amelia_block_size() { return AMY_BLOCK_SIZE; }
AMELIA_API int amelia_sample_rate() { return AMY_SAMPLE_RATE; }

AMELIA_API int amelia_start(uint32_t seed, const char *settings) {
  if (gRunning) return 0;
  gOut.clear();
  gSaved = settings ? settings : "";
  Mod::setRoomDefaults(true);                     // the weather is AMELIA's room: in1 warmth, in2 damp, in3 stir
  Params::resetAll();
  Mod::reset(0);
  Console::loadSettings();
  if (!seed) seed = plat_entropy();
  Mod::reseed(seed);

  amy_config_t c = amy_default_config();
  c.audio = AMY_AUDIO_IS_NONE;
  c.features.default_synths = 0; c.features.startup_bleep = 0; c.features.audio_in = 0;
  c.features.partials = 0; c.features.custom = 0;
  c.platform.multicore = 0; c.platform.multithread = 0;
  c.max_oscs = AMY_OSC_POOL; c.max_buses = 1; c.max_voices = 28; c.max_synths = 10;
  c.max_sequencer_tags = 16; c.max_memory_patches = 4;
  c.amy_external_bus_postprocess_hook = busHook;
  amy_start(c);
  Mod::apply(); Params::commitLive();
  Sound::shapeReset();
  Sound::begin();
  Conductor::begin(seed, plat_ms());
  Console::begin();
  gLastMod = 0; gLastRoom = 0; gRoomSeen = false;
  gRunning = true;
  return 0;
}

AMELIA_API int amelia_render(int16_t *out, int frames) {
  if (!gRunning) return 0;
  int done = 0;
  while (done + AMY_BLOCK_SIZE <= frames) {
    int16_t *b = amy_simple_fill_buffer();
    memcpy(out + done * 2, b, AMY_BLOCK_SIZE * 2 * sizeof(int16_t));
    done += AMY_BLOCK_SIZE;
    Console::meter(b, AMY_BLOCK_SIZE);
    uint32_t now = plat_ms();
    if (gRoomSeen) Room::feedInputs();
    if (now - gLastMod >= 40) { Mod::tick(now); gLastMod = now; }
    Mod::apply();
    Params::commitLive();
    Conductor::tick(now);
    Sound::tick(now);
    Console::tick(now);
  }
  return done;
}

AMELIA_API void amelia_exec(const char *line) { if (gRunning && line) Console::exec(line); }

AMELIA_API void amelia_room(float tempC, float rh) {
  if (!gRunning) return;
  Room::update(plat_ms(), true, tempC, rh);
  gRoomSeen = true;
}

AMELIA_API void amelia_input(int n, float v) { if (gRunning && n >= 1 && n <= NUM_INPUTS) Mod::setInput(n - 1, v); }

// the Sound studio: pass the panel's status stream (@ lines) through amelia_output
AMELIA_API void amelia_set_stream(int on) { gStream = on != 0; }

// every setting by number (for saving a palette), and a setting's chosen value (not its modulated one)
AMELIA_API int amelia_param_count() { return P_COUNT; }
AMELIA_API int amelia_param_name(int i, char *buf, int len) {
  if (i < 0 || i >= P_COUNT || len <= 0) return 0;
  strncpy(buf, PDEF[i].name, len - 1); buf[len - 1] = 0;
  return 1;
}
AMELIA_API float amelia_param_base(const char *name) {
  int id = Params::find(name);
  return id < 0 ? NAN : Params::base(id);
}

// every part's shaping back to as designed (the Sound studio hears the palettes plain)
AMELIA_API void amelia_shape_reset() { Sound::shapeReset(); }

AMELIA_API float amelia_param(const char *name) {
  int id = Params::find(name);
  return id < 0 ? NAN : Params::live(id);
}

// key 0-11, mode 0-5, style 0-6, palette (-1 = edited), bpm, bar; name gets the palette's name (or "")
AMELIA_API void amelia_state(int *key, int *mode, int *style, int *palette, float *bpm, char *name, int nameLen) {
  const Conductor::State &s = Conductor::state();
  if (key) *key = s.root;
  if (mode) *mode = s.mode;
  if (style) *style = s.style;
  int p = s.palette;                                     // the last palette chosen (our space/air tweaks are on top)
  if (palette) *palette = p;
  if (bpm) *bpm = s.bpm;
  if (name && nameLen > 0) {
    const char *n = p >= 0 ? Conductor::paletteName(p) : "";
    strncpy(name, n ? n : "", nameLen - 1); name[nameLen - 1] = 0;
  }
}

// desk shaping: synth 1 drone, 2 pad, 3 arp, 4 bells, 6 bass; what 0..10 = attack, decay, sustain, release,
// cutoff, resonance, filter envelope amount, filter attack, decay, sustain, release (multipliers; sustains -1..1)
AMELIA_API void amelia_shape(int synth, int what, float v) { Sound::shape(synth, what, v); }

// what a palette sets ("name value;name value;..."), for mixing one palette's sounds with another's style
AMELIA_API int amelia_palette_settings(int i, char *buf, int len) {
  const char *s = Conductor::paletteSettings(i);
  if (!buf || len <= 0) return 0;
  strncpy(buf, s ? s : "", len - 1); buf[len - 1] = 0;
  return (int)strlen(buf);
}

AMELIA_API int amelia_palette_count() { return Conductor::paletteCount(); }
AMELIA_API int amelia_palette_name(int i, char *buf, int len) {
  const char *n = Conductor::paletteName(i);
  if (!n || len <= 0) return 0;
  strncpy(buf, n, len - 1); buf[len - 1] = 0;
  return 1;
}

// a setting's range and kind (type: 0 linear, 1 log, 2 whole number, 3 on/off, 4 choice), choice labels split by |
AMELIA_API int amelia_param_info(const char *name, float *mn, float *mx, float *def, int *type, char *labels, int len) {
  int id = Params::find(name);
  if (id < 0) return 0;
  const ParamDef &d = PDEF[id];
  if (mn) *mn = d.min;
  if (mx) *mx = d.max;
  if (def) *def = d.def;
  if (type) *type = d.type;
  if (labels && len > 0) { strncpy(labels, d.labels ? d.labels : "", len - 1); labels[len - 1] = 0; }
  return 1;
}

AMELIA_API int amelia_output(char *buf, int len) {
  int n = (int)gOut.size();
  if (len <= 0) return n;
  int k = n < len - 1 ? n : len - 1;
  memcpy(buf, gOut.data(), k); buf[k] = 0;
  gOut.erase(0, k);
  return k;
}

AMELIA_API void amelia_stop() {
  if (!gRunning) return;
  amy_stop();
  gRunning = false;
}
