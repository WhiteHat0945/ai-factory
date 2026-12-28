"""The shapes of data the API accepts. FastAPI checks every request against them."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, SecretStr, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
ModelName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class WorkerIn(BaseModel):
    name: Name
    instructions: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)
    ]
    model: ModelName = ""  # empty means "use the factory's model"
    temperature: float = Field(default=0.7, ge=0, le=2)


class LineIn(BaseModel):
    name: Name
    worker_ids: list[str] = Field(min_length=1, max_length=12)


class RunIn(BaseModel):
    line_id: str
    job: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40000)]


class MessageIn(BaseModel):
    # Empty for the assistant, which answers everything. Lines from earlier versions still work.
    line_id: str = ""
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40000)] = ""
    # The pages to open for this message. Nothing else is opened, so a link that is only
    # part of the text stays closed.
    links: list[Annotated[str, StringConstraints(max_length=2000)]] = Field(default=[], max_length=20)
    # Go on using the page from the message before this one.
    keep_page: bool = True
    # Attached files and skills, by id, and whether to go on using the files from before.
    files: list[str] = Field(default=[], max_length=20)
    keep_files: bool = True
    skills: list[str] = Field(default=[], max_length=20)


class RedoIn(BaseModel):
    # edit: use my text for this step. ask: let the worker change it. again: just rerun it.
    action: Literal["edit", "ask", "again"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40000)] = ""


class EditIn(BaseModel):
    """A message that was sent earlier, in other words."""
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40000)]
    links: list[Annotated[str, StringConstraints(max_length=2000)]] = Field(default=[], max_length=20)


class TitleIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class VersionIn(BaseModel):
    run_id: str


class KeyIn(BaseModel):
    key: SecretStr


class SkillIn(BaseModel):
    name: Annotated[str, StringConstraints(max_length=200)]
    text: Annotated[str, StringConstraints(max_length=100000)]


class ModelIn(BaseModel):
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class SettingsIn(BaseModel):
    """Only what is given is changed."""
    default_model: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ] | None = None
    # What the person likes to be called. Empty when they'd rather not say.
    name: Annotated[str, StringConstraints(max_length=200)] | None = None
    welcomed: bool | None = None  # whether the first welcome was shown
