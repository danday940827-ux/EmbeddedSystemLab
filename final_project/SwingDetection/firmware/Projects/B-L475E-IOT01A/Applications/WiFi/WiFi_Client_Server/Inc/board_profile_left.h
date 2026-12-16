#ifndef BOARD_PROFILE_LEFT_H
#define BOARD_PROFILE_LEFT_H
/* Local destination may be overridden without changing tracked defaults. */
#if defined(__has_include)
#if __has_include("board_profile_left_local.h")
#include "board_profile_left_local.h"
#endif
#endif
#ifndef BOARD_REMOTE_IP
#define BOARD_REMOTE_IP {192,168,0,155}
#endif
#define BOARD_REMOTE_PORT 8003
#endif
