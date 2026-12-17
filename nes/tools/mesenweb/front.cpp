// The browser's side of Mesen's libretro core (nes/web/index.html): one console, linked in
// statically, driven a frame at a time from JavaScript.  Picture: Mesen's XRGB8888 handed on
// as RGBA bytes (256 x 240, or wider through an NTSC filter).  Sound: 16-bit stereo,
// gathered between calls to nes_audio_take.  Two standard controllers, each one byte of RETRO_DEVICE_ID_JOYPAD
// bits.  nes_var sets one of the core's options (mesen_ntsc_filter ...) for the next frame.
// Mesen's own libretro.cpp is compiled in here (its console is a static of that file: the
// work RAM is read through it), so the archive's copy of it is never linked.
#include "libretro.cpp"
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <map>
#include <string>
#include <emscripten/emscripten.h>

extern "C" {
static uint32_t frame[1024 * 480];
static int fw = 256, fh = 240, frames = 0;
static int16_t audio[2 * 16384];
static int audioN = 0;
static uint16_t pads[4];
static std::map<std::string, std::string> vars;
static bool varsChanged = false;
static char sysDir[] = "/nes", saveDir[] = "/nes/saves";

static void logOut(enum retro_log_level level, const char *fmt, ...) {
  if(level < RETRO_LOG_WARN) return;
  va_list ap; va_start(ap, fmt); vfprintf(stderr, fmt, ap); va_end(ap);
}

static bool env(unsigned cmd, void *data) {
  switch(cmd) {
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((retro_log_callback *)data)->log = logOut; return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY: *(const char **)data = sysDir; return true;
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char **)data = saveDir; return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: return *(retro_pixel_format *)data == RETRO_PIXEL_FORMAT_XRGB8888;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
      retro_variable *v = (retro_variable *)data;
      auto it = vars.find(v->key);
      v->value = it == vars.end() ? nullptr : it->second.c_str();
      return it != vars.end();
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool *)data = varsChanged; varsChanged = false; return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES: case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS: case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
    case RETRO_ENVIRONMENT_SET_GEOMETRY: case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
      return true;
    default: return false;
  }
}

static void video(const void *data, unsigned w, unsigned h, size_t pitch) {
  if(!data) return;
  if(w > 1024) w = 1024;
  if(h > 480) h = 480;
  for(unsigned y = 0; y < h; y++) {   // (to RGBA's bytes in memory: an ImageData's own order)
    const uint32_t *s = (const uint32_t *)((const uint8_t *)data + y * pitch);
    uint32_t *d = frame + y * w;
    for(unsigned x = 0; x < w; x++) { uint32_t v = s[x]; d[x] = 0xFF000000 | (v & 0xFF) << 16 | (v & 0xFF00) | (v >> 16 & 0xFF); }
  }
  fw = w; fh = h; frames++;
}
static size_t audioBatch(const int16_t *data, size_t n) {
  size_t room = 16384 - audioN, k = n < room ? n : room;
  memcpy(audio + 2 * audioN, data, k * 4);
  audioN += k;
  return n;   // (what does not fit is dropped: the page takes it every frame)
}
static void audioOne(int16_t l, int16_t r) { int16_t s[2] = {l, r}; audioBatch(s, 1); }
static void inputPoll() {}
static int16_t inputState(unsigned port, unsigned device, unsigned index, unsigned id) {
  if(port >= 4) return 0;
  return id < 16 ? (pads[port] >> id) & 1 : 0;
}

EMSCRIPTEN_KEEPALIVE void nes_var(const char *key, const char *value) { vars[key] = value; varsChanged = true; }
EMSCRIPTEN_KEEPALIVE int nes_init(int sampleRate) {
  static char rate[16];
  snprintf(rate, sizeof rate, "%d", sampleRate);
  vars["mesen_audio_sample_rate"] = rate;
  vars["mesen_region"] = "NTSC";
  retro_set_environment(env);
  retro_init();   // (before the rest: Mesen's renderer and mixer are made here)
  retro_set_video_refresh(video);
  retro_set_audio_sample(audioOne);
  retro_set_audio_sample_batch(audioBatch);
  retro_set_input_poll(inputPoll);
  retro_set_input_state(inputState);
  return 1;
}
EMSCRIPTEN_KEEPALIVE int nes_load(const uint8_t *data, int size) {
  retro_game_info g = {"/nes/fsub.nes", data, (size_t)size, nullptr};
  if(!retro_load_game(&g)) return 0;
  retro_set_controller_port_device(0, RETRO_DEVICE_JOYPAD);
  retro_set_controller_port_device(1, RETRO_DEVICE_JOYPAD);
  return 1;
}
EMSCRIPTEN_KEEPALIVE void nes_unload() { retro_unload_game(); }
EMSCRIPTEN_KEEPALIVE void nes_reset() { retro_reset(); }
EMSCRIPTEN_KEEPALIVE void nes_pad(int port, int bits) { if(port >= 0 && port < 4) pads[port] = bits; }
EMSCRIPTEN_KEEPALIVE void nes_frame() { retro_run(); }
EMSCRIPTEN_KEEPALIVE uint32_t *nes_fb() { return frame; }
EMSCRIPTEN_KEEPALIVE int nes_fb_w() { return fw; }
EMSCRIPTEN_KEEPALIVE int nes_fb_h() { return fh; }
EMSCRIPTEN_KEEPALIVE int nes_frames() { return frames; }
EMSCRIPTEN_KEEPALIVE int16_t *nes_audio() { return audio; }
EMSCRIPTEN_KEEPALIVE int nes_audio_take() { int n = audioN; audioN = 0; return n; }
// The console's 2 KB, and the cartridge's work RAM (every bank of it), to read where the game is.
EMSCRIPTEN_KEEPALIVE uint8_t *nes_ram() { return (uint8_t *)retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM); }
EMSCRIPTEN_KEEPALIVE uint8_t *nes_wram() { return _console->GetMapper()->GetWorkRam(); }
EMSCRIPTEN_KEEPALIVE int nes_wram_size() { return _console->GetMapper()->GetMemorySize(DebugMemoryType::WorkRam); }
EMSCRIPTEN_KEEPALIVE uint8_t *nes_sram() { return _console->GetMapper()->GetSaveRam(); }
EMSCRIPTEN_KEEPALIVE int nes_sram_size() { return _console->GetMapper()->GetMemorySize(DebugMemoryType::SaveRam); }
}
