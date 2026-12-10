// conductor.cpp - the generative player (see conductor.h)
//
// Six styles:
//   Ambient     slow chords every chord.len steps, arpeggio, bells (the Studio engine)
//   Groove      the arcade's groove mode (Ambient Machine v12b-v13): bars of 16 steps, a 4-chord progression played
//               twice, a driven bass whose pattern follows the energy, 8th-note arpeggio
//   Adventure   the arcade's v14 adventure: heroic progressions, march / oom-pah / gallop / quest bass, chip 16ths,
//               a lead melody built from motifs (THEME THEME CONTRAST THEME, cadence in bar 8), a march on the drums
//   Industrial  new: Phrygian / Aeolian only, pedal-heavy progressions, machine bass patterns, four-on-the-floor with
//               crushed snares and metal hits, bitcrushed stabs
//   Epic        new (0.7.0): sword-and-sorcery. Aeolian / Dorian / Phrygian, the i-bVI-bVII progressions of film and
//               game scores, a low string ostinato (bells of doom at low energy, a 3-3-2 battle rhythm at high),
//               taiko and timpani with rolls into each section, a horn theme from the Adventure motif generator but
//               in long notes, brass and choir chords, a harp
//   Glitch Hop  new (0.7.5), after BT's stutter edits and Mr. Bill's swung, detailed mid-tempo grooves: 104 BPM with
//               swung 16ths (beat.swing), half-time snare when calm and a backbeat when busy, ghost snares, crisp hats;
//               edits by beat.glitch: ratchets (2-6 hits in a step), snare stutter rolls into phrase ends, hat bursts,
//               drop-outs and tape stops (the bass dives an octave, the drums stop); a Wobble bass whose LFO changes
//               speed each bar (half notes to 16ths); a crushed Blip arpeggio that ratchets and jumps octaves; glass
//               chimes chopped into stutters; lush 7th chords; Dorian / Aeolian / Lydian
#include "conductor.h"
#include "params.h"
#include "sound.h"
#include "rng.h"
#include "platform.h"
#include "modulation.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const int8_t MODES[6][7] = {
  { 0, 1, 3, 5, 7, 8, 10 },   // Phrygian
  { 0, 2, 3, 5, 7, 8, 10 },   // Aeolian
  { 0, 2, 3, 5, 7, 9, 10 },   // Dorian
  { 0, 2, 4, 5, 7, 9, 10 },   // Mixolydian
  { 0, 2, 4, 5, 7, 9, 11 },   // Ionian
  { 0, 2, 4, 6, 7, 9, 11 },   // Lydian
};
static const uint8_t ARP_DIVS[6] = { 1, 2, 3, 4, 6, 8 };
enum Style : uint8_t { ST_AMBIENT, ST_GROOVE, ST_ADVENTURE, ST_INDUSTRIAL, ST_EPIC, ST_GLITCH, ST_LOFI, ST_COUNT };
static const char *STYLE_NAMES[ST_COUNT] = { "ambient", "groove", "adventure", "industrial", "epic", "glitch hop", "lo-fi" };

// ---------------------------------------------------------------- palettes
// A palette is a list of settings. Choosing one first puts every setting in PAL_OWNED back to its default,
// then applies its own lines, so nothing from the previous palette lingers.
struct Palette { const char *name; const char *set; };
static const Palette PALETTES[] = {
  { "Glass",      "drone.snd 0;pad.snd 1;arp.snd 0;bell.snd 1;air.snd 0" },
  { "Warm",       "drone.snd 1;pad.snd 0;arp.snd 1;bell.snd 0;air.snd 1" },
  { "Dusk",       "drone.snd 2;pad.snd 2;arp.snd 3;bell.snd 3;air.snd 3" },
  { "Organ",      "drone.snd 3;pad.snd 3;arp.snd 4;bell.snd 2;air.snd 2" },
  { "Kalimba",    "drone.snd 1;pad.snd 4;arp.snd 2;bell.snd 0;air.snd 0" },
  { "Groove",     "style 1;beat.tempo 140;drone.on 0;bass.on 1;bass.snd 0;bass.cut 300;bass.res 5;drums.on 0;"
                  "pad.snd 4;pad.atk 0.3;pad.rel 1;arp.snd 1;arp.decay 0.45;arp.len 0.8;bell.snd 2;air.snd 0;"
                  "rev.live 0.72;echo.lvl 0.35;echo.steps 3;echo.parts 0;chorus.lvl 0.25" },
  { "Adventure",  "style 2;beat.tempo 120;drone.on 0;bass.on 1;bass.snd 1;bass.cut 900;bass.res 0.8;bass.env 1.2;"
                  "drums.on 1;drums.kit 1;pad.snd 1;pad.atk 0.1;pad.rel 0.5;arp.snd 5;arp.decay 0.3;arp.len 0.8;"
                  "bell.snd 4;bell.decay 0.9;air.on 0;rev.live 0.6;echo.lvl 0.2;echo.steps 3;echo.parts 0;chorus.lvl 0.15" },
  { "Industrial", "style 3;beat.tempo 100;grit 0.7;drone.snd 4;drone.cut 380;bass.on 1;bass.snd 2;bass.cut 220;"
                  "bass.res 6;bass.env 3.5;bass.decay 0.18;drums.on 1;drums.kit 2;pad.snd 4;pad.atk 0.8;pad.rel 1;pad.four 0;"
                  "pad.res 2.5;arp.snd 6;arp.rate 1;arp.len 0.5;arp.decay 0.35;bell.snd 5;bell.decay 1.4;air.snd 3;"
                  "air.freq 300;rev.live 0.78;rev.damp 0.85;echo.lvl 0.3;echo.steps 3;echo.parts 2;chorus.lvl 0" },
  { "Epic",       "style 4;beat.tempo 84;drone.snd 2;drone.cut 240;bass.on 1;bass.snd 4;bass.cut 420;bass.res 1.2;"
                  "bass.env 1.5;bass.decay 0.35;drums.on 1;drums.kit 3;pad.snd 5;pad.atk 0.7;pad.rel 1.5;pad.res 1.2;"
                  "pad.four 0;arp.snd 7;arp.decay 1.6;arp.len 1.5;bell.snd 6;bell.decay 1.5;air.snd 0;air.freq 500;"
                  "rev.live 0.9;rev.damp 0.55;echo.lvl 0.15;echo.steps 4;echo.parts 0;chorus.lvl 0.2" },
  { "Glitch Hop", "style 5;beat.tempo 104;beat.swing 0.18;grit 0.35;drone.on 0;bass.on 1;bass.snd 5;bass.cut 360;"
                  "bass.res 1.6;bass.env 1.2;bass.decay 0.3;drums.on 1;drums.kit 4;pad.snd 1;pad.atk 0.35;pad.rel 1.2;"
                  "pad.four 0.75;arp.snd 8;arp.decay 0.22;arp.len 0.5;bell.snd 1;bell.decay 0.7;air.snd 2;air.freq 2400;"
                  "rev.live 0.78;rev.damp 0.5;echo.lvl 0.22;echo.steps 3;echo.parts 2;chorus.lvl 0.45" },
  // lo-fi beats: dusty swung boom-bap at 80, Rhodes sevenths and ninths, a round bass, a plucked guitar noodling,
  // a music box now and then, vinyl crackle, and the tape wavers
  { "Lo-Fi",      "style 6;beat.tempo 80;beat.swing 0.22;grit 0.4;wow 0.55;drone.on 0;bass.on 1;bass.snd 3;bass.cut 420;"
                  "bass.res 0.7;bass.env 0.4;bass.decay 0.5;drums.on 1;drums.kit 5;pad.snd 6;pad.atk 0.01;pad.rel 0.6;"
                  "pad.four 1;pad.res 0.7;arp.snd 1;arp.decay 0.6;arp.len 1.5;bell.snd 2;bell.decay 1.2;air.snd 2;"
                  "air.freq 3200;rev.live 0.55;rev.damp 0.8;echo.lvl 0.18;echo.steps 3;echo.parts 2;chorus.lvl 0.4" },
};
static const int NUM_PALETTES = sizeof(PALETTES) / sizeof(PALETTES[0]);
static const int PAL_OWNED[] = {
  P_STYLE, P_BEAT_TEMPO, P_GRIT, P_DRN_ON, P_PAD_ON, P_ARP_ON, P_BELL_ON, P_AIR_ON, P_BASS_ON, P_DRUM_ON,
  P_DRN_SND, P_PAD_SND, P_ARP_SND, P_BELL_SND, P_AIR_SND, P_BASS_SND, P_DRUM_KIT,
  P_DRN_CUT, P_PAD_ATK, P_PAD_REL, P_PAD_RES, P_PAD_FOUR, P_ARP_RATE, P_ARP_LEN, P_ARP_DECAY, P_BELL_DECAY, P_AIR_FREQ,
  P_BASS_CUT, P_BASS_RES, P_BASS_ENV, P_BASS_DEC, P_REV_LIVE, P_REV_DAMP, P_ECHO_LVL, P_ECHO_STEPS, P_ECHO_PARTS, P_CHO_LVL,
  P_BEAT_SWING, P_WOW,
};
// the sounds autoplay may swap to in the ambient style (the beat sounds stay with their palettes)
static const uint8_t AMB_SND_COUNT[5] = { 4, 5, 5, 4, 4 };

