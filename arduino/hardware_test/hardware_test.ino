// TwinLens wiring test. Use this while building, BEFORE the real sketch.
//
// - Lights each signal pin for 1 second, in order, and prints which one
//   should be on (open Serial Monitor at 115200 baud to read it).
// - Hold the button: the buzzer sounds and every light turns on.
//
// Pins are the same as the real sketch:
//   D2 N-S red   D3 N-S yellow   D4 N-S green
//   D5 E-W red   D6 E-W yellow   D7 E-W green
//   A0 buzzer +  A1 button (other leg to GND)

const uint8_t LIGHTS[] = {2, 3, 4, 5, 6, 7};
const char* const NAMES[] = {
  "D2  N-S RED", "D3  N-S YELLOW", "D4  N-S GREEN",
  "D5  E-W RED", "D6  E-W YELLOW", "D7  E-W GREEN"
};
const uint8_t COUNT = 6;
const uint8_t PIN_BUZZER = A0;
const uint8_t PIN_BUTTON = A1;

uint8_t current = 0;
unsigned long lastStep = 0;
bool wasPressed = false;

void allOff() {
  for (uint8_t i = 0; i < COUNT; i++) digitalWrite(LIGHTS[i], LOW);
}

void setup() {
  for (uint8_t i = 0; i < COUNT; i++) pinMode(LIGHTS[i], OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  Serial.begin(115200);
  Serial.println(F("TwinLens wiring test. Each light comes on for 1 s in order."));
  Serial.println(F("Hold the button: buzzer on, all lights on."));
  allOff();
  digitalWrite(LIGHTS[0], HIGH);
  Serial.print(F("Should be on now: "));
  Serial.println(NAMES[0]);
  lastStep = millis();
}

void loop() {
  bool pressed = digitalRead(PIN_BUTTON) == LOW;

  if (pressed) {
    if (!wasPressed) Serial.println(F("Button pressed: buzzer on, all lights on"));
    digitalWrite(PIN_BUZZER, HIGH);
    for (uint8_t i = 0; i < COUNT; i++) digitalWrite(LIGHTS[i], HIGH);
    wasPressed = true;
    return;
  }

  if (wasPressed) {
    Serial.println(F("Button released"));
    digitalWrite(PIN_BUZZER, LOW);
    allOff();
    digitalWrite(LIGHTS[current], HIGH);
    wasPressed = false;
  }

  if (millis() - lastStep >= 1000) {
    lastStep = millis();
    digitalWrite(LIGHTS[current], LOW);
    current = (current + 1) % COUNT;
    digitalWrite(LIGHTS[current], HIGH);
    Serial.print(F("Should be on now: "));
    Serial.println(NAMES[current]);
  }
}
