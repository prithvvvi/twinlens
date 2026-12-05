#pragma once
#include "Arduino.h"
struct LiquidCrystal{ std::string rows[2]; int r=0;
  LiquidCrystal(int,int,int,int,int,int){}
  void begin(int,int){} void setCursor(int,int row){r=row;}
  void print(const char*s){rows[r]=s;} };
