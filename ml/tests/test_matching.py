"""Phase 4 FP/FN matching and threshold sweep."""

from __future__ import annotations

import pytest

from evaluation.matching import Box, match_image, records_for_csv, size_bucket, summarize, sweep_thresholds, \
    yolo_label_to_boxes

CATS = ["surface_crack", "pothole_deterioration", "fod", "standing_water", "marking_deterioration"]


def test_error_types():
    gts = [
        Box("surface_crack", (0, 0, 100, 100)),
        Box("fod", (200, 200, 220, 220)),          # will be predicted as pothole -> wrong_class
        Box("standing_water", (400, 400, 500, 500)),  # badly localized
        Box("marking_deterioration", (600, 0, 700, 50)),  # missed
    ]
    preds = [
        Box("surface_crack", (2, 2, 100, 100), 0.9),        # TP
        Box("surface_crack", (0, 0, 98, 98), 0.8),          # duplicate
        Box("pothole_deterioration", (200, 200, 221, 221), 0.7),  # class confusion
        Box("standing_water", (450, 450, 560, 560), 0.6),   # localization (IoU ~0.15)
        Box("fod", (900, 700, 910, 710), 0.5),              # background
    ]
    m = match_image("a.jpg", preds, gts, 1000, 800)
    kinds = [(p.outcome, p.error_type) for p in m.preds]
    assert kinds == [("tp", None), ("fp", "duplicate"), ("fp", "class_confusion"),
                     ("fp", "localization"), ("fp", "background")]
    assert [(g.outcome, g.error_type) for g in m.gts] == [
        ("tp", None), ("fn", "wrong_class"), ("fn", "poor_localization"), ("fn", "missed")]

    s = summarize([m], CATS)
    assert s["overall"]["tp"] == 1 and s["overall"]["fp"] == 4 and s["overall"]["fn"] == 3
    assert s["confusion"]["fod"] == {"pothole_deterioration": 1}
    assert s["confusion"]["marking_deterioration"] == {"(missed)": 1}
    assert s["per_class"]["surface_crack"]["fp_types"]["duplicate"] == 1
    assert s["per_class"]["fod"]["recall_by_size"]["small"]["recall"] == 0.0
    assert len(records_for_csv([m])) == 7


def test_greedy_matching_prefers_confident_box():
    gts = [Box("fod", (0, 0, 10, 10))]
    preds = [Box("fod", (0, 0, 10, 10), 0.3), Box("fod", (0, 0, 9, 10), 0.9)]
    m = match_image("x", preds, gts, 100, 100)
    assert m.preds[0].confidence == 0.9 and m.preds[0].outcome == "tp"


def test_sweep_recommends_best_f1_and_respects_min_recall():
    gts = [Box("fod", (i * 20, 0, i * 20 + 10, 10)) for i in range(4)]
    preds = [Box("fod", (i * 20, 0, i * 20 + 10, 10), c) for i, c in enumerate([0.9, 0.8, 0.3, 0.2])]
    preds += [Box("fod", (500, 500, 510, 510), 0.85), Box("fod", (600, 600, 610, 610), 0.25)]
    m = match_image("x", preds, gts, 1000, 1000)
    sweep = sweep_thresholds([m], ["fod", "surface_crack"], thresholds=[0.1, 0.5, 0.95])
    rec = sweep["fod"]["recommended"]
    # t=0.5: tp 2 fp 1 -> P .667 R .5 F1 .571 ; t=0.1: tp 4 fp 2 -> P .667 R 1 F1 .8
    assert rec["threshold"] == 0.1 and rec["f1"] == pytest.approx(0.8)
    assert sweep["surface_crack"]["recommended"] is None

    tight = sweep_thresholds([m], ["fod"], thresholds=[0.5, 0.95], min_recall={"fod": 0.9})
    assert tight["fod"]["recommended"]["constraint_met"] is False


def test_yolo_labels_and_size_buckets():
    boxes = yolo_label_to_boxes(["2 0.5 0.5 0.1 0.2", "9 0.5 0.5 0.1 0.1", "bad"], {2: "fod"}, 1000, 500)
    assert len(boxes) == 1 and boxes[0].xyxy == pytest.approx((450, 200, 550, 300))
    assert size_bucket((0, 0, 10, 10), 640, 640) == "small"
    assert size_bucket((0, 0, 50, 50), 640, 640) == "medium"
    assert size_bucket((0, 0, 200, 200), 640, 640) == "large"
