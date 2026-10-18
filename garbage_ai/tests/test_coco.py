import json

import cv2
import numpy as np
import pytest
import yaml

from src.preparation import collect_sources, inside


def test_coco_explicit_mapping_exclusions_and_dimensions(tmp_path):
    images = tmp_path/'images'
    images.mkdir()
    cv2.imwrite(str(images/'one.png'), np.zeros((40, 60, 3), dtype=np.uint8))
    annotations = dict(images=[dict(id=1, file_name='one.png', width=60, height=40)],
                       categories=[dict(id=9, name='Plastic bottle'), dict(id=12, name='Composite')],
                       annotations=[dict(image_id=1, category_id=9, bbox=[6, 4, 30, 20])])
    ann = tmp_path/'annotations.json'
    ann.write_text(json.dumps(annotations))
    mapping = tmp_path/'mapping.yaml'
    mapping.write_text(yaml.safe_dump({'mapping': {'Plastic bottle': 'PLASTIC', 'Composite': None}}))
    manifest = tmp_path/'manifest.yaml'
    manifest.write_text(yaml.safe_dump({'sources': [dict(name='coco', format='coco', images=str(images), annotations=str(ann), mapping=str(mapping), independent_images=True)]}))
    records, skipped = collect_sources(manifest)
    assert records[0]['boxes'][0] == (0, 0.35, 0.35, 0.5, 0.5)
    assert not skipped
    annotations['annotations'].append(dict(image_id=1, category_id=12, bbox=[1,1,3,3]))
    ann.write_text(json.dumps(annotations))
    records, skipped = collect_sources(manifest)
    assert not records and len(skipped) == 1
    annotations['images'][0]['width'] = 100
    ann.write_text(json.dumps(annotations))
    with pytest.raises(ValueError, match='dimensions'):
        collect_sources(manifest)


def test_path_traversal_rejected(tmp_path):
    with pytest.raises(ValueError, match='escapes'):
        inside(tmp_path, '../other.png')


def coco_fixture(tmp_path):
    images = tmp_path/'images'
    images.mkdir()
    # One valid image; one resized and one orientation-mismatched image.
    for name, shape in [('valid', (40, 60)), ('resized', (20, 30)), ('rotated', (60, 40))]:
        cv2.imwrite(str(images/f'{name}.png'), np.zeros((*shape, 3), dtype=np.uint8))
    coco = dict(images=[dict(id=i, file_name=f'{name}.png', width=60, height=40)
                        for i, name in enumerate(('valid', 'resized', 'rotated'))],
                categories=[dict(id=0, name='plastic')],
                annotations=[dict(image_id=i, category_id=0, bbox=[6, 4, 30, 20]) for i in range(3)])
    (tmp_path/'annotations.json').write_text(json.dumps(coco))
    (tmp_path/'mapping.yaml').write_text(yaml.safe_dump({'mapping': {'plastic': 'PLASTIC'}}))
    source = dict(name='coco', format='coco', images='images', annotations='annotations.json',
                  mapping='mapping.yaml', independent_images=True)
    return source


def test_dimension_skip_excludes_and_audits_resized_and_rotated_images(tmp_path):
    source = coco_fixture(tmp_path)
    source['dimension_mismatch'] = 'skip'
    manifest = tmp_path/'source.yaml'
    manifest.write_text(yaml.safe_dump({'sources': [source]}))
    records, skipped = collect_sources(manifest)
    assert len(records) == 1 and records[0]['path'].name == 'valid.png'
    assert [row['decoded_size'] for row in skipped] == [[30, 20], [40, 60]]
    assert all(row['annotation_size'] == [60, 40] for row in skipped)
    assert all(row['reason'] == 'COCO dimension mismatch' for row in skipped)
    assert (tmp_path/'images/resized.png').exists()


def test_default_dimension_policy_is_strict(tmp_path):
    source = coco_fixture(tmp_path)
    manifest = tmp_path/'source.yaml'
    manifest.write_text(yaml.safe_dump({'sources': [source]}))
    with pytest.raises(ValueError, match='annotation.*decoded'):
        collect_sources(manifest)


def test_bad_dimension_policy_and_missing_image_still_fail(tmp_path):
    source = coco_fixture(tmp_path)
    manifest = tmp_path/'source.yaml'
    source['dimension_mismatch'] = 'stretch'
    manifest.write_text(yaml.safe_dump({'sources': [source]}))
    with pytest.raises(ValueError, match='must be error or skip'):
        collect_sources(manifest)
    source['dimension_mismatch'] = 'skip'
    manifest.write_text(yaml.safe_dump({'sources': [source]}))
    (tmp_path/'images/valid.png').unlink()
    with pytest.raises(ValueError, match='Missing or unreadable'):
        collect_sources(manifest)


def test_invalid_coco_box_skips_entire_image_with_explicit_policy(tmp_path):
    source = coco_fixture(tmp_path)
    source.update(dimension_mismatch='skip', invalid_box='skip_image')
    annotations_path = tmp_path/'annotations.json'
    data = json.loads(annotations_path.read_text())
    # Keep the valid box too: neither annotation may survive the image exclusion.
    data['annotations'].append(dict(image_id=0, category_id=0, bbox=[1, -1, 10, 10]))
    annotations_path.write_text(json.dumps(data))
    manifest = tmp_path/'source.yaml'
    manifest.write_text(yaml.safe_dump({'sources': [source]}))
    records, skipped = collect_sources(manifest)
    assert not records
    assert len(skipped) == 3
    audit = next(row for row in skipped if row['image'] == 'valid.png')
    assert audit['reason'] == 'invalid bounding box'
    source['invalid_box'] = 'error'
    manifest.write_text(yaml.safe_dump({'sources': [source]}))
    with pytest.raises(ValueError, match='Invalid source bounding box'):
        collect_sources(manifest)
