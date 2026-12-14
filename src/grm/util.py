from fnmatch import fnmatch
import logging
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
from urllib.parse import urlparse


log = logging.getLogger(__name__)


class GrmException(Exception):
    ...


class InvalidArgsError(GrmException):
    def __init__(
        self,
        message: str,
        field: str = "",
        file: str | os.PathLike | None = None,
    ):
        super().__init__(message)
        self.field = field
        self.file = file

    def __str__(self):
        s = "Invalid "
        s += "config " if self.file else "argument "
        if self.field:
            s += f" '{self.field}'"
        if self.file:
            s += f" (file '{self.file}')"

        return f"{s}: {super().__str__()}"


class UserAbort(BaseException):
    ...


class RemoteRepository:
    def __init__(self, provider: str, url: str):
        self.provider = provider
        self.url = url

        self._p_url = urlparse(url)
        self._path = PurePosixPath(self._p_url.path.removeprefix("/"))

    @property
    def hostname(self) -> str:
        return self._p_url.netloc

    @property
    def path(self) -> str:
        return str(self._path)

    @property
    def owner(self) -> str:
        return str(self._path.parent)

    @property
    def name(self) -> str:
        return self._path.name.removesuffix(".git")


def run_cmd(
    cwd: Path | None,
    args,
    timeout: float | None = 10.0,
    check: bool = True
):
    try:
        return subprocess.run(
            args,
            cwd=cwd,
            check=check,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.CalledProcessError as exc:
        log.debug(
            "subprocess error (%d). cwd=[%s], args=%s, stderr=%s",
            exc.returncode,
            cwd,
            args,
            exc.stderr,
        )
        raise
    except subprocess.TimeoutExpired as exc:
        log.debug(
            "subprocess timeout (%f s). cwd=[%s], args=%s, output=%s\n%s",
            exc.timeout,
            cwd,
            args,
            exc.stderr,
            exc.stdout,
        )
        raise


def matches_globs(value: str, globs: list[str]) -> bool:
    matches: bool | None = None
    for pattern in globs:
        if pattern.startswith("!"):
            if fnmatch(value, pattern[1:]):
                matches = False
            elif matches is None:
                matches = True
        else:
            if fnmatch(value, pattern):
                matches = True
            else:
                matches = False

    return matches or False


def confirm(message: str = "Continue?"):
    if input(f"{message} (y/N) ").lower() not in ('y', 'yes'):
        raise UserAbort()
