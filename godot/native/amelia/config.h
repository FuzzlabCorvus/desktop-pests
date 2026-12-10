// config.h - hardware and build settings for AmbientAMY
// Two boards, picked automatically by the board you compile for:
//   ESP32-S3 with PSRAM (Lonely Binary ESP32-S3 N16R8 + expansion base) - recommended. Reverb, echo and AMY's event
//     pool live in PSRAM. Arduino IDE: board "ESP32S3 Dev Module", PSRAM "OPI PSRAM", Flash Size "16MB".
//   ESP32 DevKit V1 (ESP32-WROOM-32, no PSRAM) - works, but AMY's reverb does not fit next to the engine (no reverb).
#pragma once
#if defined(__has_include)
#if __has_include("sdkconfig.h")
#include "sdkconfig.h"     // CONFIG_IDF_TARGET_* (which chip), whichever file includes this first
#endif
#endif

#define AM_NAME     "AmbientAMY"
#define AM_VERSION     "0.7.9"

// ---------------------------------------------------------------- audio pins
// Amp board labels:  BCLK = BCK = SCK,  LRC = LRCLK = WS = WSEL,  DIN = SD = SDATA = DATA (the audio data, NOT shutdown).
// Amp enable pin if you wired one (MAX98357A "SD", NS4168 "CTRL"). -1 = not wired (MAX98357A then runs by itself;
// an NS4168 board needs CTRL tied high or wired here). Held low at boot, raised once AMY is running.
// Heartbeat LED: -1 to disable. Slow blink = playing, fast = engine overloaded.
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  #define AM_BOARD "ESP32-S3"
  // Same pins as the arcade and the TVs (Lonely Binary base terminals 15 16 17 18, TK100 NS4168 amp).
  #define PIN_I2S_BCLK   15
  #define PIN_I2S_LRC    16
  #define PIN_I2S_DOUT   17
  #define PIN_AMP_ENABLE -1     // the NULLLAB NS4168 has no CTRL pin, so GPIO 18 is free (button 3)
  #define PIN_LED        -1     // the base has no plain LED (GPIO 48 drives an RGB LED on some S3 boards)
#else
  #define AM_BOARD "ESP32"
  // DevKit V1 pin labels are the GPIO numbers (D26 = GPIO 26).
  #define PIN_I2S_BCLK   26
  #define PIN_I2S_LRC    25
  #define PIN_I2S_DOUT   22
  #define PIN_AMP_ENABLE -1
  #define PIN_LED        2      // blue LED on most DevKit V1 boards
#endif
#define AMP_ON_DELAY_MS 60

// Hard volume ceiling (0..1), applied on top of the vol.max setting. Lower it if the amp or the supply can't take full
// volume, so no saved setting or panel slider can push past it.
#define VOL_CAP        1.0f

// Sum left and right before the amp. Keep 1 for a single speaker: the parts drift around the stereo field and an amp
// that only plays one channel would otherwise lose them. 0 = true stereo (two amps, or one stereo DAC).
#ifndef MONO_OUT          // Desktop Pests builds with MONO_OUT=0: stereo speakers
#define MONO_OUT       1
#endif

// ---------------------------------------------------------------- AMELIA: screen + room sensor (ESP32-S3 build)
// Lonely Binary 2.4" ST7789 (240 x 320) on the base's ribbon socket, SHT45 on I2C. Set AMELIA 0 for the bare player.
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  #define AMELIA       1
#else
  #define AMELIA       0
#endif
#define TFT_CS         10       // the base's ribbon socket (same for every LB screen size)
#define TFT_DC         2
#define TFT_RST        42
#define TFT_SCLK       12
#define TFT_MOSI       11
#define TFT_BL         41       // backlight, HIGH = on
#define TFT_ROTATION   1        // 1 landscape; 3 = landscape upside down (if the picture is flipped in the pod)
#define TFT_SPI_HZ     40000000
#define SCREEN_FPS     5
#define SCREEN_FAST_FPS 15       // the scope and the joystick readout (only that half of the screen is sent)
#define SCREEN_FAST_MAX_LOAD 0.6f   // above this AMY render load the scope drops to SCREEN_FPS (core 0 is shared)
#define PIN_I2C_SDA    38       // SHT45 + MCP23017 (SDA blue, SCL yellow, 3V3 red, GND black)
#define PIN_I2C_SCL    39
// Controls (controls.h). Every switch connects its pin to GND when closed (internal pull-ups, no resistors).
// A switch pin is either a GPIO terminal on the base, or MCP(n) = pin n of the MCP23017 expander:
//   n 0-7 = PA0-PA7 (GPA0-7), 8-15 = PB0-PB7 (GPB0-7). PA7 and PB7 are OUTPUT-ONLY on current MCP23017s (Microchip
//   datasheet rev D, 2022), so the firmware drives them low: never wire them.
#define MCP(n)         (100 + (n))
// Joystick = KY-023 / HW-504 style thumbstick, powered from 3V3 (its "+5V" pin to 3V3). X/Y are analog: GPIO only.
#define PIN_JOY_X      5        // VRx (ADC)
#define PIN_JOY_Y      6        // VRy (ADC)
#define PIN_JOY_SW     MCP(0)   // SW on the expander's PA0: screen trend / scope
#define PIN_ENC_A      13       // volume encoder (EC11) A and B: GPIO only (read in pin interrupts)
#define PIN_ENC_B      14
#define PIN_ENC_SW     MCP(1)   // push on the expander's PA1: mute on/off
#define ENC_STEP       0.025f   // volume change per detent (faster turns move further)
#define ENC_REVERSE    0        // 1 if turning clockwise lowers the volume
#define JOY_INVERT_X   0
#define JOY_INVERT_Y   0
#define JOY_DEADZONE   0.15f    // share of the way to the end that counts as resting (0.7.9: was 0.12)
#define JOY_SETTLE_POLLS 3      // polls (20 ms each) the stick must stay out of the dead zone to count as moved
// The base has 7 GPIO terminals left for switches: 4 buttons + 3 toggles, all bare wire into push-in terminals.
// 3 group toggles (followed at boot and whenever flipped): TEXTURE = drone + pad + air, MELODY = arpeggio + bells,
// RHYTHM = bass + drums. Autoplay has no toggle (on by default; the panel can change it).
#define TOG_PINS       { 7, 48, 21 }
// 4 buttons: palette -, palette +, new piece, next style
#define BTN_PINS       { 8, 9, 18, 40 }
#define MCP_ADDR       -1       // -1 = find it at boot (0x20-0x27: Seengreat/Waveshare boards default to 0x27,
                                // Adafruit to 0x20). Or set the address to skip the search.
