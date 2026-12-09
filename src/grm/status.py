import logging
from pathlib import Path
import typer
from typing import Annotated, Optional, NamedTuple
import sys

from grm.console import Text, Table
from grm.find import find_repos
from grm.git import (
    GitException,
    GitRepository,
    GitStatus,
    StatusCode,
    UpstreamTrack
)


class StatusRow(NamedTuple):
    status: str | Text
    head: str | Text
    track: str | Text
    upstream: str | Text
    path: str | Text


app = typer.Typer()
log = logging.getLogger(__name__)


@app.command("status", help="Check repository status")
def cmd_status(
    path: Annotated[Path, typer.Argument(
        dir_okay=True,
        help="Repository search path",
    )],
    depth: Annotated[int, typer.Option(
        "-d", "--depth",
        help="Maximum search recursion depth (0 for no limit)",
    )] = 0,
    hidden: Annotated[bool, typer.Option(
        "--hidden",
        help="Include hidden files (starting with '.') in search",
    )] = False,
    filters: Annotated[list[str], typer.Option(
        "-g", "--glob",
        help="Repository path filter (relative from search root path)",
    )] = [],
    sort: Annotated[bool, typer.Option(
        "--sort",
        help="Sort output by repository path",
    )] = False,
    color: Annotated[Optional[bool], typer.Option(
        show_default="auto",
        help="Always/never enable colors in output",
    )] = None,
):
    repos = find_repos(path, depth=depth, hidden=hidden, filters=filters)

    table: Table = Table(color=sys.stdout.isatty() if color is None else color)

    for repo in repos:
        try:
            table.add_row(render_status(path, repo))
        except (GitException, FileNotFoundError) as exc:
            log.error("ERROR: %s", exc)

    if sort:
        table.sort(key=lambda x: x[4])

    print(table)


def render_status(
    workspace: Path,
    repo: GitRepository,
) -> StatusRow:
    status = repo.status()
    status_text = short_status(status)

    branch = repo.current_branch()
    if branch is None:
        head_text = Text("(empty)", dim=True) if repo.is_empty() \
                else repo.describe()
        track_text = " "
        upstream_text = "-"
    else:
        upstream = branch.upstream_short
        if upstream:
            track = UpstreamTrack(branch.track)
            if track == UpstreamTrack.BEHIND:
                head_text = branch.name_short
                track_text = Text(track.value, fg="cyan")
                upstream_text = Text(upstream, fg="cyan")
            elif track == UpstreamTrack.AHEAD:
                head_text = Text(branch.name_short, fg="cyan")
                track_text = Text(track.value, fg="cyan")
                upstream_text = upstream
            elif track == UpstreamTrack.DIVERGED:
                head_text = Text(branch.name_short, fg="red")
                track_text = Text(track.value, fg="red")
                upstream_text = Text(upstream, fg="red")
            else:
                head_text = branch.name_short
                track_text = " "
                upstream_text = upstream
        else:
            head_text = branch.name_short
            track_text = " "
            upstream_text = "-"

    repo_path = Text(
        str(repo.path.relative_to(workspace, walk_up=True)),
        fg="default" if status.is_clean() else "red",
    )

    return StatusRow(
        status_text,
        head_text,
        track_text,
        upstream_text,
        repo_path
    )


def short_status(status: GitStatus) -> Text:
    t = Text()
    index, worktree = status.summary()

    for code in [c for c in StatusCode][:-2]:
        if worktree[code]:
            t += Text(code.value, fg="red")
        elif index[code]:
            t += Text(code.value, fg="green")
        else:
            t += Text("-")

    return t
