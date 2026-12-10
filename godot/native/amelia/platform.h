// platform.h - the few things the portable code needs from the board.
// Implemented in AmbientAMY.ino for the ESP32 and in hosttest/ for the desktop test build.
#pragma once
#include <stdint.h>
#include <stddef.h>

uint32_t plat_ms();                        // AMY's clock (milliseconds of audio played)
void     plat_out(const char *line);       // one line to the serial port
void     plat_logf(const char *fmt, ...);  // human-readable log line ("# " prefixed)
uint32_t plat_entropy();                   // a random 32-bit number for seeding
bool     plat_store(const char *text);     // save the settings text (NVS on the ESP32)
bool     plat_fetch(char *buf, size_t len);// load it back; false if nothing saved
size_t   plat_free_heap();                 // bytes free
size_t   plat_largest_block();             // largest allocatable block
size_t   plat_min_free_heap();             // lowest free heap since boot
size_t   plat_delay_free();                // memory for delay lines (PSRAM if the board has it)
size_t   plat_delay_largest();
float    plat_block_rate();                // audio blocks per second delivered (I2S paces this to about 172)
void     plat_reboot();
