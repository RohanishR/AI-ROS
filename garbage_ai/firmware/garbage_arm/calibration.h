#pragma once
// Fill with the SAME PWM endpoints/frequency used for your angle calibration.
// Do not guess generic 500..2500 us: 0/180 may hit mechanical stops.
// Array order = PCA9685 channels 0,1,2,3,4. Never channel 5.
const bool CALIBRATION_CONFIRMED = false;
const unsigned int PWM_HZ = 50;
const unsigned int PULSE_AT_0_US[5] = {0, 0, 0, 0, 0};
const unsigned int PULSE_AT_180_US[5] = {0, 0, 0, 0, 0};
// These are commanded-angle bounds, not proof of mechanical clearance.
const int MIN_DEG[5] = {0, 90, 180, 20, 100};
const int MAX_DEG[5] = {180, 150, 180, 20, 100};
