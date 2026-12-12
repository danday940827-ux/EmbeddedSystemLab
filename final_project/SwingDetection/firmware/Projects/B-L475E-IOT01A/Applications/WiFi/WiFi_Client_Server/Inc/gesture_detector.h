#ifndef GESTURE_DETECTOR_H
#define GESTURE_DETECTOR_H
#include <stdint.h>
#include <string.h>
#include <limits.h>

/* OR V2: gyro rules from gesture_study_v1; acceleration rules from acceleration_study_v1.
 * Right hand, board face up, USB to the left. Units below are mdps and ms.
 * Fixed idle bias reproduces the evaluated rule; no silent online adaptation. */
#define GESTURE_TRIGGER_MDPS 90000L
#define GESTURE_PEAK_MDPS 80000L
#define GESTURE_QUIET_MDPS 25000L
#define GESTURE_WINDOW_MS 200U
#ifndef GESTURE_DEDUP_PEAK_ENABLED
#define GESTURE_DEDUP_PEAK_ENABLED 1 /* Reject an already accepted peak timestamp only. */
#endif
#ifndef GESTURE_RECOVERY_ENABLED
#define GESTURE_RECOVERY_ENABLED 0 /* TEMP TEST: 1 restores cooldown + quiet recovery. */
#endif
#define GESTURE_COOLDOWN_MS 250U /* From onset; retain rebound protection. */
#define GESTURE_QUIET_SAMPLES 4U /* ~77 ms at 52 Hz, after decision. */
#define GESTURE_DOMINANCE_PERCENT 55U
#define GESTURE_PRE_SAMPLES 8U
#define GESTURE_DIRECTION_MG 150L
#define GESTURE_DIRECTION_EARLY_MS 60U
#ifndef GESTURE_DIRECTION_POST_ONSET_ONLY
#define GESTURE_DIRECTION_POST_ONSET_ONLY 0 /* Experimental: replay regressed; keep baseline by default. */
#endif
#define GESTURE_ACCEL_CLIP_MG 7800L
#define GESTURE_GYRO_CLIP_MDPS 1120000L
#define GESTURE_ACCEL_TRIGGER_MG 500L
#define GESTURE_ACCEL_PEAK_MG 600L
#define GESTURE_ACCEL_QUIET_MG 150L
#define GESTURE_BIAS_X_MDPS 2520L
#define GESTURE_BIAS_Y_MDPS (-3955L)
#define GESTURE_BIAS_Z_MDPS (-875L)

typedef enum {
  GESTURE_NONE=0, GESTURE_DON=1, GESTURE_KA=2, GESTURE_UNKNOWN=3
} GestureKind;
/* Peak diagnostic reason: 1 accepted, 2 opposite lobe, 3 lockout, 4 timeout. */
typedef struct {
  uint32_t onset_ms,peak_ms;
  int32_t peak_mdps,opposite_mdps;
  uint8_t reason,axis;
} PeakTrace;

typedef struct {
  PeakTrace peak_traces[3];
  uint8_t peak_trace_count;
  GestureKind kind;
  uint32_t onset_ms, decision_ms, peak_ms;
  GestureKind gyro_kind, accel_kind;
  uint8_t trigger_mask; /* 1: gyro, 2: accel, 3: both at candidate start */
  int8_t direction_sign[3];
  uint8_t cancel_reason, candidate_cancelled; /* bit 1: accel clip; bit 2: gyro clip */
  uint8_t direction_ok; /* boolean final direction gate */
  uint8_t duplicate_peak;
  uint8_t started, gap_cancelled; /* Telemetry only; no decision-rule changes. */
} GestureDecision;
typedef struct {
  int32_t history[GESTURE_PRE_SAMPLES][3], accel_history[GESTURE_PRE_SAMPLES][3], gravity_q8[3];
  uint32_t history_ms[GESTURE_PRE_SAMPLES];
  uint8_t history_count, quiet, above, accel_above, armed, capturing, have_trigger, have_sample, have_gravity, trigger_mask;
  int8_t down_sign,left_sign,early_sign[3];
  uint8_t early_count[3];
  int64_t energy[3], accel_energy[3];
  int32_t accel_peak[3];
  uint32_t accel_peak_ms[3];
  int32_t positive_peak[3];
  uint32_t peak_ms[3], onset_ms, last_trigger_ms, last_sample_ms;
  uint32_t last_accepted_peak_ms;
  uint8_t have_accepted_peak;
} GestureDetector;

