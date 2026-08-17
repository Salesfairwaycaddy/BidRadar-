import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Local dev: SQLite file, zero setup.
# Production: set DATABASE_URL (e.g. Railway/Render Postgres addon gives you this
# automatically) and the app switches over with no code changes needed.
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bidradar.db")
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DB_PATH}")

# Some hosts (Railway, Render, Heroku-style) hand out "postgres://" - SQLAlchemy 2.x
# wants "postgresql://". Normalize so a copy-pasted URL just works.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
