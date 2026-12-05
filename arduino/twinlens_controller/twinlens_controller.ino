// TwinLens traffic light controller for the Arduino Uno
//
// The Uno owns the lights. The laptop can only ask for things over USB serial,
// and the Uno decides when it is actually safe to change. All of the timing
// rules (min green, max green, yellow, all-red) live here, so a bug on the
// laptop can never make the lights unsafe.
//
// Wiring (see the build guide for the exact breadboard holes):
//   D2 NS red    D3 NS yellow    D4 NS green     (north-south head)
//   D5 EW red    D6 EW yellow    D7 EW green     (east-west head)
//   D8 LCD RS    D9 LCD E        D10-D13 LCD D4-D7
//   A0 active buzzer (+)         A1 push button (other leg to GND)
//
// Serial: 115200 baud, one command per line, newline at the end.
//   HB              heartbeat, "laptop is still alive"
//   REQ NS 12       serve NS, ideally 12 s of green in total
//   REQ EW REST     keep EW green past max green (only while these keep coming)
//   MODE AUTO       follow the laptop's requests
//   MODE FIXED      ignore requests, run the fixed-time plan
//   PING            answers PONG
// The Uno prints:
//   ST,<mode>,<ns lamp>,<ew lamp>,<seconds in this step>   e.g. ST,AUTO,G,R,7.2
//   lamps are G, Y or R. Sent every 0.2 s and whenever something changes.

#include <LiquidCrystal.h>

// ---- pins ----
const uint8_t PIN_NS_RED = 2;
const uint8_t PIN_NS_YEL = 3;
const uint8_t PIN_NS_GRN = 4;
const uint8_t PIN_EW_RED = 5;
const uint8_t PIN_EW_YEL = 6;
const uint8_t PIN_EW_GRN = 7;
const uint8_t PIN_BUZZER = A0;
const uint8_t PIN_BUTTON = A1;

LiquidCrystal lcd(8, 9, 10, 11, 12, 13);

// ---- timing (demo values, real signals are longer) ----
const unsigned long MIN_GREEN_MS = 5000;
const unsigned long MAX_GREEN_MS = 20000;
const unsigned long YELLOW_MS = 2000;
const unsigned long ALL_RED_MS = 1000;
const unsigned long FIXED_GREEN_MS = 10000;     // fixed-time plan, also the "before" baseline
const unsigned long STARTUP_ALL_RED_MS = 2000;  // all red for 2 s after power-up
const unsigned long WATCHDOG_MS = 2000;         // no valid message for this long -> fallback
const unsigned long REST_FRESH_MS = 1500;       // a REST request only counts for this long
const unsigned long REPORT_MS = 200;
const unsigned long LCD_MS = 250;
const unsigned long DEBOUNCE_MS = 50;

enum Phase { PHASE_NS, PHASE_EW };
enum Step { STEP_GREEN, STEP_YELLOW, STEP_ALL_RED };
// FIXED    = fixed-time plan, waiting for the laptop (this is how we start)
// AUTO     = following the laptop
// FALLBACK = laptop went quiet, fixed-time plan until it says MODE AUTO again
// MANUAL   = someone pressed the button, fixed-time until it's pressed again
// FAULT    = the lamp check failed, all red until the Uno is reset
enum Mode { MODE_FIXED, MODE_AUTO, MODE_FALLBACK, MODE_MANUAL, MODE_FAULT };

Phase greenPhase = PHASE_EW;   // the phase that is green now (or was green before yellow / all-red)
Phase nextPhase = PHASE_NS;    // who gets green after the all-red
Step step = STEP_ALL_RED;
Mode mode = MODE_FIXED;

unsigned long stepStart = 0;
unsigned long allRedLength = STARTUP_ALL_RED_MS;
unsigned long greenTarget = FIXED_GREEN_MS;  // how long the laptop wants this green to last
bool restRequested = false;
unsigned long lastRestMsg = 0;
unsigned long lastValidMsg = 0;
unsigned long lastReport = 0;
unsigned long lastLcd = 0;
bool reportNow = true;

char nsLamp = 'R';
char ewLamp = 'R';

// button
bool buttonLatched = false;
bool lastButtonReading = HIGH;
bool buttonState = HIGH;
unsigned long lastButtonChange = 0;

// buzzer: we toggle it in loop() so nothing ever blocks
uint8_t beepsLeft = 0;
bool buzzerOn = false;
unsigned long lastBuzzerToggle = 0;
const unsigned long BEEP_MS = 120;

// serial input
char lineBuf[40];
uint8_t lineLen = 0;

// ------------------------------------------------------------

const char* modeName(Mode m) {
  switch (m) {
    case MODE_FIXED: return "FIXED";
    case MODE_AUTO: return "AUTO";
    case MODE_FALLBACK: return "FB";
    case MODE_MANUAL: return "MANUAL";
    default: return "FAULT";
  }
}

void beep(uint8_t times) {
  beepsLeft = times * 2;  // each beep is an on and an off
  lastBuzzerToggle = 0;
}

