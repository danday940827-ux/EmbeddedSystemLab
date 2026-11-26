#ifndef GESTURE_DETECTOR_H
#define GESTURE_DETECTOR_H
#include <stdint.h>
#include <string.h>
#include <limits.h>

/* Frozen train-only parameters from gesture_study_v1/locked_parameters.json.
 * Right hand, board face up, USB to the left. Units below are mdps and ms.
 * Fixed idle bias reproduces the evaluated rule; no silent online adaptation. */
#define GESTURE_TRIGGER_MDPS 90000L
#define GESTURE_PEAK_MDPS 80000L
#define GESTURE_QUIET_MDPS 25000L
#define GESTURE_WINDOW_MS 200U
#define GESTURE_COOLDOWN_MS 350U
#define GESTURE_QUIET_SAMPLES 8U
#define GESTURE_DOMINANCE_PERCENT 55U
#define GESTURE_BIAS_X_MDPS 2520L
#define GESTURE_BIAS_Y_MDPS (-3955L)
#define GESTURE_BIAS_Z_MDPS (-875L)

typedef enum {
  GESTURE_NONE=0, GESTURE_DON=1, GESTURE_KA=2, GESTURE_UNKNOWN=3
} GestureKind;
typedef struct {
  GestureKind kind;
  uint32_t onset_ms, decision_ms, peak_ms;
} GestureDecision;
typedef struct {
  int32_t history[3][3];
  uint32_t history_ms[3];
  uint8_t history_count, quiet, above, armed, capturing, have_trigger, have_sample;
  int64_t energy[3];
  int32_t positive_peak[3];
  uint32_t peak_ms[3], onset_ms, last_trigger_ms, last_sample_ms;
} GestureDetector;

static inline const char *Gesture_Name(GestureKind kind) {
  return kind==GESTURE_DON ? "DON" : kind==GESTURE_KA ? "KA" :
         kind==GESTURE_UNKNOWN ? "UNKNOWN" : "NONE";
}
static inline void Gesture_Reset(GestureDetector *s) {
  memset(s,0,sizeof(*s));
}
static inline void Gesture_Accumulate(GestureDetector *s,const int32_t *g,uint32_t ms) {
  for (unsigned axis=0;axis<3;axis++) {
    s->energy[axis]+=(int64_t)g[axis]*g[axis];
    if (g[axis]>s->positive_peak[axis]) {
      s->positive_peak[axis]=g[axis]; s->peak_ms[axis]=ms;
    }
  }
}
static inline GestureKind Gesture_Update(GestureDetector *s,const int32_t *raw,
                                        uint32_t ms,GestureDecision *out) {
  *out=(GestureDecision){GESTURE_NONE,0,0,0};
  /* No candidate may bridge missing samples or clipped gyro measurements. */
  if (s->have_sample && (uint32_t)(ms-s->last_sample_ms)>100U) Gesture_Reset(s);
  for (unsigned axis=0;axis<3;axis++) {
    if (raw[axis]>=1120000L || raw[axis]<=-1120000L) {
      Gesture_Reset(s); return GESTURE_NONE;
    }
  }
  s->last_sample_ms=ms; s->have_sample=1;
  const int32_t bias[3]={GESTURE_BIAS_X_MDPS,GESTURE_BIAS_Y_MDPS,GESTURE_BIAS_Z_MDPS};
  int32_t g[3]; int64_t magnitude2=0;
  for (unsigned axis=0;axis<3;axis++) {
    g[axis]=raw[axis]-bias[axis];
    magnitude2+=(int64_t)g[axis]*g[axis];
  }
  if (s->capturing) {
    Gesture_Accumulate(s,g,ms);
    if ((uint32_t)(ms-s->onset_ms)>=GESTURE_WINDOW_MS) {
      int64_t total=s->energy[0]+s->energy[1]+s->energy[2];
      GestureKind kind=GESTURE_UNKNOWN;
      unsigned dominant=2;
      if (total>0 && s->energy[1]*100>=total*GESTURE_DOMINANCE_PERCENT &&
          s->positive_peak[1]>=GESTURE_PEAK_MDPS) { kind=GESTURE_DON; dominant=1; }
      else if (total>0 && s->energy[2]*100>=total*GESTURE_DOMINANCE_PERCENT &&
               s->positive_peak[2]>=GESTURE_PEAK_MDPS) kind=GESTURE_KA;
      *out=(GestureDecision){kind,s->onset_ms,ms,s->peak_ms[dominant]};
      s->capturing=s->armed=s->quiet=s->above=0;
    }
  } else {
    if (magnitude2<(int64_t)GESTURE_QUIET_MDPS*GESTURE_QUIET_MDPS) {
      if (s->quiet<255) s->quiet++;
    } else s->quiet=0;
    if (s->quiet>=GESTURE_QUIET_SAMPLES &&
        (!s->have_trigger || (uint32_t)(ms-s->last_trigger_ms)>=GESTURE_COOLDOWN_MS)) s->armed=1;
    if (magnitude2>=(int64_t)GESTURE_TRIGGER_MDPS*GESTURE_TRIGGER_MDPS) {
      if (s->above<2) s->above++;
    } else s->above=0;
    if (s->armed && s->above>=2) {
      s->onset_ms=s->last_trigger_ms=ms; s->have_trigger=s->capturing=1;
      s->armed=s->quiet=s->above=0;
      for (unsigned axis=0;axis<3;axis++) { s->energy[axis]=0; s->positive_peak[axis]=INT32_MIN; }
      for (unsigned i=0;i<s->history_count;i++) Gesture_Accumulate(s,s->history[i],s->history_ms[i]);
      Gesture_Accumulate(s,g,ms);
    }
  }
  if (s->history_count==3) {
    memmove(s->history,s->history+1,2*sizeof(s->history[0]));
    memmove(s->history_ms,s->history_ms+1,2*sizeof(s->history_ms[0]));
    s->history_count=2;
  }
  memcpy(s->history[s->history_count],g,sizeof(g));
  s->history_ms[s->history_count++]=ms;
  return out->kind;
}
#endif