// ---------------------------------------------------------------- beat material (from the arcade's ambient engine)
#define R_ -99
struct BassPat { const char *name; int8_t n[16]; uint16_t acc, slide; uint8_t len10, energy; };
static const BassPat BASS[] = {
  // groove (v12b)                                                                       accents slides len energy
  { "pedal",      { 0,R_,R_,R_, R_,R_,R_,R_, R_,R_,R_,R_, R_,R_,R_,R_ }, 0x0001, 0x0000, 150,  5 },
  { "eighths",    { 0,R_, 0,R_,  0,R_, 0,R_,  0,R_, 0,R_,  0,R_, 0,R_ }, 0x0101, 0x0000,  15, 25 },
  { "walk",       { 0,R_, 0,R_,  4,R_, 0,R_,  0,R_, 0,R_,  4,R_, 7,R_ }, 0x0101, 0x0000,  14, 35 },
  { "offbeat",    {R_,R_, 0,R_, R_,R_, 0,R_, R_,R_, 0,R_, R_,R_, 0,R_ }, 0x0000, 0x0000,  13, 45 },
  { "syncopated", { 0,R_,R_, 0, R_,R_, 0,R_,  0,R_, 0,R_, R_, 7,R_, 0 }, 0x0101, 0x0000,   9, 55 },
  { "303",        { 0,R_, 0, 7, R_, 0,R_, 4,  0,R_, 0, 7, R_, 0, 7,R_ }, 0x1111, 0x0088,  10, 62 },
  { "gallop",     { 0, 0, 7, 0,  0, 0, 7, 0,  0, 0, 7, 0,  0, 0, 7, 7 }, 0x1111, 0x0000,   7, 78 },
  { "moroder",    { 0, 7, 0, 7,  0, 7, 0, 7,  0, 7, 0, 7,  0, 7, 0, 7 }, 0x1111, 0x0000,   7, 92 },
  // adventure (v14)
  { "march",      { 0,R_,R_,R_,  4,R_,R_,R_,  0,R_,R_,R_,  4,R_,R_,R_ }, 0x0101, 0x0000,  26, 20 },
  { "oom-pah",    { 0,R_, 4,R_,  7,R_, 4,R_,  0,R_, 4,R_,  7,R_, 4,R_ }, 0x0101, 0x0000,  14, 40 },
  { "gallop",     { 0,R_, 0, 0,  4,R_, 4, 4,  0,R_, 0, 0,  4,R_, 7, 4 }, 0x1111, 0x0000,   9, 75 },
  { "quest",      { 0,R_, 0,R_,  2,R_, 4,R_,  7,R_, 4,R_,  2,R_, 1,R_ }, 0x0101, 0x0000,  15, 55 },
  // industrial (new; degree 1 is the flat second in Phrygian)
  { "machine",    { 0,R_,R_, 0, R_,R_, 0,R_, R_, 0,R_,R_,  0,R_, 1,R_ }, 0x1001, 0x0000,   9, 35 },
  { "stomp",      { 0,R_, 0,R_,  0, 0,R_, 0,  0,R_, 0,R_,  0, 0, 7, 0 }, 0x0101, 0x0000,   7, 60 },
  { "pulse",      { 0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0 }, 0x1111, 0x0000,   6, 85 },
  { "grind",      { 0, 0, 7, 0,  0, 1, 0, 0,  0, 0, 7, 0,  0, 1, 0, 7 }, 0x1111, 0x0220,   6, 95 },
  // epic (new): low strings
  { "toll",       { 0,R_,R_,R_, R_,R_,R_,R_,  0,R_,R_,R_, R_,R_,R_,R_ }, 0x0101, 0x0000,  70, 10 },
  { "doom",       { 0,R_,R_, 0,  0,R_,R_,R_,  0,R_,R_, 0,  4,R_, 2,R_ }, 0x0909, 0x0000,  18, 30 },
  { "ostinato",   { 0,R_, 0,R_,  0,R_, 0, 0,  0,R_, 0,R_,  0,R_, 4, 2 }, 0x0101, 0x0000,   9, 50 },
  { "charge",     { 0,R_, 0, 0,  0,R_, 0, 0,  0,R_, 0, 0,  4,R_, 4, 4 }, 0x1111, 0x0000,   8, 70 },
  { "battle",     { 0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 4, 4 }, 0x4949, 0x0000,   7, 90 },   // 3-3-2 accents
  // glitch hop (new): the wobble bass, long notes for the LFO to talk through, then chopped
  { "growl",      { 0,R_,R_,R_, R_,R_,R_,R_,  0,R_,R_,R_,  4,R_,R_,R_ }, 0x0101, 0x0000,  75, 15 },
  { "talk",       { 0,R_,R_, 0, R_,R_, 0,R_, R_,R_, 0,R_,  0,R_,R_,R_ }, 0x1049, 0x0000,  28, 40 },
  { "chop",       { 0,R_, 0,R_, R_, 0,R_,R_,  0,R_,R_, 0, R_, 0, 4,R_ }, 0x0905, 0x0000,  12, 62 },
  { "zig",        { 0, 0,R_, 0, R_, 7,R_, 0,  0,R_, 0,R_,  4,R_, 2,R_ }, 0x0109, 0x0820,  10, 85 },
  // lo-fi (new): lazy and round, late notes that answer the kick
  { "lazy",       { 0,R_,R_,R_, R_,R_,R_,R_, R_,R_, 0,R_, R_,R_,R_,R_ }, 0x0001, 0x0000,  60, 15 },
  { "knock",      { 0,R_,R_, 0, R_,R_,R_,R_, R_,R_, 0,R_, R_,R_, 4,R_ }, 0x0401, 0x0000,  22, 35 },
  { "stroll",     { 0,R_,R_,R_, R_,R_, 2,R_,  4,R_,R_,R_, R_,R_, 6,R_ }, 0x0101, 0x0000,  18, 55 },
  { "bounce",     { 0,R_,R_, 0, R_,R_, 7,R_, R_,R_, 0,R_, R_, 4,R_,R_ }, 0x0409, 0x0000,  13, 75 },
};
// The arcade never let groove pick "syncopated" or "303" (GROOVE_BASS_SYNC_PCT 0), so neither does this.
static const uint8_t POOL_GROOVE[] = { 0, 1, 2, 3, 6, 7 };
static const uint8_t POOL_ADV[] = { 8, 9, 10, 11 };
static const uint8_t POOL_IND[] = { 12, 13, 14, 15, 7 };
static const uint8_t POOL_EPIC[] = { 16, 17, 18, 19, 20 };
static const uint8_t POOL_GLITCH[] = { 21, 22, 23, 24 };
static const uint8_t POOL_LOFI[] = { 25, 26, 27, 28 };

static const int8_t PROG_MINOR[6][4] = { {0,5,2,6}, {0,6,5,6}, {0,3,5,6}, {5,6,0,4}, {0,2,6,5}, {0,5,3,6} };
static const int8_t PROG_MAJOR[6][4] = { {0,4,5,3}, {5,3,0,4}, {0,5,3,4}, {3,4,0,5}, {0,3,5,4}, {0,4,5,3} };
static const int8_t ADV_MINOR[6][4]  = { {0,5,6,0}, {0,3,6,2}, {0,6,5,6}, {0,2,6,3}, {5,6,0,0}, {0,3,4,0} };
static const int8_t ADV_MAJOR[6][4]  = { {0,3,4,0}, {0,5,3,4}, {0,4,5,3}, {3,4,0,0}, {0,6,3,0}, {0,1,3,4} };
static const int8_t IND_PROG[6][4]   = { {0,0,1,0}, {0,6,0,5}, {0,0,6,6}, {0,5,1,0}, {0,3,0,6}, {0,0,0,1} };
// epic: i-bVI-bVII-i and friends (minor), I-bVII-IV-I and friends (Mixolydian)
static const int8_t EPIC_MINOR[6][4] = { {0,5,6,0}, {0,5,2,6}, {0,3,5,4}, {0,6,5,6}, {5,6,0,0}, {0,2,6,3} };
static const int8_t EPIC_MAJOR[6][4] = { {0,6,3,0}, {0,3,6,0}, {3,6,0,0}, {0,4,3,6}, {0,6,4,0}, {0,5,6,0} };
// glitch hop: i-VI-III-VII and friends (minor); in Lydian, I-II-vi-V, the bright raised fourth BT loves
static const int8_t GLITCH_MINOR[6][4] = { {0,5,2,6}, {0,3,5,4}, {0,0,5,6}, {0,6,5,3}, {3,4,0,0}, {0,2,5,4} };
static const int8_t GLITCH_MAJOR[6][4] = { {0,1,5,4}, {0,4,5,3}, {5,3,0,4}, {0,1,0,4}, {3,4,0,5}, {0,5,1,4} };
// lo-fi: ii-V-I, I-vi-ii-V, IV-iii-ii-I (major); i-iv (Dorian's i7-IV7), ii(half-dim)-v-i, i-VII-VI-v (minor).
// Every chord is a seventh (pad.four 1); half of them are voiced 3-5-7-9 with the bass on the root.
static const int8_t LOFI_MINOR[6][4] = { {0,3,0,3}, {0,5,3,4}, {1,4,0,0}, {5,4,3,0}, {0,6,5,4}, {3,4,0,5} };
static const int8_t LOFI_MAJOR[6][4] = { {1,4,0,0}, {0,5,1,4}, {3,2,1,0}, {3,4,2,5}, {5,1,4,0}, {3,0,3,0} };
// mode setting -> mode played: groove keeps most, adventure avoids Phrygian and Lydian, industrial stays minor,
// epic turns Ionian into Aeolian and Lydian into Dorian (Phrygian stays: the sorcerer's mode)
static const uint8_t MODE_MAP[ST_COUNT][6] = {
  { 0, 1, 2, 3, 4, 5 }, { 0, 1, 2, 1, 4, 5 }, { 1, 1, 2, 3, 4, 4 }, { 0, 0, 1, 1, 1, 0 }, { 0, 1, 2, 3, 1, 2 },
  { 0, 1, 2, 2, 1, 5 },     // glitch: Mixolydian -> Dorian, Ionian -> Aeolian, Lydian stays
  { 1, 1, 2, 4, 4, 5 } };   // lo-fi: Phrygian -> Aeolian, Mixolydian -> Ionian (jazzier sevenths)
