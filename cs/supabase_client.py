import os
from functools import lru_cache

from supabase import Client, create_client
from supabase.lib.client_options import SyncClientOptions


@lru_cache
def get_cs_anon_client() -> Client:
    """Anon client for auth token verification against the CS Supabase project."""
    url = os.getenv("LINDEN_CS_SUPABASE_URL")
    api_key = os.getenv("LINDEN_CS_SUPABASE_API_KEY")
    if not url:
        raise RuntimeError("LINDEN_CS_SUPABASE_URL must be configured.")
    if not api_key:
        raise RuntimeError("LINDEN_CS_SUPABASE_API_KEY must be configured.")
    return create_client(url, api_key)


@lru_cache
def get_supabase_client() -> Client:
    url = os.getenv("LINDEN_CS_SUPABASE_URL")
    service_key = os.getenv("LINDEN_CS_SUPABASE_SERVICE_ROLE_KEY")
    if not url:
        raise RuntimeError("LINDEN_CS_SUPABASE_URL must be configured.")
    if not service_key:
        raise RuntimeError("LINDEN_CS_SUPABASE_SERVICE_ROLE_KEY must be configured.")
    # TODO: before prod — switch to user-scoped JWT instead of service role key.
    # The service role key bypasses RLS entirely; add proper RLS policies on
    # linden_cs_public tables and authenticate with the user's token instead.
    client = create_client(url, service_key, options=SyncClientOptions(schema="linden_cs_public"))
    client.postgrest.auth(service_key)
    return client
