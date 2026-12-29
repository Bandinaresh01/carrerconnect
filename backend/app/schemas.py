from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Preferences(Input):
    experience: Short = "Fresher / Entry Level"
    education: Short = "B.Tech Artificial Intelligence and Machine Learning"
    roles: list[Short] = Field(
        default=[
            "Python Developer",
            "Backend Developer",
            "Software Engineer",
            "AI/ML Engineer",
            "GenAI Engineer",
        ],
        min_length=1,
        max_length=30,
    )
    locations: list[Short] = Field(
        default=["Hyderabad", "Bengaluru", "India"], min_length=1, max_length=30
    )


def candidate(db):
    from .db import Candidate

    row = db.get(Candidate, 1)
    if row is None:
        row = Candidate(id=1, preferences=Preferences().model_dump())
        db.add(row)
        db.flush()
    return row