static const float TEMPO_SWING[ST_COUNT] = { 0, 0, 0.067f, 0.04f, 0.06f, 0.03f, 0.025f };   // adventure 112-128 at 120, as in the arcade
#define PROG_LOOPS 2
#define LEAD_LO 67
#define LEAD_HI 86

// ---------------------------------------------------------------- state
static Conductor::State S;
static Rng R;
static int sArpPool[24], sArpN = 0, sArpPos = 0, sArpDir = 1, sArpDiv = 4;
static uint32_t sSwingMs = 0;           // this step's swing delay (beat styles: every second 16th, by beat.swing)
static int sArpRatchet = 1, sArpOct = 0; // glitch: the next arp note repeats k times in its step / jumps octaves
static int sGlitchEdit = 0, sGlitchKick = 0;   // glitch: the edit under way, the kick pattern
static uint32_t sGlitchDropTo = 0;            // glitch: silent until this step (a drop-out)
static int sLofiKick = 0;                     // lo-fi: the kick pattern (per progression)
static bool sLofiStop = false;                // lo-fi: a tape stop ends this bar
// ambient glitch (0.7.6): in the Ambient style the RHYTHM switch (bass + drums) has nothing to play, so it switches
// on stutters, ratchets and tape stops instead, as often as beat.glitch says
static uint32_t sAmbNextEdit = 0, sAmbStopAt = 0, sAmbResumeAt = 0, sAmbArpQuietTo = 0;
static uint8_t sAmbStop = 0;                  // 0 playing, 1 the tape is stopping, 2 stopped (notes cleared)
static int8_t sAmbForce = 0;                  // console "glitch": that edit (1-4) at the next step
static bool glitchDropping();
static uint32_t sNextStep = 0;
static float sStepMs = 268;
static int sLastKey = -1, sLastMode = -1;
static bool sRechord = false;
static int sStyle = ST_AMBIENT;
static int8_t sProgDeg[4] = { 0, 3, 4, 0 };
static int sProgPos = 3, sProgLoop = PROG_LOOPS - 1, sProgId = -1, sBassPat = 1;
static bool sNewProg = true;

#define NOTE_RING 96
static NoteEv sRing[NOTE_RING];
static uint16_t sRingW = 0, sRingR = 0;

static uint32_t sLastNote[8];

static void pushNote(int part, int note, float vel, uint32_t len, uint32_t delay = 0) {
  if (part >= 0 && part < 8 && vel > 0) sLastNote[part] = plat_ms() + delay;
  NoteEv &e = sRing[sRingW % NOTE_RING];
  e.t = plat_ms() + delay; e.part = (uint8_t)part; e.note = (uint8_t)note;
  e.vel = (uint8_t)(vel * 127.0f + 0.5f); e.lenMs = (uint16_t)(len > 65000 ? 65000 : len);
  sRingW++;
  if ((uint16_t)(sRingW - sRingR) > NOTE_RING) sRingR = sRingW - NOTE_RING;
}

static inline float P(int id) { return Params::live(id); }
static inline int PI_(int id) { return Params::ilive(id); }

static int scaleNote(int deg) {
  int oct = deg >= 0 ? deg / 7 : -((-deg + 6) / 7);
  int d = deg - oct * 7;
  return oct * 12 + MODES[S.mode][d];
}
static int regBase(int m) { return m + S.root - (S.root > 6 ? 12 : 0); }
static int droneNote(int root) { int n = 48 + root; if (n > 54) n -= 12; return n; }

static void setEvent(const char *fmt, const char *a = "", const char *b = "") {
  snprintf(S.lastEvent, sizeof(S.lastEvent), fmt, a, b);
  S.lastEventMs = plat_ms();
  plat_logf("auto: %s", S.lastEvent);
}

static float humanVel(float lo, float hi) {
  float h = P(P_HUMAN);
  float mid = 0.5f * (lo + hi), half = 0.5f * (hi - lo) * (0.3f + 0.7f * h);
  return R.range(mid - half, mid + half);
}
static uint32_t humanDelay() { return (uint32_t)(R.uni() * 25.0f * P(P_HUMAN)); }

// Note echo: replay the note on the tempo grid, each repeat quieter. Costs voices, not memory.
static void echoNote(int part, int n, float vel, uint32_t len, uint32_t delay0) {
  if (!Sound::noteEcho()) return;
  float lvl = P(P_ECHO_LVL);
  if (lvl <= 0.001f) return;
  int which = PI_(P_ECHO_PARTS);   // 0 arp, 1 bells, 2 both
  if ((part == PART_ARP && which == 1) || (part == PART_BELL && which == 0)) return;
  uint32_t gap = (uint32_t)(sStepMs * PI_(P_ECHO_STEPS));
  if (len > gap * 19 / 20) len = gap * 19 / 20;   // a note-off is matched by note number: keep repeats from cutting each other
  float v = vel * lvl;
  for (int k = 1; k <= 4 && v >= 0.06f; k++) {
    Sound::note(part, (float)n, v, len, delay0 + gap * k);
    pushNote(part, n, v, len, delay0 + gap * k);
    v *= P(P_ECHO_FB);
  }
}

// ---------------------------------------------------------------- harmony
static int chordPick() {
  int tot = 0;
  for (int i = 0; i < 7; i++) tot += PI_(P_CW0 + i);
  if (tot <= 0) return 0;
  int r = R.below(tot);
  for (int i = 0; i < 7; i++) { r -= PI_(P_CW0 + i); if (r < 0) return i; }
  return 0;
}

static void buildArpPool() {
  int cd[3] = { S.chordDeg % 7, (S.chordDeg + 2) % 7, (S.chordDeg + 4) % 7 };
  sArpN = 0;
  int octs = PI_(P_ARP_OCT);
  for (int o = 0; o < octs; o++) for (int k = 0; k < 3; k++) sArpPool[sArpN++] = cd[k] + 7 * o;
  for (int i = 1; i < sArpN; i++) for (int j = i; j > 0 && sArpPool[j] < sArpPool[j - 1]; j--) { int t = sArpPool[j]; sArpPool[j] = sArpPool[j - 1]; sArpPool[j - 1] = t; }
  if (sArpPos >= sArpN) sArpPos = sArpN - 1;
  if (sArpPos < 0) sArpPos = 0;
}

// the pad plays S.chordDeg (released first)
static void padChord(float velLo, float velHi, uint32_t strumMax) {
  Sound::allOff(PART_PAD);
  for (int i = 0; i < S.nPad; i++) pushNote(PART_PAD, S.padNotes[i], 0, 0);
  static const int OFFS3579[4] = { 2, 4, 6, 8 };            // lo-fi: rootless, with the ninth (the bass has the root)
  static const int OFFS1357[4] = { 0, 2, 4, 6 };
  const bool ninth = sStyle == ST_LOFI && R.chance(0.5f);
  const int *OFFS = ninth ? OFFS3579 : OFFS1357;
  S.nPad = ninth || R.chance(P(P_PAD_FOUR)) ? 4 : 3;
  uint32_t strum = 0;
  for (int k = 0; k < S.nPad; k++) {
    int n = PI_(P_PAD_BASE) + S.root + scaleNote(S.chordDeg + OFFS[k]);
    S.padNotes[k] = n;
    float v = humanVel(velLo, velHi);
    if (Params::on(P_PAD_ON)) { Sound::note(PART_PAD, (float)n, v, 0, strum); pushNote(PART_PAD, n, v, 0, strum); }
    strum += 10 + (uint32_t)(R.uni() * strumMax * P(P_HUMAN));
  }
}

static void newChord() {   // ambient style
  S.root = PI_(P_KEY) % 12;
  S.mode = PI_(P_MODE) % 6;
  sLastKey = PI_(P_KEY) % 12; sLastMode = PI_(P_MODE) % 6;
  Sound::setDroneRoot(droneNote(S.root));
  int prev = S.chordDeg;
  S.chordDeg = chordPick();
  if (S.chordDeg == prev) S.chordDeg = chordPick();   // a second draw makes repeats rarer, not impossible
  padChord(0.62f, 0.8f, 90);
  buildArpPool();
}

