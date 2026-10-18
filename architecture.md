# Architecture — ROS2 Smart Garbage Classification and Sorting Robot

## 1. Project Overview

The project is a **ROS2-based Smart Garbage Classification and Sorting Robot** that uses computer vision and a robotic arm to automatically identify, pick, and sort waste.

The system uses:

- USB Camera / Pi Camera
- YOLO for waste detection
- OpenCV for image processing
- ROS2 as the core communication framework
- Camera-to-robot coordinate transformation
- MoveIt 2 for robotic-arm motion planning
- Robotic arm with gripper
- Five waste bins:
  - Plastic
  - Paper
  - Metal
  - Glass
  - Organic

Development will initially be performed on a **laptop**. The system can later be migrated to a **Raspberry Pi** using the same modular ROS2 architecture.

---

## 2. High-Level System Architecture

```text
                         ┌──────────────────┐
                         │      CAMERA      │
                         │ USB / Pi Camera  │
                         └────────┬─────────┘
                                  │
                           Image Frames
                                  │
                                  ▼
                  ┌────────────────────────────┐
                  │       LAPTOP / PI          │
                  │                            │
                  │          ROS2              │
                  │                            │
                  │  YOLO + OpenCV             │
                  │  Object Detection          │
                  │  Waste Classification      │
                  │  Position Estimation       │
                  └─────────────┬──────────────┘
                                │
                    Waste Type + Target Position
                                │
                                ▼
                  ┌────────────────────────────┐
                  │    ARM CONTROLLER NODE     │
                  │                            │
                  │        MoveIt 2            │
                  │  Motion + Grasp Planning   │
                  └─────────────┬──────────────┘
                                │
                          Joint Commands
                                │
                                ▼
                     ┌────────────────────┐
                     │    ROBOTIC ARM     │
                     │    + GRIPPER       │
                     └─────────┬──────────┘
                               │
                         Pick and Place
                               │
                               ▼
       ┌──────────┬──────────┬──────────┬──────────┬──────────┐
       │          │          │          │          │          │
    Plastic     Paper      Metal      Glass     Organic
       Bin        Bin        Bin        Bin        Bin
```

---

## 3. Core Processing Pipeline

```text
Garbage placed in workspace
            ↓
Camera captures image
            ↓
ROS2 Camera Node
            ↓
YOLO + OpenCV
            ↓
Object Detection
            ↓
Waste Classification
            ↓
Bounding Box + Confidence
            ↓
Object Position Estimation
            ↓
Camera Coordinates → Robot Coordinates
            ↓
ROS2 Target Pose
            ↓
MoveIt 2 Motion Planning
            ↓
Robotic Arm moves to object
            ↓
Gripper closes
            ↓
Arm lifts object
            ↓
Arm moves to correct bin
            ↓
Gripper releases object
            ↓
Arm returns to home position
```

---

## 4. ROS2 Node Architecture

### 4.1 Camera Node

**Node:** `/camera_node`

Responsibilities:

- Capture images from the USB camera.
- Convert frames into ROS2 image messages.
- Publish the camera stream.

**Publishes:**

```text
/camera/image_raw
```

**Message:**

```text
sensor_msgs/msg/Image
```

---

### 4.2 Detection Node

**Node:** `/detection_node`

Responsibilities:

- Subscribe to camera images.
- Convert ROS2 images using `cv_bridge`.
- Run YOLO inference.
- Detect waste objects.
- Generate bounding boxes and confidence scores.

Example:

```text
Object: Plastic Bottle
Confidence: 0.96
Bounding Box: (x, y, width, height)
```

**Publishes:**

```text
/detections
```

A custom detection message can contain:

```text
class_name
confidence
x_min
y_min
x_max
y_max
```

---

### 4.3 Classification Node

**Node:** `/classification_node`

The classification node maps YOLO's detected object classes into the project's five waste categories.

