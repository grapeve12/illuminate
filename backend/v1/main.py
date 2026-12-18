import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.db import Base, engine
from src.router import router
from src.service import AppError
from src.storage import IMAGE_DIR, presigned_url, s3

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
Base.metadata.create_all(engine)

app = FastAPI(title="FRIDAI Backend", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
if s3:
    # S3 모드: 이미지는 EC2를 거치지 않고 브라우저가 S3에서 직접 받는다.
    @app.get("/images/{name}")
    def get_image(name: str) -> RedirectResponse:
        return RedirectResponse(presigned_url(name))
else:
    app.mount("/images", StaticFiles(directory=IMAGE_DIR))


@app.exception_handler(AppError)
def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})
