# AMELIA's music engine, for Desktop Pests

`bin/amelia.dll` (Windows) and `bin/libamelia.so` (Linux) hold the music engine of AMELIA, the ambient music
machine: the AmbientAMY firmware's portable code (`amelia/`, firmware 0.7.9, MIT) running on the AMY synthesizer
library (shorepine, MIT, version 1.2.210, `LICENSE-AMY`). `amelia_desk.cpp` is the same loop as the firmware's
desktop test, behind a small C interface that `src/Music/Amelia.cs` calls.

Changes from the firmware files: `config.h` lets the build choose `MONO_OUT` (Desktop Pests plays stereo). The
build turns on the ESP32-S3's audio echo (`ECHO_MAX_MS=1480`), as on AMELIA. `amy_stubs.c` stands in for AMY's
sound-device code: the blocks go to Godot instead.

Rebuild after changing anything here (needs gcc, and mingw-w64 for the Windows DLL): `./build.sh`. The binaries are
committed, so the project runs without a C toolchain.
