from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.db import Base, engine
from src.exceptions import AppError
from src.router import router

Base.metadata.create_all(engine)

app = FastAPI()
app.include_router(router)


@app.exception_handler(AppError)
def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.get("/")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "ai-inference-server"}
