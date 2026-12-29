import keyring
import pytest
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import data_transfer
from app.db.database import Base, get_db
from app.main import app


class MemoryKeyring(KeyringBackend):
    priority = 5

    def __init__(self):
        super().__init__()
        self.keys = {}

    def get_password(self, service, username):
        return self.keys.get((service, username))

    def set_password(self, service, username, password):
        self.keys[service, username] = password

    def delete_password(self, service, username):
        del self.keys[service, username]


@pytest.fixture(autouse=True)
def key_storage():
    """Tests never touch the real keys of the user."""
    original = keyring.get_keyring()
    storage = MemoryKeyring()
    keyring.set_keyring(storage)
    yield storage
    keyring.set_keyring(original)


@pytest.fixture(autouse=True)
def backup_dir(tmp_path, monkeypatch):
    """Imports in tests leave no files next to the real data."""
    monkeypatch.setattr(data_transfer, "BACKUP_DIR", tmp_path / "backups")
    return tmp_path / "backups"


@pytest.fixture
def db():
    """In-memory database, so tests never touch data/scheduler.db."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    yield session
    session.close()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()
