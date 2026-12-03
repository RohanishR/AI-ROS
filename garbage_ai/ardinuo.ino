#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

Adafruit_PWMServoDriver pwm(0x40);

// PCA9685 channels
const uint8_t S0 = 0;  // Base
const uint8_t S1 = 1;  // Shoulder
const uint8_t S2 = 2;  // Elbow
const uint8_t S3 = 3;  // Wrist
const uint8_t S4 = 4;  // Auxiliary joint
const uint8_t S5 = 5;  // Gripper

// Use your previously tested pulse settings.
// These must be calibrated for your individual servos.
const int PULSE_MIN = 150;
const int PULSE_MAX = 600;

const int GRIP_OPEN = 120;
const int GRIP_CLOSED = 30;

const int STEP_DELAY_MS = 20;

// Initial commanded positions; verify the real arm pose
// before running a complete sequence.
int current[6] = {90, 120, 90, 10, 100, 30};

bool busy = false;

int angleToPulse(int angle) {
  angle = constrain(angle, 0, 180);
  return map(angle, 0, 180, PULSE_MIN, PULSE_MAX);
}

void writeServo(uint8_t ch, int angle) {
  pwm.setPWM(ch, 0, angleToPulse(angle));
}

void moveJoint(uint8_t ch, int target) {
  target = constrain(target, 0, 180);

  int start = current[ch];
  int step = (target >= start) ? 1 : -1;

  for (int a = start; a != target; a += step) {
    writeServo(ch, a);
    delay(STEP_DELAY_MS);
  }

  writeServo(ch, target);
  current[ch] = target;
  delay(250);
}

// Move joints in a deliberate order.
// This is not collision-aware motion planning.
void moveBody(int base, int shoulder, int elbow,
              int wrist, int auxiliary) {
  moveJoint(S1, shoulder);
  moveJoint(S2, elbow);
  moveJoint(S3, wrist);
  moveJoint(S4, auxiliary);
  moveJoint(S0, base);
}

void homePosition() {
  Serial.println("Moving to HOME...");

  moveBody(90, 120, 90, 10, 100);
  moveJoint(S5, GRIP_CLOSED);

  Serial.println("Home pose commanded.");
}

void pickObject() {
  Serial.println("Starting PICKUP...");

  // Open gripper before approaching the object.
  moveJoint(S5, GRIP_OPEN);

  // Approach the fixed pickup location.
  moveBody(90, 80, 140, 10, 100);

  delay(500);

  // Grip the object.
  moveJoint(S5, GRIP_CLOSED);
  delay(500);

  // Lift by returning to the defined home body pose.
  // Keep the gripper closed while carrying the object.
  moveBody(90, 120, 90, 10, 100);

  Serial.println("Pickup and lift completed.");
}

void rotateToBin(int binAngle, const char* binName) {
  Serial.print("Rotating to ");
  Serial.println(binName);

  // Rotate only after returning to the raised/home body pose.
  moveJoint(S0, binAngle);
}

void dropObject() {
  Serial.println("Dropping object...");

  // Your specified drop pose.
  moveJoint(S4, 90);
  moveJoint(S5, GRIP_OPEN);

  delay(700);

  // Restore the auxiliary joint while still at the bin.
  moveJoint(S4, 100);

  Serial.println("Release commanded.");
}

void returnHome() {
  Serial.println("Returning HOME...");

  // Return base and other joints to home.
  moveBody(90, 120, 90, 10, 100);

  // Empty gripper returns to your home setting.
  moveJoint(S5, GRIP_CLOSED);

  Serial.println("Home pose restored.");
}

void sortWaste(int binAngle, const char* binName) {
  if (busy) return;
  busy = true;

  Serial.println();
  Serial.println("===== SORT CYCLE START =====");

  pickObject();
  rotateToBin(binAngle, binName);
  dropObject();
  returnHome();

  Serial.println("===== SORT CYCLE COMPLETE =====");
  Serial.println();

  busy = false;
}

void printHelp() {
  Serial.println();
  Serial.println("Robotic arm sorting controller");
  Serial.println("Commands:");
  Serial.println("  home    - Move to home pose");
  Serial.println("  metal   - Pick and drop in metal bin (S0=180)");
  Serial.println("  plastic - Pick and drop in plastic bin (S0=0)");
  Serial.println("  paper   - Pick and drop in paper bin (S0=45)");
  Serial.println("  glass   - Pick and drop in glass bin (S0=135)");
  Serial.println("  help    - Show commands");
  Serial.println();
}

void setup() {
  Serial.begin(9600);
  Serial.setTimeout(100);

  Wire.begin();
  pwm.begin();
  pwm.setPWMFreq(50);

  delay(500);

  // Do not automatically move at startup.
  Serial.println("PCA9685 sorting controller ready.");
  Serial.println("Check the actual arm pose before use.");
  printHelp();
}

void loop() {
  if (!Serial.available() || busy) return;

  String command = Serial.readStringUntil('\n');
  command.trim();
  command.toLowerCase();

  if (command == "help") {
    printHelp();
  }
  else if (command == "home") {
    homePosition();
  }
  else if (command == "metal") {
    sortWaste(180, "METAL");
  }
  else if (command == "plastic") {
    sortWaste(0, "PLASTIC");
  }
  else if (command == "paper") {
    sortWaste(45, "PAPER");
  }
  else if (command == "glass") {
    sortWaste(135, "GLASS");
  }
  else {
    Serial.println("Unknown command. Type help.");
  }
}
