// conductor.h - the generative player: harmony, chords, arpeggio, bells, bass, drums, and the autoplay events.
// Styles: Ambient (slow chords) and three beat styles after the arcade's ambient engine: Groove, Adventure, Industrial.
// Musical logic follows the Ambient Machine Studio engine (chord weights, arpeggio pool, bell sparkle);
// the notes themselves are played by AMY through sound.h.
#pragma once
#include <stdint.h>

struct NoteEv { uint32_t t; uint8_t part; uint8_t note; uint8_t vel; uint16_t lenMs; };   // vel 0 = note off

namespace Conductor {
  void begin(uint32_t seed, uint32_t nowMs);
  void tick(uint32_t nowMs);                 // call every loop pass
  bool act(const char *name, int arg);       // chord, bell, palette N, newpiece, restart, event, panic
  int  takeNotes(NoteEv *out, int max);      // notes since the last call (for the panel's note roll)

  struct State {
    int root, mode, chordDeg;
    int padNotes[4], nPad;
    float bpm;
    uint32_t step, seed;
    uint32_t nextEventMs;
    char lastEvent[64];
    uint32_t lastEventMs;
    int restingPart; uint32_t restUntil;
    int style, bar;                          // bar 0..7 of the progression in the beat styles, -1 in ambient
    int palette;                             // last palette chosen (or matched at start), -1 = none
  };
  const State &state();
  const char *paletteName(int i);
  const char *paletteSettings(int i);        // "name value;name value;..." (what choosing it sets)
  int paletteCount();
  int paletteOwnedCount();                   // the settings every palette resets to default before its own
  int paletteOwned(int i);
  const char *bassName();                    // the bass pattern playing ("" in ambient)
  int  currentPalette();                     // the palette the current settings match, -1 if none (edited)
  uint32_t lastNoteMs(int part);             // when the part last started a note (scheduled echoes included)
}
