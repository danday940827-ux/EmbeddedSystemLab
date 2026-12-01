#include <assert.h>
#include <stdio.h>
#include "mode_control.h"
static StreamMode mode=MODE_DEBUG;
static unsigned replies, errors;
static uint32_t last_id;
static int handle(const char *line) {
  StreamMode next=mode;
  int action=line ? Mode_Parse(line,&last_id,&next) : 0;
  if (action==2) mode=next;
  if (action) replies++; else errors++;
  return 1;
}
static int fail_send(const char *line) { (void)line; return 0; }
int main(void) {
  int8_t down=0,left=0; uint32_t direction_id=0;
  assert(Direction_Parse("CMD,99,SET_DIRECTION,-1,1",&direction_id,&down,&left)==2);
  assert(direction_id==99 && down==-1 && left==1);
  assert(Direction_Parse("CMD,100,GET_DIRECTION",&direction_id,&down,&left)==1);
  assert(Direction_Parse("CMD,100,SET_DIRECTION,2,1",&direction_id,&down,&left)==0);
  assert(Direction_Parse("CMD,100,SET_DIRECTION,-1,1,EXTRA",&direction_id,&down,&left)==0);
  CommandBuffer b={0};
  const char *a="CMD,1,SET_MODE,EVENT_";
  assert(Mode_Feed(&b,(const uint8_t *)a,strlen(a),handle));
  assert(mode==MODE_DEBUG && replies==0);
  const char *c="ONLY\nCMD,2,GET_MODE\r\nCMD,3,SET_MODE,DEBUG\n";
  assert(Mode_Feed(&b,(const uint8_t *)c,strlen(c),handle));
  assert(mode==MODE_DEBUG && replies==3 && last_id==3);
  StreamMode next=mode; uint32_t id;
  assert(Mode_Parse("CMD,4294967295,SET_MODE,EVENT_ONLY",&id,&next)==2);
  assert(id==UINT32_MAX && next==MODE_EVENT_ONLY);
  const char *bad[]={"CMD,4294967296,GET_MODE","CMD,-1,GET_MODE",
    "CMD,1,SET_MODE,INVALID","CMD,1,GET_MODE,EXTRA","CMD,1", "", "CMD,,GET_MODE"};
  for (unsigned i=0;i<sizeof(bad)/sizeof(bad[0]);i++) {
    next=mode; assert(Mode_Parse(bad[i],&id,&next)==0); assert(next==mode);
  }
  uint8_t huge[200]; memset(huge,'A',sizeof(huge));
  assert(Mode_Feed(&b,huge,sizeof(huge),handle));
  const char *recover="\nCMD,4,SET_MODE,EVENT_ONLY\n";
  assert(Mode_Feed(&b,(const uint8_t *)recover,strlen(recover),handle));
  assert(errors==1 && mode==MODE_EVENT_ONLY && last_id==4);
  const uint8_t nul[]={ 'C','M','D',',','1',0,'\n' };
  assert(Mode_Feed(&b,nul,sizeof(nul),handle)); assert(errors==2);
  const char *q="CMD,5,GET_MODE\nCMD,6,GET_MODE\n";
  assert(!Mode_Feed(&b,(const uint8_t *)q,strlen(q),fail_send));
  puts("Mode protocol: split/coalesced TCP, CRLF, uint32, invalid/oversized/NUL recovery, TX failure passed");
}
