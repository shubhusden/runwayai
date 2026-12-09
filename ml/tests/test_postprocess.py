"""Phase 4 accuracy-tuning helpers: tiling, NMS, per-class thresholds."""

from __future__ import annotations

import numpy as np
import pytest

from runway_cv.postprocess import ClassThresholds, box_iou, make_tiles, merge_detections, nms


def test_tiles_cover_image_with_overlap():
    tiles = make_tiles(1500, 1000, 640, overlap=0.2)
    assert all(x2 - x1 == 640 and y2 - y1 == 640 for x1, y1, x2, y2 in tiles)
    covered = np.zeros((1000, 1500), bool)
    for x1, y1, x2, y2 in tiles:
        covered[y1:y2, x1:x2] = True
    assert covered.all()
    assert tiles[-1][2:] == (1500, 1000)  # last tile shifted inwards, not padded


def test_small_image_is_one_tile():
    assert make_tiles(500, 400, 640) == [(0, 0, 500, 400)]


@pytest.mark.parametrize("tile,overlap", [(0, 0.2), (640, 0.95)])
def test_tile_arguments_validated(tile, overlap):
    with pytest.raises(ValueError):
        make_tiles(100, 100, tile, overlap)


def test_iou_and_nms():
    boxes = np.array([[0, 0, 10, 10], [1, 1, 10, 10], [20, 20, 30, 30]], float)
    assert box_iou(boxes[:1], boxes[1:2])[0, 0] == pytest.approx(81 / 100)
    assert nms(boxes, np.array([0.9, 0.8, 0.7]), 0.5) == [0, 2]


def test_merge_is_class_wise():
    boxes = np.array([[0, 0, 10, 10], [0, 0, 10, 10], [0, 0, 10, 10]], float)
    keep = merge_detections(boxes, np.array([0.5, 0.9, 0.6]), np.array([0, 1, 0]), 0.5)
    assert keep == [1, 2]  # one per class, best score first


def test_class_thresholds():
    t = ClassThresholds(default=0.35, per_class={"fod": 0.2})
    assert t.minimum == 0.2
    assert t.accepts("fod", 0.25) and not t.accepts("surface_crack", 0.25)
    assert ClassThresholds.parse(" fod=0.2, standing_water=0.5 ") == {"fod": 0.2, "standing_water": 0.5}
    with pytest.raises(ValueError):
        ClassThresholds.parse("fod")
    with pytest.raises(ValueError):
        ClassThresholds(per_class={"fod": 1.5})
