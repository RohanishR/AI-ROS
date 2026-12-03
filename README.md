# 🤖 Robotic Arm Waste Sorting Controller

An Arduino-based robotic arm controller designed for an automated waste segregation system. The system uses an Arduino Uno and PCA9685 PWM servo driver to control a six-servo robotic arm and perform predefined waste-sorting movements.

The controller supports separate sorting sequences for **Metal, Plastic, Paper, and Glass** using predefined robotic arm positions.

## ✨ Features

- Six-servo robotic arm control using PCA9685.
- Smooth, gradual servo movements.
- Predefined home position.
- Fixed-position object pickup sequence.
- Separate sorting positions for different waste categories.
- Automated pick, lift, rotate, drop-position, and return-home sequences.
- Serial Monitor-based command interface.
- Individual servo channel configuration.
- Gripper stop-signal safety handling.

## 🛠️ Hardware Requirements

| Component | Quantity |
|---|---:|
| Arduino Uno | 1 |
| PCA9685 16-channel PWM Servo Driver | 1 |
| MG995 Servo Motors | 3 |
| SG90 Servo Motors | 2 |
| MG90S Servo Motor | 1 |
| External 5V, 10A power supply | 1 |
| Jumper wires | As required |
| Robotic arm mechanical assembly | 1 |

*Note: The servo assignments and quantities should be checked against the actual assembled hardware before operation.*

## 💻 Software Requirements

- Arduino IDE
- Adafruit PWM Servo Driver Library
- Wire Library (included with Arduino)
- Arduino Uno board support

### Required Arduino Library

Install the following library through Arduino IDE:

`Adafruit PWM Servo Driver Library`

## 🔌 Hardware Connections

### Arduino Uno to PCA9685

| Arduino Uno | PCA9685 |
|---|---|
| 5V | VCC |
| GND | GND |
| A4 | SDA |
| A5 | SCL |

### Servo Channel Mapping

| PCA9685 Channel | Joint | Servo |
|---|---|---|
| Channel 0 | Base | MG995 |
| Channel 1 | Shoulder | MG995 |
| Channel 2 | Elbow | MG995 |
| Channel 3 | Wrist | SG90 |
| Channel 4 | Gripper | MG90S |
| Channel 5 | Auxiliary Joint | SG90 |

### External Power Supply

- Connect the external servo supply positive terminal to PCA9685 V+.
- Connect the supply negative terminal to PCA9685 GND.
- Connect Arduino GND and PCA9685 GND together.
- Connect Arduino 5V to PCA9685 VCC for logic power.

**Important:** Never power multiple servos directly from the Arduino 5V pin. Check the PCA9685 board's V+ voltage rating and the servos' voltage requirements before connecting power.

## ⚙️ Servo Configuration

The controller uses a 50 Hz PWM frequency.

| Parameter | Value |
|---|---:|
| PWM Frequency | 50 Hz |
| Initial pulse range | 205–410 |
| Movement step delay | 20 ms |
| Gripper channel | 4 |
| Gripper stop pulse | 300 |

The pulse range is an initial configuration and must be calibrated for each servo individually.

### Gripper Configuration

The MG90S used in the current assembly exhibited the following behavior during testing:

| Pulse value | Observed behavior |
|---:|---|
| 295 | Rotates forward |
| 300 | Stops |
| 325 | Rotates backward |

Because this behavior resembles a continuous-rotation servo, the current controller sends a stop signal to the gripper rather than attempting angle-based opening and closing.

**Gripper opening and closing are currently disabled.** Confirm the servo type and calibrate it before enabling automatic gripping.

## 🤖 Robotic Arm Positions

The controller uses predefined positions for the robotic arm.

### Home Position

| Joint | Angle |
|---|---:|
| Base | 90° |
| Shoulder | 120° |
| Elbow | 90° |
| Wrist | 10° |
| Auxiliary | 100° |

### Pickup Position

