import os

from supabase import Client, create_client

# Uses the service_role key so server-side operations (e.g. RevenueCat webhook
# handler) can bypass RLS. Never expose this key to clients.
# Get it from: Supabase dashboard → Project Settings → API → service_role key
supabase: Client = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_SERVICE_ROLE_KEY"],
)
