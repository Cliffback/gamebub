/* Cartridge bus probe for the boot core's picorv32. Runs an op list from 0x8000 (12 bytes per op:
   op, addr, val) and appends results to 0xA000 as bytes; status word at 0x7FF0. */
typedef volatile unsigned V;
#define P(o) (*(V*)(0x02000000u+(o)))
#define DIR P(0x300)
#define OUT P(0x310)
#define IN  P(0x320)
#define EN  P(0x380)
#define STATUS (*(V*)0x7FF0)
#define NCS (1u<<24)
#define NRD (1u<<25)
#define NWR (1u<<26)
#define NCS2 (1u<<28)
#define IDLE (NCS|NRD|NWR|NCS2)
#define DLO 3u
#define DHI 4u
#define DCTL ((1u<<3)|(1u<<4))
static void wait(unsigned n){ for(volatile unsigned i=0;i<n;i++); }
static unsigned rd8(unsigned a){
  a&=0xffff; DIR=DCTL|DLO; OUT=IDLE|a; wait(2); OUT=(IDLE&~NCS2)|a; OUT=(IDLE&~NCS2&~NRD)|a; wait(4);
  unsigned v=(IN>>16)&0xff; OUT=IDLE|a; wait(1); return v; }
static void wr8(unsigned a,unsigned d){
  a&=0xffff; d=(d&0xff)<<16; DIR=DCTL|DLO; OUT=IDLE|a|d; DIR=DCTL|DLO|DHI; wait(2);
  OUT=(IDLE&~NCS2)|a|d; wait(1); OUT=(IDLE&~NCS2&~NWR)|a|d; wait(2); OUT=(IDLE&~NCS2)|a|d; wait(1);
  OUT=IDLE|a|d; wait(1); DIR=DCTL|DLO; }
static unsigned rom16(unsigned a){
  DIR=DCTL|DLO|DHI; OUT=IDLE|a; wait(2); OUT=(IDLE&~NCS)|a; wait(2); DIR=DCTL|DHI;
  OUT=(IDLE&~NCS&~NRD)|a; wait(4); unsigned v=IN&0xffff; OUT=IDLE|a; wait(1); return v; }
void main(void){
  volatile unsigned char*r=(volatile unsigned char*)0xA000; V*o=(V*)0x8000;
  STATUS=1; OUT=IDLE; DIR=DCTL|DLO; EN=1; wait(300000);
  for(;;o+=3){ unsigned a=o[1],v=o[2];
    switch(o[0]){
      case 1: wr8(a,v); break;
      case 2: for(unsigned i=0;i<v;i++) *r++=rd8(a+i); break;
      case 3: for(unsigned i=0;i<v;i++){unsigned x=rom16(a+i);*r++=x;*r++=x>>8;} break;
      case 4: wait(v); break;
      case 5: OUT=a; DIR=v; break;            /* raw pins: out, dir */
      case 6: *r++=(IN>>16); break;           /* sample AHi */
      case 7: { /* core-style read: nCS2+nRD together, A16-23 released */
        DIR=DCTL|DLO; OUT=IDLE|(a&0xffff); OUT=(IDLE&~NCS2&~NRD)|(a&0xffff); wait(v); *r++=IN>>16; OUT=IDLE|(a&0xffff); break; }
      case 8: { /* core-style write, no slack: nCS2 low, nWR low, nWR high, nCS2 high */
        unsigned x=(a&0xffff)|((v&0xff)<<16); OUT=IDLE|x; DIR=DCTL|DLO|DHI; OUT=(IDLE&~NCS2)|x; OUT=(IDLE&~NCS2&~NWR)|x; OUT=(IDLE&~NCS2)|x; OUT=IDLE|x; break; }
      case 10: { /* parametrised read: v = setup | order<<8 | gap<<12 | width<<16; order 0 together, 1 nCS2 first, 2 nRD first */
        unsigned x=a&0xffff, su=v&0xff, od=(v>>8)&15, gap=(v>>12)&15, w=v>>16;
        DIR=DCTL|DLO; OUT=IDLE|x; if(su)wait(su);
        if(od==1){OUT=(IDLE&~NCS2)|x; if(gap)wait(gap);} if(od==2){OUT=(IDLE&~NRD)|x; if(gap)wait(gap);}
        OUT=(IDLE&~NCS2&~NRD)|x; if(w)wait(w); *r++=IN>>16; OUT=IDLE|x; break; }
      case 9: { /* nCS2 and nWR both fall / both rise together */
        unsigned x=(a&0xffff)|((v&0xff)<<16); OUT=IDLE|x; DIR=DCTL|DLO|DHI; OUT=(IDLE&~NCS2&~NWR)|x; wait(1); OUT=IDLE|x; break; }
      default: OUT=IDLE; STATUS=2; for(;;);
    } } }
