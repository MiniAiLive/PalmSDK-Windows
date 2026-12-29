// MiniAiLive Palm — Server Engine C API (Windows / Linux).
//
// Deliberately generic, non-descriptive symbol names (px_*). The exported symbol
// table reveals nothing about licensing: there is no "verify", "license" or
// "activate" symbol, and failures are returned as plain integer codes with no
// human-readable strings compiled in.
//
// Binding: the engine is unlocked by a license bound to this machine's code
// (see px_fingerprint). The model-decryption key is split between the binary and
// the license, so a patched check does not unlock the models.
//
// Threading: px_start/px_stop are not thread-safe against each other; px_detect/
// px_enroll/px_match are safe to call concurrently after a successful px_start.
#ifndef PALMID_SERVER_H
#define PALMID_SERVER_H

#include <stddef.h>

#if defined(_WIN32)
  #ifdef PALMID_BUILD
    #define PX_API __declspec(dllexport)
  #else
    #define PX_API __declspec(dllimport)
  #endif
#else
  #define PX_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

// ---- status codes (px_start) ----------------------------------------------
//   0   = ready
//   1..5 = license could not be accepted (format / signature / wrong machine /
//          expired / certificate) — intentionally not individually named here
//   100 = model container could not be opened
//   101 = a required model is missing from the container
//   102 = inference session could not be created
// Negative returns from other calls mean "not ready / bad arguments".

// This machine's code (e.g. "7F3A-91C0-4B2E-D5A8-6610"). Writes a NUL-terminated
// string into buf. Returns the string length, or a negative value if buf is too
// small (need >= 25). Safe to call before px_start.
PX_API int px_fingerprint(char* buf, int buf_cap);

// Start the engine. license = the license string you were issued for THIS
// machine's code; pack_path = path to models.palmpack. threads <= 0 = auto.
// Returns a status code (see above); 0 means ready.
PX_API int px_start(const char* license, const char* pack_path, int threads);

// Fill engine capabilities after a successful px_start. Any out pointer may be
// NULL. det_side = detector input side (px_detect image is det_side*det_side*3);
// features = licensed-feature bitmask; has_liveness = 1 if liveness is usable.
// Returns 0 on success, negative if not started.
PX_API int px_info(int* det_side, unsigned* features, int* has_liveness);

// Low-level detector. img = det_side*det_side*3 bytes, uint8 RGB. Writes up to
// out_cap floats of raw detector output into out. Returns the number of floats
// written, or negative on error.
PX_API int px_detect(const unsigned char* img, float* out, int out_cap);

// Enrol: turn n palm crops (each 192*192*3 uint8 RGB, concatenated) into an
// OPAQUE encrypted template. hand = "left" or "right". Writes the template into
// out and returns its length, or negative on error (out_cap too small returns
// the needed size negated). Store the bytes as-is; they hold no raw biometrics.
PX_API int px_enroll(const unsigned char* crops, int n, const char* hand,
                     unsigned char* out, int out_cap);

// Match n probe crops against a stored template. high_sec != 0 tightens the
// threshold. On success writes 5 floats to out5:
//   [0]=fused score [1]=deep score [2]=code score [3]=threshold [4]=1.0 if match
// Returns 0 on success, negative on error.
PX_API int px_match(const unsigned char* crops, int n,
                    const unsigned char* templ, int templ_len,
                    int high_sec, float out5[5]);

// ---- high-level image API (decode + detect + crop done inside the engine) --
// These take a full still image (JPEG/PNG/BMP bytes) and do everything the
// engine needs internally, so a host application never touches the CV pipeline.

// Enrol from one photo. img = encoded image bytes. hand = "left"/"right"/"" (auto).
// Writes the opaque template to out, returns its length (or -needed if out_cap too
// small). out_conf (may be NULL) receives the detector confidence. Returns -1 if
// not started, -2 if no palm was found in the image.
PX_API int px_enroll_image(const unsigned char* img, int img_len, const char* hand,
                           unsigned char* out, int out_cap, float* out_conf);

// Match one photo against a stored template. On success writes 5 floats to out5
// (fused, deep, code, threshold, match) and the detector confidence to out_conf
// (may be NULL). Returns 0 on success, -1 not started, -2 no palm, <-2 other.
PX_API int px_match_image(const unsigned char* img, int img_len,
                          const unsigned char* templ, int templ_len,
                          int high_sec, float out5[5], float* out_conf);

// Engine build version string, e.g. "3.0.0". Never fails.
PX_API const char* px_version(void);

// Release the engine.
PX_API void px_stop(void);

#ifdef __cplusplus
}
#endif

#endif  // PALMID_SERVER_H
