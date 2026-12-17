from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.db import Base, engine
from src.router import router
from src.service import AppError
from src.storage import IMAGE_DIR

Base.metadata.create_all(engine)

app = FastAPI()
app.include_router(router)
app.mount("/images", StaticFiles(directory=IMAGE_DIR))


@app.exception_handler(AppError)
def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.get("/")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "ai-inference-server"}
