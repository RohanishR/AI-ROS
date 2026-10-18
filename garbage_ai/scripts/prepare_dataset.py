import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.preparation import prepare_dataset


def main():
    parser = argparse.ArgumentParser(description='Convert/merge mapped COCO/YOLO sources with group-aware splits')
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--dest', required=True)
    parser.add_argument('--ratios', nargs=3, type=float, default=(0.7, 0.2, 0.1))
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    try:
        report = prepare_dataset(args.manifest, args.dest, args.ratios, args.seed)
        print(json.dumps(report, indent=2))
        return 0 if report['valid'] else 2
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f'Preparation error: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