static inline const char *Gesture_Name(GestureKind kind) {
  return kind==GESTURE_DON ? "DON" : kind==GESTURE_KA ? "KA" :
         kind==GESTURE_UNKNOWN ? "UNKNOWN" : "NONE";
}
static inline void Gesture_Reset(GestureDetector *s) {
  memset(s,0,sizeof(*s));
}
static inline void Gesture_Accumulate(GestureDetector *s,const int32_t *g,const int32_t *a,uint32_t ms) {
  for (unsigned axis=0;axis<3;axis++) {
    int32_t absolute=a[axis]<0 ? -a[axis] : a[axis];
    int32_t direction_age=(int32_t)(ms-s->onset_ms);
    if ((!GESTURE_DIRECTION_POST_ONSET_ONLY || direction_age>=0) &&
        direction_age<=(int32_t)GESTURE_DIRECTION_EARLY_MS && absolute>=GESTURE_DIRECTION_MG && s->early_count[axis]<2) {
      int8_t sign=a[axis]<0 ? -1 : 1;
      if (s->early_count[axis] && sign==s->early_sign[axis]) s->early_count[axis]++;
      else { s->early_sign[axis]=sign; s->early_count[axis]=1; }
    }
    s->accel_energy[axis]+=(int64_t)a[axis]*a[axis];
    if (absolute>s->accel_peak[axis]) { s->accel_peak[axis]=absolute; s->accel_peak_ms[axis]=ms; }
    s->energy[axis]+=(int64_t)g[axis]*g[axis];
    if (g[axis]>s->positive_peak[axis]) {
      s->positive_peak[axis]=g[axis]; s->peak_ms[axis]=ms;
    }
  }
}
static inline GestureKind Gesture_Update(GestureDetector *s,const int16_t *accel,const int32_t *raw,
                                        uint32_t ms,GestureDecision *out) {
  memset(out,0,sizeof(*out));
  /* No candidate may bridge missing samples or clipped gyro measurements. */
  if (s->have_sample && (uint32_t)(ms-s->last_sample_ms)>100U) {
    out->gap_cancelled=s->capturing; out->onset_ms=s->onset_ms;
    int8_t down=s->down_sign,left=s->left_sign; Gesture_Reset(s); s->down_sign=down; s->left_sign=left;
  }
  uint8_t clipping=0;
  for (unsigned axis=0;axis<3;axis++) {
    if (accel[axis]>=GESTURE_ACCEL_CLIP_MG || accel[axis]<=-GESTURE_ACCEL_CLIP_MG) clipping|=1U;
    if (raw[axis]>=GESTURE_GYRO_CLIP_MDPS || raw[axis]<=-GESTURE_GYRO_CLIP_MDPS) clipping|=2U;
  }
  if (clipping) {
    out->cancel_reason=clipping; out->onset_ms=s->onset_ms;
    out->candidate_cancelled=s->capturing;
    int8_t down=s->down_sign,left=s->left_sign;
    Gesture_Reset(s); s->down_sign=down; s->left_sign=left; return GESTURE_NONE;
  }
  s->last_sample_ms=ms; s->have_sample=1;
  const int32_t bias[3]={GESTURE_BIAS_X_MDPS,GESTURE_BIAS_Y_MDPS,GESTURE_BIAS_Z_MDPS};
  int32_t g[3],a[3]; int64_t magnitude2=0,accel_magnitude2=0;
  if (!s->have_gravity) {
    for (unsigned axis=0;axis<3;axis++) s->gravity_q8[axis]=(int32_t)accel[axis]*256;
    s->have_gravity=1;
  }
  for (unsigned axis=0;axis<3;axis++) {
    int32_t delta=(int32_t)accel[axis]*256-s->gravity_q8[axis];
    a[axis]=delta/256;
    s->gravity_q8[axis]+=delta/16; /* causal approximate gravity, not world-frame acceleration */
    accel_magnitude2+=(int64_t)a[axis]*a[axis];
    g[axis]=raw[axis]-bias[axis];
    magnitude2+=(int64_t)g[axis]*g[axis];
  }
  if (s->capturing) {
    Gesture_Accumulate(s,g,a,ms);
    if ((uint32_t)(ms-s->onset_ms)>=GESTURE_WINDOW_MS) {
      int64_t total=s->energy[0]+s->energy[1]+s->energy[2];
      int64_t atotal=s->accel_energy[0]+s->accel_energy[1]+s->accel_energy[2];
      GestureKind gyro=GESTURE_NONE,acc=GESTURE_NONE,kind=GESTURE_UNKNOWN;
      if (total>0 && s->energy[1]*100>=total*GESTURE_DOMINANCE_PERCENT &&
          s->positive_peak[1]>=GESTURE_PEAK_MDPS) gyro=GESTURE_DON;
      else if (total>0 && s->energy[2]*100>=total*GESTURE_DOMINANCE_PERCENT &&
               s->positive_peak[2]>=GESTURE_PEAK_MDPS) gyro=GESTURE_KA;
      if (atotal>0 && s->accel_energy[2]*100>=atotal*GESTURE_DOMINANCE_PERCENT &&
          s->accel_peak[2]>=GESTURE_ACCEL_PEAK_MG) acc=GESTURE_DON;
      else if (atotal>0 && s->accel_energy[1]*100>=atotal*GESTURE_DOMINANCE_PERCENT &&
               s->accel_peak[1]>=GESTURE_ACCEL_PEAK_MG) acc=GESTURE_KA;
      /* Either classifier can accept; conflicting confident results are rejected.
       * Accel-only translation does NOT need to pass any gyro strength gate. */
      if (gyro!=GESTURE_NONE && (acc==GESTURE_NONE || acc==gyro)) kind=gyro;
      else if (acc!=GESTURE_NONE && gyro==GESTURE_NONE) kind=acc;
      uint8_t direction_ok=0;
      if (kind==GESTURE_DON) direction_ok=s->down_sign && s->early_count[2]>=2 && s->early_sign[2]==s->down_sign;
      if (kind==GESTURE_KA) direction_ok=s->left_sign && s->early_count[1]>=2 && s->early_sign[1]==s->left_sign;
      if (!direction_ok) kind=GESTURE_UNKNOWN; /* Mandatory for BOTH OR paths. */
      uint32_t peak=ms;
      if (kind==GESTURE_DON || kind==GESTURE_KA) {
        unsigned gi=kind==GESTURE_DON ? 1U : 2U;
        unsigned ai=kind==GESTURE_DON ? 2U : 1U;
        peak=acc==kind ? s->accel_peak_ms[ai] : s->peak_ms[gi];
      }
      if (kind==GESTURE_DON || kind==GESTURE_KA) {
#if GESTURE_DEDUP_PEAK_ENABLED
        if (s->have_accepted_peak && peak==s->last_accepted_peak_ms) {
          kind=GESTURE_UNKNOWN; out->duplicate_peak=1;
        } else
#endif
        { s->last_accepted_peak_ms=peak; s->have_accepted_peak=1; }
      }
      out->kind=kind; out->onset_ms=s->onset_ms; out->decision_ms=ms; out->peak_ms=peak;
      for (unsigned axis=0;axis<3;axis++) out->direction_sign[axis]=s->early_count[axis]>=2 ? s->early_sign[axis] : 0;
      out->direction_ok=direction_ok;
      out->gyro_kind=gyro; out->accel_kind=acc; out->trigger_mask=s->trigger_mask;
      s->capturing=s->armed=s->quiet=s->above=s->accel_above=0;
    }
  } else {
    if (magnitude2<(int64_t)GESTURE_QUIET_MDPS*GESTURE_QUIET_MDPS &&
        accel_magnitude2<(int64_t)GESTURE_ACCEL_QUIET_MG*GESTURE_ACCEL_QUIET_MG) {
      if (s->quiet<255) s->quiet++;
    } else s->quiet=0;
#if GESTURE_RECOVERY_ENABLED
    if (s->quiet>=GESTURE_QUIET_SAMPLES &&
        (!s->have_trigger || (uint32_t)(ms-s->last_trigger_ms)>=GESTURE_COOLDOWN_MS)) s->armed=1;
#else
    s->armed=1; /* No cooldown or quiet gate; still one active 200 ms candidate. */
#endif
    if (magnitude2>=(int64_t)GESTURE_TRIGGER_MDPS*GESTURE_TRIGGER_MDPS) {
      if (s->above<2) s->above++;
    } else s->above=0;
    if (accel_magnitude2>=(int64_t)GESTURE_ACCEL_TRIGGER_MG*GESTURE_ACCEL_TRIGGER_MG) {
      if (s->accel_above<2) s->accel_above++;
    } else s->accel_above=0;
    if (s->armed && (s->above>=2 || s->accel_above>=2)) {
      s->trigger_mask=(s->above>=2 ? 1U : 0U)|(s->accel_above>=2 ? 2U : 0U);
      s->onset_ms=s->last_trigger_ms=ms; s->have_trigger=s->capturing=1;
      out->started=1; out->onset_ms=ms; out->trigger_mask=s->trigger_mask;
      s->armed=s->quiet=s->above=s->accel_above=0;
      memset(s->early_count,0,sizeof(s->early_count));
      memset(s->early_sign,0,sizeof(s->early_sign));
      for (unsigned axis=0;axis<3;axis++) { s->energy[axis]=s->accel_energy[axis]=0; s->accel_peak[axis]=0; s->positive_peak[axis]=INT32_MIN; }
      for (unsigned i=0;i<s->history_count;i++) Gesture_Accumulate(s,s->history[i],s->accel_history[i],s->history_ms[i]);
      Gesture_Accumulate(s,g,a,ms);
    }
  }
  if (s->history_count==GESTURE_PRE_SAMPLES) {
    memmove(s->history,s->history+1,(GESTURE_PRE_SAMPLES-1)*sizeof(s->history[0]));
    memmove(s->accel_history,s->accel_history+1,(GESTURE_PRE_SAMPLES-1)*sizeof(s->accel_history[0]));
    memmove(s->history_ms,s->history_ms+1,(GESTURE_PRE_SAMPLES-1)*sizeof(s->history_ms[0]));
    s->history_count=GESTURE_PRE_SAMPLES-1;
  }
  memcpy(s->history[s->history_count],g,sizeof(g));
  memcpy(s->accel_history[s->history_count],a,sizeof(a));
  s->history_ms[s->history_count++]=ms;
  return out->kind;
}
#endif