// ---------------------------------------------------------------- melody
static void arpStep(float lenSteps) {
  if (!Params::on(P_ARP_ON) || sArpN == 0) return;
  if (!R.chance(P(P_ARP_DENS))) return;
  int d = PI_(P_ARP_DIR);
  if (d == 0) { if (++sArpPos >= sArpN) sArpPos = 0; }
  else if (d == 1) { if (--sArpPos < 0) sArpPos = sArpN - 1; }
  else if (d == 2) {
    sArpPos += sArpDir;
    if (sArpPos >= sArpN - 1) { sArpPos = sArpN - 1; sArpDir = -1; }
    else if (sArpPos <= 0) { sArpPos = 0; sArpDir = 1; }
  } else sArpPos = R.below(sArpN);
  if (R.chance(P(P_ARP_JUMP))) sArpPos = R.below(sArpN);
  int n = regBase(PI_(P_ARP_BASE)) + scaleNote(sArpPool[sArpPos]);
  float v = humanVel(0.5f, 0.9f);
  if (sStyle != ST_AMBIENT && (S.step % 4) == 0) v = v < 0.85f ? v + 0.12f : 0.97f;   // the beat's downbeats lean in
  uint32_t len = (uint32_t)(sStepMs * sArpDiv * lenSteps * R.range(0.8f, 1.2f));
  uint32_t gap = (uint32_t)(sStepMs * PI_(P_ECHO_STEPS));
  if (Sound::noteEcho() && P(P_ECHO_LVL) > 0.001f && PI_(P_ECHO_PARTS) != 1 && len > gap * 19 / 20) len = gap * 19 / 20;
  uint32_t dl = sStyle == ST_AMBIENT ? humanDelay() : sSwingMs;   // beat styles stay on the (swung) grid
  n += 12 * sArpOct;
  if (sArpRatchet > 1) {                                     // glitch: k hits inside this step, fading
    const int k = sArpRatchet;
    const uint32_t sub = (uint32_t)(sStepMs / k);
    for (int i = 0; i < k; i++) {
      Sound::note(PART_ARP, (float)n, v, sub * 8 / 10, dl + sub * i);
      pushNote(PART_ARP, n, v, sub * 8 / 10, dl + sub * i);
      v *= 0.82f;
    }
    sArpRatchet = 1; sArpOct = 0;
    return;
  }
  sArpOct = 0;
  Sound::note(PART_ARP, (float)n, v, len, dl);
  pushNote(PART_ARP, n, v, len, dl);
  echoNote(PART_ARP, n, v, len, dl);
}

// glitch hop: a chime chopped into a stutter (the same note 4-8 times at 1/32 or 1/64, fading), or a single chime
static void glitchBell(float g) {
  if (!Params::on(P_BELL_ON) || !R.chance(P(P_BELL_DENS) * 2.0f)) return;
  int span = PI_(P_BELL_SPAN);
  int n = regBase(PI_(P_BELL_BASE)) + scaleNote(R.below(span < 1 ? 1 : span));
  float v = humanVel(0.5f, 0.85f);
  if (R.chance(0.35f * g)) {
    const int k = 4 + R.below(5);
    const uint32_t sub = (uint32_t)(sStepMs / (R.chance(0.5f) ? 2 : 4));
    for (int i = 0; i < k; i++) { Sound::note(PART_BELL, (float)n, v, sub * 7 / 10, sSwingMs + sub * i); pushNote(PART_BELL, n, v, sub * 7 / 10, sSwingMs + sub * i); v *= 0.86f; }
    return;
  }
  uint32_t len = (uint32_t)(P(P_BELL_DECAY) * 1000.0f);
  Sound::note(PART_BELL, (float)n, v, len, sSwingMs);
  pushNote(PART_BELL, n, v, len, sSwingMs);
  echoNote(PART_BELL, n, v, len, sSwingMs);
}

static void bell(bool force) {
  if (!force && (!Params::on(P_BELL_ON) || !R.chance(P(P_BELL_DENS)))) return;
  int span = PI_(P_BELL_SPAN);
  int n = regBase(PI_(P_BELL_BASE)) + scaleNote(R.below(span < 1 ? 1 : span));
  float v = force ? 0.95f : humanVel(0.45f, 0.85f);
  uint32_t len = (uint32_t)(P(P_BELL_DECAY) * 1000.0f);
  uint32_t dl = force ? 0 : humanDelay();
  Sound::note(PART_BELL, (float)n, v, len, dl);
  pushNote(PART_BELL, n, v, len, dl);
  echoNote(PART_BELL, n, v, len, dl);
}

// ---------------------------------------------------------------- the beat styles
static float energy() { return P(P_ENERGY); }

static int pickByEnergy(const uint8_t *pool, int n, int avoid, int busy) {
  int w[8], sum = 0;
  for (int i = 0; i < n && i < 8; i++) {
    int eT = 100 - (3 * abs(busy - (int)BASS[pool[i]].energy)) / 2;
    if (eT < 0) eT = 0;
    w[i] = (pool[i] == avoid && n > 1) ? 0 : 200 + 4 * eT;
    sum += w[i];
  }
  int r = R.below(sum);
  for (int i = 0; i < n && i < 8; i++) { if (r < w[i]) return pool[i]; r -= w[i]; }
  return pool[0];
}

// --- Adventure lead: the arcade's motif generator. A section is the 8 bars of a progression (4 chords, twice).
// Motif A on odd bars, motif B on even bars, a cadence in bar 8; motifs are chord-relative scale degrees, so each
// bar follows its chord. Sections go THEME THEME CONTRAST THEME, and a new theme comes every fourth section.
#define MEL_HOLD -100
#define MEL_REST -101
struct Motif { int8_t d[16]; };
static Motif sTheme[2], sContrast[2], sCad;
static uint8_t sSection = 0;
static bool sHaveTheme = false;
static const char *const RHY[] = {
  "x---x-x-x---x---", "x--x--x-x---x-x-", "x-----x-x-x-x---", "x---x---x-x-x-x-",
  "x-x-x---x-----..", "x---x-x-x-x-x---", "x--x--x-x-x-x---", "x.x.x---x---x-x-" };
static const char *const RHY_EPIC[] = {
  "x-------x---x---", "x-----x-x-------", "x---x---x-------", "x-------x-x-x---", "x-----x-x---x---", "x--x----x-------" };
static const char *const CAD[] = { "x---x---x-------", "x-x-x---x-------", "x--x--x-x-------" };
static int8_t snapChord(int deg) {                       // the nearest chord tone (0, 2, 4, 7 ...)
  int o = deg >= 0 ? deg / 7 : -((-deg + 6) / 7), r = deg - 7 * o;
  static const int8_t near[7] = { 0, 0, 2, 2, 4, 4, 7 };
  return (int8_t)(7 * o + near[r]);
}
static void makeMotif(Motif &m, bool rising, int start) {
  const char *r = sStyle == ST_EPIC ? RHY_EPIC[R.below(sizeof(RHY_EPIC) / sizeof(RHY_EPIC[0]))]
                                    : RHY[R.below(sizeof(RHY) / sizeof(RHY[0]))];
  int deg = start;
  for (int i = 0; i < 16; i++) {
    if (r[i] == '-') { m.d[i] = MEL_HOLD; continue; }
    if (r[i] == '.') { m.d[i] = MEL_REST; continue; }
    if (i > 0) {
      int step = R.below(5) - 2;                          // -2 .. +2 scale steps
      if (step == 0) step = rising ? 1 : -1;
      if (R.below(100) < 60) step = (rising ? 1 : -1) * abs(step);   // lean up (A) or down (B)
      if (i == 8 && R.below(100) < 25) step = rising ? 3 : -3;        // a heroic leap on beat 3
      deg += step;
    }
    if (deg > 9) deg -= 3;
    if (deg < -3) deg += 3;
    if (i == 0 || i == 8) deg = snapChord(deg);         // strong beats on chord tones
    m.d[i] = (int8_t)deg;
  }
}
static void makeCadence(Motif &m) {
  const char *r = CAD[R.below(sizeof(CAD) / sizeof(CAD[0]))];
  static const int8_t path[3][3] = { { 4, 2, 0 }, { 2, 1, 0 }, { 4, 3, 2 } };
  const int8_t *pp = path[R.below(3)];
  int k = 0;
  for (int i = 0; i < 16; i++) {
    if (r[i] == '-') { m.d[i] = MEL_HOLD; continue; }
    if (r[i] == '.') { m.d[i] = MEL_REST; continue; }
    m.d[i] = (int8_t)(k < 2 ? pp[k] : 0); k++;          // down to the root, held
    if (r[i + 1 < 16 ? i + 1 : 15] != '-' && i >= 8) m.d[i] = 0;
  }
}
static void advNewSection() {
  const int form = sSection % 4;
  if (!sHaveTheme || (form == 0 && sSection > 0 && R.below(100) < 70)) {
    int s0 = R.below(3) * 2;                              // start on the root, 3rd or 5th
    makeMotif(sTheme[0], true, s0);
    makeMotif(sTheme[1], false, snapChord(s0 + 2));
    sHaveTheme = true;
  }
  if (form == 2) { makeMotif(sContrast[0], false, 4); makeMotif(sContrast[1], true, 2); }
  makeCadence(sCad);
  sSection++;
}
static void advLead(int s, int bar) {
  if (!Params::on(P_BELL_ON)) return;
  if (sStyle == ST_EPIC && sSection <= 1) return;          // epic: the first section is the drums and strings alone
  const int form = (sSection + 3) % 4;                     // (advNewSection already counted this one)
  const Motif *mm = (form == 2) ? sContrast : sTheme;
  const Motif &m = (bar == 7) ? sCad : mm[(bar & 1) ? 1 : 0];
  const int d = m.d[s];
  if (d == MEL_HOLD || d == MEL_REST || R.below(100) >= 97) return;
  int len = 1; while (s + len < 16 && m.d[s + len] == MEL_HOLD) len++;
  int note = regBase(72) + scaleNote(S.chordDeg + d);
  if (bar == 7 && s >= 8) note = regBase(72) + scaleNote(d);   // the cadence ends on the key
  const int lo = sStyle == ST_EPIC ? 58 : LEAD_LO, hi = sStyle == ST_EPIC ? 77 : LEAD_HI;   // the horn sits lower
  while (note > hi) note -= 12;
  while (note < lo) note += 12;
  const float vel = (s == 0) ? 0.88f : ((s % 4) == 0 ? 0.76f : 0.63f);
  uint32_t ms = (uint32_t)(sStepMs * len * 0.9f);
  Sound::note(PART_BELL, (float)note, vel, ms, 0);
  pushNote(PART_BELL, note, vel, ms);
}

