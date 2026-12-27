// Checks the physical cartridge pins (CartridgePins) while SimGba runs cart_test.s. See run.sh.
`timescale 1ns/1ps
module tb;
 reg clock=0, reset=1; always #29.8 clock=~clock;
 SimGba d(.clock(clock),.reset(reset),.io_enable(1'b1),.io_keypad_l(0),.io_keypad_r(0),.io_keypad_down(0),.io_keypad_up(0),.io_keypad_left(0),.io_keypad_right(0),.io_keypad_start(0),.io_keypad_select(0),.io_keypad_b(0),.io_keypad_a(0),.io_configGBPlayer(0),.io_emuCartConfig_hasGyro(0),.io_emuCartConfig_hasAccel(0),.io_emuCartConfig_hasRtc(0),.io_emuCartConfig_hasRumble(0),.io_emuCartConfig_hasGpio(0),.io_emuCartConfig_backupAutodetect(0),.io_emuCartConfig_backupSize(0),.io_emuCartConfig_backupType(0),.io_emuCartConfig_enabled(1),.io_emuCartRomSize(25'h10000),.io_emuCartBackup_dataRead(0),.io_emuCartBackup_done(1));
`define G d.gba.cart
`ifdef NEW
 wire nCS=`G.io_cartridge_pins_nCS,nCS2=`G.io_cartridge_pins_nCS2,nRD=`G.io_cartridge_pins_nRD,nWR=`G.io_cartridge_pins_nWR,LD=`G.io_cartridge_pins_ADLoDir,HD=`G.io_cartridge_pins_AHiDir;
 wire [15:0] AD=`G.io_cartridge_pins_ADLoOut; wire [7:0] AH=`G.io_cartridge_pins_AHiOut;
`else
 wire nCS=`G.io_cartridge_nCS,nCS2=`G.reg_nCS2,nRD=`G.io_cartridge_nRD,nWR=`G.io_cartridge_nWR,LD=1,HD=1;
 wire [15:0] AD=`G.io_cartridge_ADLoOut; wire [7:0] AH=`G.io_cartridge_AHiOut;
`endif
 realtime tL=0,tH=0,tCSf=0,tCSr=0,tC2f=0,tC2r=0,tRf=0,tWf=0,tWr=0,tRr=0; integer nchk=0,nbad=0;
 task ck(input bit ok,input string m); nchk++; if(!ok) begin nbad++; if(nbad<40) $display("PINBAD %t %s",$realtime,m); end endtask
 always @(AD or LD) begin if(!reset&&LD) begin ck($realtime-tCSf>25||nCS,"AD hold after nCS"); ck($realtime-tWr>25,"AD hold after nWR rise"); if(!nWR) ck(0,"AD change during nWR"); if(!nCS2 && $realtime-tC2f>1) ck(0,"AD change during nCS2"); end tL=$realtime; end
 always @(AH or HD) begin if(!reset&&HD&&!nCS) ck(0,"A16-23 change during nCS"); if(!reset) begin ck($realtime-tWr>25,"AH hold after nWR rise"); if(!nWR) ck(0,"AH change in nWR"); end tH=$realtime; end
 always @(negedge nCS) if(!reset) begin ck(LD&&HD&&$realtime-tL>25&&$realtime-tH>25,"address setup nCS"); ck($realtime-tCSr>50,"nCS high time"); ck(nCS2,"nCS2 low at nCS"); ck(nRD&&nWR,"strobe low at nCS"); tCSf=$realtime; end
 always @(posedge nCS) begin tCSr=$realtime; end
 always @(negedge nCS2) if(!reset) begin ck(LD&&$realtime-tL>25,"address setup nCS2"); ck(nCS&&nRD&&nWR,"others at nCS2"); tC2f=$realtime; end
 always @(posedge nCS2) if(!reset) begin tC2r=$realtime; ck(nRD,"nRD low at nCS2 rise"); end
 always @(negedge nRD) if(!reset) begin tRf=$realtime; ck(nCS^nCS2,"select at nRD"); if(!nCS) ck(!LD&&$realtime-tCSf>80,"nCS to nRD / dir"); if(!nCS2) ck($realtime-tC2f>25&&!HD,"nCS2 to nRD / dir"); end
 real minR=1e9,minW=1e9;
 always @(posedge nRD) if(!reset) begin tRr=$realtime; if($realtime-tRf<minR) minR=$realtime-tRf; end
 always @(negedge nWR) if(!reset) begin tWf=$realtime; ck(nCS^nCS2,"select at nWR"); if(!nCS2) ck($realtime-tC2f>25&&$realtime-tL>25&&$realtime-tH>25&&HD,"RAM wr setup"); if(!nCS) ck($realtime-tL>25&&LD,"ROM wr data setup"); end
 always @(posedge nWR) if(!reset) begin tWr=$realtime; if($realtime-tWf<minW) minW=$realtime-tWf; if(!nCS||$realtime-tCSr<1) $display("ROMWR %h low=%0.0f",AD,$realtime-tWf); else $display("RAMWR %h %h low=%0.0f",AD,AH,$realtime-tWf);
  if(AD==16'hFFFF&&nCS) begin #500 $display("END t=%0t cycles=%0d checks=%0d bad=%0d minRD=%0.0f minWR=%0.0f",$realtime,d.regCycle,nchk,nbad,minR,minW); $finish; end end
 initial begin $readmemh("rom.hex",d.cartRom_ext.Memory); $readmemh("bios.hex",d.biosRom_ext.Memory); #600 reset=0; #1.2ms $display("TIMEOUT cycles=%0d checks=%0d bad=%0d minRD=%0.0f minWR=%0.0f",d.regCycle,nchk,nbad,minR,minW); $finish; end
endmodule
