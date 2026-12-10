// modulation.h - sources and routes.
// A SOURCE is a 0..1 signal: four slow random "drifts", a "breath" sine, and six INPUTS for real controls
// (knobs, sensors) - see controls.h. A ROUTE drives one parameter from one source between two values.
// This is the panel's Mapping tab: the Studio's "room readings -> sound" idea, with drift standing in for the room.
#pragma once
#include <stdint.h>
#include "params.h"

enum SourceId : uint8_t {
  S_OFF = 0, S_DRIFT_A, S_DRIFT_B, S_DRIFT_C, S_DRIFT_D, S_BREATH,
  S_IN1, S_IN2, S_IN3, S_IN4, S_IN5, S_IN6,
  S_COUNT
};
#define NUM_INPUTS 6
#define NUM_ROUTES 8

struct Route {
  uint8_t src;     // SourceId, S_OFF = unused slot
  int16_t dest;    // ParamId
  float lo, hi;    // value when the source is 0 and 1
};

namespace Mod {
  void  reset(uint32_t seed);          // drift state, inputs and the default routes
  void  reseed(uint32_t seed);         // drift state only
  void  defaultRoutes();
  void  setRoomDefaults(bool on);      // a room sensor is fitted: the default routes listen to in1-in3 (see room.h)
  void  tick(uint32_t nowMs);          // advance drift and breath (call 10-50 times a second)
  void  apply();                       // live = base, then every route overrides its destination
  float source(int s);
  void  setInput(int n, float v);      // n = 0..5, v = 0..1 (a knob, a sensor, the panel)
  bool  inputUsed(int n);              // true once something has set this input
  bool  setRoute(int slot, int src, int dest, float lo, float hi);
  const Route &route(int slot);
  int   routedBy(int paramId);         // slot driving this parameter, or -1
  int   srcFind(const char *name);
  const char *srcName(int s);
  void  writeRoutes(LineOut out, bool onlyChanged);   // "route N src dest lo hi" lines
  bool  routesAreDefault();
}
