#ifndef SWING_DETECTOR_H
#define SWING_DETECTOR_H
#include <stdint.h>
/* Euclidean high-pass acceleration; tune these values, then rebuild. */
#define SWING_HIGH_MG 800
#define SWING_LOW_MG 250
#define SWING_COOLDOWN_MS 700U
#define SWING_QUIET_MS 250U
#define SWING_WARMUP_MS 500U
typedef struct {
  int32_t gravity[3]; /* Q8 mg, low-pass alpha=1/16 (~0.3 s at 52 Hz). */
  uint32_t start, last_event, quiet_since;
  uint8_t initialized, armed, quiet;
} SwingDetector;
static inline int Swing_Update(SwingDetector *s, const int16_t xyz[3], uint32_t ms)
{
  int64_t energy = 0;
  if (!s->initialized) {
    for (int i=0;i<3;i++) s->gravity[i]=(int32_t)xyz[i]*256;
    s->start=ms; s->initialized=1; s->armed=0; s->quiet=0;
    s->last_event=ms;
    return 0;
  }
  for (int i=0;i<3;i++) {
    int32_t delta=(int32_t)xyz[i]*256-s->gravity[i];
    int32_t dynamic=delta/256;
    energy+=(int64_t)dynamic*dynamic;
    s->gravity[i]+=delta/16;
  }
  if (energy <= (int64_t)SWING_LOW_MG*SWING_LOW_MG) {
    if (!s->quiet) { s->quiet=1; s->quiet_since=ms; }
    if ((uint32_t)(ms-s->quiet_since)>=SWING_QUIET_MS &&
        (uint32_t)(ms-s->start)>=SWING_WARMUP_MS &&
        (uint32_t)(ms-s->last_event)>=SWING_COOLDOWN_MS) s->armed=1;
  } else s->quiet=0;
  if (s->armed && energy >= (int64_t)SWING_HIGH_MG*SWING_HIGH_MG) {
    s->armed=0; s->last_event=ms; s->quiet=0; return 1;
  }
  return 0;
}
#endif
