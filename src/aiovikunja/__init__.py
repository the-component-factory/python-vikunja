"""Asynchronous Python client for Vikunja."""

from .exceptions import (
    VikunjaAuthenticationError,
    VikunjaConnectionError,
    VikunjaError,
    VikunjaNotFoundError,
)
from .markdown import html_to_markdown, markdown_to_html
from .models import (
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
    WebhookEvent,
)
from .vikunja import VikunjaClient
from .webhooks import SIGNATURE_HEADER, verify_webhook_signature

__all__ = [
    "SIGNATURE_HEADER",
    "Bucket",
    "Info",
    "Label",
    "Notification",
    "Project",
    "ProjectView",
    "RepeatMode",
    "Task",
    "TaskChanges",
    "TaskComment",
    "TaskPriority",
    "User",
    "VikunjaAuthenticationError",
    "VikunjaClient",
    "VikunjaConnectionError",
    "VikunjaError",
    "VikunjaNotFoundError",
    "Webhook",
    "WebhookEvent",
    "html_to_markdown",
    "markdown_to_html",
    "verify_webhook_signature",
]
