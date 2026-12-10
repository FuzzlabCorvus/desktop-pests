// sound.cpp - the five parts as AMY synths (see sound.h)
//
// AMY building blocks used here (wire codes in brackets):
//   synth [i] = a pool of voices playing one patch; num_voices [iv], oscs_per_voice [in], synth_level [iV]
//   osc [v] (voice-relative when sent with i), wave [w], freq coefs [f const,note], amp coefs [a const,note,vel,eg0]
//   filter type [G] / cutoff coefs [F const,note,vel,eg0,eg1,mod0] / resonance [R], envelopes [A] [B] (ms,level pairs,
//   last pair = release), chain [c], LFO source [L], portamento [m], effects: reverb [h], chorus [k], echo [M], EQ [x],
//   volume [V].
#include "sound.h"
#include "params.h"
#include "platform.h"
#include "config.h"
#include "modulation.h"
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
extern "C" {
#include "amy.h"
}

static const uint8_t SYN[PART_COUNT] = { 1, 2, 3, 4, 5, 6, 7 };
static const char *PNAME[PART_COUNT] = { "drone", "pad", "arp", "bell", "air", "bass", "drums" };
// Designed balance of the parts at 100 % level (synth_level).
static const float PART_SCALE[PART_COUNT] = { 1.5f, 0.75f, 1.65f, 1.15f, 0.47f, 1.0f, 1.0f };   // bass, drums: set on the host test
static const int ON_ID[PART_COUNT]  = { P_DRN_ON, P_PAD_ON, P_ARP_ON, P_BELL_ON, P_AIR_ON, P_BASS_ON, P_DRUM_ON };
static const int LVL_ID[PART_COUNT] = { P_DRN_LVL, P_PAD_LVL, P_ARP_LVL, P_BELL_LVL, P_AIR_LVL, P_BASS_LVL, P_DRUM_LVL };
// the toggle group each part belongs to (TEXTURE, MELODY, RHYTHM): its level multiplies the part's
static const int GRP_ID[PART_COUNT] = { P_TEX_LVL, P_TEX_LVL, P_MEL_LVL, P_MEL_LVL, P_TEX_LVL, P_RHY_LVL, P_RHY_LVL };
// Level trim per sound, measured solo on the host test: the distorted sounds come out far hotter.
// The Epic sounds (0.7.0), balanced against the sounds they replace in a palette:
#define TRIM_BRASS 0.9f
#define TRIM_HARP  0.6f
#define TRIM_HORN  1.6f
#define TRIM_CELLO 1.6f
#define TRIM_WAR   2.2f
#define STYLE_GAIN_EPIC 0.89f
// Glitch Hop (0.7.5)
#define TRIM_WOBBLE 0.9f
#define TRIM_GLITCH 2.0f
#define TRIM_BLIP   1.5f
#define STYLE_GAIN_GLITCH 1.0f
#define TRIM_RHODES 1.4f
#define TRIM_DUSTY  4.4f
#define STYLE_GAIN_LOFI 1.3f
static float soundTrim(int p) {
  switch (p) {
    case PART_DRONE: return (Params::ilive(P_DRN_SND) == 4 ? 0.32f : 1.0f) * (Params::ilive(P_STYLE) == 4 ? 0.5f : 1.0f);   // Machine; under Epic's drums
    case PART_BELL:  return Params::ilive(P_BELL_SND) == 5 ? 0.35f : Params::ilive(P_BELL_SND) == 6 ? TRIM_HORN : 1.0f;   // Anvil, Horn
    case PART_BASS:  { static const float T[6] = { 0.45f, 2.2f, 0.095f, 1.0f, TRIM_CELLO, TRIM_WOBBLE }; return T[Params::ilive(P_BASS_SND) % 6]; }
    case PART_DRUMS: { static const float T[6] = { 2.8f, 2.8f, 0.5f, TRIM_WAR, TRIM_GLITCH, TRIM_DUSTY }; return T[Params::ilive(P_DRUM_KIT) % 6]; }
    case PART_PAD:   return Params::ilive(P_PAD_SND) == 5 ? TRIM_BRASS : Params::ilive(P_PAD_SND) == 6 ? TRIM_RHODES : 1.0f;   // Brass, Rhodes
    case PART_ARP:   return Params::ilive(P_ARP_SND) == 6 ? 0.18f : Params::ilive(P_ARP_SND) == 7 ? TRIM_HARP : Params::ilive(P_ARP_SND) == 8 ? TRIM_BLIP : 1.0f;
    default: return 1.0f;
  }
}
static const float VOL_GAIN = 8.8f;      // AMY volume at vol = 100 % (balanced on the host test: -18 dBFS rms at vol 70 %)

static bool  sTrace = false;
static uint32_t sMsgs = 0;
static bool  sLite = false;
static float sGain[PART_COUNT];          // fade position x level
static float sGainSent[PART_COUNT];
static bool  sHeld[PART_COUNT];          // drone / air note currently held
static int   sDroneRoot = 51;
static bool  sGlideArmed = false;
static float sBpm = 0;            // the tempo playing now (Conductor via setTempo); 0 = not told yet: the tempo setting
static uint32_t sTapeUntil = 0;   // a tape stop is under way: the drone's glide is off until then
static float sWanderPh[4];
static uint32_t sLastTick = 0, sLastWander = 0, sLastApply = 0;
static float sWanderSent[4];
static int   sEcho = 0;                  // see echoState()
static int   sReverb = 0;                // see reverbState()
static uint32_t sFxSentAt = 0;
static float sEchoMsSent = -1;
static bool audioEchoWanted() { return ECHO_MAX_MS > 0 && Params::ilive(P_ECHO_TYPE) == 1; }
static int   sPadVoices = PAD_VOICES;

// ---------------------------------------------------------------- message helpers
// ---------------------------------------------------------------- desk shaping (Desktop Pests)
// Per-part adjustments on top of each sound's own design, applied to every patch message as it goes to AMY:
// amp envelope (A): attack, decay, release times multiplied, sustain moved toward full (+) or toward none (-);
// filter: cutoff and resonance multiplied, envelope amount (eg0/eg1 coefficients of F) multiplied, filter
// envelope (B) like the amp one. Indexed by AMY synth number (1 drone, 2 pad, 3 arp, 4 bells, 6 bass).
enum { SH_ATK, SH_DEC, SH_SUS, SH_REL, SH_CUT, SH_RES, SH_ENV, SH_FATK, SH_FDEC, SH_FSUS, SH_FREL, SH_COUNT };
static float sShape[8][SH_COUNT];
static inline float shq(float v) { return fabsf(v) < 1e-4f ? 0.0f : v; }   // AMY reads no exponents
static bool sShapeInit = false;
static bool sShaped[8];

static void shapeInit() {
  for (int i = 0; i < 8; i++) { for (int k = 0; k < SH_COUNT; k++) sShape[i][k] = (k == SH_SUS || k == SH_FSUS) ? 0.0f : 1.0f; sShaped[i] = false; }
  sShapeInit = true;
}

