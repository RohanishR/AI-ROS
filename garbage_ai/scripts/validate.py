import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.training import evaluate_model
from src.utils import ROOT


def main():
    parser = argparse.ArgumentParser(description='Evaluate five-class model on val or held-out test split')
    parser.add_argument('--weights', required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--split', choices=('val', 'test'), default='test')
    parser.add_argument('--device', default='auto')
    parser.add_argument('--imgsz', type=int, default=640)
    parser.add_argument('--batch', type=int, default=8)
    parser.add_argument('--project', default=str(ROOT / 'outputs/evaluation'))
    args = parser.parse_args()
    try:
        run, report = evaluate_model(**vars(args))
        print(json.dumps(report, indent=2))
        print(f'Evaluation saved: {run}')
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(2, f'Evaluation error: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
