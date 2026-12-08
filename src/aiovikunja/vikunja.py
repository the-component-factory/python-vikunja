"""Asynchronous Python client for Vikunja."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Self, Unpack

from aiohttp import ClientError, ClientSession
from aiohttp.hdrs import METH_DELETE, METH_GET, METH_POST, METH_PUT
from mashumaro.exceptions import InvalidFieldValue, MissingField
import orjson
from yarl import URL

from aiovikunja.exceptions import (
    VikunjaAuthenticationError,
    VikunjaConnectionError,
    VikunjaError,
    VikunjaNotFoundError,
)
from aiovikunja.models import (
    Bucket,
    Info,
    Label,
    Notification,
    Project,
    ProjectView,
    RepeatMode,
    Task,
    TaskChanges,
    TaskComment,
    TaskPriority,
    User,
    Webhook,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime, timedelta

    from multidict import CIMultiDictProxy

VERSION = "1"

# Vikunja sends at most this many items per page by default. A server with a
# lower limit sends fewer items and more pages.
PAGE_SIZE = 50


def _decode[T](decoder: Callable[[Any], T], payload: Any) -> T:
    """Decode a response and raise VikunjaError when it does not match."""
    try:
        return decoder(payload)
    except (MissingField, InvalidFieldValue, ValueError) as err:
        msg = f"Unable to parse the response of Vikunja: {err}"
        raise VikunjaError(msg) from err


def _serialize_datetime(value: datetime | None) -> str | None:
    """Return a time in the format of Vikunja. None clears the time."""
    return None if value is None else value.isoformat()


@dataclass
class VikunjaClient:  # pylint: disable=too-many-public-methods
    """Main class for handling connections with Vikunja.

    The URL is the address of the Vikunja API without /api/v1, for example
    http://192.168.1.2:3456. The token is an API token of the user.
    """

    url: URL | str
    token: str
    session: ClientSession | None = None
    request_timeout: int = 10
    _close_session: bool = False

    def _api_url(self, endpoint: str) -> URL:
        url = URL(self.url)
        return url.with_path(f"{url.path.rstrip('/')}/api/v1/{endpoint}")

    async def _request(
        self,
        endpoint: str,
        *,
        method: str = METH_GET,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
    ) -> tuple[Any, CIMultiDictProxy[str]]:
        """Handle a request to Vikunja and return the payload and the headers."""
        url = self._api_url(endpoint)
        if self.session is None:
            self.session = ClientSession()
            self._close_session = True

        headers = {
            "User-Agent": f"python-vikunja/{VERSION}",
            "Authorization": f"Bearer {self.token}",
        }

        try:
            async with asyncio.timeout(self.request_timeout):
                response = await self.session.request(
                    method, url, headers=headers, params=params, json=json
                )
                body = await response.read()
        except TimeoutError as err:
            msg = f"Timeout occurred while connecting to {url}"
            raise VikunjaConnectionError(msg) from err
        except ClientError as err:
            msg = f"Error occurred while communicating with {url}: {err}"
            raise VikunjaConnectionError(msg) from err

        try:
            payload = orjson.loads(body)  # pylint: disable=no-member
        except orjson.JSONDecodeError as err:  # pylint: disable=no-member
            msg = f"Unexpected response with status {response.status} from {url}"
            raise VikunjaError(msg) from err

        if response.status < HTTPStatus.BAD_REQUEST:
            return payload, response.headers

        detail = payload.get("message") if isinstance(payload, dict) else None
        msg = f"Request to {url} failed (status {response.status}): {detail}"
        if response.status == HTTPStatus.UNAUTHORIZED:
            raise VikunjaAuthenticationError(msg)
        if response.status == HTTPStatus.NOT_FOUND:
            raise VikunjaNotFoundError(msg)
        raise VikunjaError(msg)

    async def _request_all(
        self, endpoint: str, params: dict[str, str] | None = None
    ) -> list[Any]:
        """Return the items of all pages of a list endpoint."""
        items: list[Any] = []
        params = {**(params or {}), "per_page": str(PAGE_SIZE)}
        page = 1
        while True:
            payload, headers = await self._request(
                endpoint,
                params={
                    **(params or {}),
                    "page": str(page),
                    "per_page": str(PAGE_SIZE),
                },
            )
            if not isinstance(payload, list):
                msg = f"Unexpected response of Vikunja for {endpoint}: {payload}"
                raise VikunjaError(msg)
            items.extend(payload)
            if page >= int(headers.get("x-pagination-total-pages", "1")):
                return items
            page += 1

    async def get_info(self) -> Info:
        """Return public information about the server. It needs no token."""
        payload, _ = await self._request("info")
        return _decode(Info.from_dict, payload)

    async def get_user(self) -> User:
        """Return the user of the token."""
        payload, _ = await self._request("user")
        return _decode(User.from_dict, payload)

    async def get_projects(self) -> list[Project]:
        """Return the projects that are not archived.

        The list also has saved filters and the favorites, which
        Project.is_pseudo_project marks.
        """
        items = await self._request_all("projects")
        projects = [_decode(Project.from_dict, item) for item in items]
        return [
            project
            if project.views
            else replace(project, views=await self.get_project_views(project.id))
            for project in projects
        ]

    async def get_project_views(self, project_id: int) -> list[ProjectView]:
        """Return the views of a project."""
        payload, _ = await self._request(f"projects/{project_id}/views")
        return [_decode(ProjectView.from_dict, item) for item in payload or []]

    async def get_tasks(
        self, *, done: bool | None = None, done_since: datetime | None = None
    ) -> list[Task]:
        """Return the tasks of all projects, also of archived projects.

        Give done to get only the tasks that are done or not done. Give
        done_since with done=False to also get the tasks that were done
        after that time.
        """
        filters = []
        if done is not None:
            filters.append(f"done = {str(done).lower()}")
        if done_since is not None:
            filters.append(f"done_at > {done_since.isoformat()}")
        params = {"filter": " || ".join(filters)} if filters else None
        items = await self._request_all("tasks", params)
        return [_decode(Task.from_dict, item) for item in items]

    async def get_view_tasks(self, project_id: int, view_id: int) -> list[Task]:
        """Return the tasks of a list, gantt or table view, in view order.

        The view filter applies. The default list view shows only the tasks
        that are not done.
        """
        items = await self._request_all(f"projects/{project_id}/views/{view_id}/tasks")
        return [_decode(Task.from_dict, item) for item in items]

    async def get_buckets(self, project_id: int, view_id: int) -> list[Bucket]:
        """Return the buckets of a kanban view, in their order."""
        payload, _ = await self._request(
            f"projects/{project_id}/views/{view_id}/buckets"
        )
        buckets = [_decode(Bucket.from_dict, item) for item in payload or []]
        return sorted(buckets, key=lambda bucket: bucket.position)

    async def move_task_to_bucket(
        self, project_id: int, view_id: int, bucket_id: int, task_id: int
    ) -> None:
        """Move a task to a bucket of a kanban view.

        A move to the done bucket of the view marks the task as done.
        """
        await self._request(
            f"projects/{project_id}/views/{view_id}/buckets/{bucket_id}/tasks",
            method=METH_POST,
            json={"task_id": task_id},
        )

    async def set_task_position(
        self, task_id: int, view_id: int, position: float
    ) -> None:
        """Set the position of a task in a view.

        A lower position comes first. Put the task between two tasks with a
        position between their positions.
        """
        await self._request(
            f"tasks/{task_id}/position",
            method=METH_POST,
            json={
                "task_id": task_id,
                "project_view_id": view_id,
                "position": position,
            },
        )

    async def create_task(  # noqa: PLR0913
        self,
        project_id: int,
        title: str,
        *,
        description: str | None = None,
        due_date: datetime | None = None,
        priority: TaskPriority | None = None,
        reminders: list[datetime] | None = None,
        repeat_after: timedelta | None = None,
        repeat_mode: RepeatMode | None = None,
    ) -> Task:
        """Create a task in a project and return it."""
        task: dict[str, Any] = {"title": title}
        if description is not None:
            task["description"] = description
        if due_date is not None:
            task["due_date"] = _serialize_datetime(due_date)
        if priority is not None:
            task["priority"] = int(priority)
        if reminders:
            task["reminders"] = [
                {"reminder": _serialize_datetime(reminder)} for reminder in reminders
            ]
        if repeat_after is not None:
            task["repeat_after"] = int(repeat_after.total_seconds())
        if repeat_mode is not None:
            task["repeat_mode"] = int(repeat_mode)
        payload, _ = await self._request(
            f"projects/{project_id}/tasks", method=METH_PUT, json=task
        )
        return _decode(Task.from_dict, payload)

    async def update_task(self, task_id: int, **changes: Unpack[TaskChanges]) -> Task:
        """Change fields of a task and return the task.

        Vikunja clears every field that an update leaves out. So this gets
        the task first and sends it back with the changes.
        """
        task, _ = await self._request(f"tasks/{task_id}")
        if not isinstance(task, dict):
            msg = f"Unexpected response of Vikunja for task {task_id}: {task}"
            raise VikunjaError(msg)
        task.update(changes)
        if "due_date" in changes:
            task["due_date"] = _serialize_datetime(changes["due_date"])
        if "priority" in changes:
            task["priority"] = int(changes["priority"])
        if "reminders" in changes:
            task["reminders"] = [
                {"reminder": _serialize_datetime(reminder)}
                for reminder in changes["reminders"]
            ]
        if "repeat_after" in changes:
            task["repeat_after"] = int(changes["repeat_after"].total_seconds())
        if "repeat_mode" in changes:
            task["repeat_mode"] = int(changes["repeat_mode"])
        payload, _ = await self._request(
            f"tasks/{task_id}", method=METH_POST, json=task
        )
        return _decode(Task.from_dict, payload)

    async def get_labels(self) -> list[Label]:
        """Return the labels that the user can use."""
        items = await self._request_all("labels")
        return [_decode(Label.from_dict, item) for item in items]

    async def create_label(self, title: str) -> Label:
        """Create a label and return it."""
        payload, _ = await self._request(
            "labels", method=METH_PUT, json={"title": title}
        )
        return _decode(Label.from_dict, payload)

    async def add_label_to_task(self, task_id: int, label_id: int) -> None:
        """Add a label to a task."""
        await self._request(
            f"tasks/{task_id}/labels", method=METH_PUT, json={"label_id": label_id}
        )

    async def set_task_labels(self, task_id: int, label_ids: list[int]) -> None:
        """Set the labels of a task. It removes the labels that are not given."""
        await self._request(
            f"tasks/{task_id}/labels/bulk",
            method=METH_POST,
            json={"labels": [{"id": label_id} for label_id in label_ids]},
        )

    async def add_task_comment(self, task_id: int, comment: str) -> TaskComment:
        """Add a comment in HTML to a task and return it."""
        payload, _ = await self._request(
            f"tasks/{task_id}/comments", method=METH_PUT, json={"comment": comment}
        )
        return _decode(TaskComment.from_dict, payload)

    async def get_notifications(self) -> list[Notification]:
        """Return the notifications of the user, the newest first."""
        items = await self._request_all("notifications")
        return [_decode(Notification.from_dict, item) for item in items]

    async def search_users(self, query: str) -> list[User]:
        """Return the users whose username, name or email matches a query."""
        payload, _ = await self._request("users", params={"s": query})
        return [_decode(User.from_dict, item) for item in payload or []]

    async def set_task_assignees(self, task_id: int, user_ids: list[int]) -> None:
        """Set the assignees of a task. It removes the users that are not given."""
        await self._request(
            f"tasks/{task_id}/assignees/bulk",
            method=METH_POST,
            json={"assignees": [{"id": user_id} for user_id in user_ids]},
        )

    async def get_project_webhooks(self, project_id: int) -> list[Webhook]:
        """Return the webhooks of a project."""
        items = await self._request_all(f"projects/{project_id}/webhooks")
        return [_decode(Webhook.from_dict, item) for item in items]

    async def create_project_webhook(
        self,
        project_id: int,
        target_url: str,
        events: list[str],
        *,
        secret: str | None = None,
    ) -> Webhook:
        """Create a webhook for events of a project and its child projects.

        With a secret, Vikunja signs each request. Check it with
        verify_webhook_signature. By default Vikunja does not send webhooks
        to private IP addresses. The Vikunja option
        outgoingrequests.allownonroutableips changes this.
        """
        webhook: dict[str, Any] = {"target_url": target_url, "events": events}
        if secret is not None:
            webhook["secret"] = secret
        payload, _ = await self._request(
            f"projects/{project_id}/webhooks", method=METH_PUT, json=webhook
        )
        return _decode(Webhook.from_dict, payload)

    async def touch_project(self, project_id: int) -> None:
        """Save a project without changes.

        Vikunja then sends a project.updated event to the webhooks of the
        project. Vikunja has no endpoint to test a webhook, so this can test
        one. It changes only the time at which the project was updated.
        """
        project, _ = await self._request(f"projects/{project_id}")
        if not isinstance(project, dict):
            msg = f"Unexpected response of Vikunja for project {project_id}: {project}"
            raise VikunjaError(msg)
        await self._request(f"projects/{project_id}", method=METH_POST, json=project)

    async def delete_project_webhook(self, project_id: int, webhook_id: int) -> None:
        """Delete a webhook of a project."""
        await self._request(
            f"projects/{project_id}/webhooks/{webhook_id}", method=METH_DELETE
        )

    async def delete_task(self, task_id: int) -> None:
        """Move a task to the trash. Vikunja deletes it after 30 days."""
        await self._request(f"tasks/{task_id}", method=METH_DELETE)

    async def close(self) -> None:
        """Close open client session."""
        if self.session and self._close_session:
            await self.session.close()

    async def __aenter__(self) -> Self:
        """Async enter."""
        return self

    async def __aexit__(self, *_exc_info: object) -> None:
        """Async exit."""
        await self.close()