void updateBuzzer(unsigned long now) {
  if (beepsLeft == 0) {
    if (buzzerOn) {
      buzzerOn = false;
      digitalWrite(PIN_BUZZER, LOW);
    }
    return;
  }
  if (lastBuzzerToggle == 0 || now - lastBuzzerToggle >= BEEP_MS) {
    buzzerOn = !buzzerOn;
    digitalWrite(PIN_BUZZER, buzzerOn ? HIGH : LOW);
    lastBuzzerToggle = now;
    beepsLeft--;
  }
}

void setMode(Mode m) {
  if (mode == m) return;
  if (mode == MODE_FAULT) return;  // only a reset gets you out of FAULT
  mode = m;
  restRequested = false;
  if (step == STEP_GREEN) greenTarget = FIXED_GREEN_MS;
  reportNow = true;
}

// Every time the lamps change we go through here. If both roads would ever
// show something other than red at the same time, we stop everything.
void writeLamps() {
  char ns = 'R';
  char ew = 'R';
  if (step == STEP_GREEN) {
    if (greenPhase == PHASE_NS) ns = 'G'; else ew = 'G';
  } else if (step == STEP_YELLOW) {
    if (greenPhase == PHASE_NS) ns = 'Y'; else ew = 'Y';
  }

  if (mode == MODE_FAULT || (ns != 'R' && ew != 'R')) {
    ns = 'R';
    ew = 'R';
    if (mode != MODE_FAULT) {
      mode = MODE_FAULT;
      beep(5);
    }
  }

  digitalWrite(PIN_NS_RED, ns == 'R' ? HIGH : LOW);
  digitalWrite(PIN_NS_YEL, ns == 'Y' ? HIGH : LOW);
  digitalWrite(PIN_NS_GRN, ns == 'G' ? HIGH : LOW);
  digitalWrite(PIN_EW_RED, ew == 'R' ? HIGH : LOW);
  digitalWrite(PIN_EW_YEL, ew == 'Y' ? HIGH : LOW);
  digitalWrite(PIN_EW_GRN, ew == 'G' ? HIGH : LOW);

  if (ns != nsLamp || ew != ewLamp) reportNow = true;
  nsLamp = ns;
  ewLamp = ew;
}

void startGreen(unsigned long now) {
  greenPhase = nextPhase;
  step = STEP_GREEN;
  stepStart = now;
  greenTarget = FIXED_GREEN_MS;
  restRequested = false;
  reportNow = true;
}

void startYellow(unsigned long now) {
  step = STEP_YELLOW;
  stepStart = now;
  reportNow = true;
}

void startAllRed(unsigned long now) {
  step = STEP_ALL_RED;
  stepStart = now;
  allRedLength = ALL_RED_MS;
  nextPhase = (greenPhase == PHASE_NS) ? PHASE_EW : PHASE_NS;
  reportNow = true;
}

bool greenShouldEnd(unsigned long now) {
  unsigned long elapsed = now - stepStart;
  if (elapsed < MIN_GREEN_MS) return false;  // min green always runs in full

  if (mode != MODE_AUTO) return elapsed >= FIXED_GREEN_MS;

  bool resting = restRequested && (now - lastRestMsg < REST_FRESH_MS);
  if (resting) return false;  // the laptop says the other road is empty
  if (elapsed >= MAX_GREEN_MS) return true;

  unsigned long target = greenTarget;
  if (target < MIN_GREEN_MS) target = MIN_GREEN_MS;
  if (target > MAX_GREEN_MS) target = MAX_GREEN_MS;
  return elapsed >= target;
}

void runSignal(unsigned long now) {
  unsigned long elapsed = now - stepStart;
  if (mode == MODE_FAULT) return;

  if (step == STEP_GREEN) {
    if (greenShouldEnd(now)) startYellow(now);
  } else if (step == STEP_YELLOW) {
    if (elapsed >= YELLOW_MS) startAllRed(now);
  } else {
    if (elapsed >= allRedLength) startGreen(now);
  }
}

// ---- serial commands ----

void handleRequest(char* phaseWord, char* amountWord, unsigned long now) {
  if (phaseWord == NULL || amountWord == NULL) {
    Serial.println(F("ERR,REQ needs a phase and a time"));
    return;
  }
  Phase p;
  if (strcmp(phaseWord, "NS") == 0) p = PHASE_NS;
  else if (strcmp(phaseWord, "EW") == 0) p = PHASE_EW;
  else {
    Serial.println(F("ERR,phase must be NS or EW"));
    return;
  }

  lastValidMsg = now;
  if (mode != MODE_AUTO) return;      // we heard it, but we're not taking requests
  if (step != STEP_GREEN) return;     // already changing, nothing to decide

  if (p == greenPhase) {
    if (strcmp(amountWord, "REST") == 0) {
      restRequested = true;
      lastRestMsg = now;
    } else {
      restRequested = false;
      long seconds = atol(amountWord);
      if (seconds < 0) seconds = 0;
      if (seconds > 600) seconds = 600;
      greenTarget = (unsigned long)seconds * 1000UL;
    }
  } else {
    // the laptop wants the other road: end this green as soon as min green allows
    restRequested = false;
    greenTarget = MIN_GREEN_MS;
  }
}