// --- drums
static void hit(int role, float vel, int pitch = 0, uint32_t delay = 0) {
  delay += sSwingMs;
  int n = Sound::drum(role, vel, delay, pitch);
  if (role != DR_HAT && role != DR_SHAKER) pushNote(PART_DRUMS, n, vel, 120, delay);   // hats would flood the note roll
}
static void drumStep(int s, int bar) {
  const float e = energy();
  switch (sStyle) {
    case ST_ADVENTURE: {   // the arcade's march, with fills at the end of bars 4 and 8
      const bool fill = (bar == 7 && s >= 12) || (bar == 3 && s >= 14);
      const bool gallop = sBassPat == 10;
      if (fill) { hit(DR_SNARE, 0.55f + 0.1f * (s - 12)); if (s == 15) hit(DR_KICK, 0.8f); return; }
      if (s == 0 || s == 8 || (gallop && (s == 3 || s == 11)) || (s == 14 && R.below(100) < 35)) hit(DR_KICK, s == 0 ? 1.0f : 0.8f);
      if (s == 4 || s == 12) hit(DR_SNARE, s == 12 ? 0.9f : 0.8f);
      if ((s & 1) == 0) hit(s == 6 && (bar & 1) ? DR_OPEN : DR_HAT, (s % 4 == 2) ? 0.9f : 0.6f);
      break;
    }
    case ST_GROOVE: {      // (the arcade's groove had no drums; this is a light house kit if you switch them on)
      if (s % 4 == 0) hit(DR_KICK, s == 0 ? 1.0f : 0.85f);
      if (s == 4 || s == 12) hit(DR_CLAP, 0.75f);
      if (s % 4 == 2) hit(DR_OPEN, 0.55f);
      if ((s & 1) && e > 0.55f) hit(DR_HAT, 0.3f + 0.2f * R.uni());
      if (bar == 7 && s >= 13) hit(DR_CLAP, 0.4f + 0.15f * (s - 13));
      break;
    }
    case ST_GLITCH: {      // half-time when calm, a backbeat when busy, swing; edits by beat.glitch
      const float g = P(P_BEAT_GLITCH) * (0.4f + 0.8f * e);
      if (glitchDropping()) return;                          // a drop-out: a step or two of silence
      // phrase ends (bars 4 and 8, sometimes 2 and 6): 1 snare stutter roll, 2 tape stop, 3 hat burst into a drop
      if (s == 12 && (bar == 3 || bar == 7 || ((bar & 1) && R.chance(0.35f * g)))) {
        sGlitchEdit = R.chance(g) ? 1 + R.below(3) : 0;
        static const char *const EDIT[4] = { "", "stutter roll", "tape stop", "hat burst and drop" };
        if (sGlitchEdit) plat_logf("glitch: %s", EDIT[sGlitchEdit]);
      }
      if (sGlitchEdit == 1 && s >= 12) {
        static const int RAT[4] = { 2, 3, 4, 6 };
        const int k = RAT[s - 12];
        for (int i = 0; i < k; i++) hit(DR_SNARE, 0.32f + 0.14f * (s - 12) + 0.03f * i, (s - 12) * 2 + i / 2, (uint32_t)(sStepMs * i / k));
        if (s == 15) sGlitchEdit = 0;
        return;
      }
      if (sGlitchEdit == 2 && s >= 13) { if (s == 15) sGlitchEdit = 0; return; }   // tape stop: the drums stop with the bass
      if (sGlitchEdit == 3 && s == 13) {
        for (int i = 0; i < 6; i++) hit(DR_HAT, 0.25f + 0.1f * i, i, (uint32_t)(sStepMs * i / 6));
        sGlitchDropTo = S.step + 3; sGlitchEdit = 0;         // steps 14 and 15 fall silent
        return;
      }
      static const uint16_t KICKS[4] = { 0x0441, 0x0C09, 0x4281, 0x0845 };   // 0 6 10 | 0 3 10 11 | 0 7 9 14 | 0 2 6 11
      const bool half = e < 0.45f;
      if ((KICKS[sGlitchKick & 3] >> s) & 1) hit(DR_KICK, s == 0 ? 1.0f : 0.82f);
      if (half ? s == 8 : (s == 4 || s == 12)) { hit(DR_SNARE, 0.95f); if (e > 0.6f) hit(DR_CLAP, 0.6f); }
      if ((s == 7 || s == 14 || s == 11) && R.chance(0.35f + 0.4f * e)) hit(DR_SNARE, 0.16f + 0.08f * R.uni(), 2);   // ghosts
      // hats: 16ths when busy, 8ths when calm; the off-8ths lean in; sometimes a ratchet
      if (e > 0.3f || (s & 1) == 0) {
        if (R.chance(0.18f * g)) { const int k = 2 + R.below(3); for (int i = 0; i < k; i++) hit(DR_HAT, 0.3f + 0.08f * i, 0, (uint32_t)(sStepMs * i / k)); }
        else hit(DR_HAT, (s % 4 == 2) ? 0.55f : 0.28f + 0.1f * R.uni());
      }
      if (s == 14 && R.chance(0.3f)) hit(DR_OPEN, 0.4f);
      if ((s & 1) && R.chance(0.07f * g)) hit(DR_METAL, 0.35f, 12 + R.below(13));   // a zap
      if (s == 15 && !half && R.chance(0.3f * g)) { hit(DR_KICK, 0.6f, 0, (uint32_t)(sStepMs / 2)); }   // a kick stutter into the bar
      break;
    }
    case ST_LOFI: {        // boom-bap, dusty and late: the snare sits behind the beat, hats wander, a shaker when busy
      if (sLofiStop && s > 12) return;                       // the tape is stopping
      static const uint16_t KICKS[4] = { 0x0401, 0x0481, 0x0409, 0x2401 };   // 0 10 | 0 7 10 | 0 3 10 | 0 10 13
      const uint32_t lazy = (uint32_t)(sStepMs * 0.08f);
      if ((KICKS[sLofiKick & 3] >> s) & 1) hit(DR_KICK, s == 0 ? 0.95f : 0.72f);
      if (s == 4 || s == 12) hit(DR_SNARE, 0.78f + 0.08f * R.uni(), 0, lazy);
      if ((s == 7 || s == 15) && R.chance(0.2f + 0.3f * e)) hit(DR_SNARE, 0.14f + 0.07f * R.uni(), 1, lazy);   // ghosts
      if ((s & 1) == 0) { if (R.chance(0.92f)) hit(DR_HAT, (s % 4 == 0) ? 0.48f : 0.3f + 0.08f * R.uni()); }
      else if (R.chance(0.1f + 0.45f * e)) hit(DR_HAT, 0.13f + 0.06f * R.uni());   // swung in-betweens
      if (s == 14 && (bar & 1) && R.chance(0.4f)) hit(DR_OPEN, 0.28f);
      if (e > 0.45f && (s & 3) == 2) hit(DR_SHAKER, 0.22f + 0.1f * R.uni());
      if (bar == 7 && s == 14 && R.chance(0.5f)) hit(DR_TOM, 0.4f, -3);
      break;
    }
    case ST_EPIC: {        // war drums: a boom on one, taiko answers, timpani rolls into every new section
      if (bar == 7 && s >= 8) { hit(DR_TOM, 0.35f + 0.08f * (s - 8), (s & 1) ? -2 : 0); if (s == 15) hit(DR_KICK, 1.0f); return; }
      if (bar == 3 && s >= 12) { hit(DR_TOM, 0.4f + 0.1f * (s - 12)); return; }
      if (s == 0 && (bar & 1) == 0 && e > 0.55f) hit(DR_METAL, 0.45f, -4);            // the anvil, every other bar
      if (e < 0.35f) {                                     // distant: one boom, an answer
        if (s == 0) hit(DR_KICK, 1.0f);
        if (s == 10 && R.chance(0.6f)) hit(DR_TOM, 0.55f, -5);
        break;
      }
      if (e < 0.7f) {                                      // the march to war: x--x--x-x---x-x-
        if (s == 0 || s == 8) hit(DR_KICK, s == 0 ? 1.0f : 0.8f);
        if (s == 3 || s == 6) hit(DR_TOM, 0.7f, s == 3 ? 0 : -3);
        if (s == 12 || s == 14) hit(DR_TOM, s == 12 ? 0.8f : 0.6f, s == 12 ? 2 : 0);
        if (s == 4 || s == 12) hit(DR_SNARE, 0.45f);
        break;
      }
      // battle: taiko sixteenths with 3-3-2 accents, booms on one and three
      static const uint16_t ACC = 0x4949;
      const bool acc = (ACC >> s) & 1;
      if (acc || R.chance(0.5f * e)) hit(DR_TOM, acc ? 0.85f : 0.35f + 0.1f * R.uni(), acc ? 0 : 5);
      if (s == 0 || s == 8) hit(DR_KICK, 1.0f);
      if (s == 4 || s == 12) hit(DR_SNARE, 0.6f);
      break;
    }
    case ST_INDUSTRIAL: {  // four on the floor, crushed snare and clap, metal on the offbeats
      if (bar == 7 && s >= 12) { hit(DR_TOM, 0.6f + 0.1f * (s - 12), -2 * (s - 12)); if (s == 12) hit(DR_KICK, 1.0f); return; }
      if (s % 4 == 0) hit(DR_KICK, s == 0 ? 1.0f : 0.92f);
      if ((s == 10 && R.chance(0.25f + 0.4f * e)) || (s == 15 && R.chance(0.5f * e))) hit(DR_KICK, 0.7f);
      if (s == 4 || s == 12) { hit(DR_SNARE, 0.9f); hit(DR_CLAP, 0.6f); }
      if ((s == 6 || s == 14) && R.chance(0.35f + 0.5f * e)) { static const int8_t PIT[3] = { 0, -5, 3 }; hit(DR_METAL, 0.65f + 0.2f * R.uni(), PIT[R.below(3)]); }
      if (e > 0.35f || (s & 1) == 0) hit(DR_HAT, (s % 4 == 2) ? 0.55f : 0.28f + 0.1f * R.uni());
      break;
    }
  }
}

