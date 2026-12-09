"""Phase 5: the rule engine is explicit, bounded and never reads confidence."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.severity import SeverityCriteria
from app.services import severity_engine as eng

C = eng.DEFAULT_CRITERIA
V = eng.DEFAULT_CRITERIA_VERSION


def box(cat, x1, y1, x2, y2, **extra):
    return {"defect_category": cat, "bounding_box": {"x1_norm": x1, "y1_norm": y1, "x2_norm": x2, "y2_norm": y2},
            "measured_dimensions": {"area_ratio": (x2 - x1) * (y2 - y1)}, "review_status": "pending", **extra}


def run(defects, section="Main runway", criteria=C, verified=False):
    return eng.assess_image(defects, runway_section=section, criteria=criteria, criteria_version=V, verified=verified)


def test_confidence_never_changes_severity():
    a = box("pothole_deterioration", 0.1, 0.1, 0.3, 0.3, confidence_score=0.99)
    b = box("pothole_deterioration", 0.1, 0.1, 0.3, 0.3, confidence_score=0.05)
    c = box("pothole_deterioration", 0.1, 0.1, 0.3, 0.3, confidence_score=None)
    ra, rb, rc = (run([x])[0] for x in (a, b, c))
    assert ra.model_dump() == rb.model_dump() == rc.model_dump()
    assert "confidence" not in str([f.model_dump() for f in ra.factors]).lower().replace(
        "detection confidence is not used", "")


def test_small_fod_is_high_and_large_fod_in_touchdown_zone_is_critical():
    small = run([box("fod", 0.5, 0.5, 0.52, 0.52)])[0]  # 0.04% of frame
    assert small.severity == "high" and small.score == 55
    big = run([box("fod", 0.3, 0.3, 0.55, 0.55)], section="Touchdown zone 09L")[0]  # 6.25%
    assert big.severity == "critical" and big.score == 95
    zone = next(f for f in big.factors if f.key == "zone")
    assert zone.points == 10 and "touchdown" in zone.detail


def test_crack_uses_longest_side_not_area():
    # A long thin crack: tiny area, but spans 70% of the frame width.
    r = run([box("surface_crack", 0.1, 0.5, 0.8, 0.51)])[0]
    size = next(f for f in r.factors if f.key == "size")
    assert size.label.startswith("Longest") and size.points == 30
    assert r.score == 45 and r.severity == "medium"


def test_cluster_points_ignore_false_positives():
    cracks = [box("surface_crack", 0.1 * i, 0.1, 0.1 * i + 0.05, 0.15) for i in range(3)]
    assert all(r.score == 25 for r in run(cracks))  # 15 + cluster(3) 10
    cracks[2]["review_status"] = "false_positive"
    out = run(cracks)
    assert out[2] is None and out[0].score == 15


def test_shoulder_lowers_and_score_is_clamped():
    r = run([box("marking_deterioration", 0.1, 0.1, 0.12, 0.12)], section="North shoulder")[0]
    assert r.score == 0 and r.severity == "low"


def test_best_zone_wins_when_several_match():
    z = eng.match_zone("Threshold / touchdown zone", C)
    assert z[0] == "Touchdown zone" and z[2] == 10


def test_verified_flag_and_rationale():
    r = run([box("standing_water", 0.1, 0.1, 0.5, 0.5)], verified=True)[0]
    assert r.is_verified_criteria and "Verified airport criteria" in r.rationale
    r = run([box("standing_water", 0.1, 0.1, 0.5, 0.5)])[0]
    assert "Preliminary" in r.rationale and "confidence is not used" in r.rationale


def test_criteria_validation():
    data = C.model_dump(mode="json")
    bad = {**data, "levels": {"medium": 50, "high": 40, "critical": 80}}
    with pytest.raises(ValidationError):
        SeverityCriteria.model_validate(bad)
    cats = dict(data["categories"])
    cats.pop("fod")
    with pytest.raises(ValidationError):
        SeverityCriteria.model_validate({**data, "categories": cats})
    cats = dict(data["categories"])
    cats["fod"] = {**cats["fod"], "size_bands": [{"below": 0.1, "points": 0}]}
    with pytest.raises(ValidationError):
        SeverityCriteria.model_validate({**data, "categories": cats})
    assert SeverityCriteria.model_validate(data) == C
