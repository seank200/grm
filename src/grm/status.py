import logging
import typer
from typing import Annotated
from pathlib import Path

from grm.config import FindOptions
from grm.find import find_repos
from grm.git import GitException
from grm.util import TableView


app = typer.Typer()
log = logging.getLogger(__name__)


@app.command("status")
def cmd_status(
    path: Annotated[Path, typer.Argument(
        dir_okay=True,
        show_default="Current working directory",
        default_factory=Path.cwd,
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
):
    repos = find_repos(path, FindOptions(depth, hidden, filters))

    table = TableView()

    for repo in repos:
        log.debug("%s", repo.path)
        try:
            for worktree in repo.list_worktrees():
                if worktree.path.is_relative_to(path):
                    worktree_path = worktree.path.relative_to(path)
                else:
                    worktree_path = worktree.path

                status = repo.status(worktree)
                branch = repo.current_branch(worktree=worktree)

                branch_name = branch.name_short if branch else None
                upstream_name = branch.upstream_short if branch else None

                table.add_row((
                    status.short(),
                    branch_name if branch_name else "-",
                    upstream_name if upstream_name else "-",
                    branch.track if branch else "-",
                    str(worktree_path),
                ))
        except GitException as exc:
            log.error("ERROR: %s", exc)
            table.add_row((
                ".......",
                "-",
                "-",
                "-",
                str(repo.path),
            ))

    print(table)
