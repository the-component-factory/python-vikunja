"""Asynchronous Python client for Vikunja."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import aiohttp
from aiohttp.hdrs import METH_DELETE, METH_GET, METH_POST, METH_PUT
from aiointercept import CallbackResult, aiointercept
import orjson
import pytest

from aiovikunja import (
    RepeatMode,
    Task,
    TaskPriority,
    VikunjaAuthenticationError,
    VikunjaClient,
    VikunjaConnectionError,
    VikunjaError,
    VikunjaNotFoundError,
)

from . import load_fixture
from .const import API, HEADERS, PAGE, TOKEN, URL

if TYPE_CHECKING:
    from syrupy import SnapshotAssertion


async def test_get_info(
    responses: aiointercept, client: VikunjaClient, snapshot: SnapshotAssertion
) -> None:
    """Test retrieving the server information."""
    responses.get(f"{API}/info", body=load_fixture("info.json"))
    assert await client.get_info() == snapshot
    responses.assert_called_once_with(f"{API}/info", METH_GET, headers=HEADERS)


async def test_get_user(
    responses: aiointercept, client: VikunjaClient, snapshot: SnapshotAssertion
) -> None:
    """Test retrieving the user of the token."""
    responses.get(f"{API}/user", body=load_fixture("user.json"))
    assert await client.get_user() == snapshot


async def test_get_projects(
    responses: aiointercept, client: VikunjaClient, snapshot: SnapshotAssertion
) -> None:
    """Test retrieving the projects."""
    responses.get(
        f"{API}/projects?page=1&per_page=50",
        body=load_fixture("projects.json"),
        headers={"x-pagination-total-pages": "1"},
    )
    projects = await client.get_projects()
    assert projects == snapshot
    assert [project.is_pseudo_project for project in projects] == [
        False,
        False,
        True,
    ]
    assert [project.list_view.id for project in projects if project.list_view] == [
        1,
        9,
        5,
    ]
    assert replace(projects[0], views=[]).list_view is None
    assert [project.kanban_view.id for project in projects if project.kanban_view] == [
        4,
        12,
        8,
    ]
    responses.assert_called_once_with(
        f"{API}/projects", METH_GET, params=PAGE, headers=HEADERS
    )


@pytest.mark.parametrize(
    ("done", "params"),
    [
        pytest.param(None, PAGE, id="all"),
        pytest.param(False, {"filter": "done = false", **PAGE}, id="not_done"),
        pytest.param(True, {"filter": "done = true", **PAGE}, id="done"),
    ],
)
async def test_get_tasks(
    responses: aiointercept,
    client: VikunjaClient,
    snapshot: SnapshotAssertion,
    done: bool | None,  # noqa: FBT001
    params: dict[str, str],
) -> None:
    """Test retrieving the tasks."""
    query = "&".join(f"{key}={value}" for key, value in params.items())
    responses.get(
        f"{API}/tasks?{query}",
        body=load_fixture("tasks.json"),
        headers={"x-pagination-total-pages": "1"},
    )
    assert await client.get_tasks(done=done) == snapshot
    responses.assert_called_once_with(
        f"{API}/tasks", METH_GET, params=params, headers=HEADERS
    )


async def test_get_open_and_recently_done_tasks(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test retrieving the open tasks and the tasks done since a time."""
    responses.get(
        f"{API}/tasks?filter=done+%3D+false+%7C%7C+done_at+%3E+2026-12-01T00:00:00%2B00:00&per_page=50&page=1",
        body=load_fixture("tasks.json"),
    )
    await client.get_tasks(done=False, done_since=datetime(2026, 12, 1, tzinfo=UTC))
    responses.assert_called_once_with(
        f"{API}/tasks",
        METH_GET,
        params={
            "filter": "done = false || done_at > 2026-12-01T00:00:00+00:00",
            **PAGE,
        },
        headers=HEADERS,
    )


