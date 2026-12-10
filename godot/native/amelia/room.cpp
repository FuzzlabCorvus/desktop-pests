// room.cpp - see room.h
#include "room.h"
#include "config.h"
#include "modulation.h"
#include "params.h"
#include <math.h>

static bool  sPresent = false;
static int   sFails = 0;
static uint32_t sLastOk = 0, sLastMs = 0, sHistAt = 0;
static float sT = 0, sH = 0;             // smoothed (about 20 s): the screen
static float sTm = 0, sHm = 0;           // smoothed by room.react: the music
static float sThr = 0, sHhr = 0;         // the last hour's average: the centre when following
static float sTslow = 0, sHslow = 0;     // baseline (about 10 min)
static float sStir = 0;
static float sHistT[ROOM_HIST], sHistH[ROOM_HIST];
static int   sHistN = 0;
static float sAccT = 0, sAccH = 0; static int sAccN = 0;

static float clamp01(float x) { return x < 0 ? 0 : x > 1 ? 1 : x; }   // (NaN reads as 0)
// a setting, kept sane even before the settings are loaded (the desktop test feeds history first)
static float setting(int id, float lo, float fallback) { float v = Params::base(id); return (v >= lo) ? v : fallback; }

namespace Room {

void update(uint32_t now, bool ok, float tC, float rh) {
  if (!ok || !(tC > -40 && tC < 125) || !(rh >= 0 && rh <= 100)) { sFails++; return; }
  sFails = 0;
  float dt = sLastMs ? (now - sLastMs) * 0.001f : 0.0f;
  if (dt > 60) dt = 60;
  sLastMs = now;
  if (!sPresent) { sPresent = true; sT = sTslow = sTm = sThr = tC; sH = sHslow = sHm = sHhr = rh; sHistAt = now; }
  sLastOk = now;
  float kf = 1.0f - expf(-dt / 20.0f), ks = 1.0f - expf(-dt / 600.0f);
  sT += kf * (tC - sT);  sH += kf * (rh - sH);
  sTslow += ks * (sT - sTslow);  sHslow += ks * (sH - sHslow);
  float km = 1.0f - expf(-dt / setting(P_ROOM_REACT, 1.0f, 6.0f)), kh = 1.0f - expf(-dt / 3600.0f);
  sTm += km * (tC - sTm);  sHm += km * (rh - sHm);
  sThr += kh * (sT - sThr);  sHhr += kh * (sH - sHhr);
  // stir: distance from the 10-minute baseline. At room.stir 1x, 1 C or 6 %RH away reads as fully stirred; it
  // relaxes as the baseline catches up (a shower next door, a window opened, the heating coming on).
  float sens = setting(P_ROOM_STIR, 0.05f, 1.0f);
  float d = sens * fmaxf(fabsf(sTm - sTslow) / 1.0f, fabsf(sHm - sHslow) / 6.0f);
  float target = clamp01(d);
  sStir += (target > sStir ? 1.0f - expf(-dt / 8.0f) : 1.0f - expf(-dt / 90.0f)) * (target - sStir);
  // trend history: the average of each 3.75-minute window
  sAccT += sT; sAccH += sH; sAccN++;
  if (now - sHistAt >= ROOM_HIST_MS) {
    sHistAt = now;
    if (sHistN == ROOM_HIST) {
      for (int i = 1; i < ROOM_HIST; i++) { sHistT[i - 1] = sHistT[i]; sHistH[i - 1] = sHistH[i]; }
      sHistN--;
    }
    sHistT[sHistN] = sAccT / sAccN; sHistH[sHistN] = sAccH / sAccN; sHistN++;
    sAccT = sAccH = 0; sAccN = 0;
  }
}

bool  present() { return sPresent; }
bool  fresh(uint32_t) { return sPresent && sFails < 10; }   // fewer than 10 failed reads in a row
float tempC() { return sT; }
float rh() { return sH; }
float dewC() {   // Magnus formula
  const float a = 17.62f, b = 243.12f;
  float g = logf(fmaxf(sH, 1.0f) / 100.0f) + a * sT / (b + sT);
  return b * g / (a - g);
}
float centreT() { float f = clamp01(Params::base(P_ROOM_FOLLOW)); return (1 - f) * setting(P_ROOM_T, -40, 21) + f * sThr; }
float centreH() { float f = clamp01(Params::base(P_ROOM_FOLLOW)); return (1 - f) * setting(P_ROOM_H, 0.1f, 45) + f * sHhr; }
float warmth() { return clamp01(0.5f + (sTm - centreT()) / setting(P_ROOM_TSPAN, 0.1f, 3)); }
float damp()   { return clamp01(0.5f + (sHm - centreH()) / setting(P_ROOM_HSPAN, 0.5f, 16)); }
float stir()   { return sStir; }

int history(float *t, float *h, int max) {
  int n = 0;
  int start = sHistN > max ? sHistN - max : 0;
  for (int i = start; i < sHistN; i++, n++) { t[n] = sHistT[i]; h[n] = sHistH[i]; }
  if (sAccN && n < max) { t[n] = sAccT / sAccN; h[n] = sAccH / sAccN; n++; }   // the window in progress
  return n;
}

void feedInputs() {
  if (!sPresent) return;
  Mod::setInput(0, warmth());
  Mod::setInput(1, damp());
  Mod::setInput(2, stir());
}

}  // namespace Room