```text
YOLO Class              Waste Category

plastic_bottle    →     PLASTIC
plastic_bag       →     PLASTIC
newspaper         →     PAPER
cardboard         →     PAPER
aluminum_can      →     METAL
glass_bottle      →     GLASS
banana_peel       →     ORGANIC
```

The mapping should be configurable rather than hard-coded.

**Publishes:**

```text
/waste_object
```

Example information:

```text
type: PLASTIC
confidence: 0.96
bounding_box: ...
```

---

## 5. Object Position Estimation

Classification alone is not enough for a robotic arm.

The arm must know **where the garbage is located**.

YOLO provides a bounding box:

```text
       x_min                 x_max
          │                    │
          ▼                    ▼
          ┌────────────────────┐
          │                    │
          │         ●          │
          │       center       │
          │                    │
          └────────────────────┘
          ▲                    ▲
        y_min                y_max
```

The center point is calculated as:

```text
u = (x_min + x_max) / 2
v = (y_min + y_max) / 2
```

Here `(u, v)` represents the object's position in image pixels.

For a simple flat sorting workspace, camera calibration can be used to convert the image position into robot coordinates.

For 3D positioning, a depth camera such as an Intel RealSense can provide depth information.

---

## 6. Coordinate Transformation

The system converts:

```text
Image Coordinates
       ↓
Camera Calibration
       ↓
Robot Coordinates
       ↓
Target Pose
```

Example:

```text
Image:
(u, v) = (420, 260)

        ↓

Robot:
(X, Y, Z) = (0.25, 0.12, 0.05) m
```

ROS2 TF2 can be used to manage coordinate frames such as:

```text
camera_frame
     ↓
robot_base
     ↓
arm_base
     ↓
end_effector
```

This allows the arm controller to work with consistent coordinate frames.

---

## 7. Robotic Arm Controller

**Node:**

```text
/arm_controller_node
```

Responsibilities:

- Receive the detected waste category.
- Receive the target position.
- Determine the appropriate bin position.
- Generate pick-and-place commands.
- Communicate with MoveIt 2.
- Execute the arm trajectory.

---

## 8. MoveIt 2

**MoveIt 2** is used for robotic-arm motion planning.

It calculates a safe trajectory between the current arm position and the target position.

```text
Target Object
      ↓
Target Pose
      ↓
MoveIt 2
      ↓
Motion Planning
      ↓
Collision Checking
      ↓
Joint Trajectory
      ↓
Robot Arm
```

MoveIt 2 is particularly useful because it allows the project to demonstrate ROS2-based manipulation rather than simply sending fixed servo angles.

---

## 9. Pick-and-Place Workflow

### Step 1 — Detect

YOLO detects the waste.

```text
Plastic Bottle
Confidence: 96%
```

### Step 2 — Locate

The system calculates the object's position.

```text
Target = (X, Y, Z)
```

### Step 3 — Plan

MoveIt 2 plans a path to the object.

### Step 4 — Pick

The arm:

1. Moves above the object.
2. Moves down.
3. Closes the gripper.
4. Lifts the object.

### Step 5 — Select Bin

The classification determines the destination.

```text
PLASTIC → Plastic Bin
PAPER   → Paper Bin
METAL   → Metal Bin
GLASS   → Glass Bin
ORGANIC → Organic Bin
```

### Step 6 — Place

The arm moves to the selected bin and opens the gripper.

### Step 7 — Reset

The arm returns to its home position.

---

## 10. ROS2 Communication

```text
/camera/image_raw
        │
        ▼
 /detection_node
        │
        ▼
 /detections
        │
        ▼
 /classification_node
        │
        ▼
 /waste_object
        │
        ▼
 /coordinate_node
        │
        ▼
 /target_pose
        │
        ▼
 /arm_controller_node
        │
        ▼
     MoveIt 2
        │
        ▼
  Robotic Arm
```

### Main Topics

