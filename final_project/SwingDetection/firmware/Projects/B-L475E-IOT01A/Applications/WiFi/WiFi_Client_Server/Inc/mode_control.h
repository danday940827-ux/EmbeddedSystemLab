#ifndef MODE_CONTROL_H
#define MODE_CONTROL_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>

typedef enum { MODE_DEBUG, MODE_EVENT_ONLY } StreamMode;
typedef struct { char line[96]; unsigned used; uint8_t discard; } CommandBuffer;
static inline const char *Mode_Name(StreamMode mode) {
  return mode == MODE_EVENT_ONLY ? "EVENT_ONLY" : "DEBUG";
}
/* Strict ASCII grammar; validate fully before changing state. */
static inline int Mode_Parse(const char *line, uint32_t *id, StreamMode *mode) {
  *id=0;
  if (strncmp(line,"CMD,",4)) return 0;
  const char *s=line+4;
  if (*s<'0' || *s>'9') return 0;
  uint32_t n=0;
  while (*s>='0' && *s<='9') {
    unsigned digit=(unsigned)(*s++-'0');
    if (n>(UINT32_MAX-digit)/10U) return 0;
    n=n*10U+digit;
  }
  if (*s++!=',') return 0;
  *id=n;
  if (!strcmp(s,"GET_MODE")) return 1;
  if (!strcmp(s,"SET_MODE,DEBUG")) { *mode=MODE_DEBUG; return 2; }
  if (!strcmp(s,"SET_MODE,EVENT_ONLY")) { *mode=MODE_EVENT_ONLY; return 2; }
  return 0;
}
/* callback receives NULL for an oversized/non-ASCII command. Consume until LF
 * before accepting another command, including across TCP packet boundaries. */
static inline int Mode_Feed(CommandBuffer *b, const uint8_t *data, size_t n,
                            int (*line_ready)(const char *)) {
  for (size_t i=0;i<n;i++) {
    unsigned char c=data[i];
    if (c=='\n') {
      if (!b->discard && b->used && b->line[b->used-1]=='\r') b->used--;
      b->line[b->used]=0;
      int ok=line_ready(b->discard ? NULL : b->line);
      b->used=0; b->discard=0;
      if (!ok) return 0;
    } else if (!b->discard) {
      if (c<32 && c!='\r') b->discard=1;
      else if (c>126 || b->used>=sizeof(b->line)-1) b->discard=1;
      else b->line[b->used++]=(char)c;
    }
  }
  return 1;
}
#endif
