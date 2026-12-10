// amy_stubs.c - AMY's audio-device hooks, empty: Desktop Pests pulls finished blocks with amy_simple_fill_buffer()
// and plays them through Godot, so AMY never opens a sound device (built with AMY_NO_MINIAUDIO).
#include <stddef.h>
#include <stdint.h>
void amy_update_tasks(void) {}
void amy_platform_init(void) {}
void amy_platform_deinit(void) {}
size_t amy_i2s_write(const uint8_t *buffer, size_t nbytes) { (void)buffer; return nbytes; }
int16_t *amy_render_audio(void) { return NULL; }
void delay_ms(uint32_t ms) { (void)ms; }