| Topic | Publisher | Subscriber | Message |
|---|---|---|---|
| `/camera/image_raw` | Camera Node | Detection Node | `sensor_msgs/msg/Image` |
| `/detections` | Detection Node | Classification Node | Custom detection message |
| `/waste_object` | Classification Node | Coordinate/Arm Node | Custom waste message |
| `/target_pose` | Coordinate Node | Arm Controller | `geometry_msgs/msg/Pose` |

---

## 11. Services and Actions

ROS2 services can be used for short request-response operations.

Example:

```text
/reset_arm
```

The arm can also use a ROS2 action for long-running pick-and-place operations.

Example:

```text
/pick_and_place
```

An action can provide:

- Goal
- Feedback
- Result
- Cancellation

Example:

```text
Goal:
Pick PLASTIC at (X,Y,Z)
and place it in Plastic Bin.

Feedback:
Moving to object...
Gripping...
Moving to bin...
Releasing...

Result:
SUCCESS
```

---

## 12. Hardware Architecture

### Main Hardware

| Component | Purpose |
|---|---|
| Laptop | Runs ROS2, YOLO, OpenCV |
| USB Camera | Captures waste images |
| Robotic Arm | Picks and places waste |
| Gripper | Holds waste |
| ESP32/Arduino | Optional low-level hardware controller |
| Power Supply | Powers arm/controller |
| 5 Waste Bins | Collect sorted waste |
| Frame/Table | Holds the workspace |

### Optional Hardware

- Intel RealSense depth camera
- IR sensor for object presence
- Ultrasonic sensor
- Raspberry Pi
- Emergency stop button

---

## 13. Software Architecture

```text
Application Layer
        │
        ▼
Waste Detection & Classification
        │
        ▼
Position Estimation
        │
        ▼
ROS2 Middleware
        │
        ├── Topics
        ├── Services
        ├── Actions
        └── TF2
        │
        ▼
MoveIt 2
        │
        ▼
Robot Driver
        │
        ▼
Robotic Arm
```

---

## 14. Development Platform

The project will initially be developed on a laptop.

### Laptop

Runs:

- Ubuntu 22.04
- ROS2 Humble
- Python
- YOLO
- OpenCV
- MoveIt 2
- RViz2

### Hardware Connected to Laptop

```text
USB Camera ──────┐
                 │
                 ▼
              Laptop
                 │
                 ▼
            ROS2 + AI
                 │
                 ▼
           Robotic Arm
```

This provides more processing power for YOLO and makes development and debugging easier.

---

## 15. Raspberry Pi Migration

After the system works on the laptop, ROS2 can be migrated to a Raspberry Pi.

### Laptop Version

```text
Camera
  ↓
Laptop
ROS2 + YOLO
  ↓
Robotic Arm
```

### Raspberry Pi Version

```text
Pi Camera
  ↓
Raspberry Pi
ROS2 + Optimized YOLO
  ↓
Robotic Arm
```

The modular ROS2 node architecture allows the AI and robotic-control components to be moved without redesigning the entire system.

A lightweight/optimized YOLO model may be required for Raspberry Pi deployment.

---

## 16. Recommended ROS2 Package Structure

```text
garbage_sorting_ws/
└── src/
    ├── garbage_camera/
    │   └── camera_node
    │
    ├── garbage_detection/
    │   └── detection_node
    │
    ├── garbage_classification/
    │   └── classification_node
    │
    ├── garbage_coordinates/
    │   └── coordinate_node
    │
    ├── garbage_arm_control/
    │   └── arm_controller_node
    │
    └── garbage_interfaces/
        ├── msg/
        ├── srv/
        └── action/
```

---

## 17. Error Handling

The system should not allow uncertain detections to trigger the arm.

Example:

```text
YOLO Confidence < 60%
          ↓
      UNKNOWN
          ↓
 Do not pick object
          ↓
Wait for another detection
```

Other errors to handle:

- Camera disconnected
- No object detected
- Multiple objects detected
- Low AI confidence
- Arm motion failure
- Gripper failure
- Invalid target coordinates
- Obstacle/collision during motion

---

## 18. Multiple Object Handling

If multiple waste items are visible, YOLO can detect multiple objects.

