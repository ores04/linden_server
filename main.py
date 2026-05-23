from dotenv import load_dotenv

load_dotenv()

import os
import logfire
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from calories.router import router as calories_router
from cs.billing.router import router as billing_router
from cs.router import router as cs_router
from calories.process_note.router import router as calories_v2_router
from calories.process_image.router import router as calories_process_image_router
from calories.workout.load_state_router import router as workout_load_state_router
from calories.food.product_nutrition import close_product_db_pool, init_product_db_pool
from genai_prices import UpdatePrices, wait_prices_updated_async
from calories.workout.score_router import router as workout_score_router
from foods.router import router as foods_v2_router
from calories.workout.constants import ensure_embeddings_backfilled
from issues.router import router as issues_router
from notes.router import router as notes_router
from process_calories import router as process_calories_router
from revenuecat.router import router as revenuecat_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    update_prices = UpdatePrices()
    update_prices.start()
    await wait_prices_updated_async(timeout=10.0)
    await init_product_db_pool()
    await ensure_embeddings_backfilled()
    try:
        yield
    finally:
        await close_product_db_pool()
        update_prices.stop()


app = FastAPI(lifespan=lifespan)

frontend_origin = os.getenv("FRONTEND_ORIGIN", "").strip().rstrip("/")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://webapp.effort-less.de",
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:8080",
        "http://localhost:5173",
    ]
    + ([frontend_origin] if frontend_origin else []),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logfire.configure()
logfire.instrument_fastapi(app)
logfire.instrument_pydantic_ai()


app.include_router(calories_router, prefix="/calories")
app.include_router(calories_v2_router, prefix="/v2/calories")
app.include_router(calories_process_image_router, prefix="/v2/calories")
app.include_router(workout_score_router, prefix="/v2/calories")
app.include_router(workout_load_state_router, prefix="/v2/calories")
app.include_router(foods_v2_router, prefix="/v2/foods")
app.include_router(revenuecat_router, prefix="/revenuecat")
app.include_router(process_calories_router)
app.include_router(issues_router)
app.include_router(notes_router)
app.include_router(cs_router)
app.include_router(billing_router)


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello {name}"}
