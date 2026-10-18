import cv2

COLORS = {'PLASTIC': (0, 165, 255), 'PAPER': (255, 255, 0), 'METAL': (180, 180, 180),
          'GLASS': (255, 100, 30), 'ORGANIC': (50, 200, 50), 'UNKNOWN': (30, 30, 240)}


def annotate(image, result, show_unknown=False):
    frame = image.copy()
    for det in result['detections']:
        if det['category'] == 'UNKNOWN' and not show_unknown:
            continue
        x1, y1, x2, y2 = [round(v) for v in det['bbox']]
        color = COLORS[det['category']]
        label = (f"UNCERTAIN (guess: {det['class_name']} {det['confidence']:.0%})"
                 if det['category'] == 'UNKNOWN' else f"{det['category']} {det['confidence']:.0%}")
        if 'track_id' in det:
            label += f" #{det['track_id']}"
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, label, (max(0, x1), max(18, y1-6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2, cv2.LINE_AA)
    accepted = sum(d['category'] != 'UNKNOWN' for d in result['detections'])
    uncertain = len(result['detections']) - accepted
    text = f"FPS {result.get('fps', 0):.1f} | inference {result['inference_time_ms']:.1f} ms | accepted {accepted} | uncertain {uncertain}"
    cv2.putText(frame, text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(frame, text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return frame
