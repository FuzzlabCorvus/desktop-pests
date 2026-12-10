// params.cpp - the parameter store (see params.h)
#include "params.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

const ParamDef PDEF[P_COUNT] = {
#define X(sym, name, group, type, mn, mx, df, unit, labels, desc) { name, group, type, (float)(mn), (float)(mx), (float)(df), unit, labels, desc },
#include "params_table.h"
#undef X
};

static float sBase[P_COUNT];
static float sLive[P_COUNT];
static float sCommitted[P_COUNT];
static uint32_t sDirty[(P_COUNT + 31) / 32];
static uint32_t sBaseStamp = 1;

static inline void dirtySet(int id) { sDirty[id >> 5] |= (1u << (id & 31)); }

namespace Params {

void resetAll() {
  for (int i = 0; i < P_COUNT; i++) { sBase[i] = PDEF[i].def; sLive[i] = sBase[i]; sCommitted[i] = NAN; }
  markAllDirty();
  sBaseStamp++;
}

int find(const char *name) {
  if (!name) return -1;
  for (int i = 0; i < P_COUNT; i++) if (strcmp(PDEF[i].name, name) == 0) return i;
  return -1;
}

float clampv(int id, float v) {
  const ParamDef &d = PDEF[id];
  if (v != v) v = d.def;
  if (v < d.min) v = d.min;
  if (v > d.max) v = d.max;
  if (d.type == PT_I || d.type == PT_E) v = floorf(v + 0.5f);
  if (d.type == PT_B) v = (v >= 0.5f) ? 1.0f : 0.0f;
  return v;
}

bool set(int id, float v) {
  if (id < 0 || id >= P_COUNT) return false;
  v = clampv(id, v);
  if (v == sBase[id]) return false;
  sBase[id] = v;
  sBaseStamp++;
  return true;
}

float base(int id) { return sBase[id]; }
float live(int id) { return sLive[id]; }
int   ilive(int id) { return (int)floorf(sLive[id] + 0.5f); }
bool  on(int id) { return sLive[id] >= 0.5f; }
bool  isDefault(int id) { return fabsf(sBase[id] - PDEF[id].def) < 1e-6f; }

void beginLive() { for (int i = 0; i < P_COUNT; i++) sLive[i] = sBase[i]; }
void setLive(int id, float v) { if (id >= 0 && id < P_COUNT) sLive[id] = clampv(id, v); }

void commitLive() {
  for (int i = 0; i < P_COUNT; i++) {
    // Tiny wobbles from a slow route are not worth an AMY message.
    float a = sLive[i], b = sCommitted[i];
    float eps = (PDEF[i].type == PT_L) ? fabsf(a) * 0.002f : (PDEF[i].max - PDEF[i].min) * 0.0005f;
    if (b != b || fabsf(a - b) > eps) { sCommitted[i] = a; dirtySet(i); }
  }
}

bool takeDirty(int id) {
  uint32_t m = 1u << (id & 31);
  bool d = (sDirty[id >> 5] & m) != 0;
  sDirty[id >> 5] &= ~m;
  return d;
}

void markAllDirty() { for (unsigned k = 0; k < sizeof(sDirty) / sizeof(sDirty[0]); k++) sDirty[k] = 0xffffffffu; }

bool anyBaseChangedSince(uint32_t &stamp) {
  if (stamp == sBaseStamp) return false;
  stamp = sBaseStamp;
  return true;
}

static void fmtNum(char *buf, int len, float v) {
  if (fabsf(v - floorf(v + 0.5f)) < 1e-6f && fabsf(v) < 1e6f) snprintf(buf, len, "%d", (int)floorf(v + 0.5f));
  else snprintf(buf, len, "%.5g", (double)v);
}

void writeChanged(LineOut out) {
  char line[96], num[24];
  for (int i = 0; i < P_COUNT; i++) {
    if (isDefault(i)) continue;
    fmtNum(num, sizeof(num), sBase[i]);
    snprintf(line, sizeof(line), "set %s %s", PDEF[i].name, num);
    out(line);
  }
}

// JSON string with " and \ escaped
static int jstr(char *dst, int room, const char *s) {
  int n = 0;
  if (room < 3) return 0;
  dst[n++] = '"';
  for (; *s && n < room - 3; s++) {
    if (*s == '"' || *s == '\\') { dst[n++] = '\\'; }
    dst[n++] = *s;
  }
  dst[n++] = '"';
  dst[n] = 0;
  return n;
}

void writeDefs(LineOut out) {
  static const char *TN[] = { "num", "log", "int", "bool", "enum" };
  static char line[640];
  char a[24], b[24], c[24];
  for (int i = 0; i < P_COUNT; i++) {
    const ParamDef &d = PDEF[i];
    fmtNum(a, sizeof(a), d.min); fmtNum(b, sizeof(b), d.max); fmtNum(c, sizeof(c), d.def);
    int n = snprintf(line, sizeof(line), "@P {\"i\":%d,\"id\":\"%s\",\"g\":\"%s\",\"t\":\"%s\",\"min\":%s,\"max\":%s,\"def\":%s,\"u\":",
                     i, d.name, d.group, TN[d.type], a, b, c);
    n += jstr(line + n, sizeof(line) - n, d.unit);
    n += snprintf(line + n, sizeof(line) - n, ",\"opts\":");
    n += jstr(line + n, sizeof(line) - n, d.labels);
    n += snprintf(line + n, sizeof(line) - n, ",\"d\":");
    n += jstr(line + n, sizeof(line) - n, d.desc);
    snprintf(line + n, sizeof(line) - n, "}");
    out(line);
  }
}

void writeValues(LineOut out) {
  static char line[P_COUNT * 22 + 32];
  char num[24];
  int n = snprintf(line, sizeof(line), "@V {\"b\":[");
  for (int i = 0; i < P_COUNT && n < (int)sizeof(line) - 30; i++) {
    fmtNum(num, sizeof(num), sBase[i]);
    n += snprintf(line + n, sizeof(line) - n, "%s%s", i ? "," : "", num);
  }
  n += snprintf(line + n, sizeof(line) - n, "],\"l\":[");
  for (int i = 0; i < P_COUNT && n < (int)sizeof(line) - 30; i++) {
    fmtNum(num, sizeof(num), sLive[i]);
    n += snprintf(line + n, sizeof(line) - n, "%s%s", i ? "," : "", num);
  }
  snprintf(line + n, sizeof(line) - n, "]}");
  out(line);
}

int label(int id, int idx, char *buf, int len) {
  const char *s = PDEF[id].labels;
  buf[0] = 0;
  for (int k = 0; *s && k < idx; s++) if (*s == '|') k++;
  int n = 0;
  while (*s && *s != '|' && n < len - 1) buf[n++] = *s++;
  buf[n] = 0;
  return n;
}

}  // namespace Params
