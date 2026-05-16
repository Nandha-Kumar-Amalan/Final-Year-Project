from __future__ import annotations

from pathlib import Path
import os

import cv2


class EdgeDetector:
    def __init__(self, model_path: str):
        self.model_path = model_path
        self.model = None
        self._load_model()

    def _load_model(self) -> None:
        try:
            from ultralytics import YOLO  # type: ignore

            self.model = YOLO(self.model_path)
        except Exception:
            self.model = None

    def detect(self, image_path: str) -> dict:
        if self.model is None:
            if os.getenv("INFERENCE_ALLOW_MOCK", "0").strip() in {"1", "true", "yes"}:
                return {"animal": "wild_boar", "confidence": 0.75, "mode": "mock"}
            return {"animal": "none", "confidence": 0.0, "mode": "unavailable"}

        result = self.model(image_path, verbose=False)[0]
        if not result.boxes:
            return {"animal": "none", "confidence": 0.0}

        top = max(result.boxes, key=lambda b: float(b.conf))
        cls_id = int(top.cls)
        name = result.names[cls_id]
        conf = float(top.conf)
        return {"animal": name, "confidence": conf}


def preprocess_for_inference(src: str, dst: str) -> str:
    image = cv2.imread(src)
    if image is None:
        raise FileNotFoundError(src)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    out = Path(dst)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), enhanced)
    return str(out)
