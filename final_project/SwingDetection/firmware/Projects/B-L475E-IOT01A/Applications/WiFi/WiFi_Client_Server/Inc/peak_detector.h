#ifndef PEAK_DETECTOR_H
#define PEAK_DETECTOR_H
#include "detector_config.h"
#include "gesture_detector.h"

#define PEAK_START_MDPS 90000L
#define PEAK_DROP_MDPS 40000L
#define PEAK_LOOKBACK_MS 400U
#define PEAK_TIMEOUT_MS 400U
#define PEAK_LOCKOUT_MS 80U
#define PEAK_RATIO_NUM SWING_PEAK_RATIO_NUM
#define PEAK_RATIO_DEN SWING_PEAK_RATIO_DEN
#define PEAK_DOMINANCE_PERCENT 55U
#define PEAK_RECENT_CAPACITY 96U /* 800 ms at 104 Hz plus margin. */

typedef struct { uint32_t ms; int32_t g[2]; } PeakSample;
typedef struct { uint32_t onset_ms,ms; int32_t height; uint8_t active; } PeakPending;
typedef struct {
  PeakSample history[3],recent[PEAK_RECENT_CAPACITY];
  PeakPending pending[2];
  int32_t valley[2];
  uint32_t last_sample_ms,last_peak_ms;
  uint8_t count,recent_start,recent_count,have_sample,have_peak;
} PeakDetector;