void handleLine(char* line, unsigned long now) {
  char* cmd = strtok(line, " ");
  if (cmd == NULL) return;

  if (strcmp(cmd, "HB") == 0) {
    lastValidMsg = now;
  } else if (strcmp(cmd, "REQ") == 0) {
    char* phaseWord = strtok(NULL, " ");
    char* amountWord = strtok(NULL, " ");
    handleRequest(phaseWord, amountWord, now);
  } else if (strcmp(cmd, "MODE") == 0) {
    char* which = strtok(NULL, " ");
    if (which != NULL && strcmp(which, "AUTO") == 0) {
      lastValidMsg = now;
      if (!buttonLatched) setMode(MODE_AUTO);
    } else if (which != NULL && strcmp(which, "FIXED") == 0) {
      lastValidMsg = now;
      if (!buttonLatched) setMode(MODE_FIXED);
    } else {
      Serial.println(F("ERR,MODE must be AUTO or FIXED"));
    }
  } else if (strcmp(cmd, "PING") == 0) {
    lastValidMsg = now;
    Serial.println(F("PONG"));
  } else {
    Serial.println(F("ERR,unknown command"));
  }
}

void readSerial(unsigned long now) {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      lineBuf[lineLen] = '\0';
      if (lineLen > 0) handleLine(lineBuf, now);
      lineLen = 0;
    } else if (lineLen < sizeof(lineBuf) - 1) {
      lineBuf[lineLen++] = c;
    } else {
      lineLen = 0;  // line too long, throw it away
      Serial.println(F("ERR,line too long"));
    }
  }
}

void checkWatchdog(unsigned long now) {
  if (mode == MODE_AUTO && now - lastValidMsg > WATCHDOG_MS) {
    setMode(MODE_FALLBACK);
    beep(3);
  }
}

void readButton(unsigned long now) {
  bool reading = digitalRead(PIN_BUTTON);
  if (reading != lastButtonReading) {
    lastButtonChange = now;
    lastButtonReading = reading;
  }
  if (now - lastButtonChange > DEBOUNCE_MS && reading != buttonState) {
    buttonState = reading;
    if (buttonState == LOW) {  // pressed (INPUT_PULLUP, so pressed reads LOW)
      buttonLatched = !buttonLatched;
      if (buttonLatched) {
        setMode(MODE_MANUAL);
        beep(1);
      } else {
        setMode(MODE_FIXED);  // the laptop will switch us back to AUTO
        beep(2);
      }
    }
  }
}

void report(unsigned long now) {
  if (!reportNow && now - lastReport < REPORT_MS) return;
  float seconds = (now - stepStart) / 1000.0;
  Serial.print(F("ST,"));
  Serial.print(modeName(mode));
  Serial.print(',');
  Serial.print(nsLamp);
  Serial.print(',');
  Serial.print(ewLamp);
  Serial.print(',');
  Serial.println(seconds, 1);
  lastReport = now;
  reportNow = false;
}

const char* lampWord(char lamp) {
  if (lamp == 'G') return "GRN";
  if (lamp == 'Y') return "YEL";
  return "RED";
}

void updateLcd(unsigned long now) {
  if (now - lastLcd < LCD_MS) return;
  lastLcd = now;

  char row0[17];
  char row1[17];
  snprintf(row0, sizeof(row0), "NS:%s  EW:%s   ", lampWord(nsLamp), lampWord(ewLamp));
  unsigned long tenths = (now - stepStart) / 100;
  snprintf(row1, sizeof(row1), "%-7s %4lu.%lus  ", modeName(mode), tenths / 10, tenths % 10);
  lcd.setCursor(0, 0);
  lcd.print(row0);
  lcd.setCursor(0, 1);
  lcd.print(row1);
}

void setup() {
  pinMode(PIN_NS_RED, OUTPUT);
  pinMode(PIN_NS_YEL, OUTPUT);
  pinMode(PIN_NS_GRN, OUTPUT);
  pinMode(PIN_EW_RED, OUTPUT);
  pinMode(PIN_EW_YEL, OUTPUT);
  pinMode(PIN_EW_GRN, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_BUTTON, INPUT_PULLUP);

  Serial.begin(115200);
  lcd.begin(16, 2);
  lcd.print("TwinLens");

  unsigned long now = millis();
  stepStart = now;
  lastValidMsg = now;
  writeLamps();  // all red to start
  Serial.println(F("HELLO,TWINLENS,1"));
  beep(1);
}

void loop() {
  unsigned long now = millis();
  readSerial(now);
  readButton(now);
  checkWatchdog(now);
  runSignal(now);
  writeLamps();
  updateBuzzer(now);
  report(now);
  updateLcd(now);
}
