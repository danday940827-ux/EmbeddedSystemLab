#ifndef BUILD_PROFILE_H
#define BUILD_PROFILE_H

/* Output policy only. Never use these flags to gate sensor/detector updates. */
#ifndef SWING_DEMO_BUILD
#define SWING_DEMO_BUILD 0
#endif
#if SWING_DEMO_BUILD != 0 && SWING_DEMO_BUILD != 1
#error SWING_DEMO_BUILD must be 0 or 1
#endif
#define SWING_FIRMWARE_VERSION "1.2-demo.1"
#if SWING_DEMO_BUILD
#define SWING_BUILD_LABEL "DEMO"
#else
#define SWING_BUILD_LABEL "DEV"
#endif
#ifdef BOARD_HAND_LEFT
#define SWING_HAND_LABEL "LEFT"
#else
#define SWING_HAND_LABEL "RIGHT"
#endif
#define SWING_BUILD_RECORD "BUILD,1," SWING_BUILD_LABEL "," SWING_HAND_LABEL "," SWING_FIRMWARE_VERSION "\n"
#endif
