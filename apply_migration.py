import os
import psycopg
from dotenv import load_dotenv

load_dotenv()
db_url = os.environ.get("DATABASE_URL")

with open("migrations/match_food_products.sql", "r") as f:
    sql = f.read()

print("Applying migration...")
with psycopg.connect(db_url) as conn:
    conn.execute(sql)
    conn.commit()
print("Success!")
