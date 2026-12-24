import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"])
with engine.connect() as conn:
    print("Connected! MySQL", conn.execute(text("SELECT VERSION()")).scalar())