// times x mul (ms, whole numbers, at least 1), the held level moved by sus
static void shapeEnv(char *out, size_t cap, const char *payload, size_t n, float atk, float dec, float sus, float rel) {
  char tmp[160]; if (n >= sizeof(tmp)) n = sizeof(tmp) - 1;
  memcpy(tmp, payload, n); tmp[n] = 0;
  const char *f[24]; int nf = 0;
  for (char *c = tmp, *start = tmp; ; c++) {
    if (*c == ',' || *c == 0) { bool end = *c == 0; *c = 0; if (nf < 24) f[nf++] = start; start = c + 1; if (end) break; }
  }
  int pairs = nf / 2;
  size_t o = 0; out[0] = 0;
  for (int i = 0; i < nf; i++) {
    char num[24];
    if (!*f[i]) num[0] = 0;
    else if (i / 2 < pairs && (i & 1) == 0) {                     // a time
      int pi = i / 2; float m = pi == 0 ? atk : pi == pairs - 1 ? rel : dec;
      int t = (int)(atof(f[i]) * m + 0.5f); if (t < 1) t = 1;
      snprintf(num, sizeof(num), "%d", t);
    } else if (i / 2 < pairs && pairs >= 3 && i / 2 == pairs - 2) { // the held (sustain) level
      float l = (float)atof(f[i]);
      l = sus >= 0 ? l + sus * (1.0f - l) : l * (1.0f + sus);
      snprintf(num, sizeof(num), "%.3g", shq(l));
    } else snprintf(num, sizeof(num), "%s", f[i]);
    o += snprintf(out + o, o < cap ? cap - o : 0, "%s%s", i ? "," : "", num);
  }
}

static void shapeMsg(char *buf, size_t cap) {
  if (buf[0] != 'i') return;
  int syn = atoi(buf + 1);
  if (syn < 1 || syn > 7 || !sShaped[syn]) return;
  const float *S = sShape[syn];
  char out[260]; size_t o = 0;
  const char *p = buf;
  while (*p && o < sizeof(out) - 1) {
    const char *code = p;
    size_t cl = 1;
    if (*p == 'G' && p[1] >= 'A' && p[1] <= 'Z') cl = 2;          // GC GF GD GH: distortion settings
    const char *pl = p + cl, *e = pl;
    while (*e && !((*e >= 'A' && *e <= 'Z') || (*e >= 'a' && *e <= 'z'))) e++;
    size_t n = (size_t)(e - pl);
    char seg[200];
    if (cl == 1 && (*code == 'A' || *code == 'B')) {
      bool amp = *code == 'A';
      shapeEnv(seg, sizeof(seg), pl, n, S[amp ? SH_ATK : SH_FATK], S[amp ? SH_DEC : SH_FDEC], S[amp ? SH_SUS : SH_FSUS], S[amp ? SH_REL : SH_FREL]);
      o += snprintf(out + o, sizeof(out) - o, "%c%s", *code, seg);
    } else if (cl == 1 && *code == 'F') {                            // cutoff coefficients: const, note, vel, eg0, eg1, mod0
      char tmp[160]; size_t m = n < sizeof(tmp) - 1 ? n : sizeof(tmp) - 1; memcpy(tmp, pl, m); tmp[m] = 0;
      o += snprintf(out + o, sizeof(out) - o, "F");
      int idx = 0; char *start = tmp;
      for (char *c = tmp; ; c++) {
        if (*c == ',' || *c == 0) {
          bool end = *c == 0; *c = 0;
          if (*start && (idx == 0 || idx == 3 || idx == 4)) {
            float v = (float)atof(start) * (idx == 0 ? S[SH_CUT] : S[SH_ENV]);
            if (idx == 0) { if (v < 20) v = 20; if (v > 18000) v = 18000; }
            o += snprintf(out + o, sizeof(out) - o, "%s%.5g", idx ? "," : "", shq(v));
          } else o += snprintf(out + o, sizeof(out) - o, "%s%s", idx ? "," : "", start);
          idx++; start = c + 1;
          if (end) break;
        }
      }
    } else if (cl == 1 && *code == 'R' && n > 0) {
      float r = (float)atof(pl) * S[SH_RES]; if (r < 0.5f) r = 0.5f; if (r > 16) r = 16;
      o += snprintf(out + o, sizeof(out) - o, "R%.3g", r);
    } else {
      o += snprintf(out + o, sizeof(out) - o, "%.*s", (int)(cl + n), code);
    }
    p = e;
  }
  if (o < sizeof(out)) { strncpy(buf, out, cap - 1); buf[cap - 1] = 0; }
}

static void am(const char *fmt, ...) {
  char buf[260];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  if (sShapeInit) shapeMsg(buf, sizeof(buf));
  amy_add_message(buf);
  sMsgs++;
  if (sTrace) plat_logf("amy %s", buf);
}
// AMY's parser does not read exponents, so keep numbers in plain decimal.
static float q(float v) { return fabsf(v) < 1e-4f ? 0.0f : v; }

static inline float P(int id) { return Params::live(id); }
static inline int   PI_(int id) { return Params::ilive(id); }
static inline int   ms(float s) { return (int)(s * 1000.0f + 0.5f); }

// AMY's per-osc distortion (clip, fold, bitcrush). Every configure sets it explicitly, so a sound without it
// switches off what the previous sound used. drive 1..16, bits 1..24 (24 = off), rate = sample-hold length.
static void dist(int synth, int osc, bool clip, bool fold, float drive, int bits, int rate) {
  am("i%dv%dGC%dGF%dGD%.3gGH%d,%d", synth, osc, clip ? 1 : 0, fold ? 1 : 0, drive < 1 ? 1.0f : drive, bits, rate < 1 ? 1 : rate);
}
static void distOff(int synth, int osc) { am("i%dv%dGC0GF0GH0", synth, osc); }

