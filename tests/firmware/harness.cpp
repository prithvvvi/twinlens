// Runs the real Arduino sketch on the laptop with fake pins and a fake clock,
// and checks the safety rules every simulated millisecond.
// Run from the twinlens folder:
//   g++ -std=c++17 -I tests/firmware tests/firmware/harness.cpp -o /tmp/fwtest && /tmp/fwtest
#include "Arduino.h"
unsigned long fake_now=0; int pin_state[20]={0}; int button_level=1; FakeSerial Serial;
#include "../../arduino/twinlens_controller/twinlens_controller.ino"
#include <iostream>
#include <cassert>
char ns(){ if(pin_state[2])return 'R'; if(pin_state[3])return 'Y'; if(pin_state[4])return 'G'; return '?';}
char ew(){ if(pin_state[5])return 'R'; if(pin_state[6])return 'Y'; if(pin_state[7])return 'G'; return '?';}
int lit(int a,int b,int c){return pin_state[a]+pin_state[b]+pin_state[c];}
bool hb_on=false;
void run_ms(unsigned long ms, const char* hb_every=nullptr, unsigned long hb_period=500){
  if(!hb_every && hb_on) hb_every="HB\n";
  for(unsigned long i=0;i<ms;i++){ fake_now++; if(hb_every && fake_now%hb_period==0) Serial.send(hb_every); loop();
    // safety invariants every ms
    assert(lit(2,3,4)==1 && lit(5,6,7)==1);
    assert(!(ns()!='R' && ew()!='R'));
  }
}
std::string lastST(){ auto p=Serial.out.rfind("ST,"); auto e=Serial.out.find('\n',p); return Serial.out.substr(p,e-p);}
int main(){
  setup();
  assert(ns()=='R'&&ew()=='R');
  run_ms(1999); assert(ns()=='R'&&ew()=='R');
  run_ms(2); assert(ns()=='G'); std::cout<<"boot ok "<<lastST()<<"\n";
  // fixed plan: NS green 10s then yellow 2s, allred 1s, EW green
  run_ms(9990); assert(ns()=='G'); run_ms(15); assert(ns()=='Y'); run_ms(2000); assert(ns()=='R'&&ew()=='R');
  run_ms(1000); assert(ew()=='G'); std::cout<<"fixed cycle ok\n";
  // go AUTO
  hb_on=true; Serial.send("MODE AUTO\n"); run_ms(5); std::cout<<lastST()<<"\n"; assert(lastST().find("AUTO")!=std::string::npos);
  // ask to keep EW resting beyond max
  unsigned long t0=fake_now;
  for(int i=0;i<60;i++){ Serial.send("REQ EW REST\n"); run_ms(500); }
  assert(ew()=='G'); std::cout<<"rest past max ok ("<<(fake_now-t0)/1000<<"s)\n";
  // now request NS: should end at once (past min green) -> yellow
  Serial.send("REQ NS 10\n"); run_ms(5); assert(ew()=='Y'); std::cout<<"switch on request ok\n";
  run_ms(3000); assert(ns()=='G');
  // during NS green, request NS 8 with heartbeats: should end at 8s
  t0=fake_now; 
  for(int i=0;i<30 && ns()=='G';i++){ Serial.send("REQ NS 8\n"); run_ms(500);} 
  std::cout<<"NS green lasted ~"<<(fake_now-t0)<<"ms (expect ~8000)\n";
  run_ms(3000); assert(ew()=='G');
  // request NS immediately: must still respect min green 5s
  t0=fake_now; while(ew()=='G'){ Serial.send("REQ NS 10\n"); run_ms(100);} 
  std::cout<<"min green held for "<<(fake_now-t0)<<"ms (expect >=~5000)\n"; assert(fake_now-t0>=4900);
  run_ms(3000); assert(ns()=='G');
  // max green: REQ NS 60 should be capped at 20s
  t0=fake_now; while(ns()=='G'){ Serial.send("REQ NS 60\n"); run_ms(250);} 
  std::cout<<"max green capped at "<<(fake_now-t0)<<"ms (expect ~20000)\n"; assert(fake_now-t0<=20300);
  // watchdog: silence -> fallback
  hb_on=false;
  run_ms(2500); std::cout<<lastST()<<"\n"; assert(lastST().find("FB")!=std::string::npos);
  // fallback keeps cycling safely for 60s
  run_ms(60000); std::cout<<"fallback cycling ok "<<lastST()<<"\n";
  // back to auto
  hb_on=true;
  Serial.send("MODE AUTO\n"); run_ms(10); assert(lastST().find("AUTO")!=std::string::npos);
  // button press -> MANUAL, MODE AUTO ignored
  button_level=0; run_ms(100); button_level=1; run_ms(100); assert(lastST().find("MANUAL")!=std::string::npos);
  Serial.send("MODE AUTO\n"); run_ms(10); assert(lastST().find("MANUAL")!=std::string::npos);
  button_level=0; run_ms(100); button_level=1; run_ms(100); assert(lastST().find("FIXED")!=std::string::npos);
  Serial.send("MODE AUTO\n"); run_ms(10); assert(lastST().find("AUTO")!=std::string::npos);
  Serial.send("GARBAGE\nREQ XX 5\n"); run_ms(10);
  std::cout<<"LCD: ["<<lcd.rows[0]<<"] ["<<lcd.rows[1]<<"]\n";
  std::cout<<"ALL FIRMWARE TESTS PASSED\n";
}
