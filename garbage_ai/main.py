import argparse
import cv2
import time
import os
from core.detector import GarbageDetector
from core.classifier import WasteClassifier
from core.visualizer import Visualizer

def process_image(source_path: str, detector, classifier, visualizer):
    print(f"Processing image: {source_path}")
    frame = cv2.imread(source_path)
    if frame is None:
        print(f"Error: Could not read image {source_path}")
        return

    detections, inf_time = detector.predict(frame)
    detections = classifier.process_detections(detections)
    
    # Print results to console
    print("-" * 15)
    for det in detections:
        print(f"Object: {det['class_name']}")
        print(f"Category: {det['final_category']}")
        print(f"Confidence: {det['confidence']*100:.0f}%")
        print("-" * 15)

    frame = visualizer.draw(frame, detections, fps=0, inference_time_ms=inf_time)
    
    os.makedirs("outputs", exist_ok=True)
    out_path = os.path.join("outputs", os.path.basename(source_path))
    cv2.imwrite(out_path, frame)
    print(f"Saved annotated image to {out_path}")

def process_video_stream(source, detector, classifier, visualizer):
    """Handles webcam, camera indices, IP streams, and video files"""
    is_cam_index = str(source).isdigit()
    is_stream_url = str(source).startswith(('http://', 'https://', 'rtsp://'))
    is_webcam = str(source).lower() == 'webcam' or is_cam_index or is_stream_url
    
    if is_cam_index:
        cam_id = int(source)
        cap = cv2.VideoCapture(cam_id)
        print(f"Starting camera (index {cam_id})... Press 'q' to quit.")
    elif is_stream_url:
        cap = cv2.VideoCapture(source)
        print(f"Connecting to stream {source}... Press 'q' to quit.")
    elif is_webcam:
        cap = cv2.VideoCapture(0)
        print("Starting default webcam... Press 'q' to quit.")
    else:
        cap = cv2.VideoCapture(source)
        print(f"Processing video: {source}")
        
        # Setup video writer
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps_in = int(cap.get(cv2.CAP_PROP_FPS)) or 30
        os.makedirs("outputs", exist_ok=True)
        out_path = os.path.join("outputs", os.path.basename(source))
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out_video = cv2.VideoWriter(out_path, fourcc, fps_in, (width, height))

    if not cap.isOpened():
        print(f"Error: Could not open video/camera source '{source}'")
        return

    fps_tracker = 0
    prev_time = time.time()

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # Inference
        detections, inf_time = detector.predict(frame)
        
        # Classification
        detections = classifier.process_detections(detections)
        
        # FPS calc
        curr_time = time.time()
        fps_tracker = 1 / (curr_time - prev_time) if (curr_time - prev_time) > 0 else 0
        prev_time = curr_time

        # Print high confidence detections occasionally (or every frame if needed)
        if is_webcam and len(detections) > 0:
            print("\033[H\033[J", end="") 
            print("-" * 15)
            for det in detections:
                print(f"Object: {det['class_name']}")
                print(f"Category: {det['final_category']}")
                print(f"Confidence: {det['confidence']*100:.0f}%")
            print("-" * 15)

        # Visualization
        frame = visualizer.draw(frame, detections, fps=fps_tracker, inference_time_ms=inf_time)
        
        if is_webcam:
            cv2.imshow('Garbage Classification AI', frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        else:
            out_video.write(frame)

    cap.release()
    if is_webcam:
        cv2.destroyAllWindows()
    else:
        out_video.release()
        print(f"Saved annotated video to {out_path}")


def list_cameras(max_tested: int = 5):
    """Scan and list available camera indices"""
    print("Scanning available camera indices...")
    found = []
    for i in range(max_tested):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            found.append(i)
            cap.release()
    if found:
        print(f"Available camera indices: {found}")
        print("Tip: If Lenovo SmartConnect is running as a webcam, try using one of these indices (e.g. --source 1)")
    else:
        print("No camera devices detected.")


def main():
    parser = argparse.ArgumentParser(description="Smart Garbage Classification AI Module")
    parser.add_argument('--source', type=str, default=None,
                        help="Source: 'webcam', camera index (e.g., '0', '1', '2'), stream URL, image (.jpg/.png), or video (.mp4)")
    parser.add_argument('--list-cameras', action='store_true',
                        help="Scan and display available camera indices")
    args = parser.parse_args()

    if args.list_cameras:
        list_cameras()
        return

    if not args.source:
        parser.error("--source is required unless using --list-cameras")

    # Initialize AI Core Components
    # Hardcoded config path for standalone testing. Later ROS2 can pass this.
    config_path = os.path.join(os.path.dirname(__file__), 'config', 'config.yaml')
    
    classifier = WasteClassifier(config_path)
    
    # Read model path, device, and confidence from config
    import yaml
    try:
        with open(config_path, 'r') as f:
            cfg = yaml.safe_load(f)
            model_path = cfg.get('model', {}).get('path', 'yolov8s.pt')
            device = cfg.get('inference', {}).get('device', 'cpu')
            conf_threshold = cfg.get('inference', {}).get('confidence_threshold', 0.35)
    except Exception:
        model_path = 'yolov8s.pt'
        device = 'cpu'
        conf_threshold = 0.35
        
    detector = GarbageDetector(model_path, device=device, conf_threshold=conf_threshold)
    visualizer = Visualizer()

    source = args.source
    
    # Route to appropriate processor
    if source.lower() == 'webcam' or source.isdigit() or source.startswith(('http://', 'https://', 'rtsp://')):
        process_video_stream(source, detector, classifier, visualizer)
    elif source.lower().endswith(('.mp4', '.avi', '.mov')):
        process_video_stream(source, detector, classifier, visualizer)
    elif source.lower().endswith(('.jpg', '.jpeg', '.png')):
        process_image(source, detector, classifier, visualizer)
    else:
        print(f"Unsupported source format '{source}'. Provide 'webcam', camera index ('1'), video file, or image file.")

if __name__ == "__main__":
    main()
