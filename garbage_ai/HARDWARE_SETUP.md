# Uno + PCA9685: supervised arm-motion stage

Verification on 2026-10-18: Python test suite passed (91 tests). The locked
firmware compiled for `arduino:avr:uno` using AVR core 1.8.8, Adafruit PWM Servo
Driver Library 3.0.3 and BusIO 1.17.4: 7,716 bytes flash, 564 bytes static RAM.
The PWM library was installed during verification; pyserial was already
available in C:\Python313\python.exe. No firmware was uploaded, serial port
opened, or hardware movement tested. Recompile after entering real calibration.

This extension is separate from the AI application and does not implement ROS2.
It previews or performs an **unloaded, operator-confirmed motion test**, not a
complete pick-and-drop cycle. Camera detections cannot trigger movement.
Channel 5/gripper is postponed: no open/close/hold angle was supplied. It is OFF
after firmware startup, not actively holding its old position. Disconnect it
and mechanically secure anything that could fall. No object should be carried
during this test.

## Recorded poses (channels 0,1,2,3,4)

| Pose | Angles in degrees |
|---|---|
| Pickup/home | 90, 90, 180, 20, 100 |
| Raised/clearance | 90, 150, 180, 20, 100 |
| Metal bin, lowered | 130, 90, 180, 20, 100 |
| Plastic bin, lowered | 180, 90, 180, 20, 100 |
| Glass bin, lowered | 0, 90, 180, 20, 100 |
| Paper | Disabled; proposed S0=40 awaiting confirmation |
| Organic | Disabled; no position provided |

Your S1=150 pose is treated as clearance; verify this physically. The sequence
raises S1, rotates S0, lowers S1, raises S1, rotates to 90, and lowers to home.
S2–S4 stay at your values. No arbitrary Cartesian pickup location is inferred.

## Wiring (power OFF while wiring)

| Arduino Uno | PCA9685 |
|---|---|
| 5V | VCC (logic only) |
| GND | GND |
| A4 / SDA | SDA |
| A5 / SCL | SCL |
| D7 | OE |

Connect an external pull-up (e.g. 10 kΩ) between OE and logic VCC, and verify OE
is HIGH during reset on your board (check onboard pull-downs). Firmware pulls OE
LOW only after explicit initialization. Wire servo signal leads to channels
0–4 with correct V+/GND polarity. Use default I2C address 0x40.

Use a separate regulated servo supply to PCA9685 V+ and GND; join its ground to
Uno/PCA9685 ground. Choose voltage and current capacity from your servo ratings
and combined load/stall currents. **Do not power the arm servos from Uno 5V or
USB.** See the official [Adafruit wiring guide](https://learn.adafruit.com/16-channel-pwm-servo-driver/hooking-it-up).

Secure the base, support the arm, keep the sweep clear, and provide an accessible
servo-power cutoff. Removing power or disabling PWM can make the arm fall.
Software STOP is not a safety-rated emergency stop.

## Required PWM calibration before movement

Degree values alone do not specify PWM pulse widths. In
`firmware/garbage_arm/calibration.h`, enter per-channel pulse widths at commanded
0° and 180° and the frequency from the sketch you used to calibrate these poses.
These are the endpoints of that sketch's conversion, not an instruction to
move every joint through its whole range. If your old calibration uses PCA
counts, share the sketch; do not substitute guessed microseconds.

Default endpoints are zero and `CALIBRATION_CONFIRMED=false`, so firmware
rejects initialization/motion. Verify mechanically allowed limits, especially
S2=180 and S0=0/180, and pulse mapping before setting the flag true. Frequency
defaults to 50 Hz but must match your servo/calibration. A supported unloaded
arm must already be at the home pose before INIT_HOME. There is no encoder or
homing sensor: initialization from another pose can cause a sudden movement.

## Firmware setup

In Arduino IDE, select **Arduino Uno**, install **Adafruit PWM Servo Driver
Library** and its **Adafruit BusIO** dependency using Library Manager. Use a
recent Arduino AVR Boards core supporting Wire timeouts. Open
`firmware/garbage_arm/garbage_arm.ino`; calibration.h is in the same folder.
Verify/compile first. Upload only with servo power disconnected and the arm
supported. The supplied locked firmware can be uploaded for communication
checks, but cannot move the servos. No upload is performed by the Python script.

The driver API follows the official [Adafruit library](https://github.com/adafruit/Adafruit-PWM-Servo-Driver-Library).

## Windows commands

From PowerShell:

```powershell
cd "C:\Users\charu\Desktop\Project\AI ROS\garbage_ai"
C:\Python313\python.exe scripts/arm_control.py --category METAL
C:\Python313\python.exe scripts/arm_control.py --category PLASTIC
C:\Python313\python.exe scripts/arm_control.py --category GLASS
```

These are dry runs: no serial port opens and nothing moves. Optional serial setup:

```powershell
C:\Python313\python.exe -m pip install -r requirements-arm.txt
C:\Python313\python.exe -m serial.tools.list_ports
```

Only AFTER calibration, wiring and mechanical checks, replace COM3 with your
listed Uno port, close Arduino Serial Monitor, and run:

```powershell
C:\Python313\python.exe scripts/arm_control.py --category METAL --port COM3 --execute
```

The script requires SUPPORTED before opening USB (which may reset Uno), HOME
before enabling pulses, then Enter before each movement. Anything else cancels.
Ctrl+C sends a best-effort STOP. On Linux use your environment's `python` and
the actual device such as `/dev/ttyACM0`; configure serial group access as needed.

## Protocol and failure behavior

115200 baud, ASCII newline commands: HELLO, INIT_HOME, LIFT, ROTATE angle,
LOWER, PING, STOP, DISABLE. Replies are `DONE <command>` or `ERR <reason>`.
PING has no reply. Python matches completions and never retries motion.
Rotation is rejected unless commanded S1 is 150. Moves interpolate one degree
per 40 ms; physical speed/load/arrival are not measured. During movement the
client sends heartbeat PING every 0.5 seconds. A 2-second heartbeat loss stops
interpolation and locks movement while retaining the last PWM command.

STOP also locks movement and keeps PWM holding the last commanded pose;
DISABLE/reset disables outputs and may release the arm. Neither guarantees
physical stopping or holding. Reinitialization requires physically returning
the supported arm to home, not blindly repeating the command. I2C write failure
disables outputs. A frozen MCU/power failure still needs physical safeguards.

## Future integration and limitations

`src.arm.motion_plan(config, category)` is independent of YOLO, serial and ROS2.
`src.arm.ArmLink` handles a serial transport. The existing detector continues to
return structured detections, but is deliberately not wired to arm execution.
Before integration: calibrate gripper open/closed positions, confirm paper and
organic bins, validate collision-free paths and payloads, add object selection,
stable multi-frame classification and operator approval. Current vision results
remain unreliable; see DETECTION_DIAGNOSIS.md. Bounding boxes are not 3D robot
coordinates; moving pickups need calibration and depth/another positioning method.
