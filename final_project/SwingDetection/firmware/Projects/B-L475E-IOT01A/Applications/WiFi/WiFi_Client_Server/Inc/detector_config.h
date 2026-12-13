#ifndef DETECTOR_CONFIG_H
#define DETECTOR_CONFIG_H
/* 1: guarded gyro peaks V1; 0: original direction/window detector. Rebuild to switch. */
#ifndef SWING_USE_PEAK_V1
#define SWING_USE_PEAK_V1 1
#endif

/* v1.0 release: 1 selects the validated 1.0 ratio; 0 keeps the historical 1.5 comparison.
 * Rebuild and flash after changing; leave all other peak parameters unchanged.
 * May also be selected with -DSWING_PEAK_RATIO_PROFILE=1 for replay builds.
 */
#ifndef SWING_PEAK_RATIO_PROFILE
#define SWING_PEAK_RATIO_PROFILE 1
#endif
#if SWING_PEAK_RATIO_PROFILE == 0
#define SWING_PEAK_RATIO_NUM 3U
#define SWING_PEAK_RATIO_DEN 2U
#elif SWING_PEAK_RATIO_PROFILE == 1
#define SWING_PEAK_RATIO_NUM 1U
#define SWING_PEAK_RATIO_DEN 1U
#else
#error "SWING_PEAK_RATIO_PROFILE must be 0 (baseline) or 1 (ratio 1.0 experiment)"
#endif
#endif
