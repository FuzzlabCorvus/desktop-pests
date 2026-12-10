// modulation.cpp - drift sources, breath, inputs and routes (see modulation.h)
#include "modulation.h"
#include "rng.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

static const char *SRC_NAMES[S_COUNT] = {
  "off", "driftA", "driftB", "driftC", "driftD", "breath", "in1", "in2", "in3", "in4", "in5", "in6"
};

struct Drift {
  float v, mid, target;     // two one-pole stages chasing a target that jumps now and then
  float holdLeft;           // seconds until the next target
  float rate;               // relative speed of this drift
};

static Drift sDrift[4];
static float sBreathPh = 0;
static float sInput[NUM_INPUTS];
static bool  sInputUsed[NUM_INPUTS];
static Route sRoutes[NUM_ROUTES];
static Rng   sRng;
static uint32_t sLastMs = 0;
static bool  sStarted = false;
static bool  sRoom = false;

namespace Mod {

void defaultRoutes() {
  for (int i = 0; i < NUM_ROUTES; i++) sRoutes[i] = Route{ S_OFF, -1, 0, 1 };
  // Brightness, busy-ness, space and pace wander slowly, as the room did in the Studio.
  sRoutes[0] = Route{ S_DRIFT_A, P_PAD_CUT,  700, 2600 };
  sRoutes[1] = Route{ S_DRIFT_A, P_ARP_CUT,  1800, 6000 };
  sRoutes[2] = Route{ S_DRIFT_B, P_ARP_DENS, 0.35f, 0.9f };
  sRoutes[3] = Route{ S_DRIFT_C, P_REV_LVL,  0.4f, 0.7f };
  sRoutes[4] = Route{ S_BREATH,  P_BELL_DENS, 0.015f, 0.09f };
  sRoutes[5] = Route{ S_DRIFT_D, P_TEMPO,    52, 60 };
  sRoutes[6] = Route{ S_DRIFT_B, P_DRN_MOVE, 0.25f, 0.8f };
  sRoutes[7] = Route{ S_DRIFT_B, P_ENERGY,   0.25f, 0.85f };  // the beat styles get busier and calmer
  if (sRoom) {   // the real room takes over from most of the drifts (room.h: in1 warmth, in2 damp, in3 stir)
    sRoutes[0] = Route{ S_IN1, P_PAD_CUT,  450, 4200 };          // warmer room, brighter pad
    sRoutes[1] = Route{ S_IN1, P_ARP_CUT,  1200, 8000 };         // ... and a brighter arpeggio
    sRoutes[3] = Route{ S_IN2, P_REV_LVL,  0.25f, 0.9f };        // damper air, bigger reverb
    sRoutes[4] = Route{ S_IN3, P_BELL_DENS, 0.015f, 0.16f };     // the room changing, more bells
    sRoutes[5] = Route{ S_IN1, P_TEMPO,    48, 64 };             // warmer room, a little quicker
    sRoutes[6] = Route{ S_IN2, P_AIR_LVL,  0.3f, 1.2f };         // damper air, more wind / surf / rain
  }
}

void setRoomDefaults(bool on) { sRoom = on; }

bool routesAreDefault() {
  Route saved[NUM_ROUTES];
  memcpy(saved, sRoutes, sizeof(saved));
  defaultRoutes();
  bool same = true;
  for (int i = 0; i < NUM_ROUTES; i++) {
    const Route &a = saved[i], &b = sRoutes[i];
    if (a.src != b.src) { same = false; break; }
    if (a.src == S_OFF) continue;
    if (a.dest != b.dest || fabsf(a.lo - b.lo) > 1e-6f || fabsf(a.hi - b.hi) > 1e-6f) { same = false; break; }
  }
  memcpy(sRoutes, saved, sizeof(saved));
  return same;
}

void reseed(uint32_t seed) {
  sRng.seed(seed ^ 0xA5A5F00Du);
  static const float rates[4] = { 0.8f, 1.0f, 0.6f, 0.5f };
  for (int i = 0; i < 4; i++) {
    float v = sRng.range(0.2f, 0.8f);
    sDrift[i] = Drift{ v, v, v, sRng.range(5, 20), rates[i] };
  }
  sBreathPh = sRng.uni();
  sStarted = false;
}

void reset(uint32_t seed) {
  reseed(seed);
  for (int i = 0; i < NUM_INPUTS; i++) { sInput[i] = 0.5f; sInputUsed[i] = false; }
  defaultRoutes();
}

void tick(uint32_t nowMs) {
  if (!sStarted) { sLastMs = nowMs; sStarted = true; return; }
  float dt = (nowMs - sLastMs) * 0.001f;
  sLastMs = nowMs;
  if (dt <= 0 || dt > 1) return;
  float speed = Params::live(P_DRIFT_SPD);
  for (int i = 0; i < 4; i++) {
    Drift &d = sDrift[i];
    float r = speed * d.rate;
    d.holdLeft -= dt * r;
    if (d.holdLeft <= 0) {
      // Next target: mostly a step away from where we are, sometimes a big swing.
      float jump = sRng.chance(0.25f) ? sRng.range(-0.8f, 0.8f) : sRng.range(-0.35f, 0.35f);
      float t = d.target + jump;
      if (t < 0) t = -t;
      if (t > 1) t = 2 - t;
      d.target = t < 0 ? 0 : (t > 1 ? 1 : t);
      d.holdLeft = sRng.range(12, 40);
    }
    float k = 1 - expf(-dt * r / 9.0f);   // about 9 s per stage at 1x
    d.mid += k * (d.target - d.mid);
    d.v += k * (d.mid - d.v);
  }
  sBreathPh += dt / Params::live(P_BREATH);
  if (sBreathPh >= 1) sBreathPh -= floorf(sBreathPh);
}

float source(int s) {
  switch (s) {
    case S_DRIFT_A: case S_DRIFT_B: case S_DRIFT_C: case S_DRIFT_D: return sDrift[s - S_DRIFT_A].v;
    case S_BREATH: return 0.5f - 0.5f * cosf(6.2831853f * sBreathPh);
    case S_IN1: case S_IN2: case S_IN3: case S_IN4: case S_IN5: case S_IN6: return sInput[s - S_IN1];
    default: return 0;
  }
}

void setInput(int n, float v) {
  if (n < 0 || n >= NUM_INPUTS) return;
  sInput[n] = v < 0 ? 0 : (v > 1 ? 1 : v);
  sInputUsed[n] = true;
}
bool inputUsed(int n) { return n >= 0 && n < NUM_INPUTS && sInputUsed[n]; }

void apply() {
  Params::beginLive();
  for (int i = 0; i < NUM_ROUTES; i++) {
    const Route &r = sRoutes[i];
    if (r.src == S_OFF || r.dest < 0 || r.dest >= P_COUNT) continue;
    float x = source(r.src);
    float v;
    if (PDEF[r.dest].type == PT_L && r.lo > 0 && r.hi > 0) v = r.lo * powf(r.hi / r.lo, x);   // even steps in pitch
    else v = r.lo + (r.hi - r.lo) * x;
    Params::setLive(r.dest, v);
  }
}

bool setRoute(int slot, int src, int dest, float lo, float hi) {
  if (slot < 0 || slot >= NUM_ROUTES || src < 0 || src >= S_COUNT) return false;
  if (src == S_OFF) { sRoutes[slot] = Route{ S_OFF, -1, 0, 1 }; return true; }
  if (dest < 0 || dest >= P_COUNT || PDEF[dest].type == PT_B) return false;
  sRoutes[slot] = Route{ (uint8_t)src, (int16_t)dest, Params::clampv(dest, lo), Params::clampv(dest, hi) };
  return true;
}

const Route &route(int slot) { return sRoutes[slot]; }

int routedBy(int paramId) {
  for (int i = NUM_ROUTES - 1; i >= 0; i--) if (sRoutes[i].src != S_OFF && sRoutes[i].dest == paramId) return i;
  return -1;
}

int srcFind(const char *name) {
  for (int i = 0; i < S_COUNT; i++) if (strcmp(SRC_NAMES[i], name) == 0) return i;
  return -1;
}
const char *srcName(int s) { return (s >= 0 && s < S_COUNT) ? SRC_NAMES[s] : "?"; }

void writeRoutes(LineOut out, bool onlyChanged) {
  if (onlyChanged && routesAreDefault()) return;
  char line[96];
  for (int i = 0; i < NUM_ROUTES; i++) {
    const Route &r = sRoutes[i];
    if (r.src == S_OFF) snprintf(line, sizeof(line), "route %d off", i + 1);
    else snprintf(line, sizeof(line), "route %d %s %s %.5g %.5g", i + 1, SRC_NAMES[r.src], PDEF[r.dest].name, (double)r.lo, (double)r.hi);
    out(line);
  }
}

}  // namespace Mod
