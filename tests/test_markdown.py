"""Asynchronous Python client for Vikunja."""

import pytest

from aiovikunja import html_to_markdown, markdown_to_html


@pytest.mark.parametrize(
    ("html", "markdown"),
    [
        pytest.param("<p>Kitchen</p>", "Kitchen", id="paragraph"),
        pytest.param(
            "<p>Buy <strong>milk</strong> and <em>eggs</em></p>",
            "Buy **milk** and *eggs*",
            id="emphasis",
        ),
        pytest.param(
            "<ul><li><p>One</p></li><li><p>Two</p></li></ul>",
            "- One\n- Two",
            id="list",
        ),
        pytest.param("<h2>Title</h2>", "## Title", id="heading"),
        pytest.param(
            '<p><a href="https://vikunja.io">Vikunja</a></p>',
            "[Vikunja](https://vikunja.io)",
            id="link",
        ),
        pytest.param("<p></p>", "", id="empty_paragraph"),
        pytest.param("", "", id="empty"),
    ],
)
def test_html_to_markdown(html: str, markdown: str) -> None:
    """Test converting a Vikunja description to Markdown."""
    assert html_to_markdown(html) == markdown


@pytest.mark.parametrize(
    ("markdown", "html"),
    [
        pytest.param("Kitchen", "<p>Kitchen</p>", id="paragraph"),
        pytest.param("First\nSecond", "<p>First<br />\nSecond</p>", id="line_break"),
        pytest.param(
            "- One\n- Two", "<ul>\n<li>One</li>\n<li>Two</li>\n</ul>", id="list"
        ),
        pytest.param("", "", id="empty"),
    ],
)
def test_markdown_to_html(markdown: str, html: str) -> None:
    """Test converting Markdown to a Vikunja description."""
    assert markdown_to_html(markdown) == html