async def test_get_view_tasks(responses: aiointercept, client: VikunjaClient) -> None:
    """Test retrieving the tasks of a view in view order."""
    responses.get(
        f"{API}/projects/1/views/1/tasks?page=1&per_page=50",
        body=load_fixture("view_tasks.json"),
        headers={"x-pagination-total-pages": "1"},
    )
    tasks = await client.get_view_tasks(1, 1)
    assert [(task.id, task.position) for task in tasks] == [
        (2, 4096),
        (4, 8192),
        (3, 16384),
    ]
    responses.assert_called_once_with(
        f"{API}/projects/1/views/1/tasks", METH_GET, params=PAGE, headers=HEADERS
    )


async def test_set_task_position(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test setting the position of a task in a view."""
    responses.post(
        f"{API}/tasks/2/position",
        json={"task_id": 2, "project_view_id": 1, "position": 4096},
    )
    await client.set_task_position(2, 1, 4096)
    responses.assert_called_once_with(
        f"{API}/tasks/2/position",
        METH_POST,
        json={"task_id": 2, "project_view_id": 1, "position": 4096},
        headers=HEADERS,
    )


async def test_pagination(responses: aiointercept, client: VikunjaClient) -> None:
    """Test that the client reads all pages."""
    first, *rest = orjson.loads(load_fixture("tasks.json"))  # pylint: disable=no-member
    responses.get(
        f"{API}/tasks?page=1&per_page=50",
        json=[first],
        headers={"x-pagination-total-pages": "2"},
    )
    responses.get(
        f"{API}/tasks?page=2&per_page=50",
        json=rest,
        headers={"x-pagination-total-pages": "2"},
    )
    tasks = await client.get_tasks()
    assert [task.id for task in tasks] == [2, 3, 4, 5]


async def test_create_task(responses: aiointercept, client: VikunjaClient) -> None:
    """Test creating a task with all fields."""
    responses.put(f"{API}/projects/1/tasks", body=load_fixture("task.json"))
    task = await client.create_task(
        1,
        "Water all plants",
        description="<p>Kitchen</p>",
        due_date=datetime(2026, 12, 11, 8, tzinfo=UTC),
        priority=TaskPriority.URGENT,
        reminders=[datetime(2026, 12, 11, 7, tzinfo=UTC)],
    )
    assert task.id == 2
    responses.assert_called_once_with(
        f"{API}/projects/1/tasks",
        METH_PUT,
        json={
            "title": "Water all plants",
            "description": "<p>Kitchen</p>",
            "due_date": "2026-12-11T08:00:00+00:00",
            "priority": 4,
            "reminders": [{"reminder": "2026-12-11T07:00:00+00:00"}],
        },
        headers=HEADERS,
    )


async def test_create_task_title_only(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test creating a task with only a title."""
    responses.put(f"{API}/projects/1/tasks", body=load_fixture("task.json"))
    await client.create_task(1, "Water all plants")
    responses.assert_called_once_with(
        f"{API}/projects/1/tasks",
        METH_PUT,
        json={"title": "Water all plants"},
        headers=HEADERS,
    )


@pytest.mark.parametrize(
    ("due_date", "sent_due_date"),
    [
        pytest.param(None, None, id="clear"),
        pytest.param(
            datetime(2026, 12, 11, 8, tzinfo=UTC),
            "2026-12-11T08:00:00+00:00",
            id="set",
        ),
    ],
)
async def test_update_task(
    responses: aiointercept,
    client: VikunjaClient,
    due_date: datetime | None,
    sent_due_date: str | None,
) -> None:
    """Test that an update sends the full task with the changes."""
    task = orjson.loads(load_fixture("task.json"))  # pylint: disable=no-member
    responses.get(f"{API}/tasks/2", json=task)
    responses.post(f"{API}/tasks/2", json=task | {"done": True})
    updated = await client.update_task(2, done=True, due_date=due_date)
    assert updated.done
    responses.assert_called_with(
        f"{API}/tasks/2",
        METH_POST,
        json=task | {"done": True, "due_date": sent_due_date},
        headers=HEADERS,
    )


async def test_update_task_keeps_due_date(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test that an update without a due date sends the current due date."""
    task = orjson.loads(load_fixture("task.json"))  # pylint: disable=no-member
    responses.get(f"{API}/tasks/2", json=task)
    responses.post(f"{API}/tasks/2", json=task)
    await client.update_task(2, title="Water all plants")
    responses.assert_called_with(
        f"{API}/tasks/2", METH_POST, json=task, headers=HEADERS
    )


async def test_update_task_priority_and_reminders(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test that an update sends the priority and replaces the reminders."""
    task = orjson.loads(load_fixture("task.json"))  # pylint: disable=no-member
    responses.get(f"{API}/tasks/2", json=task)
    responses.post(f"{API}/tasks/2", json=task)
    reminder = datetime(2026, 12, 12, 9, tzinfo=UTC)
    await client.update_task(2, priority=TaskPriority.URGENT, reminders=[reminder])
    responses.assert_called_with(
        f"{API}/tasks/2",
        METH_POST,
        json=task
        | {"priority": 4, "reminders": [{"reminder": "2026-12-12T09:00:00+00:00"}]},
        headers=HEADERS,
    )


async def test_set_task_labels(responses: aiointercept, client: VikunjaClient) -> None:
    """Test that setting the labels sends all label IDs."""
    responses.post(f"{API}/tasks/2/labels/bulk", json={"labels": []})
    await client.set_task_labels(2, [1, 3])
    responses.assert_called_once_with(
        f"{API}/tasks/2/labels/bulk",
        METH_POST,
        json={"labels": [{"id": 1}, {"id": 3}]},
        headers=HEADERS,
    )


async def test_update_task_unexpected(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test that an update fails when Vikunja does not send a task."""
    responses.get(f"{API}/tasks/2", json=["unexpected"])
    with pytest.raises(VikunjaError):
        await client.update_task(2, done=True)


async def test_touch_project(responses: aiointercept, client: VikunjaClient) -> None:
    """Test that touching a project sends the project back unchanged."""
    project = orjson.loads(load_fixture("projects.json"))[0]  # pylint: disable=no-member
    responses.get(f"{API}/projects/1", json=project)
    responses.post(f"{API}/projects/1", json=project)
    await client.touch_project(1)
    responses.assert_called_with(
        f"{API}/projects/1", METH_POST, json=project, headers=HEADERS
    )


async def test_touch_project_unexpected(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test that touching fails when Vikunja does not send a project."""
    responses.get(f"{API}/projects/1", json=["unexpected"])
    with pytest.raises(VikunjaError):
        await client.touch_project(1)


async def test_get_labels(
    responses: aiointercept, client: VikunjaClient, snapshot: SnapshotAssertion
) -> None:
    """Test retrieving the labels."""
    responses.get(
        f"{API}/labels?page=1&per_page=50",
        body=load_fixture("labels.json"),
        headers={"x-pagination-total-pages": "1"},
    )
    assert await client.get_labels() == snapshot


async def test_create_label(responses: aiointercept, client: VikunjaClient) -> None:
    """Test creating a label."""
    label = orjson.loads(load_fixture("labels.json"))[0]  # pylint: disable=no-member
    responses.put(f"{API}/labels", json=label)
    assert (await client.create_label("home")).id == 1
    responses.assert_called_once_with(
        f"{API}/labels", METH_PUT, json={"title": "home"}, headers=HEADERS
    )


async def test_add_label_to_task(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test adding a label to a task."""
    responses.put(
        f"{API}/tasks/2/labels",
        json={"label_id": 1, "created": "2026-12-08T12:46:59+01:00"},
    )
    await client.add_label_to_task(2, 1)
    responses.assert_called_once_with(
        f"{API}/tasks/2/labels", METH_PUT, json={"label_id": 1}, headers=HEADERS
    )


async def test_delete_task(responses: aiointercept, client: VikunjaClient) -> None:
    """Test deleting a task."""
    responses.delete(f"{API}/tasks/2", json={"message": "Successfully deleted."})
    await client.delete_task(2)
    responses.assert_called_once_with(f"{API}/tasks/2", METH_DELETE, headers=HEADERS)


async def test_url_with_prefix(responses: aiointercept) -> None:
    """Test that the client keeps the path of the URL."""
    responses.get(
        "https://example.com/vikunja/api/v1/info", body=load_fixture("info.json")
    )
    async with (
        aiohttp.ClientSession() as session,
        VikunjaClient("https://example.com/vikunja/", TOKEN, session=session) as client,
    ):
        assert (await client.get_info()).version == "v2.8.0"


async def test_own_session(responses: aiointercept) -> None:
    """Test that the client makes and closes its own session."""
    responses.get(f"{API}/info", body=load_fixture("info.json"))
    async with VikunjaClient(URL, TOKEN) as client:
        assert (await client.get_info()).version == "v2.8.0"
        assert client.session is not None
    assert client.session.closed


async def test_unauthorized(responses: aiointercept, client: VikunjaClient) -> None:
    """Test that a rejected token raises an authentication error."""
    responses.get(
        f"{API}/user",
        status=401,
        json={
            "code": 11,
            "message": "missing, malformed, expired or otherwise invalid token provided",
        },
    )
    with pytest.raises(VikunjaAuthenticationError):
        await client.get_user()


async def test_not_found(responses: aiointercept, client: VikunjaClient) -> None:
    """Test that a missing task raises a not found error."""
    responses.delete(
        f"{API}/tasks/9999",
        status=404,
        json={"code": 4002, "message": "This task does not exist"},
    )
    with pytest.raises(VikunjaNotFoundError):
        await client.delete_task(9999)


@pytest.mark.parametrize(
    ("status", "kwargs"),
    [
        pytest.param(
            403,
            {"json": {"code": 3, "message": "Forbidden"}},
            id="forbidden",
        ),
        pytest.param(500, {"body": "Internal Server Error"}, id="not_json"),
        pytest.param(500, {"json": ["unexpected"]}, id="error_not_an_object"),
        pytest.param(200, {"json": {"code": 0}}, id="not_a_list"),
        pytest.param(200, {"json": [{"id": 1}]}, id="missing_field"),
        pytest.param(200, {"json": ["unexpected"]}, id="not_a_project"),
    ],
)
async def test_errors(
    responses: aiointercept,
    client: VikunjaClient,
    status: int,
    kwargs: dict[str, object],
) -> None:
    """Test that failed requests raise VikunjaError."""
    responses.get(f"{API}/projects?page=1&per_page=50", status=status, **kwargs)
    with pytest.raises(VikunjaError):
        await client.get_projects()


async def test_connection_error(responses: aiointercept, client: VikunjaClient) -> None:
    """Test that a connection error raises VikunjaConnectionError."""
    responses.get(f"{API}/user", exception=True)
    with pytest.raises(VikunjaConnectionError):
        await client.get_user()


async def test_timeout(responses: aiointercept) -> None:
    """Test that a timeout raises VikunjaConnectionError."""

    async def slow_response(*_args: object, **_kwargs: object) -> CallbackResult:
        await asyncio.sleep(1)
        return CallbackResult(body=load_fixture("user.json"))

    responses.get(f"{API}/user", callback=slow_response)
    async with (
        aiohttp.ClientSession() as session,
        VikunjaClient(URL, TOKEN, session=session, request_timeout=0) as client,
    ):
        with pytest.raises(VikunjaConnectionError):
            await client.get_user()


async def test_get_projects_without_views(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test fetching the views of a saved filter that the project list lacks."""
    projects = orjson.loads(load_fixture("projects.json"))  # pylint: disable=no-member
    saved_filter = projects[2]
    views = saved_filter["views"]
    saved_filter["views"] = None
    responses.get(
        f"{API}/projects?page=1&per_page=50",
        body=orjson.dumps(projects).decode(),  # pylint: disable=no-member
        headers={"x-pagination-total-pages": "1"},
    )
    responses.get(
        f"{API}/projects/{saved_filter['id']}/views",
        body=orjson.dumps(views).decode(),  # pylint: disable=no-member
    )
    result = await client.get_projects()
    assert result[2].list_view
    assert result[2].list_view.id == 5
    responses.assert_called_with(
        f"{API}/projects/{saved_filter['id']}/views", METH_GET, headers=HEADERS
    )


async def test_create_task_repeating(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test creating a task that repeats."""
    responses.put(f"{API}/projects/1/tasks", body=load_fixture("task.json"))
    task = await client.create_task(
        1,
        "Change the sheets",
        repeat_after=timedelta(weeks=2),
        repeat_mode=RepeatMode.FROM_CURRENT_DATE,
    )
    assert task.repeat_after == timedelta(weeks=1)
    assert task.repeat_mode is RepeatMode.DEFAULT
    responses.assert_called_once_with(
        f"{API}/projects/1/tasks",
        METH_PUT,
        json={"title": "Change the sheets", "repeat_after": 1209600, "repeat_mode": 2},
        headers=HEADERS,
    )


async def test_update_task_repeating(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test that an update sends the repeat interval in seconds."""
    task = orjson.loads(load_fixture("task.json"))  # pylint: disable=no-member
    responses.get(f"{API}/tasks/2", json=task)
    responses.post(f"{API}/tasks/2", json=task)
    await client.update_task(
        2, repeat_after=timedelta(0), repeat_mode=RepeatMode.MONTHLY
    )
    responses.assert_called_with(
        f"{API}/tasks/2",
        METH_POST,
        json=task | {"repeat_after": 0, "repeat_mode": 1},
        headers=HEADERS,
    )


async def test_search_users(responses: aiointercept, client: VikunjaClient) -> None:
    """Test searching users."""
    responses.get(f"{API}/users?s=john", body=f"[{load_fixture('user.json')}]")
    users = await client.search_users("john")
    assert [user.id for user in users] == [1]
    responses.assert_called_once_with(
        f"{API}/users", METH_GET, params={"s": "john"}, headers=HEADERS
    )


async def test_set_task_assignees(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test that setting the assignees sends all user IDs."""
    responses.post(f"{API}/tasks/2/assignees/bulk", json={"assignees": []})
    await client.set_task_assignees(2, [1, 3])
    responses.assert_called_once_with(
        f"{API}/tasks/2/assignees/bulk",
        METH_POST,
        json={"assignees": [{"id": 1}, {"id": 3}]},
        headers=HEADERS,
    )


async def test_task_assignees() -> None:
    """Test the assignees of a task."""
    task = orjson.loads(load_fixture("task.json"))  # pylint: disable=no-member
    task["assignees"] = [orjson.loads(load_fixture("user.json"))]  # pylint: disable=no-member
    assert [user.username for user in Task.from_dict(task).assignees] == ["john"]


async def test_add_task_comment(responses: aiointercept, client: VikunjaClient) -> None:
    """Test adding a comment to a task."""
    responses.put(f"{API}/tasks/2/comments", body=load_fixture("comment.json"))
    comment = await client.add_task_comment(2, "<p>Done at 14:32</p>")
    assert comment.id == 1
    assert comment.author.username == "john"
    responses.assert_called_once_with(
        f"{API}/tasks/2/comments",
        METH_PUT,
        json={"comment": "<p>Done at 14:32</p>"},
        headers=HEADERS,
    )


async def test_get_buckets(responses: aiointercept, client: VikunjaClient) -> None:
    """Test retrieving the buckets of a kanban view in their order."""
    buckets = orjson.loads(load_fixture("buckets.json"))  # pylint: disable=no-member
    responses.get(
        f"{API}/projects/1/views/4/buckets",
        body=orjson.dumps(buckets[::-1]).decode(),  # pylint: disable=no-member
    )
    result = await client.get_buckets(1, 4)
    assert [bucket.title for bucket in result] == ["To-Do", "Doing", "Done"]


async def test_move_task_to_bucket(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test moving a task to a bucket."""
    responses.post(f"{API}/projects/1/views/4/buckets/2/tasks", json={})
    await client.move_task_to_bucket(1, 4, 2, 5)
    responses.assert_called_once_with(
        f"{API}/projects/1/views/4/buckets/2/tasks",
        METH_POST,
        json={"task_id": 5},
        headers=HEADERS,
    )


async def test_get_notifications(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test retrieving the notifications, of which one is not read."""
    responses.get(
        f"{API}/notifications?page=1&per_page=50",
        body=load_fixture("notifications.json"),
        headers={"x-pagination-total-pages": "1"},
    )
    notifications = await client.get_notifications()
    assert [notification.name for notification in notifications] == [
        "task.comment",
        "task.reminder",
    ]
    assert notifications[0].read_at is None
    assert notifications[1].read_at == datetime(2026, 12, 8, 9, tzinfo=UTC)
