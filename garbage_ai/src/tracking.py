"""Small greedy IoU tracker for event deduplication, not physical identity."""
from .utils import number, integer


def iou(a, b):
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - intersection
    return intersection / union if union else 0


class ObjectTracker:
    def __init__(self, threshold=0.4, max_age=10):
        self.threshold = number(threshold, 'tracking IoU', 0.01, 1)
        self.max_age = integer(max_age, 'max_age')
        self.tracks = {}
        self.next_id = 1
        self.frame = 0

    def update(self, detections):
        self.frame += 1
        self.tracks = {k: v for k, v in self.tracks.items() if self.frame-v['seen'] <= self.max_age}
        available = set(self.tracks)
        for det in sorted(detections, key=lambda d: d['confidence'], reverse=True):
            matches = [(iou(det['bbox'], self.tracks[k]['bbox']), k) for k in available
                       if self.tracks[k]['class_name'] == det['class_name']]
            score, key = max(matches, default=(0, None))
            if score < self.threshold:
                key = None
            fresh = key is None
            if fresh:
                key = self.next_id
                self.next_id += 1
            else:
                available.remove(key)
            changed = not fresh and self.tracks[key]['category'] != det['category']
            self.tracks[key] = dict(det, seen=self.frame)
            det.update(track_id=key, is_new=fresh, category_changed=changed)
        return detections
