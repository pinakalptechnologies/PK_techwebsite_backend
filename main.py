from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from app.api.routes import router
from app.config import cors_settings
from app.db.session import PostgresSession


@asynccontextmanager
async def lifespan(app: FastAPI):
    postgres = PostgresSession()
    await postgres.verify_connection()
    app.state.postgres = postgres
    yield
    await postgres.dispose()


app = FastAPI(title="Pinakalp", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=512)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
