"""Constants for tests."""

VERSION = "1"

TOKEN = "tk_my-api-token"

HEADERS = {
    "User-Agent": f"python-vikunja/{VERSION}",
    "Authorization": f"Bearer {TOKEN}",
}

URL = "http://vikunja.local:3456"
API = f"{URL}/api/v1"

PAGE = {"page": "1", "per_page": "50"}
