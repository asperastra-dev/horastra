import threading
from weakref import WeakKeyDictionary

from sqlalchemy import create_engine, event, func, inspect, select, text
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

# SQLite gives the number of a deleted last row to the next one. An AI plan on the screen and
# its Undo know the rows by number, so they would then change something else. Such plans do
# not outlive the app, so it is enough to remember the numbers while it runs.
_last_ids = WeakKeyDictionary()  # By engine and table
_last_ids_lock = threading.Lock()


def _see_last_id(connection, table) -> int:
    """The highest number the table is known to have used."""
    known = _last_ids.setdefault(connection.engine, {})
    known[table.name] = max(known.get(table.name, 0), connection.scalar(select(func.max(table.c.id))) or 0)
    return known[table.name]


@event.listens_for(Base, "before_insert", propagate=True)
def _give_new_id(mapper, connection, row):
    with _last_ids_lock:
        last_id = _see_last_id(connection, row.__table__)
        if row.id is None:
            row.id = last_id + 1
        _last_ids[connection.engine][row.__table__.name] = max(last_id, row.id)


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
    # Before anything can be deleted
    with engine.connect() as connection:
        for table in Base.metadata.sorted_tables:
            _see_last_id(connection, table)
