from dotenv import load_dotenv

load_dotenv()

import logfire
from contextlib import asynccontextmanager
from fastapi import FastAPI

from calories.router import router as calories_router
from calories.workout.constants import ensure_embeddings_backfilled
from process_calories import router as process_calories_router
from revenuecat.router import router as revenuecat_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_embeddings_backfilled()
    yield


app = FastAPI(lifespan=lifespan)

logfire.configure()
logfire.instrument_fastapi(app)
logfire.instrument_pydantic_ai()

app.include_router(calories_router, prefix="/calories")
app.include_router(revenuecat_router, prefix="/revenuecat")
app.include_router(process_calories_router)


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello {name}"}
