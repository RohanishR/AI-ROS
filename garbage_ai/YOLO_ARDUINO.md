# YOLO to your working Arduino sketch — no ROS

## Updated control: automatic 3-second pickup (2026-10-22)

Sorting mode now starts a cycle automatically after a single supported category
remains above the arm confidence threshold for 3 continuous seconds and passes
the 10-frame stability check. C still triggers earlier once the existing
1.5-second/10-frame stability check passes. Invalid, low-confidence, changed or
multiple credible detections reset the countdown. No motion is queued while busy.
Q/Esc exits before a pending send, but cannot stop an already-running Arduino cycle.

After either trigger, the view must clear of proposals >=25% confidence for
1 second AFTER completion before another object can trigger. Remove the old
object fully; a failed pickup must not repeatedly restart the arm. This visual
gate is not a physical presence sensor. Automatic starts still require keeping
hands outside the workspace; wrong classifications can route to wrong bins.

Run `python main.py --source 1 --sort --port COM3 --execute` with your existing
Arduino sketch. Omit --execute/--port for a no-motion preview. No Arduino upload
is needed. These controls supersede the older C-only instructions below.

## Recommended: use your existing main.py detector

`python main.py` now defaults to camera 0, without serial control. To use exactly
the same model, mapping, image size, device and category thresholds with sorting:

```powershell
python main.py --sort
python main.py --sort --port COM3 --execute
```

The first is a dry run; the second enables actual commands after confirmation.
Replace COM3 with your Uno port. Use `--source 1` for camera 1 if needed.
Observation starts automatically; C confirms a stable category; Q quits.
No terminal READY prompt or N key is required. `--arm-conf` defaults to 0.40 and only gates arm
commands; it does not change the displayed YOLO classification. Weak/UNKNOWN
or multiple detections still block commands. Low-confidence predictions visible
in main.py may therefore not qualify to move the arm. The older standalone
`scripts/yolo_sort.py` command below uses its own detector settings; prefer
`main.py --sort` to retain your main.py configuration.

The window now displays the blocking reason or stability progress. Click the
camera window before pressing C (upper- or lowercase works). Hidden proposals
below min(0.25, arm threshold) are excluded from the sorting gate; credible
UNKNOWN/multiple proposals still block it. Pressing C too early prints why no
command was sent. A real send prints SENT, followed by Arduino messages. Missing
cycle-start acknowledgement after 5 seconds faults without retrying. This does
not guarantee that the arm stopped or that no physical movement occurred.

Use **the previous working sketch you pasted in chat**, which accepts lowercase
`metal`, `plastic`, `paper`, `glass`, `help` at **9600 baud**. Upload that sketch
using Arduino IDE, with servo power disconnected and the arm supported. This
bridge does NOT use `firmware/garbage_arm/garbage_arm.ino` or `scripts/arm_control.py`:
those implement a different protocol at 115200 baud. Do not mix the two.

The working sketch is authoritative for this integration:

| Setting | Value |
|---|---|
| PWM endpoints | 150–600 PCA9685 counts, NOT microseconds |
| PWM frequency | 50 Hz |
| Initial/home body | 90, 120, 90, 10, 100 |
| Pickup body | 90, 80, 140, 10, 100 |
| Gripper open / closed | 120 / 30 |
| Metal / plastic / paper / glass base | 180 / 0 / 45 / 135 |

These differ from your earlier listed poses. Python sends category strings only;
it does not change angles or operate individual servos. Organic and UNKNOWN
never generate commands. The sketch assumes `current[]` matches the physical
arm at startup, although it does not measure it. Verify/support the starting
pose before motion. Do not blindly use `home` from an unknown physical pose.

## Commands (PowerShell)

```powershell
cd "C:\Users\charu\Desktop\Project\AI ROS\garbage_ai"
C:\Python313\python.exe -m pip install -r requirements-arm.txt
C:\Python313\python.exe -m serial.tools.list_ports
```

First check YOLO without connecting the arm:

```powershellPS C:\Users\charu\Desktop\Project\AI ROS\garbage_ai> python main.py  
```

Try `--source 1` if your camera is index 1, or `--device cpu` without CUDA.
Click the camera window so it receives keyboard input:

1. Put one object at the calibrated fixed pickup center; remove hands.
2. Click the camera window; observation is already running.
3. Wait for a stable category (at least 10 consecutive frames and 1.5 seconds).
4. Visually verify the category and pickup placement, then press **C** to confirm.
5. Dry run prints the command without sending it. Each next object requires **C** again.

After confirming wiring, physical clearances and the working Arduino sketch,
close Arduino Serial Monitor. Substitute the actual Uno port for COM3:

```powershell
C:\Python313\python.exe scripts/yolo_sort.py --source 0 --device 0 --port COM3 --execute
```

Check/support the arm's initial pose BEFORE running --execute; it opens USB immediately.
The program checks the sketch's `help` response before allowing motion. In the
camera window, C works as above, but now sends a real sorting command.
Further commands are blocked until the sketch reports SORT CYCLE COMPLETE.
No commands are automatically retried. Observation restarts after completion;
the next object requires C again. Tap C; do not hold it down.

**Q/Esc/Ctrl+C closes Python; it cannot stop an Arduino cycle already running.**
The working sketch uses blocking delay/move loops and cannot process STOP during
movement. Have a physical servo-power cutoff and support against collapse when
power is removed. Never reach into the moving arm. A lost connection or timeout
does not prove the arm stopped; inspect before reconnecting or restarting.

## Camera and classification

Mount a fixed camera above the pickup area, looking down, outside the arm sweep.
Use diffuse lighting and a plain matte surface. Keep one object visible at a
marked pickup center. Camera height depends on field of view: the whole object
should be clearly visible. No depth, pixel-to-robot mapping or ROS is used.

The default sorting threshold is 0.40 for ALL classes, intentionally separate
from the general preview's lower plastic threshold. `--conf` can change it, but
lowering it may produce wrong bins; existing weights are unreliable on some
classes. If no stable category appears, improve lighting/placement or training;
do not assume silence is a serial fault. Multiple model proposals (including
UNKNOWN proposals above the 0.25 detection floor), unsupported classes and low
confidence reset stability. Undetected objects cannot be ruled out by software.
Manual confirmation is required because repeated predictions are not proof of
material identity, pickup alignment or a safe path.

`src/yolo_sorting.py` contains independently testable stability and serial logic.
No serial port is opened without --execute. Real model-to-arm operation still
requires a supervised hardware test; software tests cannot verify grip or motion.
