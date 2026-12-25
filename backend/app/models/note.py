from sqlalchemy import Column, Integer, Text

from app.db.database import Base


class Note(Base):
    """Something lasting about the user that the assistant takes into account."""

    __tablename__ = "notes"

    id = Column(Integer, primary_key=True)
    text = Column(Text, nullable=False)
