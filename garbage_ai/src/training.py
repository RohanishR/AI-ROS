import hashlib
import importlib.metadata
import shutil
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .dataset_validator import dataset_spec, validate_dataset
from .utils import CATEGORIES, ROOT, device_name, integer, number, write_json


def new_run(root, prefix):
    path = Path(root).resolve() / (prefix + '_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'))
    path.mkdir(parents=True, exist_ok=False)
    return path


def checked_data(data, run):
    report = validate_dataset(data)
    write_json(run / 'dataset_report.json', report)
    if not report['valid']:
        raise ValueError('Dataset failed validation: ' + '; '.join(report['errors'][:8]))
    if not report['groups_checked']:
        raise ValueError('Training/evaluation requires manifest.yaml capture groups; prepare data using scripts/prepare_dataset.py or supply an audited groups manifest')
    root, names, splits = dataset_spec(data)
    normalized = dict(path=str(root), names=names, **{k: str(v) for k, v in splits.items()})
    target = run / 'data.yaml'
    target.write_text(yaml.safe_dump(normalized), encoding='utf-8')
    return target


def train_model(data, weights='yolov8n.pt', epochs=100, batch=8, imgsz=640,
                device='auto', lr0=0.001, patience=20, seed=42,
                project=ROOT / 'outputs/train', export=ROOT / 'models/best.pt', workers=0):
    for name, value in [('epochs', epochs), ('batch', batch), ('patience', patience)]:
        integer(value, name)
    integer(imgsz, 'imgsz', 32)
    integer(seed, 'seed', 0)
    integer(workers, 'workers', 0)
    number(lr0, 'lr0', 1e-9, 1)
    resolved_device = device_name(device)
    # Download is permitted only for this explicit pretrained training default.
    if not Path(weights).is_file() and weights != 'yolov8n.pt':
        raise FileNotFoundError(f'Training weights missing: {weights}')
    run = new_run(project, 'train')
    request = dict(data=str(Path(data).resolve()), weights=str(weights), epochs=epochs, batch=batch,
                   imgsz=imgsz, device=resolved_device, requested_device=device, lr0=lr0,
                   patience=patience, seed=seed, workers=workers, optimizer='AdamW')
    request['versions'] = {p: importlib.metadata.version(p) for p in ('ultralytics', 'torch', 'numpy')}
    write_json(run / 'run_config.json', request)
    write_json(run / 'status.json', dict(status='validating'))
    try:
        normalized = checked_data(data, run)
        from ultralytics import YOLO
        model = YOLO(str(weights))
        write_json(run / 'status.json', dict(status='training'))
        model.train(data=str(normalized), epochs=epochs, batch=batch, imgsz=imgsz,
                    device=resolved_device, lr0=lr0, optimizer='AdamW', patience=patience,
                    seed=seed, workers=workers, project=str(run.parent), name=run.name,
                    exist_ok=True, save=True, plots=True, pretrained=True)
        best = run / 'weights/best.pt'
        if not best.is_file():
            raise RuntimeError(f'Training returned without checkpoint: {best}')
        export = Path(export).resolve()
        export.parent.mkdir(parents=True, exist_ok=True)
        # Preserve any existing default model before selecting the new one.
        if export.exists():
            shutil.copy2(export, run / 'previous_export.pt')
        if export != best.resolve():
            shutil.copy2(best, export)
        write_json(run / 'status.json', dict(status='completed', best=str(best), exported=str(export)))
        return run
    except BaseException as exc:
        oom = 'out of memory' in str(exc).lower()
        message = str(exc)
        if oom:
            message += ' Reduce --batch (try 1), --imgsz (try 320), or use --device cpu; partial run is retained.'
        write_json(run / 'status.json', dict(status='interrupted' if isinstance(exc, KeyboardInterrupt) else 'failed', error=message))
        if oom:
            raise RuntimeError(message) from exc
        raise


def evaluate_model(weights, data, split='test', device='auto', imgsz=640,
                   batch=8, project=ROOT / 'outputs/evaluation'):
    weights = Path(weights).resolve()
    if not weights.is_file():
        raise FileNotFoundError(f'Model weights missing: {weights}')
    if split not in ('val', 'test'):
        raise ValueError('Evaluation split must be val or test')
    integer(imgsz, 'imgsz', 32)
    integer(batch, 'batch')
    run = new_run(project, 'eval')
    normalized = checked_data(data, run)
    from ultralytics import YOLO
    model = YOLO(str(weights))
    names = [model.names[i] for i in range(len(model.names))]
    if [n.upper() for n in names] != list(CATEGORIES):
        raise ValueError(f'Evaluation requires five-class weights in dataset order; model names are {names}')
    options = dict(data=str(normalized), split=split, device=device_name(device), imgsz=imgsz,
                   batch=batch, workers=0, plots=True, conf=0.001, project=str(run.parent), name=run.name, exist_ok=True)
    write_json(run / 'run_config.json', dict(weights=str(weights), sha256=hashlib.sha256(weights.read_bytes()).hexdigest(), **options))
    metrics = model.val(**options)
    per_class = []
    evaluated = {int(class_id): index for index, class_id in enumerate(metrics.box.ap_class_index)}
    for class_id, name in enumerate(CATEGORIES):
        if class_id in evaluated:
            p, r, ap50, ap = metrics.box.class_result(evaluated[class_id])
            per_class.append(dict(class_name=name, precision=float(p), recall=float(r), mAP50=float(ap50), mAP50_95=float(ap)))
        else:
            per_class.append(dict(class_name=name, precision=None, recall=None, mAP50=None, mAP50_95=None))
    report = dict(split=split, precision=float(metrics.box.mp), recall=float(metrics.box.mr),
                  mAP50=float(metrics.box.map50), mAP50_95=float(metrics.box.map), per_class=per_class)
    write_json(run / 'metrics.json', report)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar([r['class_name'] for r in per_class], [r['mAP50_95'] or 0 for r in per_class])
    ax.set(ylabel='mAP50-95', ylim=(0, 1), title=f'{split} per-class AP (missing metrics shown as zero)')
    fig.tight_layout()
    fig.savefig(run / 'per_class_ap.png')
    plt.close(fig)
    return run, report
