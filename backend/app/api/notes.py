from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.note import Note
from app.schemas.note import NoteResponse, NoteWrite

router = APIRouter(prefix="/api/notes", tags=["notes"])


def _get_note(db: Session, note_id: int) -> Note:
    note = db.get(Note, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return note


@router.get("/", response_model=List[NoteResponse])
def get_notes(db: Session = Depends(get_db)):
    """What the assistant remembers about the user"""
    return db.query(Note).order_by(Note.id).all()


@router.post("/", response_model=NoteResponse, status_code=201)
def create_note(data: NoteWrite, db: Session = Depends(get_db)):
    note = Note(text=data.text)
    db.add(note)
    db.commit()
    return note


@router.put("/{note_id}", response_model=NoteResponse)
def update_note(note_id: int, data: NoteWrite, db: Session = Depends(get_db)):
    note = _get_note(db, note_id)
    note.text = data.text
    db.commit()
    return note


@router.delete("/{note_id}", status_code=204)
def delete_note(note_id: int, db: Session = Depends(get_db)):
    db.delete(_get_note(db, note_id))
    db.commit()