// --- bass
static void bassStep(int s) {
  if (!Params::on(P_BASS_ON)) return;
  const BassPat &bp = BASS[sBassPat];
  const int tok = bp.n[s];
  if (tok == R_) return;
  int pc = (S.root + scaleNote(S.chordDeg)) % 12;
  int root = 36 + pc; if (root > 43) root -= 12;
  // +12: a small speaker cannot play the 30-65 Hz of the arcade's original register (its AMB_SPEAKER_TUNING)
  const int note = root + scaleNote(S.chordDeg + tok) - scaleNote(S.chordDeg) + 12;
  uint32_t len = (uint32_t)(sStepMs * 0.1f * bp.len10);
  for (int t = s + 1; t < 16; t++) {
    if (bp.n[t] == R_) continue;
    if ((bp.slide >> t) & 1) len = 0;                    // the next note slides from this one: hold it
    break;
  }
  const bool acc = (bp.acc >> s) & 1, sl = (bp.slide >> s) & 1;
  float vel = acc ? 1.0f : 0.62f + 0.18f * R.uni();
  Sound::bass((float)note, vel, len, sl, sSwingMs);
  pushNote(PART_BASS, note, vel, len ? len : (uint32_t)sStepMs, sSwingMs);
}

// glitch hop: the wobble speed follows the energy, and changes each bar (sometimes halfway through: "talking")
static void glitchWobble() {
  static const float CYC[3][3] = { { 8, 4, 8 }, { 4, 2, 8.0f / 3 }, { 2, 1, 4.0f / 3 } };   // steps per wobble
  const float e = energy();
  const int band = e < 0.35f ? 0 : e < 0.7f ? 1 : 2;
  const float steps = CYC[band][R.below(3)];
  Sound::bassWobble(1000.0f / (sStepMs * steps), 0.55f + 0.45f * e);
}
// glitch hop tape stop: the bass dives an octave over the last three steps, the drums stop (drumStep)
static void tapeStop() {
  if (!Params::on(P_BASS_ON)) return;
  int pc = (S.root + scaleNote(S.chordDeg)) % 12;
  int root = 36 + pc; if (root > 43) root -= 12;
  Sound::bass((float)(root + 12), 0.9f, (uint32_t)(sStepMs * 1.0f), false, sSwingMs);
  Sound::bass((float)root, 0.8f, (uint32_t)(sStepMs * 2.6f), true, sSwingMs + (uint32_t)(sStepMs * 0.9f), (uint32_t)(sStepMs * 2.4f));
  pushNote(PART_BASS, root, 0.8f, (uint32_t)(sStepMs * 3), sSwingMs);
}

static void newProgression() {
  S.root = PI_(P_KEY) % 12;
  S.mode = MODE_MAP[sStyle][PI_(P_MODE) % 6];
  sLastKey = PI_(P_KEY) % 12; sLastMode = PI_(P_MODE) % 6;
  Sound::setDroneRoot(droneNote(S.root));
  const bool minor = MODES[S.mode][2] == 3;
  const int8_t (*tab)[4] = sStyle == ST_ADVENTURE ? (minor ? ADV_MINOR : ADV_MAJOR)
                         : sStyle == ST_INDUSTRIAL ? IND_PROG
                         : sStyle == ST_EPIC ? (minor ? EPIC_MINOR : EPIC_MAJOR)
                         : sStyle == ST_GLITCH ? (minor ? GLITCH_MINOR : GLITCH_MAJOR)
                         : sStyle == ST_LOFI ? (minor ? LOFI_MINOR : LOFI_MAJOR) : (minor ? PROG_MINOR : PROG_MAJOR);
  int pick = R.below(6);
  if (pick == sProgId) pick = (pick + 1 + R.below(5)) % 6;
  sProgId = pick;
  for (int k = 0; k < 4; k++) sProgDeg[k] = tab[pick][k];
  const int busy = (int)(energy() * 100.0f);
  if (sStyle == ST_GROOVE) sBassPat = pickByEnergy(POOL_GROOVE, sizeof(POOL_GROOVE), sBassPat, busy);
  else if (sStyle == ST_ADVENTURE) { sBassPat = pickByEnergy(POOL_ADV, sizeof(POOL_ADV), sBassPat, busy); advNewSection(); }
  else if (sStyle == ST_EPIC) { sBassPat = pickByEnergy(POOL_EPIC, sizeof(POOL_EPIC), sBassPat, busy); advNewSection(); }
  else if (sStyle == ST_GLITCH) { sBassPat = pickByEnergy(POOL_GLITCH, sizeof(POOL_GLITCH), sBassPat, busy); sGlitchKick = R.below(4); }
  else if (sStyle == ST_LOFI) { sBassPat = pickByEnergy(POOL_LOFI, sizeof(POOL_LOFI), sBassPat, busy); sLofiKick = R.below(4); }
  else sBassPat = pickByEnergy(POOL_IND, sizeof(POOL_IND), sBassPat, busy);
  char key[8], mode[16];
  Params::label(P_KEY, S.root, key, sizeof(key));
  Params::label(P_MODE, S.mode, mode, sizeof(mode));
  plat_logf("%s: %s %s, chords %d-%d-%d-%d, bass %s", STYLE_NAMES[sStyle], key, mode,
            sProgDeg[0] + 1, sProgDeg[1] + 1, sProgDeg[2] + 1, sProgDeg[3] + 1, BASS[sBassPat].name);
}

static void beatBar() {
  bool fresh = false;
  if (sNewProg) { sProgPos = 0; sProgLoop = 0; fresh = true; sNewProg = false; }
  else if (++sProgPos >= 4) {
    sProgPos = 0;
    if (++sProgLoop >= PROG_LOOPS) { sProgLoop = 0; fresh = true; }
  }
  if (fresh) newProgression();
  const int prev = S.chordDeg;
  S.chordDeg = sProgDeg[sProgPos];
  // a repeated chord keeps ringing (fewer pad voices busy, and it sounds held rather than re-struck)
  if (sStyle == ST_LOFI) padChord(0.5f, 0.68f, 70);          // the Rhodes fades, so every bar is played again
  else if (fresh || S.chordDeg != prev || S.nPad == 0) padChord(0.55f, 0.7f, 30);
  buildArpPool();
}

static bool glitchDropping() { return (int32_t)(S.step - sGlitchDropTo) < 0 && sGlitchDropTo - S.step <= 3; }

static void beatStep() {
  const int s = (int)(S.step % 16);
  if (s == 0) beatBar();
  const int bar = sProgLoop * 4 + sProgPos;
  const float e = energy();
  sSwingMs = (s & 1) ? (uint32_t)(P(P_BEAT_SWING) * sStepMs) : 0;
  if (s == 0) sGlitchEdit = 0;                               // an edit never outlives its bar (drums switched off mid-edit)
  if (sStyle == ST_GLITCH) {
    const float g = P(P_BEAT_GLITCH) * (0.4f + 0.8f * e);
    if (s == 0 || (s == 8 && R.chance(0.4f))) glitchWobble();
    if (sGlitchEdit == 2 && s == 13) tapeStop();
    else if (!(sGlitchEdit == 2 && s > 13) && !glitchDropping()) bassStep(s);
    if (R.chance(0.2f * g)) sArpRatchet = 2 + R.below(2);
    if (R.chance(0.12f * g)) sArpOct = R.chance(0.7f) ? 1 : 2;
  } else if (sStyle == ST_LOFI) {
    if (s == 0) sLofiStop = false;
    // now and then the tape stops at the end of a phrase (as often as beat.glitch says): everything winds down
    // over the last bar's last beat, the notes are cleared, and the next bar starts at speed
    if (s == 12 && bar == 7 && R.chance(0.5f * P(P_BEAT_GLITCH))) {
      Sound::tapeStop((uint32_t)fmaxf(200.0f, 4.0f * sStepMs - 330.0f), 0);
      sLofiStop = true;
      plat_logf("lo-fi: tape stop");
    }
    if (sLofiStop && s == 14) {
      Sound::allOff(PART_PAD); Sound::allOff(PART_ARP); Sound::allOff(PART_BELL); Sound::allOff(PART_BASS);
      for (int i = 0; i < S.nPad; i++) pushNote(PART_PAD, S.padNotes[i], 0, 0);
      S.nPad = 0;
    }
    if (!(sLofiStop && s > 12)) bassStep(s);
    if (s == 10 && !sLofiStop && R.chance(0.25f + 0.35f * e)) padChord(0.3f, 0.42f, 40);   // a comp on the "and"
  } else bassStep(s);
  // arpeggio: groove 8ths (16ths when busy), adventure 16ths (8ths when calm), industrial follows arp.rate
  if (sStyle == ST_GROOVE) sArpDiv = e > 0.75f ? 1 : 2;
  else if (sStyle == ST_ADVENTURE) sArpDiv = e < 0.3f ? 2 : 1;
  else if (sStyle == ST_EPIC) sArpDiv = e < 0.5f ? 2 : 1;   // the harp: 8ths, 16ths in battle
  else if (sStyle == ST_GLITCH) sArpDiv = e < 0.35f ? 2 : 1;
  else if (sStyle == ST_LOFI) sArpDiv = 2;                 // a guitar noodling in swung 8ths
  else sArpDiv = ARP_DIVS[PI_(P_ARP_RATE) % 6];
  if (S.step % sArpDiv == 0 && !(sStyle == ST_GLITCH && (glitchDropping() || (sGlitchEdit == 2 && s > 13)))
      && !(sLofiStop && s > 12)) arpStep(P(P_ARP_LEN));
  sArpRatchet = 1; sArpOct = 0;
  if (sStyle == ST_ADVENTURE || sStyle == ST_EPIC) advLead(s, bar);
  else if (sStyle == ST_GLITCH) { if (s & 1) glitchBell(P(P_BEAT_GLITCH) * (0.4f + 0.8f * e)); }
  else if (sStyle == ST_GROOVE) { if (R.chance(0.5f)) bell(false); }
  else if (sStyle == ST_LOFI) { if ((s & 3) == 2 && !sLofiStop && R.chance(0.35f)) bell(false); }   // a music box
  else if (s & 1) bell(false);                             // industrial: the anvil only off the beat
  if (Params::on(P_DRUM_ON)) drumStep(s, bar);
}