| Joint | Angle |
|---|---:|
| Base | 90° |
| Shoulder | 80° |
| Elbow | 140° |
| Wrist | 10° |
| Auxiliary | 100° |

### Waste Sorting Positions

| Waste Category | Base Rotation |
|---|---:|
| Metal | 180° |
| Plastic | 0° |
| Paper | 45° |
| Glass | 135° |

These angles are predefined movement commands and should be calibrated according to the physical arm assembly and bin positions.

## 🔄 Working Principle

The robotic arm follows a predefined sequence when a sorting command is received.

1. **Command Input:** The user sends a waste category through the Arduino Serial Monitor.
2. **Pickup:** The robotic arm moves toward the fixed pickup position.
3. **Lift:** The arm returns to its raised position.
4. **Bin Selection:** The base rotates toward the selected waste bin.
5. **Drop Position:** The auxiliary joint moves to the predefined drop position.
6. **Return:** The robotic arm returns to its home position.

*The current firmware demonstrates the movement sequence. Automatic gripping and object release are not yet enabled.*

## 🖥️ Serial Monitor Commands

Set the Arduino Serial Monitor to **9600 baud**.

| Command | Function |
|---|---|
| `home` | Move the robotic arm to its home position |
| `metal` | Execute the metal sorting movement sequence |
| `plastic` | Execute the plastic sorting movement sequence |
| `paper` | Execute the paper sorting movement sequence |
| `glass` | Execute the glass sorting movement sequence |
| `gripstop` | Send the gripper stop signal |
| `help` | Display available commands |

### Example

```text
Robotic Arm Sorting Controller
home
metal
plastic
paper
glass
gripstop
help
```

## 📂 Project Structure

```text
Robotic-Arm-Waste-Sorting/
│
├── Arduino/
│   └── waste_sorting_controller.ino
│
├── README.md
│
└── docs/
    ├── circuit_diagram.png
    └── robotic_arm_setup.png
```

## 🚀 Installation and Setup

1. Clone this repository:

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
```

2. Open the Arduino IDE.

3. Install the Adafruit PWM Servo Driver Library.

4. Connect the Arduino Uno to your computer.

5. Connect the PCA9685 and servo motors according to the wiring table.

6. Open `waste_sorting_controller.ino`.

7. Select:
   - Board: Arduino Uno
   - Port: Your Arduino COM port

8. Upload the program.

9. Open Serial Monitor at 9600 baud.

10. Enter `help` to view the available commands.

11. Test the arm without an object before running a sorting sequence.

## ⚠️ Safety Precautions

- Use an appropriate external power supply for the servo motors.
- Ensure all grounds are connected correctly.
- Verify servo channel mapping before operation.
- Calibrate each servo's movement limits.
- Keep the arm clear of obstacles during testing.
- Do not force servos against mechanical limits.
- Disconnect power before changing servo wiring.
- Do not run automatic sorting until all joints have been tested.
- The current gripper implementation only sends a stop signal; it does not provide reliable gripping.

## 🔮 Future Improvements

- Integrate a YOLO-based waste classification model.
- Connect the AI classification system to the Arduino controller.
- Implement automatic gripper opening and closing.
- Add object detection and pickup confirmation.
- Integrate ESP32 or serial communication for external control.
- Add real-time robotic arm monitoring through a web dashboard.
- Implement collision-aware motion planning.
- Automate the complete waste segregation process.

## 🎯 Project Objective

The objective of this project is to develop an automated waste segregation mechanism using a robotic arm. By combining computer vision-based waste classification with predefined robotic arm movements, the system aims to identify different waste categories and direct them toward their respective collection bins.

## 👨‍💻 Technologies Used

- Arduino C++
- Arduino Uno
- PCA9685 PWM Servo Driver
- MG995, SG90 and MG90S servo motors
- Embedded Systems
- Robotics and Automation
- Computer Vision Integration (planned)

---

**Project Status:** Robotic arm movement controller implemented; automatic gripper operation and AI integration are pending.
