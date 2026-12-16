#ifndef BOARD_PROFILE_H
#define BOARD_PROFILE_H
/* Legacy/default builds retain the original right-board destination. */
#if defined(BOARD_HAND_LEFT) && defined(BOARD_HAND_RIGHT)
#error Select only one hand
#endif
#ifdef BOARD_HAND_LEFT
#include "board_profile_left.h"
#else
#if defined(__has_include)
#if __has_include("board_profile_right_local.h")
#include "board_profile_right_local.h"
#endif
#endif
#ifndef BOARD_REMOTE_IP
#define BOARD_REMOTE_IP {192,168,0,155}
#endif
#define BOARD_REMOTE_PORT 8002
#endif
#endif
