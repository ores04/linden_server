import os

from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

# Uses the service_role key so server-side operations (e.g. RevenueCat webhook
# handler) can bypass RLS. Never expose this key to clients.
# Get it from: Supabase dashboard → Project Settings → API → service_role key
supabase: Client = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_API_KEY"),
)
