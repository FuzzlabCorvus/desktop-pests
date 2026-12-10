// params.h - the parameter store.
// Every setting has a BASE value (what you set: console, panel, saved settings, autoplay events) and a LIVE value
// (base, unless a route from a drift source or a control input is driving it). The sound engine and the conductor
// only ever read live values.
#pragma once
#include <stdint.h>

enum ParamType : uint8_t { PT_F, PT_L, PT_I, PT_B, PT_E };

enum ParamId : uint8_t {
#define X(sym, ...) sym,
#include "params_table.h"
#undef X
  P_COUNT
};

struct ParamDef {
  const char *name;
  const char *group;
  uint8_t type;
  float min, max, def;
  const char *unit;
  const char *labels;
  const char *desc;
};
extern const ParamDef PDEF[P_COUNT];

typedef void (*LineOut)(const char *line);

namespace Params {
  void  resetAll();                    // every base value back to its default
  int   find(const char *name);        // index or -1
  float clampv(int id, float v);       // clamp + round for whole-number types
  bool  set(int id, float v);          // set the base value; true if it changed
  float base(int id);
  float live(int id);
  int   ilive(int id);                 // live value rounded (for PT_I / PT_E / PT_B)
  bool  on(int id);                    // live value as a switch
  bool  isDefault(int id);

  // Live values are recomputed by the modulation code, then committed here; anything that changed gets a dirty flag.
  void  beginLive();                   // live = base for every parameter
  void  setLive(int id, float v);      // a route overrides one live value
  void  commitLive();                  // compares with the last committed values, sets dirty flags
  bool  takeDirty(int id);             // read and clear one dirty flag
  void  markAllDirty();
  bool  anyBaseChangedSince(uint32_t &stamp);   // for status streaming / autosave

  // "set name value" lines for every base value that differs from its default.
  void  writeChanged(LineOut out);
  // One JSON object per parameter (for the panel).
  void  writeDefs(LineOut out);
  void  writeValues(LineOut out);      // "@V {...}" with every base and live value
  int   label(int id, int idx, char *buf, int len);   // copy enum label idx into buf
}
