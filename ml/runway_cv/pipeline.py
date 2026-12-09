"""Preprocess -> detect -> (optionally) annotate. Used by the API and CLI."""

from __future__ import annotations

import base64
import time

from .annotate import draw_detections, encode_jpeg
from .detectors.base import BaseDefectDetector
from .preprocessing import PreprocessConfig, preprocess_image
from .schemas import DEMO_NOTICE, DetectionResult, ImageInfo


def run_detection(
    data: bytes,
    detector: BaseDefectDetector,
    preprocess: PreprocessConfig | None = None,
    return_annotated: bool = False,
    warnings: list[str] | None = None,
) -> DetectionResult:
    t0 = time.perf_counter()
    pre = preprocess_image(data, preprocess)
    t1 = time.perf_counter()
    detections = detector.detect(pre)
    t2 = time.perf_counter()
    is_demo = detector.mode == "demo"

    annotated = None
    if return_annotated:
        img = draw_detections(pre.image_bgr, detections, scale=pre.scale, demo=is_demo)
        annotated = base64.b64encode(encode_jpeg(img)).decode("ascii")

    return DetectionResult(
        inference_mode=detector.mode,
        model_version=detector.model_version,
        demo_notice=DEMO_NOTICE if is_demo else None,
        image=ImageInfo(
            width_px=pre.original_width,
            height_px=pre.original_height,
            original_format=pre.original_format,
            exif_orientation_applied=pre.exif_orientation_applied,
            sha256=pre.sha256,
        ),
        detections=detections,
        preprocessing=pre.summary(),
        detector_params=detector.analysis_params(),
        warnings=list(warnings or []),
        timing_ms={
            "preprocess": round((t1 - t0) * 1000, 1),
            "inference": round((t2 - t1) * 1000, 1),
            "total": round((time.perf_counter() - t0) * 1000, 1),
        },
        annotated_image_jpeg_base64=annotated,
    )
