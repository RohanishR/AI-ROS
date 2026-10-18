from .utils import CATEGORIES, number, read_yaml


class WasteClassifier:
    def __init__(self, mapping_path, confidence_threshold=0.6, category_thresholds=None):
        self.threshold = number(confidence_threshold, 'confidence_threshold', 0, 1)
        if category_thresholds is not None and not isinstance(category_thresholds, dict):
            raise ValueError('category_thresholds must be a category-to-threshold mapping')
        self.category_thresholds = dict(category_thresholds or {})
        for category, threshold in self.category_thresholds.items():
            if category not in CATEGORIES:
                raise ValueError(f'Invalid threshold category: {category}')
            number(threshold, f'{category} threshold', 0, 1)
        data = read_yaml(mapping_path)
        mapping = data.get('mapping')
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError('class_mapping must contain a nonempty mapping')
        self.mapping = {}
        for name, category in mapping.items():
            if not isinstance(name, str) or not name.strip() or category not in (*CATEGORIES, 'UNKNOWN'):
                raise ValueError(f'Invalid class mapping: {name!r}: {category!r}')
            key = name.strip().casefold()
            if key in self.mapping:
                raise ValueError(f'Duplicate normalized class name: {name}')
            self.mapping[key] = category

    def classify(self, class_name, confidence):
        number(confidence, 'confidence', 0, 1)
        category = self.mapping.get(class_name.strip().casefold(), 'UNKNOWN')
        threshold = self.category_thresholds.get(category, self.threshold)
        return category if confidence >= threshold else 'UNKNOWN'
