"""OpenCV cross-date runway image alignment and uncertainty evaluation (Phase 8).

Uses ORB / AKAZE keypoint extraction, Lowe's ratio test, and RANSAC homography
estimation to check whether a baseline and current runway photo share a reliable
geometric mapping before attempting 1:1 defect matching.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from .preprocessing import PreprocessConfig, preprocess_image

LOWE_RATIO = 0.75
RANSAC_REPROJ_PX = 5.0


def _match_descriptors(
    gray_a: np.ndarray, gray_b: np.ndarray, method: str
) -> Tuple[str, int, int, int, Optional[np.ndarray], Optional[np.ndarray], Optional[float]]:
    norm = cv2.NORM_HAMMING
    if method == "akaze":
        akaze_factory = getattr(cv2, "AKAZE_create", None)
        sift_factory = getattr(cv2, "SIFT_create", None)
        if akaze_factory is not None:
            extractor = akaze_factory()
            used = "akaze"
        elif sift_factory is not None:
            extractor = sift_factory(nfeatures=2000)
            used = "sift"
            norm = cv2.NORM_L2
        else:
            extractor = cv2.ORB_create(nfeatures=2000)
            used = "orb"
    else:
        extractor = cv2.ORB_create(nfeatures=2000)
        used = "orb"

    kp_a, des_a = extractor.detectAndCompute(gray_a, None)
    kp_b, des_b = extractor.detectAndCompute(gray_b, None)
    n_kp_a = len(kp_a) if kp_a is not None else 0
    n_kp_b = len(kp_b) if kp_b is not None else 0

    if des_a is None or des_b is None or len(des_a) < 2 or len(des_b) < 2:
        return used, n_kp_a, n_kp_b, 0, None, None, None

    matcher = cv2.BFMatcher(norm)
    raw_matches = matcher.knnMatch(des_a, des_b, k=2)
    good = []
    for pair in raw_matches:
        if len(pair) < 2:
            continue
        m, n = pair
        if m.distance < LOWE_RATIO * n.distance:
            good.append(m)

    if len(good) < 4:
        return used, n_kp_a, n_kp_b, len(good), None, None, None

    src_pts = np.float32([kp_a[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp_b[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, RANSAC_REPROJ_PX)
    if H is None or mask is None:
        return used, n_kp_a, n_kp_b, len(good), None, None, None

    inlier_mask = mask.ravel().astype(bool)
    if not np.any(inlier_mask):
        return used, n_kp_a, n_kp_b, len(good), None, None, None

    # Validate homography isn't degenerate / extreme shear.
    det = float(np.linalg.det(H[:2, :2]))
    if not np.isfinite(det) or det <= 0.05 or det >= 20.0:
        return used, n_kp_a, n_kp_b, len(good), None, None, None

    projected = cv2.perspectiveTransform(src_pts[inlier_mask], H)
    errors = np.linalg.norm(projected - dst_pts[inlier_mask], axis=2).ravel()
    median_err = float(np.median(errors)) if errors.size else None
    return used, n_kp_a, n_kp_b, len(good), H, inlier_mask, median_err


def _project_boxes(
    boxes: List[Dict[str, Any]],
    H: np.ndarray,
    src_w: int,
    src_h: int,
    dst_w: int,
    dst_h: int,
) -> List[Dict[str, Any]]:
    projected_list: List[Dict[str, Any]] = []
    for box in boxes:
        x1 = float(box["x1_norm"]) * src_w
        y1 = float(box["y1_norm"]) * src_h
        x2 = float(box["x2_norm"]) * src_w
        y2 = float(box["y2_norm"]) * src_h
        corners = np.float32([[[x1, y1], [x2, y1], [x2, y2], [x1, y2]]])
        mapped = cv2.perspectiveTransform(corners, H)[0]
        nx1 = max(0.0, min(1.0, float(np.min(mapped[:, 0])) / dst_w))
        ny1 = max(0.0, min(1.0, float(np.min(mapped[:, 1])) / dst_h))
        nx2 = max(0.0, min(1.0, float(np.max(mapped[:, 0])) / dst_w))
        ny2 = max(0.0, min(1.0, float(np.max(mapped[:, 1])) / dst_h))
        if nx2 - nx1 < 0.001 or ny2 - ny1 < 0.001:
            continue
        projected_list.append(
            {
                "defect_id": box.get("defect_id"),
                "x1_norm": round(nx1, 6),
                "y1_norm": round(ny1, 6),
                "x2_norm": round(nx2, 6),
                "y2_norm": round(ny2, 6),
            }
        )
    return projected_list


def compare_images(
    baseline_bytes: bytes,
    current_bytes: bytes,
    *,
    baseline_boxes: Optional[List[Dict[str, Any]]] = None,
    method: str = "auto",
    max_side_px: int = 1280,
) -> Dict[str, Any]:
    """Align baseline and current images with ORB/AKAZE + RANSAC and report uncertainty."""
    cfg = PreprocessConfig(max_side_px=max_side_px, apply_clahe=False)
    base_img = preprocess_image(baseline_bytes, cfg)
    curr_img = preprocess_image(current_bytes, cfg)

    gray_a = cv2.cvtColor(base_img.image_bgr, cv2.COLOR_BGR2GRAY)
    gray_b = cv2.cvtColor(curr_img.image_bgr, cv2.COLOR_BGR2GRAY)

    luminance_delta = round(abs(float(np.mean(gray_b)) - float(np.mean(gray_a))), 2)

    if method in {"orb", "akaze"}:
        result = _match_descriptors(gray_a, gray_b, method)
    else:
        orb_res = _match_descriptors(gray_a, gray_b, "orb")
        orb_inliers = int(np.sum(orb_res[5])) if orb_res[5] is not None else 0
        if orb_res[4] is not None and orb_inliers >= 12:
            result = orb_res
        else:
            akaze_res = _match_descriptors(gray_a, gray_b, "akaze")
            akaze_inliers = int(np.sum(akaze_res[5])) if akaze_res[5] is not None else 0
            result = akaze_res if akaze_inliers > orb_inliers else orb_res

    used_method, kp_a, kp_b, good_matches, H, inlier_mask, reproj_err = result
    inlier_count = int(np.sum(inlier_mask)) if inlier_mask is not None else 0
    inlier_ratio = round(inlier_count / good_matches, 4) if good_matches > 0 else 0.0

    warnings: List[str] = []
    if H is None:
        alignment_status = "unreliable"
        warnings.append(
            "Insufficient geometric matches to estimate a reliable RANSAC homography."
        )
    elif inlier_count >= 12 and inlier_ratio >= 0.35 and (reproj_err is None or reproj_err <= 4.0):
        alignment_status = "aligned"
    elif inlier_count >= 6 and inlier_ratio >= 0.18:
        alignment_status = "uncertain"
        warnings.append(
            "Marginal alignment quality: camera angle, focal length, or surface texture changes "
            "may cause bounding-box projection drift."
        )
    else:
        alignment_status = "unreliable"
        warnings.append(
            "Alignment inlier ratio is below threshold; 1:1 physical defect matching cannot be confirmed."
        )

    if luminance_delta > 35.0:
        warnings.append(
            f"Significant illumination difference detected (mean luminance delta {luminance_delta}/255)."
        )

    if (
        abs(
            (base_img.original_width / max(1, base_img.original_height))
            - (curr_img.original_width / max(1, curr_img.original_height))
        )
        > 0.15
    ):
        warnings.append("Aspect ratio differs noticeably between baseline and current images.")

    projected_boxes: List[Dict[str, Any]] = []
    if H is not None and alignment_status in {"aligned", "uncertain"} and baseline_boxes:
        projected_boxes = _project_boxes(
            baseline_boxes,
            H,
            base_img.width,
            base_img.height,
            curr_img.width,
            curr_img.height,
        )

    if alignment_status == "aligned":
        uncertainty_notice = (
            "Geometric alignment succeeded under RANSAC; projected matches remain candidate "
            "correspondences and require inspector verification."
        )
    else:
        uncertainty_notice = (
            "Alignment uncertainty flagged: differences in camera perspective, height, or "
            "lighting prevent reliable 1:1 physical defect confirmation."
        )

    return {
        "method": used_method,
        "alignment_status": alignment_status,
        "keypoints_baseline": kp_a,
        "keypoints_current": kp_b,
        "good_matches": good_matches,
        "inlier_count": inlier_count,
        "inlier_ratio": inlier_ratio,
        "reprojection_error_px": round(reproj_err, 3) if reproj_err is not None else None,
        "luminance_delta": luminance_delta,
        "homography_matrix": (
            [[round(float(v), 6) for v in row] for row in H.tolist()] if H is not None else None
        ),
        "projected_boxes": projected_boxes,
        "warnings": warnings,
        "uncertainty_notice": uncertainty_notice,
    }
