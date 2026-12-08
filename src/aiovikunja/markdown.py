"""Convert task descriptions between Vikunja HTML and Markdown."""

from __future__ import annotations

from markdown import markdown
from markdownify import markdownify


def html_to_markdown(html: str) -> str:
    """Return the Markdown of a description from the Vikunja editor."""
    return str(markdownify(html, heading_style="ATX", bullets="-")).strip()


def markdown_to_html(text: str) -> str:
    """Return the HTML for a description, as the Vikunja editor stores it.

    A single line break stays a line break, as people type it in a text box.
    """
    return markdown(text, extensions=["nl2br"])
