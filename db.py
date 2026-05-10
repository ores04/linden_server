import os

from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

# Anon client — uses the publishable key, subject to RLS.
# Safe for auth token verification and other user-scoped operations.
supabase: Client = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_API_KEY"),
)

# Admin client — uses the service-role key, bypasses RLS.
# Use only for server-side operations that must act outside user scope
# (e.g. RevenueCat webhook handler). Never expose this key to clients.
supabase_admin: Client = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_SERVICE_ROLE_KEY"),
)
