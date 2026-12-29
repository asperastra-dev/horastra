from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import database
from app.models.note import Note


def test_number_deleted_right_after_the_start_is_not_used_again(tmp_path, monkeypatch):
    def start():
        """As the app does, with nothing known about the numbers yet."""
        monkeypatch.setattr(database, "engine", create_engine(f"sqlite:///{tmp_path / 'scheduler.db'}"))
        database.init_db()
        return Session(database.engine)

    with start() as db:
        db.add(Note(text="First"))
        db.commit()

    with start() as db:
        db.query(Note).delete()
        note = Note(text="Second")
        db.add(note)
        db.commit()
        assert note.id == 2