namespace Sound {

const char *partName(int p) { return (p >= 0 && p < PART_COUNT) ? PNAME[p] : "?"; }
void setTrace(bool on) { sTrace = on; }
void send(const char *wire) { char buf[256]; strncpy(buf, wire, sizeof(buf) - 1); buf[sizeof(buf) - 1] = 0; amy_add_message(buf); sMsgs++; }
uint32_t messagesSent() { return sMsgs; }
bool lite() { return sLite; }
int  echoState() { return audioEchoWanted() ? sEcho : -2; }
int  reverbState() { return sReverb; }
bool noteEcho() { return !audioEchoWanted() || sEcho == -1; }
float partGain(int p) { return sGain[p]; }
int  droneRoot() { return sDroneRoot; }

// ---------------------------------------------------------------- drone: one voice, six oscs
// v0 SILENT head: filter + slow fade for the whole chain, cutoff swept by v5
// v1 root, v2 fifth (x3), v3 shimmer (x4, detuned), v4 sub (x0.5), v5 LFO
static void droneMembers() {
  // control-rate wandering of the member levels (no oscillator spent on it)
  float w[4];
  for (int k = 0; k < 4; k++) w[k] = 1.0f + 0.22f * sinf(sWanderPh[k]);
  float a[4] = { 0.50f * w[0], 0.42f * P(P_DRN_FIFTH) * w[1], 0.30f * P(P_DRN_SHIM) * w[2], 0.55f * P(P_DRN_SUB) * w[3] };
  for (int k = 0; k < 4; k++) {
    if (fabsf(a[k] - sWanderSent[k]) > 0.01f * (sWanderSent[k] + 0.05f)) {
      am("i1v%da%.4g,0,0,0", k + 1, q(a[k]));
      sWanderSent[k] = a[k];
    }
  }
}

static void droneConfigure() {
  static const uint8_t WAVES[5][4] = {
    { SINE, SINE, SINE, SINE },            // Pure
    { TRIANGLE, SAW_DOWN, SINE, SINE },    // Warm
    { PULSE, SAW_DOWN, TRIANGLE, TRIANGLE },// Reed
    { SINE, SINE, TRIANGLE, SINE },        // Organ
    { PULSE, SAW_DOWN, PULSE, SAW_DOWN },  // Machine (clipped below)
  };
  int s = PI_(P_DRN_SND) % 5;
  am("i1v0w%dc1G1R0.9F%.5g,0,0,0,0,%.4gL5a1,0,0,1A6000,1,6000,0", SILENT, P(P_DRN_CUT), q(P(P_DRN_MOVE) * 1.4f));
  am("i1v1w%dc2d0.3", WAVES[s][0]);
  am("i1v2w%dc3", WAVES[s][1]);
  am("i1v3w%dc4", WAVES[s][2]);
  am("i1v4w%d", WAVES[s][3]);
  am("i1v5w%df0.031,0a1", SINE);
  if (s == 4) dist(1, 0, true, false, 2.0f + 6.0f * P(P_GRIT), 24, 1); else distOff(1, 0);   // on the head: the whole chain
  for (int k = 0; k < 4; k++) sWanderSent[k] = -1;
  droneMembers();
}

static void droneFreqs() {
  float f = 440.0f * powf(2.0f, (sDroneRoot - 69) / 12.0f);
  am("i1v1f%.5g,0", f);
  am("i1v2f%.5g,0", f * 3.0f);
  am("i1v3f%.5g,0", f * 4.0f * 1.0035f);
  am("i1v4f%.5g,0", f * 0.5f);
}

static void droneGlide(float s) {
  int t = ms(s); if (t > 60000) t = 60000;
  for (int k = 1; k <= 4; k++) am("i1v%dm%d", k, t);
}

void setDroneRoot(int midi) {
  if (midi == sDroneRoot) return;
  sDroneRoot = midi;
  droneFreqs();
}

// ---------------------------------------------------------------- pad: PAD_VOICES voices, two oscs each
static void padEnv(int osc) {
  float a = P(P_PAD_ATK), r = P(P_PAD_REL);
  if (PI_(P_PAD_SND) % 7 == 6) {   // Rhodes: struck, then it fades; the tine (osc 1) is gone in a quarter second
    if (osc == 0) am("i2v0A%d,1,2800,0.22,%d,0", ms(a) + 3, ms(r));
    else am("i2v1A2,1,260,0.05,%d,0", ms(r));
    return;
  }
  am("i2v%dA%d,1,%d,0.75,%d,0", osc, ms(a), ms(a * 0.8f + 0.5f), ms(r));
}
static void padConfigure() {
  struct PadSnd { uint8_t w0, w1; float mult, a1, cutMul; bool filt; float duty; };
  static const PadSnd S[7] = {
    { SAW_DOWN, SAW_DOWN, 1.0f, 0.85f, 1.0f, true, 0.5f },   // Strings
    { TRIANGLE, SINE,     2.0f, 0.45f, 1.6f, true, 0.5f },   // Glass
    { PULSE,    TRIANGLE, 1.0f, 0.70f, 0.7f, true, 0.35f },  // Choir
    { SINE,     SINE,     3.0f, 0.35f, 1.0f, false, 0.5f },  // Organ (no filter)
    { SAW_DOWN, SAW_UP,   1.0f, 0.75f, 1.4f, true, 0.5f },   // Saw
    { SAW_DOWN, PULSE,    1.0f, 0.55f, 0.4f, true, 0.4f },   // Brass (the filter opens with the swell, below)
    { SINE,     SINE,     4.0f, 0.30f, 0.6f, true, 0.5f },   // Rhodes: a sine bar and a bright tine two octaves up
  };
  const int ps = PI_(P_PAD_SND) % 7;
  const PadSnd &p = S[ps];
  float det = powf(2.0f, P(P_PAD_DET) / 1200.0f);
  am("i2v0w%dc1G%dR%.3gF%.5g,0.5d%.3ga0.9,0,1,1", p.w0, p.filt ? FILTER_LPF : FILTER_NONE, P(P_PAD_RES), P(P_PAD_CUT) * p.cutMul, p.duty);
  am("i2v1w%df%.5g,1a%.3g,0,1,1", p.w1, 440.0f * p.mult * det, p.a1);
  if (ps == 5) am("i2v0F%.5g,0.5,0.7,2.2", P(P_PAD_CUT) * p.cutMul);   // brass: velocity and the swell open the filter
  padEnv(0); padEnv(1);
}

// ---------------------------------------------------------------- arp: ARP_VOICES voices, two oscs each
static void arpConfigure() {
  int d = ms(P(P_ARP_DECAY));
  int rel = d < 1200 ? d / 3 : 400;
  float cut = P(P_ARP_CUT);
  switch (PI_(P_ARP_SND)) {
    default:
    case 0:  // E-piano: sine plus a quick tine two octaves up
      am("i3v0w%dc1G0A4,1,%d,0,%d,0a0.8,0,1,1", SINE, d, rel);
      am("i3v1w%df1760,1A2,1,160,0,100,0a0.2,0,1,1", SINE);
      break;
    case 1:  // Pluck: two saws, filter snaps shut
      am("i3v0w%dc1G1R1.3F%.5g,0.5,0,0,2.2B0,1,%d,0,%d,0A3,1,%d,0,%d,0a0.5,0,1,1", SAW_DOWN, cut * 0.3f, d / 3 + 40, rel, d, rel);
      am("i3v1w%df441.5,1A3,1,%d,0,%d,0a0.4,0,1,1", SAW_DOWN, d, rel);
      break;
    case 2:  // Kalimba: sine with a short inharmonic tine
      am("i3v0w%dc1G0A1,1,%d,0,%d,0a0.85,0,1,1", SINE, d, rel);
      am("i3v1w%df2618,1A1,1,90,0,60,0a0.28,0,1,1", SINE);
      break;
    case 3:  // Soft triangle through a gentle filter
      am("i3v0w%dc1G1R0.7F%.5g,0.3A15,1,%d,0,%d,0a0.8,0,1,1", TRIANGLE, cut, d, rel);
      am("i3v1w%df880,1A15,1,%d,0,%d,0a0.12,0,1,1", SINE, d, rel);
      break;
    case 4:  // Marimba: bar tuned 1:4
      am("i3v0w%dc1G0A1,1,%d,0,%d,0a0.85,0,1,1", SINE, d * 6 / 10, rel);
      am("i3v1w%df1760,1A1,1,70,0,50,0a0.35,0,1,1", SINE);
      break;
    case 5:  // Chip: a 25 % square, short, the arcade's chip arpeggio
      am("i3v0w%dc1G0d0.25A1,1,%d,0.5,40,0a0.55,0,1,1", PULSE, d / 3 + 30);
      am("i3v1w%df880,1d0.5A1,1,40,0,30,0a0.08,0,1,1", PULSE);
      break;
    case 6:  // Stab: pulse through a resonant filter, crushed
      am("i3v0w%dc1G1R3F%.5g,0.4,0,0,2B0,1,%d,0,%d,0d0.3A1,1,%d,0,%d,0a0.55,0,1,1", PULSE, cut * 0.25f, d / 4 + 30, rel, d / 2 + 30, rel);
      am("i3v1w%df438,1A1,1,%d,0,%d,0a0.4,0,1,1", SAW_DOWN, d / 2 + 30, rel);
      break;
    case 7:  // Harp: a plucked triangle whose brightness fades faster than its body, and a quiet octave
      am("i3v0w%dc1G1R0.8F%.5g,0.4,0.5,0,1.6B0,1,%d,0,%d,0A2,1,%d,0,%d,0a0.75,0,1,1", TRIANGLE, cut * 0.5f, d / 4 + 40, rel, d, rel);
      am("i3v1w%df880,1A2,1,%d,0,%d,0a0.22,0,1,1", SINE, d / 3 + 30, rel);
      break;
    case 8:  // Blip: a sine that starts an octave up and falls onto the note in 35 ms, a pulse tick, crushed
      am("i3v0w%dc1G0f440,1,0,0,1B0,1,35,0,30,0A1,1,%d,0,%d,0a0.6,0,1,1", SINE, d / 2 + 25, rel);
      am("i3v1w%dd0.15f880,1A1,1,25,0,20,0a0.14,0,1,1", PULSE);
      break;
  }
  int s3 = PI_(P_ARP_SND);
  if (s3 == 8) dist(3, 0, false, false, 1, 10, 2);
  else if (s3 == 6) dist(3, 0, true, false, 2.0f + 4.0f * P(P_GRIT), 12 - (int)(6.0f * P(P_GRIT)), 1 + (int)(3.0f * P(P_GRIT)));
  else distOff(3, 0);
}

// ---------------------------------------------------------------- bells: BELL_VOICES voices, two oscs each
static void bellConfigure() {
  float dd = P(P_BELL_DECAY);
  struct BellSnd { uint8_t w0; float ratio, a1, d0, d1; };
  static const BellSnd S[7] = {
    { SINE,     2.756f, 0.45f, 1.0f, 0.35f },   // Bell
    { SINE,     5.404f, 0.30f, 0.8f, 0.20f },   // Glass
    { TRIANGLE, 4.0f,   0.25f, 0.5f, 0.15f },   // Music box
    { SINE,     4.2f,   0.35f, 1.2f, 0.40f },   // Chime
    { PULSE,    2.0f,   0.10f, 0.6f, 0.30f },   // Chip lead (an octave above, very quiet: brightness)
    { SINE,     3.47f,  0.70f, 0.7f, 0.50f },   // Anvil (clipped and crushed below)
    { SAW_DOWN, 1.0027f,0.45f, 1.0f, 1.0f },    // Horn (two saws a few cents apart, filter opening as it speaks)
  };
  const int bs = PI_(P_BELL_SND) % 7;
  const BellSnd &b = S[bs];
  int d0 = ms(dd * b.d0), d1 = ms(dd * b.d1);
  if (bs == 4) am("i4v0w%dc1G0d0.5A2,1,%d,0.6,%d,0a0.6,0,1,1", b.w0, d0, 80);   // a held lead: sustain, short release
  else if (bs == 6) am("i4v0w%dc1G1R1.1F420,0.5,0.9,1.8A45,1,%d,0.75,140,0a0.5,0,1,1", b.w0, d0);   // horn: a held lead too
  else am("i4v0w%dc1G0A2,1,%d,0,%d,0a0.75,0,1,1", b.w0, d0, d0 / 2);
  if (bs == 6) am("i4v1w%df%.5g,1A45,1,%d,0.75,140,0a%.3g,0,1,1", SAW_DOWN, 440.0f * b.ratio, d1, b.a1);
  else am("i4v1w%df%.5g,1A2,1,%d,0,%d,0a%.3g,0,1,1", bs == 4 ? PULSE : SINE, 440.0f * b.ratio, d1, d1 / 2, b.a1);
  if (bs == 5) dist(4, 0, true, false, 3.0f + 5.0f * P(P_GRIT), 10 - (int)(5.0f * P(P_GRIT)), 1 + (int)(2.0f * P(P_GRIT)));
  else distOff(4, 0);
}

// ---------------------------------------------------------------- air: one voice, noise + LFO
static const float AIR_LFO[4] = { 0.05f, 0.085f, 0.23f, 0.02f };
static float sAirRateSent = 0;
static void airRate() {
  // The gusts would come like clockwork from a fixed LFO: let drift C stretch and squeeze its rate.
  float r = AIR_LFO[PI_(P_AIR_SND) & 3] * (0.55f + 0.9f * Mod::source(S_DRIFT_C));
  if (fabsf(r - sAirRateSent) > 0.04f * sAirRateSent) { am("i5v1f%.4g,0", r); sAirRateSent = r; }
}
static void airConfigure() {
  float f = P(P_AIR_FREQ), m = P(P_AIR_MOVE);
  switch (PI_(P_AIR_SND)) {
    default:
    case 0:  // Wind: resonant band-pass that wanders
      am("i5v0w%dG2R3F%.5g,0,0,0,0,%.3ga0.55,0,0,1,0,%.3gL1A3000,1,4000,0", NOISE, f, q(m * 1.5f), q(m * 0.12f));
      am("i5v1w%da1", SINE);
      break;
    case 1:  // Surf: low-passed noise in slow swells
      am("i5v0w%dG1R0.7F%.5g,0,0,0,0,%.3ga0.5,0,0,1,0,%.3gL1A3000,1,4000,0", NOISE, f * 0.8f, q(m * 1.8f), q(m * 0.3f));
      am("i5v1w%da1", SINE);
      break;
    case 2: {  // Rain: high-passed hiss
      float hf = f * 3.0f; if (hf > 12000) hf = 12000;
      am("i5v0w%dG3R0.7F%.5g,0,0,0,0,%.3ga0.22,0,0,1,0,%.3gL1A3000,1,4000,0", NOISE, hf, q(m * 0.5f), q(m * 0.05f));
      am("i5v1w%da1", SINE);
      break;
    }
    case 3:  // Hum: a narrow whistle of noise
      am("i5v0w%dG2R10F%.5g,0,0,0,0,%.3ga0.9,0,0,1,0,%.3gL1A3000,1,4000,0", NOISE, f * 0.5f, q(m * 0.3f), q(m * 0.05f));
      am("i5v1w%da1", SINE);
      break;
  }
  sAirRateSent = 0;
  airRate();
}

// ---------------------------------------------------------------- bass: one voice, two oscs (v0 head with the filter)
static int sBassSnd = 0;
static float sWobbleHz = -1, sWobbleDepth = -1;
static int sBassGlideMs = 0;
static bool sBassGlide = false;
static void bassFilter() {
  // cutoff = bass.cut x 2^(env x eg1 + 1.2 x velocity): accents (high velocity) open it further
  if (sBassSnd == 5)   // Wobble: the LFO (v2) swings the cutoff about 3 octaves; it is set to the beat by the conductor
    am("i6v0F%.5g,0.25,0.6,0,%.3g,3.2R%.3g", P(P_BASS_CUT), q(P(P_BASS_ENV) * 0.5f), P(P_BASS_RES));
  else am("i6v0F%.5g,0,1.2,0,%.3g,0R%.3g", P(P_BASS_CUT), q(P(P_BASS_ENV)), P(P_BASS_RES));
  am("i6v0B0,1,%d,0,60,0", ms(P(P_BASS_DEC)));
}
static void bassConfigure() {
  sBassSnd = PI_(P_BASS_SND) % 6;
  am("i6v2w%da0", SILENT);                                  // the wobble LFO, off unless Wobble
  sWobbleHz = -1;
  switch (sBassSnd) {
    default:
    case 0:  // Acid: saw, 24 dB resonant low-pass, square sub an octave down
      am("i6v0w%dc1G4A2,1,300,0.6,60,0a0.8,0,1,1", SAW_DOWN);
      am("i6v1w%dd0.5f220,1A2,1,300,0.6,60,0a0.35,0,1,1", PULSE);
      dist(6, 0, true, false, 1.5f, 24, 1);              // the arcade's GROOVE_DRIVE 1.5
      break;
    case 1:  // Round: chip bass, a triangle and a narrow pulse, gentle filter
      am("i6v0w%dc1G1A2,1,200,0.7,50,0a0.9,0,1,1", TRIANGLE);
      am("i6v1w%dd0.25f440,1A2,1,200,0.7,50,0a0.25,0,1,1", PULSE);
      distOff(6, 0);
      break;
    case 2:  // Grit: saw folded and clipped, crushed a little
      am("i6v0w%dc1G4A1,1,250,0.7,50,0a0.7,0,1,1", SAW_DOWN);
      am("i6v1w%dd0.3f220,1A1,1,250,0.7,50,0a0.45,0,1,1", PULSE);
      dist(6, 0, true, true, 2.0f + 6.0f * P(P_GRIT), 16 - (int)(8.0f * P(P_GRIT)), 1 + (int)(2.0f * P(P_GRIT)));
      break;
    case 3:  // Sub: sine and a quiet triangle an octave up
      am("i6v0w%dc1G1A5,1,400,0.8,80,0a1,0,1,1", SINE);
      am("i6v1w%df880,1A5,1,300,0.5,80,0a0.2,0,1,1", TRIANGLE);
      distOff(6, 0);
      break;
    case 4:  // Cello: two saws a few cents apart, bowed in (a slower attack), gentle filter
      am("i6v0w%dc1G1A35,1,500,0.8,160,0a0.7,0,1,1", SAW_DOWN);
      am("i6v1w%df441.6,1A35,1,500,0.8,160,0a0.55,0,1,1", SAW_DOWN);
      distOff(6, 0);
      break;
    case 5:  // Wobble: two saws a few cents apart (a reese), the cutoff swung by an LFO, a little clip for growl
      am("i6v0w%dc1G1A3,1,600,0.85,90,0a0.7,0,1,1L2", SAW_DOWN);
      am("i6v1w%df441.3,1A3,1,600,0.85,90,0a0.6,0,1,1", SAW_UP);
      am("i6v2w%df2a0.8", SINE);
      dist(6, 0, true, false, 1.4f + 2.0f * P(P_GRIT), 16, 1);
      sWobbleHz = 2;
      break;
  }
  bassFilter();
}

// ---------------------------------------------------------------- drums: AMY's built-in TR-808 samples (PCM)
// PCM preset and the note it plays at native pitch (from AMY's pcm_tiny.h)
struct DrumHit { uint8_t preset, note; };
static const DrumHit KIT[6][DR_COUNT] = {
  //  kick      snare     clap      hat       open      tom       metal     shaker
  { { 1, 39 }, { 2, 45 }, { 9, 94 }, { 6, 53 }, { 7, 56 }, { 8, 61 }, { 10, 69 }, { 0, 89 } },   // 808
  { { 1, 41 }, { 3, 52 }, { 9, 94 }, { 6, 55 }, { 7, 58 }, { 8, 63 }, { 10, 69 }, { 0, 89 } },   // Chip (a bit higher)
  { { 1, 37 }, { 5, 41 }, { 9, 90 }, { 6, 53 }, { 7, 54 }, { 8, 55 }, { 10, 57 }, { 0, 84 } },   // Metal (lower, then crushed)
  { { 1, 31 }, { 2, 36 }, { 9, 82 }, { 6, 46 }, { 7, 44 }, { 8, 46 }, { 10, 50 }, { 0, 78 } },   // War (taiko, timpani, anvil)
  { { 1, 38 }, { 3, 54 }, { 9, 97 }, { 6, 60 }, { 7, 60 }, { 8, 66 }, { 10, 82 }, { 0, 94 } },   // Glitch (punchy, crisp, high zaps)
  { { 1, 37 }, { 2, 42 }, { 9, 88 }, { 6, 49 }, { 7, 51 }, { 8, 57 }, { 10, 64 }, { 0, 84 } },   // Dusty (slowed, dark, crushed)
};
static void drumsConfigure() {
  am("i7v0w%dA0,1,2000,1,150,0", PCM);
  int k = PI_(P_DRUM_KIT) % 6;
  // Dusty: a low-pass (an old sampler's output filter) and a lower sample rate, more of both with grit
  if (k == 5) am("i7v0G%dR0.7F%.5g", FILTER_LPF, 3400.0f - 1400.0f * P(P_GRIT));
  else am("i7v0G%d", FILTER_NONE);
  if (k == 5) dist(7, 0, false, false, 1, 12 - (int)(3.0f * P(P_GRIT)), 2 + (int)(2.0f * P(P_GRIT)));
  else if (k == 1) dist(7, 0, false, false, 1, 10, 2);
  else if (k == 4) dist(7, 0, true, false, 1.2f + 1.5f * P(P_GRIT), 13 - (int)(5.0f * P(P_GRIT)), 1 + (int)(2.0f * P(P_GRIT)));
  else if (k == 2) dist(7, 0, true, false, 2.0f + 4.0f * P(P_GRIT), 9 - (int)(5.0f * P(P_GRIT)), 1 + (int)(3.0f * P(P_GRIT)));
  else distOff(7, 0);
}

// ---------------------------------------------------------------- effects
static void applyEcho(bool force) {
  if (ECHO_MAX_MS <= 0) { sEcho = -2; return; }   // note echo, played by the conductor
  if (!audioEchoWanted()) {                       // echo.type Notes: silence the delay line if it was running
    if (sEcho == 1) { am("M0"); sEchoMsSent = -1; }
    return;
  }
  float lvl = P(P_ECHO_LVL);
  float stepMs = 15000.0f / (sBpm > 0 ? sBpm : P(P_TEMPO));
  float dms = stepMs * PI_(P_ECHO_STEPS);
  if (dms > ECHO_MAX_MS - 5) dms = ECHO_MAX_MS - 5;
  if (sEcho == -1) return;                        // refused once: stays off until reboot
  if (sEcho == 0 && plat_ms() < 2000) return;    // after the reverb has taken its memory
  if (sEcho == 0) {
    // First switch-on allocates two delay lines: check there is room.
    uint32_t n = 1; while (n < (uint32_t)(ECHO_MAX_MS * AMY_SAMPLE_RATE / 1000)) n <<= 1;
    size_t need = 2 * (n * sizeof(int32_t) + 64);
    if (plat_delay_largest() < n * sizeof(int32_t) + 64 || plat_delay_free() < need + ECHO_HEAP_MARGIN) {
      sEcho = -1;
      plat_logf("audio echo refused: needs %u KB, %u KB free (lower ECHO_MAX_MS in config.h)", (unsigned)(need / 1024), (unsigned)(plat_delay_free() / 1024));
      return;
    }
    sEcho = 1;
    force = true;
  }
  if (force || fabsf(dms - sEchoMsSent) > 0.06f * sEchoMsSent) {
    am("M%.3g,%d,%d,%.3g,0.3", q(lvl), (int)dms, ECHO_MAX_MS, P(P_ECHO_FB));
    sEchoMsSent = dms;
  } else {
    am("M%.3g,,,%.3g,0.3", q(lvl), P(P_ECHO_FB));
  }
}

// AMY allocates the reverb (~110 KB) the first time its level goes above 0, and tries again on every later 'h' if that
// failed. Each failed try nearly empties the heap, so once it has failed the reverb stays at 0 until reboot.
static void checkReverb(uint32_t now) {
  if (sReverb != 0 || !sFxSentAt || now - sFxSentAt < 300) return;
  if (P(P_REV_LVL) <= 0.001f) return;              // not asked for yet
  bool ok = amy_global.bus && amy_global.bus[0] && amy_global.bus[0]->reverb.rev && amy_global.bus[0]->reverb.rev->delay_1;
  sReverb = ok ? 1 : -1;
  if (ok) plat_logf("reverb running (%s)", plat_delay_free() > (2u << 20) ? "in PSRAM" : "in internal RAM");
  else {
    plat_logf("REVERB OFF: AMY could not get ~110 KB for it (%u KB free). A board with PSRAM fixes this.", (unsigned)(plat_delay_free() / 1024));
    am("h0");
  }
}

static void applyFx() {
  am("h%.3g,%.3g,%.3g,%.5g", sReverb < 0 ? 0.0f : q(P(P_REV_LVL)), P(P_REV_LIVE), P(P_REV_DAMP), P(P_REV_XOVER));
  if (!sFxSentAt) sFxSentAt = plat_ms() ? plat_ms() : 1;
  am("k%.3g,320,%.3g,%.3g", sLite ? 0.0f : q(P(P_CHO_LVL)), P(P_CHO_RATE), P(P_CHO_DEPTH));
  am("x%.3g,%.3g,%.3g", q(P(P_EQ_LO)), q(P(P_EQ_MID)), q(P(P_EQ_HI)));
}

// ---------------------------------------------------------------- output: volume ceiling + limiter
static volatile float sOutGain = 0;     // AMY's output gain: 0.1 x V (AMY scales its volume by 0.1)
static volatile float sLimThr = 2.0f;   // limiter ceiling, linear full scale (>= 1 = off)
static volatile float sLimMin = 1.0f;   // lowest limiter gain since the status last read it

static void applyVolume() {
  // the beat styles are denser (Industrial also distorted): trimmed so every palette sits near the same loudness
  static const float STYLE_GAIN[7] = { 1.0f, 1.0f, 1.0f, 0.8f, STYLE_GAIN_EPIC, STYLE_GAIN_GLITCH, STYLE_GAIN_LOFI };
  float v = P(P_VOL);
  float cap = fminf(P(P_VOL_MAX), VOL_CAP);
  if (v > cap) v = cap;
  float V = Params::on(P_MUTE) ? 0.0f : q(VOL_GAIN * v * v * STYLE_GAIN[PI_(P_STYLE) % 7]);
  am("V%.4g", V);
  sOutGain = 0.1f * V;
}

static void applyLimit() {
  float db = P(P_LIMIT);
  sLimThr = db > -0.05f ? 2.0f : powf(10.0f, db / 20.0f);
}

// Look-ahead peak limiter. The bus is delayed by one block; the gain for the delayed block ramps (linearly, over the
// block) to the lowest of: its own target, the next block's target, and a slow release. Both ramp ends are at or below
// the delayed block's target, so no sample goes over the ceiling, and the gain never jumps.
void postBus(uint16_t bus, void *buf, uint16_t len) {
  if (bus != 0) return;
  SAMPLE *L = (SAMPLE *)buf, *R = L + len;
#if MONO_OUT
  for (uint16_t i = 0; i < len; i++) { float m = 0.5f * (S2F(L[i]) + S2F(R[i])); L[i] = F2S(m); R[i] = F2S(m); }
#endif
  static float dly[2][AMY_BLOCK_SIZE];
  static float gPrev = 1.0f, tCur = 1.0f;
  static bool primed = false;
  const float thr = sLimThr, outG = sOutGain;
  if (thr >= 1.0f || len != AMY_BLOCK_SIZE) {             // off: pass straight through
    if (primed) { gPrev = 1.0f; tCur = 1.0f; primed = false; }
    return;
  }
  float pk = 0;
  for (uint16_t i = 0; i < len; i++) {
    float a = fabsf(S2F(L[i])), b = fabsf(S2F(R[i]));
    if (a > pk) pk = a;
    if (b > pk) pk = b;
  }
  pk *= outG;
  float tNext = pk > thr ? thr / pk : 1.0f;
  if (!primed) { for (uint16_t i = 0; i < len; i++) { dly[0][i] = 0; dly[1][i] = 0; } tCur = 1.0f; gPrev = 1.0f; primed = true; }
  const float REL = 1.0175f;                               // release: about 13 dB per second
  float gEnd = fminf(fminf(tCur, tNext), gPrev * REL);
  if (gEnd > 1.0f) gEnd = 1.0f;
  float g = gPrev, dg = (gEnd - gPrev) / len;
  for (uint16_t i = 0; i < len; i++) {
    g += dg;
    float l = dly[0][i], r = dly[1][i];
    dly[0][i] = S2F(L[i]); dly[1][i] = S2F(R[i]);
    L[i] = F2S(l * g); R[i] = F2S(r * g);
  }
  gPrev = gEnd; tCur = tNext;
  float lo = fminf(gPrev, g);
  if (lo < sLimMin) sLimMin = lo;
}

float limiterDb() {
  float g = sLimMin;
  sLimMin = 1.0f;
  return g < 0.9999f ? 20.0f * log10f(g) : 0.0f;
}

// ---------------------------------------------------------------- building
static void buildPart(int p) {
  switch (p) {
    case PART_DRONE:
      am("i1iv1in6");
      droneConfigure();
      droneGlide(0);
      droneFreqs();
      sGlideArmed = true;                          // real glide time once the first pitch has landed
      break;
    case PART_PAD:  am("i2iv%din2", sPadVoices); padConfigure(); break;
    case PART_ARP:  am("i3iv%din2", ARP_VOICES); arpConfigure(); break;
    case PART_BELL: am("i4iv%din2", BELL_VOICES); bellConfigure(); break;
    case PART_AIR:  am("i5iv1in2"); airConfigure(); break;
    case PART_BASS: am("i6iv1in3"); bassConfigure(); sBassGlide = false; sBassGlideMs = 0; break;   // v2: the wobble LFO
    case PART_DRUMS: am("i7iv%din1", DRUM_VOICES); drumsConfigure(); break;
  }
  sHeld[p] = false;
  sGainSent[p] = -1;
}

void rebuild(bool lite) {
  sLite = lite;
  sPadVoices = lite ? (PAD_VOICES > 4 ? 4 : PAD_VOICES) : PAD_VOICES;
  for (int p = 0; p < PART_COUNT; p++) { buildPart(p); sGain[p] = 0; }
  sEchoMsSent = -1;                                // after an AMY reset the echo line is still allocated: just re-send it
  applyFx();
  applyEcho(true);
  applyVolume();
  applyLimit();
  // The parts were just configured from the live values; clear the flags so nothing is sent twice.
  for (int i = 0; i < P_COUNT; i++) Params::takeDirty(i);
}

void begin() {
  for (int k = 0; k < 4; k++) sWanderPh[k] = k * 1.7f;
  rebuild(false);
}

// ---------------------------------------------------------------- notes
void note(int p, float n, float vel, uint32_t lenMs, uint32_t delayMs) {
  if (p < 0 || p >= PART_COUNT) return;
  uint32_t now = amy_sysclock();
  amy_event e = amy_default_event();
  e.synth = SYN[p];
  e.midi_note = n;
  e.velocity = vel;
  if (delayMs) e.time = now + delayMs;
  amy_add_event(&e);
  if (lenMs) {
    amy_event f = amy_default_event();
    f.synth = SYN[p];
    f.midi_note = n;
    f.velocity = 0;
    f.time = now + delayMs + lenMs;
    amy_add_event(&f);
  }
}

void noteOff(int p, float n) {
  amy_event e = amy_default_event();
  e.synth = SYN[p];
  e.midi_note = n;
  e.velocity = 0;
  amy_add_event(&e);
}

void bass(float n, float vel, uint32_t lenMs, bool slide, uint32_t delayMs, uint32_t glideMs) {
  // a slide glides into the note (portamento on both oscs); the previous note was held long enough to overlap
  int g = slide ? (int)glideMs : 0;
  if (g != sBassGlideMs) { am("i6v0m%d", g); am("i6v1m%d", g); sBassGlideMs = g; }
  sBassGlide = slide;
  note(PART_BASS, n, vel, lenMs, delayMs);
}

void tapeStop(uint32_t downMs, uint32_t holdMs) {
  const uint32_t now = amy_sysclock();
  droneGlide(0);                                    // the drone's slow glide would smooth the bend away
  sTapeUntil = now + downMs + holdMs + 400;
  const int N = 18;
  for (int i = 1; i <= N; i++) {                    // the speed falls in a straight line, so the pitch falls ever faster
    float speed = 1.0f - 0.97f * i / N;
    amy_event e = amy_default_event();
    e.pitch_bend = log2f(speed);
    e.time = now + downMs * i / N;
    amy_add_event(&e);
  }
  for (int i = 0; i <= 5; i++) {                    // spin back up
    amy_event e = amy_default_event();
    e.pitch_bend = i == 5 ? 0.0f : -2.0f * (1.0f - i / 5.0f);
    e.time = now + downMs + holdMs + 50 * i;
    amy_add_event(&e);
  }
}

void bassWobble(float hz, float depth) {
  if (sBassSnd != 5) return;
  if (fabsf(hz - sWobbleHz) < 0.01f && fabsf(depth - sWobbleDepth) < 0.01f) return;
  am("i6v2f%.4ga%.3g", hz, depth);
  sWobbleHz = hz; sWobbleDepth = depth;
}

int drum(int role, float vel, uint32_t delayMs, int pitch) {
  if (role < 0 || role >= DR_COUNT) return 0;
  const DrumHit &h = KIT[PI_(P_DRUM_KIT) % 6][role];
  uint32_t now = amy_sysclock();
  amy_event e = amy_default_event();
  e.synth = SYN[PART_DRUMS];
  e.preset = h.preset;
  e.midi_note = (float)(h.note + pitch);
  e.velocity = vel;
  if (delayMs) e.time = now + delayMs;
  amy_add_event(&e);
  // a note-off a little later keeps AMY's voice list tidy; the 150 ms release lets the sample ring out
  amy_event f = amy_default_event();
  f.synth = SYN[PART_DRUMS];
  f.preset = h.preset;
  f.midi_note = e.midi_note;
  f.velocity = 0;
  f.time = now + delayMs + (role == DR_OPEN || role == DR_METAL || role == DR_TOM ? 900 : 350);
  amy_add_event(&f);
  return h.note + pitch;
}

void allOff(int p) { am("i%dl0", SYN[p]); }

void panic() {
  for (int p = PART_PAD; p <= PART_BELL; p++) allOff(p);
  allOff(PART_BASS); allOff(PART_DRUMS);
}

// ---------------------------------------------------------------- per tick
static void applyDirty() {
  using namespace Params;
  bool fx = false, echo = false;
  if (takeDirty(P_VOL) | takeDirty(P_VOL_MAX) | takeDirty(P_MUTE) | takeDirty(P_STYLE)) applyVolume();
  if (takeDirty(P_LIMIT)) applyLimit();
  if (takeDirty(P_EQ_LO) | takeDirty(P_EQ_MID) | takeDirty(P_EQ_HI)) fx = true;
  if (takeDirty(P_REV_LVL) | takeDirty(P_REV_LIVE) | takeDirty(P_REV_DAMP) | takeDirty(P_REV_XOVER)) fx = true;
  if (takeDirty(P_CHO_LVL) | takeDirty(P_CHO_RATE) | takeDirty(P_CHO_DEPTH)) fx = true;
  if (takeDirty(P_ECHO_LVL) | takeDirty(P_ECHO_STEPS) | takeDirty(P_ECHO_FB) | takeDirty(P_ECHO_PARTS) | takeDirty(P_ECHO_TYPE) | takeDirty(P_TEMPO)) echo = true;
  if (fx) applyFx();
  if (echo) applyEcho(false);

  // drone
  if (takeDirty(P_DRN_SND)) { droneConfigure(); }
  if (takeDirty(P_DRN_CUT) | takeDirty(P_DRN_MOVE)) am("i1v0F%.5g,,,,,%.4g", P(P_DRN_CUT), q(P(P_DRN_MOVE) * 1.4f));
  if (takeDirty(P_DRN_FIFTH) | takeDirty(P_DRN_SHIM) | takeDirty(P_DRN_SUB)) droneMembers();
  if (takeDirty(P_DRN_GLIDE) && !sGlideArmed) droneGlide(P(P_DRN_GLIDE));
  // pad
  if (takeDirty(P_PAD_SND) | takeDirty(P_PAD_DET)) padConfigure();
  else {
    if (takeDirty(P_PAD_CUT)) {
      static const float CM[7] = { 1.0f, 1.6f, 0.7f, 1.0f, 1.4f, 0.4f, 0.6f };
      am("i2v0F%.5g", P(P_PAD_CUT) * CM[PI_(P_PAD_SND) % 7]);
    }
    if (takeDirty(P_PAD_RES)) am("i2v0R%.3g", P(P_PAD_RES));
    if (takeDirty(P_PAD_ATK) | takeDirty(P_PAD_REL)) { padEnv(0); padEnv(1); }
  }
  // arp
  if (takeDirty(P_ARP_SND) | takeDirty(P_ARP_DECAY)) { takeDirty(P_ARP_CUT); arpConfigure(); }
  else if (takeDirty(P_ARP_CUT)) {
    int s = PI_(P_ARP_SND);
    if (s == 1) am("i3v0F%.5g", P(P_ARP_CUT) * 0.3f);
    else if (s == 3) am("i3v0F%.5g", P(P_ARP_CUT));
    else if (s == 7) am("i3v0F%.5g", P(P_ARP_CUT) * 0.5f);
  }
  // grit: everything that uses it
  if (takeDirty(P_GRIT)) {
    if (PI_(P_DRN_SND) == 4) droneConfigure();
    if (PI_(P_ARP_SND) == 6) arpConfigure();
    if (PI_(P_BELL_SND) == 5) bellConfigure();
    if (PI_(P_BASS_SND) == 2) bassConfigure();
    if (PI_(P_DRUM_KIT) == 2 || PI_(P_DRUM_KIT) >= 4) drumsConfigure();   // Metal, Glitch, Dusty
  }
  // bass, drums
  if (takeDirty(P_BASS_SND)) { takeDirty(P_BASS_CUT); takeDirty(P_BASS_RES); takeDirty(P_BASS_ENV); takeDirty(P_BASS_DEC); bassConfigure(); }
  else if (takeDirty(P_BASS_CUT) | takeDirty(P_BASS_RES) | takeDirty(P_BASS_ENV) | takeDirty(P_BASS_DEC)) bassFilter();
  if (takeDirty(P_DRUM_KIT)) drumsConfigure();
  // bells, air
  if (takeDirty(P_BELL_SND) | takeDirty(P_BELL_DECAY)) bellConfigure();
  if (takeDirty(P_AIR_SND) | takeDirty(P_AIR_FREQ) | takeDirty(P_AIR_MOVE)) airConfigure();
}

// The audio echo's delay follows the tempo, but only when it moves by more than 1.5 % (the beat styles' tempo drifts
// a little with the energy; changing a delay line's length bends the repeats, so it is not done for every wobble).
void setTempo(float bpm) {
  if (sBpm > 0 && fabsf(bpm - sBpm) < sBpm * 0.015f) return;
  sBpm = bpm;
  if (sEcho == 1) applyEcho(false);
}

// Tape wow (slow) and flutter (fast) through AMY's global pitch bend, about 12 + 4 cents at wow 100 %. Not while a
// tape stop is using the bend.
static void wowTick(uint32_t now) {
  static uint32_t last = 0;
  static bool on = false;
  const float w = P(P_WOW);
  if (sTapeUntil) { on = true; return; }               // the tape stop sends 0 at its end; then the wow carries on
  if (w < 0.005f) {
    if (on) { amy_event e = amy_default_event(); e.pitch_bend = 0.0f; amy_add_event(&e); on = false; }
    return;
  }
  if (now - last < 40) return;
  last = now;
  const float t = now * 0.001f;
  const float bend = w * (0.010f * sinf(6.2832f * 0.43f * t) + 0.0035f * sinf(6.2832f * 4.7f * t + 1.3f)
                          + 0.002f * sinf(6.2832f * 0.13f * t + 0.5f));
  amy_event e = amy_default_event();
  e.pitch_bend = bend;
  amy_add_event(&e);
  on = true;
}

void tick(uint32_t now) {
  float dt = sLastTick ? (now - sLastTick) * 0.001f : 0.0f;
  sLastTick = now;
  if (dt > 0.5f) dt = 0.5f;

  if (sGlideArmed && dt > 0) { droneGlide(P(P_DRN_GLIDE)); sGlideArmed = false; Params::takeDirty(P_DRN_GLIDE); }
  if (sTapeUntil && (int32_t)(now - sTapeUntil) >= 0) { sTapeUntil = 0; droneGlide(P(P_DRN_GLIDE)); }   // the tape is running again
  wowTick(now);
  if (sEcho == 0 && audioEchoWanted() && now > 2000) applyEcho(true);   // take the delay line early, before it is needed
  checkReverb(now);

  // parameter changes: at most 25 times a second
  if (now - sLastApply >= 40) { sLastApply = now; applyDirty(); }

  // part fades: about 1.2 s when a part switches on or off; level changes (the knob, the panel) follow in 0.12 s
  static bool onPrev[PART_COUNT], fading[PART_COUNT];
  const float kFade = 1.0f - expf(-dt / 1.2f), kLevel = 1.0f - expf(-dt / 0.12f);
  for (int p = 0; p < PART_COUNT; p++) {
    bool on = Params::on(ON_ID[p]);
    if (on != onPrev[p]) { onPrev[p] = on; fading[p] = true; }
    float target = on ? P(LVL_ID[p]) * P(GRP_ID[p]) : 0.0f;
    float g = sGain[p] + (fading[p] ? kFade : kLevel) * (target - sGain[p]);
    if (fabsf(target - g) < 0.002f) { g = target; fading[p] = false; }
    sGain[p] = g;
    bool sustained = (p == PART_DRONE || p == PART_AIR);
    if (sustained) {
      if (!sHeld[p] && target > 0) { am("i%dn60l1", SYN[p]); sHeld[p] = true; }
      else if (sHeld[p] && target == 0 && g == 0) { allOff(p); sHeld[p] = false; }   // stop the oscillators when silent
    }
    else if (target == 0 && g == 0 && sGainSent[p] != 0) allOff(p);          // faded out: free the voices
    (void)0;
    float lv = g * PART_SCALE[p] * soundTrim(p);          // sGainSent holds the synth level actually sent
    if (fabsf(lv - sGainSent[p]) > 0.003f * (PART_SCALE[p] + 0.1f) || (lv == 0 && sGainSent[p] != 0)) {
      am("i%diV%.4g", SYN[p], q(lv));
      sGainSent[p] = lv;
    }
  }

  // drone members wander a little, a few times a second
  if (now - sLastWander >= 200) {
    float wdt = (now - sLastWander) * 0.001f;
    sLastWander = now;
    if (wdt > 1) wdt = 0.2f;
    static const float RATE[4] = { 0.043f, 0.067f, 0.091f, 0.031f };
    for (int i = 0; i < 4; i++) { sWanderPh[i] += 6.2831853f * RATE[i] * wdt; if (sWanderPh[i] > 6.2831853f) sWanderPh[i] -= 6.2831853f; }
    if (sHeld[PART_DRONE]) droneMembers();
    if (sHeld[PART_AIR]) airRate();
  }
}

// desk shaping: back to every sound as designed (a fresh start of the engine)
void shapeReset() { sShapeInit = false; for (int i = 0; i < 8; i++) sShaped[i] = false; }

// desk shaping: set one adjustment for one part (synth 1 drone, 2 pad, 3 arp, 4 bells, 6 bass) and re-send its patch
void shape(int synth, int what, float v) {
  if (!sShapeInit) shapeInit();
  if (synth < 1 || synth > 7 || what < 0 || what >= SH_COUNT) return;
  sShape[synth][what] = v;
  bool any = false;
  for (int k = 0; k < SH_COUNT; k++) if (fabsf(sShape[synth][k] - ((k == SH_SUS || k == SH_FSUS) ? 0.0f : 1.0f)) > 1e-4f) any = true;
  sShaped[synth] = true;                                  // shape this resend (back to as designed, too) ...
  switch (synth) {
    case 1: droneConfigure(); break;
    case 2: padConfigure(); break;
    case 3: arpConfigure(); break;
    case 4: bellConfigure(); break;
    case 6: bassConfigure(); break;
  }
  sShaped[synth] = any;                                   // ... then only while something is changed
}

}  // namespace Sound
