import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.calibration import analyze_confidence


def main():
    parser = argparse.ArgumentParser(description='Compare acceptance thresholds using only the validation split')
    parser.add_argument('--weights', required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--output', default='outputs/confidence_analysis.json')
    parser.add_argument('--device', default='auto')
    parser.add_argument('--imgsz', type=int, default=640)
    args = parser.parse_args()
    report = analyze_confidence(**vars(args))
    for row in report['results']:
        s = row['overall']
        print(f"conf={row['threshold']:.2f}: precision={s['precision']:.3f}, recall={s['recall']:.3f}, F1={s['f1']:.3f}")
    print(f'Report saved: {args.output}')


if __name__ == '__main__':
    main()
