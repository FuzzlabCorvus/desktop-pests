// room.h - the room as the music hears it (SHT45 temperature and humidity).
// Portable: the ESP32 feeds it readings from sht45.h, the desktop test feeds it a script.
//
// Three modulation inputs (see modulation.h) come from here when a sensor is present:
//   in1 WARMTH  temperature against a range room.tspan wide            (default routes: warmer = brighter pad and
//                                                                       arpeggio, a little quicker)
//   in2 DAMP    humidity against a range room.hspan wide               (default routes: damper = more reverb, more air)
//   in3 STIR    how fast the room is changing right now                 (default route: more bells; a shower, a window)
// The ranges are centred between fixed middles (room.t, room.h) and the room's own average over the last hour, by
// room.follow: at 100 % any change from the recent average is heard, whatever the season. room.react sets how fast
// warmth and damp follow the readings, room.stir how big a change counts as stirred.
#pragma once
#include <stdint.h>

#define ROOM_HIST 96            // trend points kept for the screen
#define ROOM_HIST_MS (225000u)  // one point every 3.75 min -> 6 hours

namespace Room {
  void  update(uint32_t nowMs, bool ok, float tempC, float rh);   // one reading (every couple of seconds)
  bool  present();               // a sensor has answered since boot
  bool  fresh(uint32_t nowMs);   // the sensor is still answering (fewer than 10 failed reads in a row)
  float tempC();                 // smoothed
  float rh();
  float dewC();
  float warmth();                // the three inputs, 0..1
  float centreT();               // the middles the ranges use now (room.follow mixes room.t/room.h and the hour average)
  float centreH();
  float damp();
  float stir();
  int   history(float *t, float *h, int max);   // oldest first; returns the count
  void  feedInputs();            // push warmth/damp/stir into Mod inputs 1-3 (no-op without a sensor)
}