Example:

```text
Bottle → Plastic → Confidence 95%
Can    → Metal   → Confidence 91%
Paper  → Paper   → Confidence 89%
```

The system should select one object at a time based on a configurable strategy, such as:

- Highest confidence
- Closest object
- Largest object
- Nearest object to the picking area

After completing one pick-and-place operation, the system processes the next object.

---

## 19. AI Model

The AI module uses a YOLO-based model trained/fine-tuned for waste detection.

Recommended approach:

```text
Pretrained YOLO
       ↓
Waste Dataset
       ↓
Fine-Tuning
       ↓
Waste Detection Model
       ↓
Webcam Testing
       ↓
ROS2 Integration
```

The final model should recognize the project's required waste categories or detailed object classes that can be mapped to:

- Plastic
- Paper
- Metal
- Glass
- Organic

---

## 20. Visualization and Debugging

RViz2 can be used to visualize:

- Robot model
- TF frames
- Target poses
- Arm movement
- Planning scene
- Sensor information

Useful ROS2 commands:

```bash
ros2 node list
ros2 topic list
ros2 topic echo /waste_object
ros2 topic echo /target_pose
ros2 action list
ros2 run rviz2 rviz2
```

---

## 21. Complete End-to-End Example

Suppose the camera sees an aluminum can.

```text
Camera
  ↓
Image
  ↓
YOLO
  ↓
"Aluminum Can"
Confidence = 94%
  ↓
Classification
  ↓
METAL
  ↓
Bounding Box Center
  ↓
Coordinate Transformation
  ↓
Robot Target Pose
  ↓
MoveIt 2
  ↓
Arm moves to can
  ↓
Gripper closes
  ↓
Arm lifts can
  ↓
Move to Metal Bin
  ↓
Gripper opens
  ↓
Can falls into Metal Bin
  ↓
Arm returns home
```

---

## 22. Future Enhancements

- Autonomous mobile robot base
- Conveyor belt for continuous feeding
- Depth camera for accurate 3D object localization
- Advanced grasp detection
- Bin fill-level monitoring
- IoT waste statistics dashboard
- More waste categories
- Improved custom dataset
- Better model fine-tuning
- Raspberry Pi/Jetson standalone deployment
- Automatic error recovery

---

## 23. Final Architecture Summary

The proposed system uses **ROS2 as the central middleware** connecting AI perception and robotic manipulation.

```text
                CAMERA
                   │
                   ▼
            ROS2 Camera Node
                   │
                   ▼
             YOLO + OpenCV
                   │
                   ▼
        Waste Detection & Classification
                   │
                   ▼
          Object Position Estimation
                   │
                   ▼
        Camera → Robot Coordinates
                   │
                   ▼
             ROS2 Target Pose
                   │
                   ▼
              MoveIt 2
                   │
                   ▼
             Robotic Arm
                   │
              ┌────┴────┐
              │ Gripper │
              └────┬────┘
                   │
                   ▼
             Pick Garbage
                   │
                   ▼
          Select Correct Bin
                   │
                   ▼
             Place Garbage
                   │
       ┌───────────┼───────────┐
       ▼           ▼           ▼
    Plastic      Paper       Metal
       Bin         Bin         Bin

       + Glass Bin + Organic Bin
```

### Core Technologies

| Technology | Role |
|---|---|
| **ROS2** | Core middleware and communication |
| **YOLO** | Waste object detection |
| **OpenCV** | Image processing |
| **Python** | AI and ROS2 node development |
| **TF2** | Coordinate transformations |
| **MoveIt 2** | Robotic-arm motion planning |
| **RViz2** | Visualization |
| **USB Camera** | Waste image acquisition |
| **Robotic Arm + Gripper** | Pick-and-place sorting |
| **ESP32/Arduino** | Optional low-level hardware control |

**Key Design Principle:** Develop and test the AI and ROS2 system on the laptop first, then migrate the same modular architecture to a Raspberry Pi if a standalone system is required.
