#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include "calibration.h"
#include <stdlib.h>
#include <string.h>

// OE must have an external pull-up to VCC so Uno reset disables outputs.
const byte OE_PIN = 7;
Adafruit_PWMServoDriver pwm(0x40);
int pose[5] = {90, 90, 180, 20, 100};
bool available = false, armed = false, moving = false;
byte movingChannel = 0;
int goal = 90;
unsigned long lastStep = 0, lastPing = 0;
char line[48], activeCommand[48];
byte used = 0;
bool overflowed = false;

void done(const char *command) { Serial.print(F("DONE ")); Serial.println(command); }
void stopMotion() { moving = false; armed = false; }

bool calibrationValid() {
  if (!CALIBRATION_CONFIRMED || PWM_HZ < 40 || PWM_HZ > 60) return false;
  for (byte i = 0; i < 5; ++i) {
    if (PULSE_AT_0_US[i] < 400 || PULSE_AT_0_US[i] > 2600 ||
        PULSE_AT_180_US[i] < 400 || PULSE_AT_180_US[i] > 2600 ||
        PULSE_AT_0_US[i] == PULSE_AT_180_US[i] ||
        MIN_DEG[i] < 0 || MAX_DEG[i] > 180 || MIN_DEG[i] > MAX_DEG[i] ||
        pose[i] < MIN_DEG[i] || pose[i] > MAX_DEG[i]) return false;
  }
  return true;
}

bool writeAngle(byte channel) {
  long pulse = (long)PULSE_AT_0_US[channel] +
      ((long)PULSE_AT_180_US[channel] - PULSE_AT_0_US[channel]) * pose[channel] / 180;
  unsigned int ticks = (unsigned long)pulse * PWM_HZ * 4096UL / 1000000UL;
  if (pwm.setPWM(channel, 0, ticks) != 0) {
    stopMotion();
    digitalWrite(OE_PIN, HIGH);
    available = false;
    Serial.println(F("ERR I2C_FAILURE_OUTPUTS_DISABLED"));
    return false;
  }
  return true;
}

void moveTo(byte channel, int target, const char *command) {
  if (target < MIN_DEG[channel] || target > MAX_DEG[channel]) {
    Serial.println(F("ERR ANGLE_LIMIT")); return;
  }
  movingChannel = channel; goal = target;
  strncpy(activeCommand, command, sizeof(activeCommand));
  lastStep = millis(); lastPing = millis(); moving = true;
}

void handle(char *command) {
  if (!strcmp(command, "PING")) { lastPing = millis(); return; }
  if (!strcmp(command, "HELLO")) { done(command); return; }
  if (!strcmp(command, "STOP")) { stopMotion(); done(command); return; }
  if (!strcmp(command, "DISABLE")) {
    stopMotion(); digitalWrite(OE_PIN, HIGH); done(command); return;
  }
  if (moving) { Serial.println(F("ERR BUSY")); return; }
  if (!available || !calibrationValid()) { Serial.println(F("ERR CALIBRATION_OR_BOARD_NOT_READY")); return; }
  if (!strcmp(command, "INIT_HOME")) {
    // Operator must physically position/support the arm at home beforehand.
    // This is NOT sensing/homing and cannot prevent a jump from another pose.
    const int home[5] = {90,90,180,20,100};
    digitalWrite(OE_PIN, HIGH);
    for (byte i = 0; i < 5; ++i) { pose[i] = home[i]; if (!writeAngle(i)) return; }
    digitalWrite(OE_PIN, LOW); armed = true; done(command); return;
  }
  if (!armed) { Serial.println(F("ERR NOT_ARMED")); return; }
  if (!strcmp(command, "LIFT")) { moveTo(1, 150, command); return; }
  if (!strcmp(command, "LOWER")) { moveTo(1, 90, command); return; }
  if (!strncmp(command, "ROTATE ", 7)) {
    char *end; long target = strtol(command + 7, &end, 10);
    if (end == command + 7 || *end || target < 0 || target > 180) {
      Serial.println(F("ERR INVALID_ANGLE")); return;
    }
    if (pose[1] != 150) { Serial.println(F("ERR LIFT_BEFORE_ROTATING")); return; }
    moveTo(0, (int)target, command); return;
  }
  Serial.println(F("ERR UNKNOWN_COMMAND"));
}

void setup() {
  digitalWrite(OE_PIN, HIGH); pinMode(OE_PIN, OUTPUT);
  Serial.begin(115200);
  Wire.begin();
  Wire.setWireTimeout(25000, true);
  available = pwm.begin();
  if (available) {
    pwm.setPWMFreq(PWM_HZ);
    // Reset/disarm means no holding torque. Channel 5 is intentionally OFF.
    for (byte i = 0; i < 16; ++i) pwm.setPWM(i, 0, 4096);
  }
  Serial.println(F("READY GARBAGE_ARM_V1 LOCKED_UNTIL_INIT"));
}

void loop() {
  // Bounded work ensures serial flooding cannot starve watchdog/motion handling.
  for (byte count = 0; count < 48 && Serial.available(); ++count) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (overflowed) { stopMotion(); Serial.println(F("ERR LINE_TOO_LONG")); }
      else { line[used] = 0; handle(line); }
      used = 0; overflowed = false;
    } else if (c < 32 || c > 126) { overflowed = true; }
    else if (used < sizeof(line) - 1) line[used++] = c;
    else overflowed = true;
  }
  if (!moving) return;
  if (millis() - lastPing > 2000) {
    stopMotion(); Serial.println(F("ERR WATCHDOG_HOLD")); return;
  }
  if (millis() - lastStep < 40) return; // at most 25 degrees/second
  lastStep = millis();
  if (pose[movingChannel] == goal) { moving = false; done(activeCommand); return; }
  pose[movingChannel] += (goal > pose[movingChannel]) ? 1 : -1;
  writeAngle(movingChannel);
}
