from sqlalchemy import create_engine, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from app.paths import DATA_DIR

DATABASE_URL = f"sqlite:///{DATA_DIR / 'scheduler.db'}"

# Create engine with SQLite-specific settings
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},  # Allow multi-threading in SQLite
    echo=False,  # Disable SQL query logging for cleaner console
)

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for declarative models
Base = declarative_base()

# Dependency to get DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def add_missing_columns(bind, table):
    """create_all leaves existing tables alone, so add the columns that came later."""
    known = {column["name"] for column in inspect(bind).get_columns(table.name)}
    with bind.begin() as connection:
        for column in table.columns:
            if column.name not in known:
                column_type = column.type.compile(bind.dialect)
                connection.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {column.name} {column_type}"))


# Initialize database (create tables)
def init_db():
    from app.models import task, recurring_template, settings, ai_settings, note  # Import models to register them
    Base.metadata.create_all(bind=engine)
    add_missing_columns(engine, task.Task.__table__)
    add_missing_columns(engine, settings.Settings.__table__)
    add_missing_columns(engine, recurring_template.RecurringTemplate.__table__)
