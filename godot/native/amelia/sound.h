// sound.h - the five parts as AMY synths, plus effects and levels.
// Everything AMY hears goes through here, as wire messages (the same text you can type after "amy" in the console).
#pragma once
#include <stdint.h>

enum Part : uint8_t { PART_DRONE, PART_PAD, PART_ARP, PART_BELL, PART_AIR, PART_BASS, PART_DRUMS, PART_COUNT };
enum DrumRole : uint8_t { DR_KICK, DR_SNARE, DR_CLAP, DR_HAT, DR_OPEN, DR_TOM, DR_METAL, DR_SHAKER, DR_COUNT };

namespace Sound {
  void  begin();                          // set up every part and the effects (AMY must be running)
  void  rebuild(bool lite);               // set everything up again (after AMY's overload reset)
  void  tick(uint32_t nowMs);             // fades, drone movement, parameter changes -> AMY (call 20-50 Hz)
  void  note(int part, float note, float vel, uint32_t lenMs, uint32_t delayMs);   // lenMs 0 = held
  void  noteOff(int part, float note);
  // bass: one voice; a slide glides from the previous note (303 style), an accent opens the filter further
  void  bass(float note, float vel, uint32_t lenMs, bool slide, uint32_t delayMs, uint32_t glideMs = 70);
  void  bassWobble(float hz, float depth);   // the Wobble bass's filter LFO (ignored by the other bass sounds)
  // tape stop: AMY's global pitch bend falls like a stopping tape over downMs (to about -5 octaves), stays down for
  // holdMs, then spins back up in 250 ms. Every oscillator follows (the effects' tails do not).
  void  tapeStop(uint32_t downMs, uint32_t holdMs);
  void  setTempo(float bpm);                  // the tempo playing now (styles, energy, tempo.all): the audio echo follows it
  int   drum(int role, float vel, uint32_t delayMs, int pitch = 0);   // returns the note used (for the note roll)
  void  allOff(int part);
  void  setDroneRoot(int midiNote);       // the drone glides there
  int   droneRoot();
  void  panic();                          // all notes off, effects tails kept
  bool  lite();
  int   reverbState();                    // 1 running, 0 not checked yet, -1 no memory (switched off, not retried)
  int   echoState();                      // audio echo: 1 running, 0 off, -1 refused (no memory), -2 note echo instead
  bool  noteEcho();                       // true: the conductor plays the echo as repeated notes
  float partGain(int p);                  // current fade x level, 0..1.5
  const char *partName(int p);
  void  setTrace(bool on);                // echo every AMY message to the console
  void  send(const char *wire);           // raw wire message (console "amy ...")
  void  shape(int synth, int what, float v);
  void  shapeReset();                          // Desktop Pests: everything back to as designed   // Desktop Pests: per-part envelope/filter adjustments (see sound.cpp)
  uint32_t messagesSent();
  // AMY's bus hook: mono sum (MONO_OUT) + look-ahead peak limiter (one block, 5.8 ms). Runs on AMY's render task.
  void  postBus(uint16_t bus, void *buf, uint16_t len);   // buf = AMY SAMPLEs, L block then R block
  float limiterDb();                      // gain reduction in the last status period (0 = not limiting, -6 = 6 dB down)
}
