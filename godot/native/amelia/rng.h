// rng.h - small deterministic random generator (same seed, same piece, on the ESP32 and on the host)
#pragma once
#include <stdint.h>

struct Rng {
  uint32_t s = 0x9E3779B9u;
  void seed(uint32_t v) { s = v ? v * 2654435761u : 0x9E3779B9u; if (!s) s = 1; for (int i = 0; i < 4; i++) next(); }
  uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
  float uni() { return (next() >> 8) * (1.0f / 16777216.0f); }          // 0 <= x < 1
  int   below(int n) { return n > 0 ? (int)(uni() * n) : 0; }           // 0 .. n-1
  float range(float a, float b) { return a + (b - a) * uni(); }
  bool  chance(float p) { return uni() < p; }
};
