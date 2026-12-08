"""Models for Vikunja."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import IntEnum
from typing import Any, NotRequired, TypedDict

from mashumaro import field_options
from mashumaro.mixins.orjson import DataClassORJSONMixin

# Vikunja sends this time for a date that is not set.
ZERO_TIME = "0001-01-01T00:00:00Z"


def _optional_datetime(value: str | None) -> datetime | None:
    if value is None or value == ZERO_TIME:
        return None
    return datetime.fromisoformat(value)


def _reminders(value: list[dict[str, Any]] | None) -> list[datetime]:
    # Vikunja also sends the time of a reminder relative to a date.
    return [datetime.fromisoformat(reminder["reminder"]) for reminder in value or []]


class RepeatMode(IntEnum):
    """How a task repeats when it is marked as done."""

    # Move the dates of the task by Task.repeat_after.
    DEFAULT = 0
    # Move the dates of the task by one month.
    MONTHLY = 1
    # Set the dates to the time of completion plus Task.repeat_after.
    FROM_CURRENT_DATE = 2


class TaskPriority(IntEnum):
    """The priority of a task."""

    UNSET = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    URGENT = 4
    DO_NOW = 5


@dataclass(frozen=True)
class Info(DataClassORJSONMixin):
    """Public information about the Vikunja server."""

    version: str
    frontend_url: str


@dataclass(frozen=True)
class User(DataClassORJSONMixin):
    """A Vikunja user."""

    id: int
    username: str
    # The display name. It is empty when the user did not set one.
    name: str


@dataclass(frozen=True)
class Label(DataClassORJSONMixin):
    """A label, which the user can add to tasks of all projects."""

    id: int
    title: str
    description: str
    hex_color: str


@dataclass(frozen=True)
class TaskComment(DataClassORJSONMixin):
    """A comment on a task."""

    id: int
    # HTML from the Vikunja editor, for example "<p>Done</p>".
    comment: str
    author: User
    created: datetime


@dataclass(frozen=True)
class Notification(DataClassORJSONMixin):
    """A notification of the user, for example about a comment on a task."""

    id: int
    # The kind of notification, for example "task.comment" or "task.reminder".
    name: str
    # The details, which depend on the kind, for example {"task": {...}}.
    notification: dict[str, Any]
    created: datetime
    read_at: datetime | None = field(
        default=None, metadata=field_options(deserialize=_optional_datetime)
    )


@dataclass(frozen=True)
class Webhook(DataClassORJSONMixin):
    """A webhook of a project. Vikunja never sends its secret back."""

    id: int
    project_id: int
    target_url: str
    events: list[str]


@dataclass(frozen=True)
class WebhookEvent(DataClassORJSONMixin):
    """The body of a webhook request."""

    # For example "task.updated".
    event_name: str
    time: datetime
    # The changed item, for example {"task": {...}, "doer": {...}}.
    data: dict[str, Any]


@dataclass(frozen=True)
class ProjectView(DataClassORJSONMixin):
    """A view of a project, which shows its tasks in a layout."""

    id: int
    title: str
    # "list", "gantt", "table" or "kanban".
    view_kind: str
    position: float


@dataclass(frozen=True)
class Bucket(DataClassORJSONMixin):
    """A bucket, or column, of a kanban view."""

    id: int
    title: str
    project_view_id: int
    position: float


@dataclass(frozen=True)
class Project(DataClassORJSONMixin):
    """A Vikunja project, which holds tasks."""

    id: int
    title: str
    description: str
    identifier: str
    hex_color: str
    # 0 for a top-level project.
    parent_project_id: int
    is_archived: bool
    is_favorite: bool
    position: float
    # The project list of Vikunja has no views for some saved filters.
    # VikunjaClient.get_projects fetches them.
    views: list[ProjectView] = field(
        metadata=field_options(
            deserialize=lambda value: [
                ProjectView.from_dict(view) for view in value or []
            ]
        ),
    )

    @property
    def list_view(self) -> ProjectView | None:
        """Return the first list view of the project."""
        return self._first_view("list")

    @property
    def kanban_view(self) -> ProjectView | None:
        """Return the first kanban view of the project."""
        return self._first_view("kanban")

    def _first_view(self, view_kind: str) -> ProjectView | None:
        views = [view for view in self.views if view.view_kind == view_kind]
        return min(views, key=lambda view: view.position, default=None)

    @property
    def is_pseudo_project(self) -> bool:
        """Return True if the project is a saved filter or the favorites.

        These projects show tasks of other projects. They have a negative ID
        and cannot hold tasks of their own.
        """
        return self.id < 0


@dataclass(frozen=True)
class Task(DataClassORJSONMixin):
    """A Vikunja task."""

    id: int
    project_id: int
    title: str
    # HTML from the Vikunja editor, for example "<p>Kitchen</p>".
    description: str
    done: bool
    priority: int
    # The task identifier, for example "#2" or "SHOP-2".
    identifier: str
    # The number of the task in its project.
    index: int
    # The position in a view. Only tasks of a view have a position.
    position: float
    created: datetime
    updated: datetime
    done_at: datetime | None = field(
        metadata=field_options(deserialize=_optional_datetime)
    )
    due_date: datetime | None = field(
        metadata=field_options(deserialize=_optional_datetime)
    )
    start_date: datetime | None = field(
        metadata=field_options(deserialize=_optional_datetime)
    )
    end_date: datetime | None = field(
        metadata=field_options(deserialize=_optional_datetime)
    )
    labels: list[Label] = field(
        default_factory=list,
        metadata=field_options(
            deserialize=lambda value: [Label.from_dict(label) for label in value or []]
        ),
    )
    reminders: list[datetime] = field(
        default_factory=list, metadata=field_options(deserialize=_reminders)
    )
    assignees: list[User] = field(
        default_factory=list,
        metadata=field_options(
            deserialize=lambda value: [User.from_dict(user) for user in value or []]
        ),
    )
    # Zero for a task that does not repeat, unless repeat_mode is MONTHLY.
    repeat_after: timedelta = field(
        default=timedelta(0),
        metadata=field_options(deserialize=lambda value: timedelta(seconds=value)),
    )
    repeat_mode: RepeatMode = RepeatMode.DEFAULT


class TaskChanges(TypedDict):
    """The fields of a task to change. Leave out a field to keep its value."""

    title: NotRequired[str]
    description: NotRequired[str]
    done: NotRequired[bool]
    # None clears the due date.
    due_date: NotRequired[datetime | None]
    priority: NotRequired[TaskPriority]
    # An empty list clears the reminders.
    reminders: NotRequired[list[datetime]]
    repeat_after: NotRequired[timedelta]
    repeat_mode: NotRequired[RepeatMode]
