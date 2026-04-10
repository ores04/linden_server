import asyncio
import logging
import math
import os

import logfire
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

_supabase_admin = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_SERVICE_ROLE_KEY"),
)

# (major, activity_description) -> (met_value, embedding | None)
_met_cache: dict[tuple[str, str], tuple[float, list[float] | None]] = {}



async def _ensure_cache_loaded() -> None:
    if not _met_cache:
        response = await asyncio.to_thread(
            lambda: _supabase_admin.schema("linden_public")
                .table("MET_CONSTS")
                .select("major, activity_description, met_value, embedding")
                .limit(10000)
                .execute()
        )
        for row in response.data:
            emb = row["embedding"]
            # pgvector returns vectors as "[0.1,0.2,...]" strings
            if isinstance(emb, str):
                emb = [float(x) for x in emb.strip("[]").split(",")]
            _met_cache[(row["major"], row["activity_description"])] = (
                float(row["met_value"]),
                emb,
            )


async def ensure_embeddings_backfilled() -> None:
    """Compute and persist embeddings for any MET_CONSTS rows that lack them."""
    logfire.info("Embeddings backfilled")

    await _ensure_cache_loaded()

    missing = [
        (major, desc)
        for (major, desc), (_, emb) in _met_cache.items()
        if emb is None
    ]
    if not missing:
        return

    logfire.info("Computing embeddings for %d MET rows" + str(len(missing)))

    from openrouter import router_client

    batch_size = 100
    for i in range(0, len(missing), batch_size):
        batch = missing[i : i + batch_size]
        texts = [desc for _, desc in batch]
        embeddings = await router_client.embed(texts)
        for (major, desc), emb in zip(batch, embeddings):
            met_val, _ = _met_cache[(major, desc)]
            _met_cache[(major, desc)] = (met_val, emb)
            await asyncio.to_thread(
                lambda m=major, d=desc, e=emb: _supabase_admin
                    .schema("linden_public")
                    .table("MET_CONSTS")
                    .update({"embedding": e})
                    .eq("major", m)
                    .eq("activity_description", d)
                    .execute()
            )



def _cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    return dot / (norm_a * norm_b + 1e-9)


async def get_closest_met_value(major: str, description: str) -> tuple[str, float]:
    """
    Return the (matched_description, met_value) for the entry under `major` whose
    activity_description is closest to `description` using cosine similarity on embeddings.
    """
    await _ensure_cache_loaded()

    from openrouter import router_client

    query_emb = (await router_client.embed([description]))[0]

    best_desc, best_met, best_sim = "", 0.0, -1.0
    for (m, desc), (met_val, emb) in _met_cache.items():
        if m != major or emb is None:
            continue
        sim = _cosine_sim(query_emb, emb)
        if sim > best_sim:
            best_sim, best_desc, best_met = sim, desc, met_val

    print("Best met value: ", best_met)
    print("Best description: ", best_desc)
    return best_desc, best_met
