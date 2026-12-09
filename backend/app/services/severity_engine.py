"""Rule-based preliminary severity (Phase 5). Pure functions, no I/O.

score = category baseline
      + size points        (bbox area or longest side as a fraction of the frame)
      + cluster points     (same-category defects in the same image)
      + section points     (keywords in the inspection's runway section text)

clamped to 0..100 and mapped to low / medium / high / critical by the cutoffs.

Rules this module keeps:
* Detection confidence is never read. ``assess_image`` drops it from its input
  before scoring, so a change in confidence cannot change a severity.
* Defects rejected as false positives are not scored and do not count toward
  clusters.
* Sizes are relative to the photo, because there is no ground sample distance
  calibration yet; the factor text says so.
* Results from the built-in default criteria are marked unverified
  (Preliminary). Only airport criteria approved by an admin against a named
  standard are marked verified.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Optional

from app.schemas.severity import (
    CategoryRule,
    SeverityCriteria,
    SeverityFactor,
    SeverityResult,
)

DEFAULT_CRITERIA_VERSION = "default-prelim-v1"

CATEGORY_NAMES = {
    "surface_crack": "Surface crack",
    "pothole_deterioration": "Pothole / deterioration",
    "fod": "FOD",
    "standing_water": "Standing water",
    "marking_deterioration": "Marking deterioration",
}

DEFAULT_CRITERIA = SeverityCriteria.model_validate(
    {
        "name": "RunwayAI default preliminary criteria",
        "levels": {"medium": 30, "high": 55, "critical": 80},
        "categories": {
            "fod": {
                "base_points": 55,
                "base_reason": "Loose objects on a runway are removed before operations continue, so FOD starts at High.",
                "size_metric": "area_ratio",
                "size_bands": [
                    {"below": 0.002, "points": 0},
                    {"below": 0.01, "points": 10},
                    {"below": 0.04, "points": 20},
                    {"below": None, "points": 30},
                ],
                "cluster_bands": [{"min_count": 3, "points": 10}],
            },
            "pothole_deterioration": {
                "base_points": 40,
                "base_reason": "Potholes and spalling release loose material and damage tyres, so they start at Medium.",
                "size_metric": "area_ratio",
                "size_bands": [
                    {"below": 0.005, "points": 0},
                    {"below": 0.02, "points": 10},
                    {"below": 0.06, "points": 20},
                    {"below": None, "points": 30},
                ],
                "cluster_bands": [{"min_count": 3, "points": 5}, {"min_count": 5, "points": 10}],
            },
            "standing_water": {
                "base_points": 30,
                "base_reason": "Standing water points to drainage or rutting problems and a hydroplaning risk.",
                "size_metric": "area_ratio",
                "size_bands": [
                    {"below": 0.02, "points": 0},
                    {"below": 0.08, "points": 10},
                    {"below": 0.2, "points": 20},
                    {"below": None, "points": 25},
                ],
                "cluster_bands": [{"min_count": 3, "points": 5}],
            },
            "surface_crack": {
                "base_points": 15,
                "base_reason": "A single crack is a maintenance item; length and clustering raise it.",
                "size_metric": "extent_ratio",
                "size_bands": [
                    {"below": 0.15, "points": 0},
                    {"below": 0.35, "points": 10},
                    {"below": 0.6, "points": 20},
                    {"below": None, "points": 30},
                ],
                "cluster_bands": [{"min_count": 3, "points": 10}, {"min_count": 6, "points": 15}],
            },
            "marking_deterioration": {
                "base_points": 10,
                "base_reason": "Worn markings reduce guidance but are not a surface hazard.",
                "size_metric": "extent_ratio",
                "size_bands": [
                    {"below": 0.25, "points": 0},
                    {"below": 0.5, "points": 10},
                    {"below": None, "points": 20},
                ],
                "cluster_bands": [],
            },
        },
        "zones": [
            {"label": "Touchdown zone", "keywords": ["touchdown", "tdz"], "points": 10},
            {"label": "Runway centreline", "keywords": ["centerline", "centreline", "center line", "centre line"],
             "points": 10},
            {"label": "Runway threshold", "keywords": ["threshold"], "points": 5},
            {"label": "Outside the full-strength runway surface",
             "keywords": ["shoulder", "blast pad", "overrun", "stopway"], "points": -10},
        ],
        "notes": (
            "Default thresholds chosen by the RunwayAI team for an academic prototype. They are not an "
            "aviation standard and are not calibrated to physical sizes. Results are Preliminary / "
            "Unverified until an airport admin approves criteria against the operator's own standard."
        ),
    }
)

LEVEL_LABELS = {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low"}


def level_for_score(score: int, criteria: SeverityCriteria) -> str:
    cut = criteria.levels
    if score >= cut.critical:
        return "critical"
    if score >= cut.high:
        return "high"
    if score >= cut.medium:
        return "medium"
    return "low"


def _norm_box(defect: Dict[str, Any]) -> Optional[tuple[float, float, float, float]]:
    b = defect.get("bounding_box") or {}
    try:
        x1, y1, x2, y2 = (float(b[k]) for k in ("x1_norm", "y1_norm", "x2_norm", "y2_norm"))
    except (KeyError, TypeError, ValueError):
        return None
    x1, x2 = sorted((min(max(x1, 0.0), 1.0), min(max(x2, 0.0), 1.0)))
    y1, y2 = sorted((min(max(y1, 0.0), 1.0), min(max(y2, 0.0), 1.0)))
    return x1, y1, x2, y2


def size_metric(defect: Dict[str, Any], metric: str) -> Optional[float]:
    """area_ratio: box area / frame area. extent_ratio: longest box side / that frame side."""
    box = _norm_box(defect)
    if metric == "area_ratio":
        dims = defect.get("measured_dimensions") or {}
        ratio = dims.get("area_ratio")
        if isinstance(ratio, (int, float)) and ratio >= 0:
            return float(min(ratio, 1.0))
        if box:
            return (box[2] - box[0]) * (box[3] - box[1])
        return None
    if box:
        return max(box[2] - box[0], box[3] - box[1])
    return None


def _size_points(rule: CategoryRule, value: Optional[float]) -> tuple[int, str]:
    if value is None:
        return 0, "Box size unknown; no size points."
    for band in rule.size_bands:
        if band.below is None or value < band.below:
            limit = f"under {band.below * 100:g}%" if band.below is not None else "largest band"
            return band.points, f"{value * 100:.2f}% ({limit})"
    return 0, ""  # unreachable: the last band is open-ended


def _cluster_points(rule: CategoryRule, count: int) -> int:
    points = 0
    for band in rule.cluster_bands:
        if count >= band.min_count:
            points = band.points
    return points


def match_zone(section: Optional[str], criteria: SeverityCriteria) -> Optional[tuple[str, str, int]]:
    """Return (label, keyword, points) for the matching zone with the most points, if any."""
    text = (section or "").lower()
    best: Optional[tuple[str, str, int]] = None
    for zone in criteria.zones:
        kw = next((k for k in zone.keywords if k in text), None)
        if kw is not None and (best is None or zone.points > best[2]):
            best = (zone.label, kw, zone.points)
    return best


def is_scorable(defect: Dict[str, Any]) -> bool:
    return defect.get("review_status") != "false_positive"


def assess_defect(
    defect: Dict[str, Any],
    *,
    same_category_count: int,
    runway_section: Optional[str],
    criteria: SeverityCriteria,
    criteria_version: str,
    verified: bool,
) -> SeverityResult:
    category = defect["defect_category"]
    rule = criteria.categories[category]
    name = CATEGORY_NAMES.get(category, category)
    factors: List[SeverityFactor] = [
        SeverityFactor(key="category", label=f"{name} baseline", value=name, points=rule.base_points,
                       detail=rule.base_reason)
    ]

    metric_value = size_metric(defect, rule.size_metric)
    s_points, s_text = _size_points(rule, metric_value)
    metric_label = "Box area / frame area" if rule.size_metric == "area_ratio" else "Longest box side / frame side"
    factors.append(SeverityFactor(
        key="size", label=metric_label,
        value=None if metric_value is None else f"{metric_value * 100:.2f}%",
        points=s_points,
        detail=(f"{s_text}. Relative to the photo only: no ground sample distance calibration, "
                "so this is not a physical size."),
    ))

    c_points = _cluster_points(rule, same_category_count)
    factors.append(SeverityFactor(
        key="cluster", label="Same-category defects in this image", value=str(same_category_count),
        points=c_points,
        detail=(f"{same_category_count} {name.lower()} defect(s) in the frame, excluding false positives."
                + ("" if rule.cluster_bands else " No cluster rule for this category.")),
    ))

    zone = match_zone(runway_section, criteria)
    if zone:
        z_label, kw, z_points = zone
        factors.append(SeverityFactor(
            key="zone", label=f"Runway section: {z_label}", value=runway_section, points=z_points,
            detail=f"Section text contains “{kw}”.",
        ))
    else:
        factors.append(SeverityFactor(
            key="zone", label="Runway section", value=runway_section or None, points=0,
            detail="No section keyword matched; no context points.",
        ))

    raw = sum(f.points for f in factors)
    score = max(0, min(100, raw))
    level = level_for_score(score, criteria)
    status = "Verified airport criteria" if verified else "Preliminary / unverified criteria"
    parts = " + ".join(f"{f.label} {f.points:+d}" for f in factors if f.points or f.key == "category")
    rationale = (
        f"{LEVEL_LABELS[level]} (score {score}/100 = {parts}). {status} {criteria_version}. "
        "Detection confidence is not used."
    )
    return SeverityResult(
        severity=level, score=score, factors=factors, criteria_version=criteria_version,
        is_verified_criteria=verified, rationale=rationale,
    )


def assess_image(
    defects: Iterable[Dict[str, Any]],
    *,
    runway_section: Optional[str],
    criteria: SeverityCriteria,
    criteria_version: str,
    verified: bool,
) -> List[Optional[SeverityResult]]:
    """Assess every defect of ONE image; ``None`` for false positives (not scored).

    Results line up with the input order.
    """
    # Confidence is stripped here so no rule can read it, now or later.
    rows = [{k: v for k, v in d.items() if k != "confidence_score" and k != "confidence"} for d in defects]
    counts = Counter(d["defect_category"] for d in rows if is_scorable(d))
    out: List[Optional[SeverityResult]] = []
    for d in rows:
        if not is_scorable(d) or d.get("defect_category") not in criteria.categories:
            out.append(None)
            continue
        out.append(assess_defect(
            d, same_category_count=counts[d["defect_category"]], runway_section=runway_section,
            criteria=criteria, criteria_version=criteria_version, verified=verified,
        ))
    return out


FALSE_POSITIVE_RATIONALE = "Not scored: an inspector marked this detection a false positive."


def unassessed_fields(rationale: str) -> Dict[str, Any]:
    return {
        "severity": "unassessed",
        "severity_score": None,
        "severity_factors": None,
        "severity_criteria_version": None,
        "severity_source": None,
        "severity_assessed_at": None,
        "severity_override_by": None,
        "severity_override_note": None,
        "is_verified_criteria": False,
        "severity_rationale": rationale,
    }


def rule_fields(result: SeverityResult, assessed_at: str) -> Dict[str, Any]:
    return {
        "severity": result.severity,
        "severity_score": result.score,
        "severity_factors": [f.model_dump() for f in result.factors],
        "severity_criteria_version": result.criteria_version,
        "severity_source": "rules",
        "severity_assessed_at": assessed_at,
        "severity_override_by": None,
        "severity_override_note": None,
        "is_verified_criteria": result.is_verified_criteria,
        "severity_rationale": result.rationale,
    }
