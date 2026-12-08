"""OpenCV DNN inference for a fixed-size YOLOv5 detection ONNX export."""

import os
from pathlib import Path
from threading import Lock

import cv2 as cv
import numpy as np


class YoloV5Detector:
    input_size = 640

    def __init__(self, class_count):
        self.class_count = class_count
        default = Path(__file__).resolve().parent / "model_data" / "garbage_yolov5.onnx"
        self.model_path = Path(os.getenv("GARBAGE_YOLOV5_ONNX", str(default))).expanduser()
        self.net = None
        self.lock = Lock()

    def detect(self, image, confidence=0.5, iou=0.3):
        height, width = image.shape[:2]
        scale = self.input_size / max(width, height)
        scaled_width, scaled_height = round(width * scale), round(height * scale)
        pad_x = (self.input_size - scaled_width) // 2
        pad_y = (self.input_size - scaled_height) // 2
        canvas = np.full((self.input_size, self.input_size, 3), 114, dtype=np.uint8)
        canvas[pad_y:pad_y + scaled_height, pad_x:pad_x + scaled_width] = cv.resize(
            image, (scaled_width, scaled_height)
        )
        blob = cv.dnn.blobFromImage(canvas, 1 / 255.0, swapRB=True)
        with self.lock:
            if self.net is None:
                if self.model_path.suffix.lower() != ".onnx" or not self.model_path.is_file():
                    raise FileNotFoundError("Expected YOLOv5 ONNX weights at {}".format(self.model_path))
                self.net = cv.dnn.readNetFromONNX(str(self.model_path))
            self.net.setInput(blob)
            output = self.net.forward()

        expected = 5 + self.class_count
        if output.ndim != 3 or output.shape[0] != 1 or output.shape[2] != expected:
            raise ValueError("Expected YOLOv5 output [1, N, {}], got {}".format(expected, output.shape))
        rows = output[0]
        classes = rows[:, 5:].argmax(axis=1)
        scores = rows[:, 4] * rows[np.arange(len(rows)), 5 + classes]
        selected = scores >= confidence
        rows, classes, scores = rows[selected], classes[selected], scores[selected]

        candidates = {}
        for row, class_id, score in zip(rows, classes, scores):
            x, y, box_width, box_height = row[:4]
            left = max(0, round((x - box_width / 2 - pad_x) / scale))
            top = max(0, round((y - box_height / 2 - pad_y) / scale))
            right = min(width, round((x + box_width / 2 - pad_x) / scale))
            bottom = min(height, round((y + box_height / 2 - pad_y) / scale))
            if left < right and top < bottom:
                candidates.setdefault(int(class_id), []).append(
                    ((left, top, right - left, bottom - top), float(score))
                )

        detections = []
        for class_id, items in candidates.items():
            boxes, box_scores = zip(*items)
            keep = cv.dnn.NMSBoxes(list(boxes), list(box_scores), confidence, iou)
            for index in np.asarray(keep, dtype=int).ravel():
                left, top, box_width, box_height = boxes[index]
                detections.append((class_id, box_scores[index], left, top,
                                   left + box_width, top + box_height))
        return sorted(detections, key=lambda item: item[1], reverse=True)
