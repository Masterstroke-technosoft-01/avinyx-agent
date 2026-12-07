from app.core.database import engine, Base
from sqlalchemy import text, inspect
import app.models

def migrate():
    print("1. Updating columns on existing tables...")
    with engine.connect() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS user_type VARCHAR DEFAULT 'citizen';"))
        conn.commit()
    print("   -> 'user_type' column confirmed on 'users'.")

    print("2. Creating any new tables in Supabase (citizens, department_workers, super_admins, user_sessions)...")
    Base.metadata.create_all(bind=engine)
    
    inspector = inspect(engine)
    all_tables = inspector.get_table_names()
    print(f"   -> Tables now live in Supabase: {all_tables}")

if __name__ == "__main__":
    migrate()
