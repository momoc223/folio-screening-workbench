"""Sign in to a loopback training instance when capturing older walkthroughs."""

import getpass
import os
from urllib.parse import urlsplit


def sign_in(page, url, username=None, password=None):
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Choose a local demo instance.")
    username = username or os.getenv("FOLIO_CAPTURE_USER") or input("Demo username: ")
    password = (
        password
        or os.getenv("FOLIO_CAPTURE_PASSWORD")
        or getpass.getpass("Demo password: ")
    )
    response = page.request.post(
        url + "/login",
        form={"username": username, "password": password},
        max_redirects=0,
    )
    if response.status != 303:
        raise ValueError("Demo sign-in failed.")
