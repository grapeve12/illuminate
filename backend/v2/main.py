from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.db import Base, engine
from src.router import router
from src.service import AppError
from src.storage import IMAGE_DIR, presigned_url, s3

Base.metadata.create_all(engine)

app = FastAPI()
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


@app.get("/")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "ai-inference-server"}