static void styleSwitch(int st) {
  Sound::panic();
  for (int i = 0; i < S.nPad; i++) pushNote(PART_PAD, S.padNotes[i], 0, 0);
  S.nPad = 0;
  sStyle = st;
  S.step = 0;
  sNewProg = true;
  sRechord = true;
  sHaveTheme = false; sSection = 0;
  sAmbStop = 0; sLofiStop = false;
  plat_logf("style %s", STYLE_NAMES[st]);
}

static float currentBpm() {   // tempo.all scales every style (0.7.7)
  if (sStyle == ST_AMBIENT) return P(P_TEMPO) * P(P_TEMPO_ALL);
  return P(P_BEAT_TEMPO) * P(P_TEMPO_ALL) * (1.0f + TEMPO_SWING[sStyle] * (2.0f * energy() - 1.0f));
}

// ---------------------------------------------------------------- autoplay events
static void scheduleEvent(uint32_t now) {
  S.nextEventMs = now + (uint32_t)(P(P_AUTO_EVERY) * R.range(0.5f, 1.5f) * 1000.0f);
}

static const int RON[PART_COUNT] = { P_DRN_ON, P_PAD_ON, P_ARP_ON, P_BELL_ON, P_AIR_ON, P_BASS_ON, P_DRUM_ON };

static void autoEvent(uint32_t now) {
  char a[24], b[24];
  const bool beat = sStyle != ST_AMBIENT;
  for (int tries = 0; tries < 6; tries++) {
    int kind = R.below(9);   // 0-1 chord, 2-3 key/mode, 4-5 sound, 6-7 rest, 8 flurry
    if (kind <= 1) {
      if (beat) { sNewProg = true; setEvent("new progression"); }
      else { sRechord = true; setEvent("new chord"); }
      return;
    }
    if (kind <= 3) {
      if (!Params::on(P_AUTO_KEYS)) continue;
      int key = PI_(P_KEY), mode = PI_(P_MODE);
      int how = R.below(4);
      if (how == 0) { Params::set(P_KEY, (float)((key + 7) % 12)); }                 // up a fifth
      else if (how == 1) { Params::set(P_KEY, (float)((key + 5) % 12)); }            // down a fifth
      else {                                                                         // one step brighter or darker
        int m = mode + (how == 2 ? 1 : -1);
        if (m < 0) m = 1;
        if (m > 5) m = 4;
        Params::set(P_MODE, (float)m);
      }
      // live values follow base on the next modulation pass; the conductor re-chords when it sees the change
      Params::label(P_KEY, (int)Params::base(P_KEY), a, sizeof(a));
      Params::label(P_MODE, (int)Params::base(P_MODE), b, sizeof(b));
      setEvent("key %s %s", a, b);
      return;
    }
    if (kind <= 5) {
      if (beat || !Params::on(P_AUTO_SNDS)) continue;     // beat styles keep their palette's sounds
      static const int SND[5] = { P_DRN_SND, P_PAD_SND, P_ARP_SND, P_BELL_SND, P_AIR_SND };
      int pi = R.below(5), id = SND[pi];
      int n = AMB_SND_COUNT[pi];
      int cur = (int)Params::base(id);
      int nx = (cur + 1 + R.below(n - 1)) % n;
      Params::set(id, (float)nx);
      Params::label(id, nx, b, sizeof(b));
      setEvent("%s sound %s", Sound::partName(pi), b);
      return;
    }
    if (kind <= 7) {
      if (!Params::on(P_AUTO_THIN) || S.restingPart >= 0) continue;
      static const int RP_AMB[3] = { PART_ARP, PART_BELL, PART_PAD };
      static const int RP_BEAT[5] = { PART_ARP, PART_BELL, PART_PAD, PART_DRUMS, PART_BASS };
      int part = beat ? RP_BEAT[R.below(5)] : RP_AMB[R.below(3)];
      if (!Params::on(RON[part])) continue;
      Params::set(RON[part], 0);
      S.restingPart = part;
      S.restUntil = now + (uint32_t)(R.range(beat ? 15 : 25, beat ? 45 : 80) * 1000.0f);
      setEvent(part == PART_DRUMS ? "%s rest (breakdown)" : "%s rests", Sound::partName(part));
      return;
    }
    if (sStyle == ST_ADVENTURE || sStyle == ST_EPIC) continue;   // the bell part is the lead there
    // flurry: a handful of bells
    int n = 3 + R.below(4);
    uint32_t t = 0;
    for (int i = 0; i < n; i++) {
      int span = PI_(P_BELL_SPAN);
      int nn = regBase(PI_(P_BELL_BASE)) + scaleNote(R.below(span < 1 ? 1 : span));
      float v = R.range(0.35f, 0.75f);
      Sound::note(PART_BELL, (float)nn, v, (uint32_t)(P(P_BELL_DECAY) * 1000.0f), t);
      pushNote(PART_BELL, nn, v, (uint32_t)(P(P_BELL_DECAY) * 1000.0f), t);
      t += beat ? (uint32_t)sStepMs * (1 + R.below(2)) : 120 + R.below(400);
    }
    setEvent("bell flurry");
    return;
  }
}

static void endRest() {
  if (S.restingPart < 0) return;
  Params::set(RON[S.restingPart], 1);
  setEvent("%s back", Sound::partName(S.restingPart));
  S.restingPart = -1;
}

static bool applyPalette(int i) {
  if (i < 0 || i >= NUM_PALETTES) return false;
  for (unsigned k = 0; k < sizeof(PAL_OWNED) / sizeof(PAL_OWNED[0]); k++) Params::set(PAL_OWNED[k], PDEF[PAL_OWNED[k]].def);
  char buf[512];
  strncpy(buf, PALETTES[i].set, sizeof(buf) - 1); buf[sizeof(buf) - 1] = 0;
  for (char *tok = strtok(buf, ";"); tok; tok = strtok(nullptr, ";")) {
    char *sp = strchr(tok, ' ');
    if (!sp) continue;
    *sp = 0;
    int id = Params::find(tok);
    if (id >= 0) Params::set(id, (float)atof(sp + 1));
    else plat_logf("palette %s: unknown setting %s", PALETTES[i].name, tok);
  }
  S.restingPart = -1;                                       // a palette decides which parts play
  S.palette = i;
  return true;
}