static inline void Peak_Reset(PeakDetector *s) { memset(s,0,sizeof(*s)); }
static inline unsigned Peak_PendingCount(const PeakDetector *s) {
  return (unsigned)s->pending[0].active+(unsigned)s->pending[1].active;
}
static inline int Peak_Dominant(const int32_t *g) {
  int64_t y=(int64_t)g[0]*g[0],z=(int64_t)g[1]*g[1],total=y+z;
  if (!total) return -1;
  int axis=y>=z ? 0 : 1;
  return (axis==0 ? y : z)*100>=total*PEAK_DOMINANCE_PERCENT ? axis : -1;
}
static inline void Peak_Trace(GestureDecision *out,const PeakPending *p,int32_t opposite,unsigned axis,unsigned reason) {
  if (out->peak_trace_count<3) {
    PeakTrace *t=&out->peak_traces[out->peak_trace_count++];
    *t=(PeakTrace){p->onset_ms,p->ms,p->height,opposite,(uint8_t)reason,(uint8_t)(axis+1)};
  }
}
static inline GestureKind Peak_Update(PeakDetector *s,const int16_t *accel,const int32_t *raw,
                                      uint32_t ms,GestureDecision *out) {
  memset(out,0,sizeof(*out));
  uint8_t clipping=0;
  for (unsigned axis=0;axis<3;axis++) {
    if (accel[axis]>=GESTURE_ACCEL_CLIP_MG || accel[axis]<=-GESTURE_ACCEL_CLIP_MG) clipping|=1;
    if (raw[axis]>=GESTURE_GYRO_CLIP_MDPS || raw[axis]<=-GESTURE_GYRO_CLIP_MDPS) clipping|=2;
  }
  if (s->have_sample && (!(uint32_t)(ms-s->last_sample_ms) || (uint32_t)(ms-s->last_sample_ms)>100U)) {
    out->gap_cancelled=Peak_PendingCount(s)>0; Peak_Reset(s);
  }
  if (clipping) {
    out->cancel_reason=clipping;out->candidate_cancelled=Peak_PendingCount(s)>0;
    Peak_Reset(s);return GESTURE_NONE;
  }
  s->have_sample=1;s->last_sample_ms=ms;
  PeakSample current={ms,{raw[1]-GESTURE_BIAS_Y_MDPS,raw[2]-GESTURE_BIAS_Z_MDPS}};
#ifdef BOARD_HAND_LEFT
  /* Mirror only the classifier evidence; raw IMU/recordings stay in board axes. */
  current.g[1] = -current.g[1];
#endif
  while (s->recent_count && (uint32_t)(ms-s->recent[s->recent_start].ms)>PEAK_LOOKBACK_MS+PEAK_TIMEOUT_MS) {
    s->recent_start=(s->recent_start+1)%PEAK_RECENT_CAPACITY;s->recent_count--;
  }
  if (s->recent_count==PEAK_RECENT_CAPACITY) {
    /* Unexpected input rate: break evidence rather than silently truncate a window. */
    out->gap_cancelled=Peak_PendingCount(s)>0;Peak_Reset(s);
    s->have_sample=1;s->last_sample_ms=ms;
  }
  s->recent[(s->recent_start+s->recent_count)%PEAK_RECENT_CAPACITY]=current;s->recent_count++;
  for (unsigned k=0;k<2;k++) if (current.g[k]<s->valley[k]) s->valley[k]=current.g[k];
  if (s->count==3) { s->history[0]=s->history[1];s->history[1]=s->history[2];s->count=2; }
  s->history[s->count++]=current;
  if (s->count<3) return GESTURE_NONE;
  PeakSample *left=&s->history[0],*middle=&s->history[1];
  PeakPending proposal[2];int32_t opposites[2]={0,0};uint8_t proposed[2]={0,0};
  int dominant=Peak_Dominant(middle->g);
  for (unsigned k=0;k<2;k++) {
    int32_t height=middle->g[k];PeakPending *p=&s->pending[k];
    if (height>=PEAK_START_MDPS && height>left->g[k] && height>=current.g[k] &&
        height-s->valley[k]>=PEAK_DROP_MDPS && dominant==(int)k) {
      if (!p->active || height>p->height) *p=(PeakPending){left->ms,middle->ms,height,1};
    }
    if (p->active && (uint32_t)(ms-p->ms)>PEAK_TIMEOUT_MS) {
      Peak_Trace(out,p,0,k,4);p->active=0;
    }
    if (p->active && p->height-current.g[k]>=PEAK_DROP_MDPS) {
      int32_t opposite=0;
      for (unsigned j=0;j<s->recent_count;j++) {
        PeakSample *r=&s->recent[(s->recent_start+j)%PEAK_RECENT_CAPACITY];
        /* Unsigned subtraction excludes future samples, including across tick wrap. */
        if ((uint32_t)(p->ms-r->ms)<=PEAK_LOOKBACK_MS && -r->g[k]>opposite) opposite=-r->g[k];
      }
      if ((int64_t)p->height*PEAK_RATIO_DEN<(int64_t)opposite*PEAK_RATIO_NUM) Peak_Trace(out,p,opposite,k,2);
      else { proposal[k]=*p;opposites[k]=opposite;proposed[k]=1; }
      p->active=0;
    }
  }
  if (proposed[0] || proposed[1]) {
    unsigned k=proposed[0] && (!proposed[1] || proposal[0].height>=proposal[1].height) ? 0U : 1U;
    PeakPending *p=&proposal[k];
    unsigned reason=s->have_peak && (uint32_t)(p->ms-s->last_peak_ms)<PEAK_LOCKOUT_MS ? 3U : 1U;
    Peak_Trace(out,p,opposites[k],k,reason);
    if (reason==1) {
      s->last_peak_ms=p->ms;s->have_peak=1;
      s->valley[0]=current.g[0];s->valley[1]=current.g[1];
      s->pending[0].active=s->pending[1].active=0;
      out->kind=k==0 ? GESTURE_DON : GESTURE_KA;
      out->gyro_kind=out->kind;out->onset_ms=p->onset_ms;out->peak_ms=p->ms;
      out->decision_ms=ms;out->trigger_mask=1;out->direction_ok=1;
    }
  }
  if (!out->kind && out->peak_trace_count) {
    out->kind=GESTURE_UNKNOWN;out->decision_ms=ms;
    out->onset_ms=out->peak_traces[0].onset_ms;out->peak_ms=out->peak_traces[0].peak_ms;
  }
  return out->kind;
}
#endif
