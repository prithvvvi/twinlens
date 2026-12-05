#pragma once
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <deque>
#define F(x) x
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define A0 14
#define A1 15
extern unsigned long fake_now;
extern int pin_state[20];
extern int button_level;
inline unsigned long millis(){return fake_now;}
inline void pinMode(int,int){}
inline void digitalWrite(int p,int v){pin_state[p]=v;}
inline int digitalRead(int){return button_level;}
struct FakeSerial{
  std::deque<char> in; std::string out;
  void begin(long){}
  int available(){return (int)in.size();}
  int read(){char c=in.front();in.pop_front();return c;}
  void print(const char*s){out+=s;}
  void print(char c){out+=c;}
  void println(const char*s){out+=s;out+="\n";}
  void println(float f,int d){char b[32];snprintf(b,32,"%.*f",d,f);out+=b;out+="\n";}
  void send(const char*s){for(;*s;s++)in.push_back(*s);}
};
extern FakeSerial Serial;
