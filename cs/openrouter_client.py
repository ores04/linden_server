import os

from openrouter import OpenRouterClient

router_client = OpenRouterClient(api_key=os.getenv("LINDEN_CS_OPENROUTER_API_KEY"))
