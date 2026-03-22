"""
Download required ONNX models for face detection and recognition.
Run this script before first use: python scripts/download_models.py
"""

import os
import urllib.request

MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models")

MODELS = {
    "face_detection_yunet_2023mar.onnx": {
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "size": "227 KB",
    },
    "face_recognition_sface_2021dec.onnx": {
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "size": "37 MB",
    },
}


def download():
    os.makedirs(MODELS_DIR, exist_ok=True)
    for name, info in MODELS.items():
        path = os.path.join(MODELS_DIR, name)
        if os.path.exists(path):
            print(f"[skip] {name} already exists")
            continue
        print(f"[download] {name} ({info['size']}) ...")
        urllib.request.urlretrieve(info["url"], path)
        print(f"[done] {name}")
    print("\nAll models ready.")


if __name__ == "__main__":
    download()
