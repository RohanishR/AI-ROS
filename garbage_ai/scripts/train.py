import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.training import train_model
from src.utils import ROOT, load_config


def main():
    parser = argparse.ArgumentParser(description='Fine-tune pretrained YOLOv8 on validated five-class waste data')
    parser.add_argument('--config', default=str(ROOT / 'config/config.yaml'))
    parser.add_argument('--data', required=True)
    parser.add_argument('--weights')
    parser.add_argument('--epochs', type=int)
    parser.add_argument('--batch', type=int)
    parser.add_argument('--imgsz', type=int)
    parser.add_argument('--device')
    parser.add_argument('--lr0', type=float)
    parser.add_argument('--patience', type=int)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--workers', type=int, default=0)
    parser.add_argument('--project', default=str(ROOT / 'outputs/train'))
    parser.add_argument('--export', default=str(ROOT / 'models/best.pt'))
    args = parser.parse_args()
    try:
        cfg = load_config(args.config)
        opts = {key: getattr(args, key) if getattr(args, key) is not None else cfg['training'][key]
                for key in ('weights', 'epochs', 'batch', 'device', 'lr0', 'patience', 'seed')}
        run = train_model(args.data, imgsz=cfg['model']['img_size'] if args.imgsz is None else args.imgsz, project=args.project,
                          export=args.export, workers=args.workers, **opts)
        print(f'Training completed. Run: {run}\nBest model: {Path(args.export).resolve()}')
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(2, f'Training error: {exc}\n')
    except KeyboardInterrupt:
        parser.exit(130, 'Training interrupted; completed epoch checkpoints remain in the run directory.\n')


if __name__ == '__main__':
    raise SystemExit(main())
