import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from insightface.app import FaceAnalysis

app = FastAPI()

# 얼굴 위치만 필요하므로 탐지 모델만 불러온다.
detector = FaceAnalysis(
    name="buffalo_l",
    root=".",
    allowed_modules=["detection"],
    providers=["CPUExecutionProvider"],
)
detector.prepare(ctx_id=-1, det_size=(640, 640))


@app.post("/detect_faces")
def detect_faces(file: UploadFile = File(...)) -> dict:
    img = cv2.imdecode(np.frombuffer(file.file.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "invalid image")

    faces = []
    for face in detector.get(img):
        x1, y1, x2, y2 = face.bbox.astype(int).tolist()
        faces.append({"x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1})
    return {"width": img.shape[1], "height": img.shape[0], "faces": faces}
