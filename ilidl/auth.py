"""Load the Lidl session cookies from a logged-in browser."""

import os
import sys
from http.cookiejar import CookieJar, LWPCookieJar

import browser_cookie3

from ilidl.exceptions import AuthError

BROWSERS = {fn.__name__: fn for fn in browser_cookie3.all_browsers}
COOKIE_ENV = "LIDL_COOKIE"
COOKIE_FILE_ENV = "LIDL_COOKIE_FILE"
# accounts.lidl.com holds the login that renews the 30-minute lidl.co.uk session.
_DOMAINS = ("lidl.co.uk", "accounts.lidl.com")


def load_cookies(browser: str) -> CookieJar | dict[str, str]:
    """Return the lidl.co.uk and accounts.lidl.com cookies.

    ``LIDL_COOKIE`` (a ``Cookie`` header copied from the browser's DevTools) wins, then the
    ``LIDL_COOKIE_FILE`` session file, then the browser's cookie store. ``LIDL_COOKIE`` holds
    only lidl.co.uk cookies, so its session cannot be renewed.

    Raises:
        AuthError: If the cookie file or the browser's cookie store cannot be read.
    """
    if raw := os.environ.get(COOKIE_ENV, "").strip():
        pairs = (part.strip().split("=", 1) for part in raw.split(";") if "=" in part)
        return {name: value for name, value in pairs}
    if path := os.environ.get(COOKIE_FILE_ENV, "").strip():
        return load_cookie_file(path)
    return load_browser_cookies(browser)


def load_cookie_file(path: str | os.PathLike[str]) -> LWPCookieJar:
    """Load a session file written by ``ilidl login --export``.

    ``LidlClient`` writes renewed cookies back to the file, so it stays signed in for as long
    as the accounts.lidl.com login lasts.

    Raises:
        AuthError: If the file cannot be read.
    """
    jar = LWPCookieJar(os.fspath(path))
    try:
        # Keep browser session cookies: the accounts.lidl.com login that renews is one.
        jar.load(ignore_discard=True)
    except OSError as exc:
        msg = (
            f"Could not read the Lidl session file {path} ({exc}). Create it on a computer"
            f" where you are logged in: ilidl login --browser NAME --export {path}"
        )
        raise AuthError(msg) from exc
    return jar


def save_cookie_file(cookies: CookieJar, path: str | os.PathLike[str]) -> None:
    """Write the cookies to ``path``, readable only by you, keeping session cookies."""
    out = LWPCookieJar()
    for cookie in cookies:
        out.set_cookie(cookie)
    # Write then rename, so a crash or a second process never sees a half-written file.
    # ponytail: no lock, so two processes renewing at once keep the last writer's cookies.
    tmp = f"{os.fspath(path)}.tmp"
    out.save(tmp, ignore_discard=True)
    os.replace(tmp, path)


def load_browser_cookies(browser: str) -> CookieJar:
    """Return the lidl.co.uk and accounts.lidl.com cookies from the browser's cookie store.

    Raises:
        AuthError: If the browser is unknown or its cookie store cannot be read.
    """
    if browser not in BROWSERS:
        msg = f"Unknown browser {browser!r}. Choose one of: {', '.join(BROWSERS)}"
        raise AuthError(msg)
    try:
        # domain_name is a substring match, so filter to the hosts the client talks to.
        found = BROWSERS[browser](domain_name="lidl")
    except browser_cookie3.BrowserCookieError as exc:
        msg = f"Could not read {browser} cookies ({exc})."
        # browser_cookie3 hides the OS error, but on macOS this is almost always privacy
        # protection stopping the terminal from reading another app's data.
        if sys.platform == "darwin" and "database file" in str(exc):
            msg += (
                " macOS is probably blocking your terminal app from reading the browser's data:"
                " add the terminal app under System Settings > Privacy & Security >"
                " Full Disk Access, restart it and retry."
            )
        msg += f" Or set {COOKIE_ENV} instead."
        raise AuthError(msg) from exc
    jar = CookieJar()
    for cookie in found:
        host = cookie.domain.lstrip(".")
        if any(host == d or host.endswith(f".{d}") for d in _DOMAINS):
            jar.set_cookie(cookie)
    return jar
