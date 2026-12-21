"""Request bodies accepted by the API."""

from typing import Literal

from pydantic import BaseModel, Field

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class Setup(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    confirm: str = Field(min_length=1, max_length=256)


class TaskIn(BaseModel):
    label: str = Field(max_length=240)
    path: str = Field(max_length=240)
    name: str = Field(max_length=240)
    log_path: str | None = Field(default=None, max_length=1024)
    allow_stop: bool = False
    allow_schedule_changes: bool = False


class TaskChange(Login):
    task: TaskIn


class NewTask(BaseModel):
    label: str = Field(default="", max_length=240)  # empty: use the task name
    name: str = Field(max_length=200)
    program: str = Field(max_length=260)
    arguments: str = Field(default="", max_length=1024)
    working_dir: str | None = Field(default=None, max_length=260)
    trigger: Literal["once", "daily", "weekly", "logon", "startup"]
    start: str | None = Field(default=None, max_length=16)
    days: list[Literal[DAYS]] = Field(default=[], max_length=7)
    repeat_minutes: int | None = Field(default=None, ge=1, le=1439)
    log_path: str | None = Field(default=None, max_length=1024)
    allow_stop: bool = False
    allow_schedule_changes: bool = False


class NewTaskChange(BaseModel):
    # Optional only for agent tokens with the create permission; the browser always sends it.
    password: str | None = Field(default=None, max_length=256)
    task: NewTask


class AgentTokenIn(Login):
    name: str = Field(min_length=1, max_length=80)
    operate: bool = False
    create: bool = False