// LED sticks: 4 x 8 WS2812 (DIYmall 8-bit sticks) chained: front, right, back, left. Needs "Adafruit NeoPixel".
#define PIN_LED_DATA   47
#define LED_COUNT      32
#define LED_MAX        70       // brightness ceiling (0-255): 32 LEDs at 70 draw ~0.5 A worst case; keep a 2 A+ supply
#define TEMP_F         1        // 1 = Fahrenheit on the screen, 0 = Celsius
// How the room maps to the music is in settings now (room.follow, room.t, room.tspan, room.h, room.hspan, room.stir,
// room.react: the Inputs tab of the panel), so it can be tuned without a new upload.
// The SHT45 reads a little high if it sits near the ESP32 or the amp; subtract that here (measure against a reference).
#define TEMP_OFFSET_C  0.0f

// ---------------------------------------------------------------- future control inputs (not used yet)
// ESP32-S3 on the Lonely Binary base, free terminals with the audio pins above:
//   AMELIA uses: 5 6 (joystick X/Y), 13 14 (encoder A/B), 38 39 (I2C: SHT45 + MCP23017), 47 (LED sticks),
//   15 16 17 (amp), 8 9 18 40 (buttons), 7 48 21 (toggles), 10 11 12 41 42 + 2 (screen). No GPIO terminal is left
//   free; spare inputs are on the expander: PA2-PA6, PB0-PB6 (PA7 and PB7 are output-only).
//   avoid: 19 20 (USB), 35-37 (PSRAM on N16R8), 0 3 45 46 (boot straps)
// DevKit V1, free with its audio pins:
//   pots / sensors (ADC1, safe with Wi-Fi):  GPIO 32 33 34 35 36(VP) 39(VN)    (34-39 are input-only, no pull-ups)
//   toggles / buttons (INPUT_PULLUP):        GPIO 4 13 14 16 17 18 19 21 23 27
//   avoid: 0 2 5 12 15 (boot straps), 1 3 (USB serial), 6-11 (flash)
// See controls.h for where they plug in.

// ---------------------------------------------------------------- engine budget (classic ESP32: ~220 KB free heap; S3: ~320 KB + PSRAM)
#define AMY_OSC_POOL     64     // AMY oscillators (the patches below use about 40)
#define PAD_VOICES        6     // pad chords overlap their release tails, so more voices than chord notes
#define ARP_VOICES        4     // note echoes share these voices
#define BELL_VOICES       3
#define DRUM_VOICES       5     // PCM drum hits (cheap: one sample oscillator each)

// Echo. Measured on the host: AMY itself ~60 KB, reverb 110 KB, chorus 5 KB, oscillators ~25 KB. That leaves no room
// on a no-PSRAM ESP32 for AMY's audio echo (a stereo power-of-two delay line: 371 ms = 128 KB, 185 ms = 64 KB).
// So by default the echo is a NOTE echo: the conductor replays arp and bell notes, quieter, on the tempo grid.
// It costs no memory and stays in tune and in time. On a board with PSRAM, AMY's audio echo can be used instead (every
// part echoes, with real feedback): the S3 build has room for 1480 ms (two 256 KB lines in PSRAM; 0.7.3), chosen with
// the echo.type setting. It is only switched on if the memory allows (ECHO_HEAP_MARGIN left over); if not, the note
// echo takes over.
#ifndef ECHO_MAX_MS
  #if defined(CONFIG_IDF_TARGET_ESP32S3)
    #define ECHO_MAX_MS  1480
  #else
    #define ECHO_MAX_MS     0
  #endif
#endif
#define ECHO_HEAP_MARGIN (40 * 1024)    // memory that must stay free after the echo line (PSRAM if the board has it)

// AMY's overload failsafe resets the engine when rendering can't keep up. When that happens the firmware rebuilds
// its voices in "lite" mode (fewer pad voices, no chorus). Smoothed render load above this also triggers lite mode.
#define LITE_LOAD        0.88f

// ---------------------------------------------------------------- serial
#define SERIAL_BAUD     115200
#define STATUS_MS        250     // status stream period when "stream on"
