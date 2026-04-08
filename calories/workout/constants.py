import asyncio

from db import supabase

# Populated on first call to get_met_value; never cleared (MET table is static data).
_met_cache: dict[tuple[str, str], float] = {}


async def get_met_value(activity: str, intensity: str) -> float:
    """
    Return the MET value for the given (activity, intensity) pair.

    On the first call the full MET_CONSTS table is fetched from Supabase via
    asyncio.to_thread (the supabase client is synchronous). All subsequent calls
    are served from the module-level _met_cache dict without touching the database.

    Raises ValueError if the (activity, intensity) combination is not found.
    """
    if not _met_cache:
        response = await asyncio.to_thread(
            lambda: supabase.table("MET_CONSTS").select("*").execute()
        )
        for row in response.data:
            _met_cache[(row["activity"], row["intensity"])] = float(row["met_value"])

    key = (activity, intensity)
    if key not in _met_cache:
        raise ValueError(
            f"No MET value found for activity={activity!r}, intensity={intensity!r}. "
            f"Available combinations: {sorted(_met_cache.keys())}"
        )
    return _met_cache[key]
