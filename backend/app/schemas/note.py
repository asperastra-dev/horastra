from typing import Annotated

from pydantic import BaseModel, StringConstraints

# Every note is part of every request to the model, so they stay short
NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class NoteWrite(BaseModel):
    text: NoteText


class NoteResponse(BaseModel):
    id: int
    text: str

    model_config = {"from_attributes": True}