// ---------------------------------------------------------------- public
namespace Conductor {

const State &state() { return S; }
const char *paletteName(int i) { return (i >= 0 && i < NUM_PALETTES) ? PALETTES[i].name : "?"; }
const char *paletteSettings(int i) { return (i >= 0 && i < NUM_PALETTES) ? PALETTES[i].set : ""; }
int paletteCount() { return NUM_PALETTES; }
uint32_t lastNoteMs(int part) { return (part >= 0 && part < 8) ? sLastNote[part] : 0; }

int currentPalette() {
  static float want[P_COUNT];
  for (int i = 0; i < NUM_PALETTES; i++) {
    for (unsigned k = 0; k < sizeof(PAL_OWNED) / sizeof(PAL_OWNED[0]); k++) want[PAL_OWNED[k]] = PDEF[PAL_OWNED[k]].def;
    bool ok = true;
    const char *p = PALETTES[i].set;
    char name[24];
    while (*p && ok) {
      const char *sp = strchr(p, ' ');
      const char *semi = strchr(p, ';');
      if (!sp) break;
      size_t n = (size_t)(sp - p); if (n >= sizeof(name)) n = sizeof(name) - 1;
      memcpy(name, p, n); name[n] = 0;
      int id = Params::find(name);
      if (id >= 0) want[id] = (float)atof(sp + 1);
      if (!semi) break;
      p = semi + 1;
    }
    for (unsigned k = 0; k < sizeof(PAL_OWNED) / sizeof(PAL_OWNED[0]) && ok; k++) {
      int id = PAL_OWNED[k];
      if (Mod::routedBy(id) >= 0) continue;                // moved by a route: not part of the match
      if (fabsf(Params::base(id) - want[id]) > 1e-3f * (1.0f + fabsf(want[id]))) ok = false;
    }
    if (ok) return i;
  }
  return -1;
}
int paletteOwnedCount() { return (int)(sizeof(PAL_OWNED) / sizeof(PAL_OWNED[0])); }
int paletteOwned(int i) { return PAL_OWNED[i]; }
const char *bassName() { return sStyle == ST_AMBIENT ? "" : BASS[sBassPat].name; }

int currentPalette();

void begin(uint32_t seed, uint32_t now) {
  memset(&S, 0, sizeof(S));
  S.seed = seed;
  S.restingPart = -1;
  S.chordDeg = -1;
  S.palette = currentPalette();
  sAmbStop = 0; sAmbNextEdit = now + 8000;
  R.seed(seed);
  sArpPos = 0; sArpDir = 1;
  S.root = PI_(P_KEY) % 12; S.mode = PI_(P_MODE) % 6;
  Sound::setDroneRoot(droneNote(S.root));
  sNextStep = now + 1500;                 // let the drone breathe in first
  sStyle = PI_(P_STYLE) % ST_COUNT;
  sNewProg = true; sProgId = -1; sHaveTheme = false; sSection = 0;
  sStepMs = 15000.0f / currentBpm();
  S.step = 0;
  scheduleEvent(now);
  snprintf(S.lastEvent, sizeof(S.lastEvent), "start");
  S.lastEventMs = now;
}

// ---------------------------------------------------------------- ambient glitch (0.7.6)
static bool ambGlitchOn() { return Params::on(P_DRUM_ON) || Params::on(P_BASS_ON); }   // the RHYTHM switch

// the arp's current note rolled over 4 steps: 2, 3, 4 then 6 hits a step, getting louder
static void ambArpRoll() {
  if (!Params::on(P_ARP_ON) || sArpN == 0) return;
  const int n = regBase(PI_(P_ARP_BASE)) + scaleNote(sArpPool[sArpPos < sArpN ? sArpPos : 0]);
  static const int RAT[4] = { 2, 3, 4, 6 };
  int hits = 0;
  for (int j = 0; j < 4; j++) for (int i = 0; i < RAT[j]; i++) {
    const uint32_t dl = (uint32_t)(sStepMs * j + sStepMs * i / RAT[j]);
    const float v = 0.3f + 0.04f * hits++;
    const uint32_t len = (uint32_t)(sStepMs / RAT[j] * 0.7f);
    Sound::note(PART_ARP, (float)n, v, len, dl); pushNote(PART_ARP, n, v, len, dl);
  }
  sAmbArpQuietTo = S.step + 4;
}
// a chime chopped into a stutter: 4-8 repeats at 1/32 or 1/64, fading
static void ambBellStutter() {
  if (!Params::on(P_BELL_ON)) return;
  int span = PI_(P_BELL_SPAN);
  int n = regBase(PI_(P_BELL_BASE)) + scaleNote(R.below(span < 1 ? 1 : span));
  float v = humanVel(0.55f, 0.85f);
  const int k = 4 + R.below(5);
  const uint32_t sub = (uint32_t)(sStepMs / (R.chance(0.5f) ? 2 : 4));
  for (int i = 0; i < k; i++) { Sound::note(PART_BELL, (float)n, v, sub * 7 / 10, sub * i); pushNote(PART_BELL, n, v, sub * 7 / 10, sub * i); v *= 0.86f; }
}
// the pad chord chopped into 8 or 12 short gates, then held again
static void ambPadChop() {
  if (!Params::on(P_PAD_ON) || S.nPad == 0) return;
  Sound::allOff(PART_PAD);
  const int k = R.chance(0.5f) ? 8 : 12;
  const uint32_t sub = (uint32_t)(sStepMs / (k == 8 ? 2 : 3));
  for (int i = 0; i <= k; i++) for (int p = 0; p < S.nPad; p++) {
    const int n = S.padNotes[p];
    const uint32_t len = i < k ? sub / 2 : 0;           // the last one is held: the chord carries on
    const float v = 0.55f + 0.15f * R.uni();
    Sound::note(PART_PAD, (float)n, v, len, sub * i); pushNote(PART_PAD, n, v, len, sub * i);
  }
}
// returns true while a tape stop holds the music
static bool ambientGlitch(uint32_t now) {
  if (sAmbStop) {
    if (sAmbStop == 1 && (int32_t)(now - sAmbStopAt) >= 0) {           // the tape has stopped: clear the notes
      Sound::allOff(PART_PAD); Sound::allOff(PART_ARP); Sound::allOff(PART_BELL);
      for (int i = 0; i < S.nPad; i++) pushNote(PART_PAD, S.padNotes[i], 0, 0);
      S.nPad = 0; sAmbStop = 2;
    }
    if ((int32_t)(now - sAmbResumeAt) >= 0) { sAmbStop = 0; sRechord = true; return false; }   // and off again, on a new chord
    return true;
  }
  const int forced = sAmbForce; sAmbForce = 0;
  if (!forced && !ambGlitchOn()) return false;
  const float g = P(P_BEAT_GLITCH);
  if (R.chance(0.18f * g)) sArpRatchet = 2 + R.below(2);              // ratchets: an arp note repeats in its step
  if (R.chance(0.08f * g)) sArpOct = 1;
  if (!forced && ((int32_t)(now - sAmbNextEdit) < 0 || !R.chance(0.03f * g))) return false;
  sAmbNextEdit = now + 8000;                                           // at least 8 s between edits
  const int k = R.below(100);
  static const char *const EDIT[4] = { "arp roll", "bell stutter", "pad chop", "tape stop" };
  const int kind = forced ? forced - 1 : k < 35 ? 0 : k < 60 ? 1 : k < 82 ? 2 : 3;
  plat_logf("glitch: %s", EDIT[kind]);
  if (kind == 0) ambArpRoll();
  else if (kind == 1) ambBellStutter();
  else if (kind == 2) ambPadChop();
  else {
    const uint32_t down = 700 + R.below(500), hold = 400 + R.below(500);
    Sound::tapeStop(down, hold);
    sAmbStop = 1; sAmbStopAt = now + down; sAmbResumeAt = now + down + hold + 250;
    return true;
  }
  return false;
}

void tick(uint32_t now) {
  // a key or mode change (from anyone): ambient re-chords straight away, the beat styles start a new progression
  // at the next bar
  if (PI_(P_KEY) % 12 != sLastKey || PI_(P_MODE) % 6 != sLastMode) {
    if (S.step > 0) { if (sStyle == ST_AMBIENT) sRechord = true; else sNewProg = true; }
    sLastKey = PI_(P_KEY) % 12; sLastMode = PI_(P_MODE) % 6;
  }
  // the user (or anything else) switching a resting part back on ends the rest
  if (S.restingPart >= 0) {
    if (Params::base(RON[S.restingPart]) >= 0.5f) S.restingPart = -1;
    else if ((int32_t)(now - S.restUntil) >= 0) endRest();
  }
  if (Params::on(P_AUTO_ON)) {
    if ((int32_t)(now - S.nextEventMs) >= 0) { autoEvent(now); scheduleEvent(now); }
  } else scheduleEvent(now);

  int guard = 0;
  while ((int32_t)(now - sNextStep) >= 0 && guard++ < 4) {
    int st = PI_(P_STYLE) % ST_COUNT;
    if (st != sStyle) styleSwitch(st);
    S.bpm = currentBpm();
    sStepMs = 15000.0f / S.bpm;
    Sound::setTempo(S.bpm);                          // the audio echo keeps time with it
    if (sStyle == ST_AMBIENT) {
      sArpDiv = ARP_DIVS[PI_(P_ARP_RATE) % 6];
      if (!ambientGlitch(sNextStep)) {               // false: a tape stop is under way, nothing new starts
        int chordLen = PI_(P_CHORD_LEN);
        if (sRechord || S.step % chordLen == 0) {
          newChord();
          if (sRechord) S.step = (S.step / chordLen) * chordLen;   // the chord clock starts again
          sRechord = false;
        }
        if (S.step % sArpDiv == 0 && (int32_t)(S.step - sAmbArpQuietTo) >= 0) arpStep(P(P_ARP_LEN));
        sArpRatchet = 1; sArpOct = 0;
        bell(false);
      }
    } else beatStep();
    S.step++;
    sNextStep += (uint32_t)sStepMs;
  }
  if ((int32_t)(now - sNextStep) > 2000) sNextStep = now + (uint32_t)sStepMs;   // after a stall, don't race to catch up
  S.style = sStyle;
  S.bar = sStyle == ST_AMBIENT ? -1 : sProgLoop * 4 + sProgPos;
}

bool act(const char *name, int arg) {
  if (!strcmp(name, "chord")) { if (sStyle == ST_AMBIENT) sRechord = true; else sNewProg = true; return true; }
  if (!strcmp(name, "bell")) { bell(true); return true; }
  if (!strcmp(name, "glitch")) {
    if (sStyle != ST_AMBIENT || sAmbStop) return false;
    sAmbForce = arg + 1;
    return true;
  }
  if (!strcmp(name, "event")) { autoEvent(plat_ms()); scheduleEvent(plat_ms()); return true; }
  if (!strcmp(name, "palette")) {
    if (!applyPalette(arg)) return false;
    setEvent("palette %s", PALETTES[arg].name);
    return true;
  }
  if (!strcmp(name, "newpiece") || !strcmp(name, "restart")) {
    uint32_t seed = !strcmp(name, "restart") ? S.seed : (plat_entropy() % 99999) + 1;
    if (!strcmp(name, "newpiece") && arg > 0) seed = (uint32_t)arg;
    Sound::panic();
    for (int i = 0; i < S.nPad; i++) pushNote(PART_PAD, S.padNotes[i], 0, 0);
    begin(seed, plat_ms());
    Mod::reseed(seed);
    sNextStep = plat_ms() + 300;
    setEvent(!strcmp(name, "restart") ? "restart" : "new piece");
    return true;
  }
  if (!strcmp(name, "panic")) {
    Sound::panic();
    for (int i = 0; i < S.nPad; i++) pushNote(PART_PAD, S.padNotes[i], 0, 0);
    S.nPad = 0;
    return true;
  }
  return false;
}

int takeNotes(NoteEv *out, int max) {
  int n = 0;
  while (sRingR != sRingW && n < max) out[n++] = sRing[(sRingR++) % NOTE_RING];
  return n;
}

}  // namespace Conductor
