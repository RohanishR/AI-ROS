import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.dataset_validator import validate_dataset
from src.utils import write_json


def main():
    parser = argparse.ArgumentParser(description='Validate local five-class YOLO detection data')
    parser.add_argument('--data', required=True)
    parser.add_argument('--report')
    parser.add_argument('--allow-missing-classes', action='store_true')
    args = parser.parse_args()
    try:
        report = validate_dataset(args.data, not args.allow_missing_classes)
        if args.report:
            write_json(args.report, report)
        print(json.dumps(report, indent=2))
        return 0 if report['valid'] else 2
    except (ValueError, OSError) as exc:
        parser.exit(2, f'Dataset error: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
