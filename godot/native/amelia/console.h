// console.h - the serial command line. People and the control panel use the same commands.
// Lines the firmware prints that start with '@' are for the panel (JSON or route lines); lines starting with '#'
// are human log lines; anything else is a direct answer to a command.
#pragma once
#include <stdint.h>
#include <stddef.h>

namespace Console {
  void begin();
  void exec(const char *line);           // run one command line
  void feed(char c);                     // byte-at-a-time input from the serial port
  void tick(uint32_t nowMs);             // status stream
  void meter(const int16_t *block, int frames);   // output level from each rendered block
  bool saveSettings();
  bool loadSettings();                   // true if saved settings were applied
  void printStatus();
  void setJoyReport(void (*fn)(char *out, size_t n));   // the `joy` command (the controls live in the sketch)
}
