from collections.abc import Collection, Iterator
import enum
import logging
from typing import Annotated, NamedTuple, Optional
import typer
from pathlib import Path
from stat import S_ISDIR, S_ISREG
from time import sleep
from random import random

from grm.console import Text
from grm.git import GitException, GitRepository
from grm.github import list_repos as github_list_repos
from grm.util import GrmException, RemoteRepository, matches_globs, confirm


app = typer.Typer()
log = logging.getLogger(__name__)


class RemoteProvider(enum.Enum):
    GITHUB = "github"
    GITLAB = "gitlab"


class CloneJob(NamedTuple):
    remote_repo: RemoteRepository
    path: Path
    exists: bool  # already cloned


class CloneResult(NamedTuple):
    remote_repo: RemoteRepository
    path: Path
    repo: Optional[GitRepository]
    exc: Optional[Exception]


DEFAULT_HOSTNAME = {
    RemoteProvider.GITHUB: "github.com",
}


@app.command("clone")
def cmd_clone(
    workspace: Annotated[Path, typer.Argument(
        help="Workspace directory path",
    )],
    owner: Annotated[str, typer.Argument(
        help="Remote account/organzation name",
    )],
    path_template: Annotated[str, typer.Option(
        "--path",
        help="Clone subpath (A Python template string. Supported "
             "fields: owner, name)",
    )] = "{name}",
    provider: Annotated[RemoteProvider, typer.Option(
        help="Remote repository service provider",
    )] = RemoteProvider.GITHUB,
    hostname: Annotated[str, typer.Option(
        help="Override hostname of remote repository service provider",
    )] = "",
    filters: Annotated[list[str], typer.Option(
        "-g", "--glob",
        help="Remote repository name filter",
    )] = [],
    disable_prompts: Annotated[bool, typer.Option(
        "-y", "--yes",
        help="Disable prompts before cloning",
    )] = False,
):
    clone_repos(
        workspace=workspace,
        owner=owner,
        path_template=path_template,
        provider=provider,
        hostname=hostname,
        filters=filters,
        disable_prompts=disable_prompts,
    )


def clone_repos(
    workspace: Path,
    owner: str,
    path_template: str,
    provider: RemoteProvider = RemoteProvider.GITHUB,
    hostname: str = "",
    filters: list[str] = [],
    disable_prompts: bool = False,
):
    new_repos: list[CloneJob] = []
    existing_repos: list[CloneJob] = []

    results: list[CloneResult] = []

    for remote_repo in list_remote_repos(owner, provider, hostname, filters):
        clone_path = workspace / path_template.format(
            owner=remote_repo.owner,
            name=remote_repo.name,
        )

        try:
            job = _create_job(remote_repo, clone_path)
            if job.exists:
                existing_repos.append(job)
            else:
                new_repos.append(job)
        except GrmException as exc:
            log.error("%s %s", Text("ERROR:", fg="red", bold=True), exc)
            results.append(CloneResult(remote_repo, clone_path, None, exc))

    _log_jobs(workspace, new_repos, existing_repos)

    if not disable_prompts:
        confirm()

    results.extend(_clone_new_repos(workspace, new_repos))

    _log_results(workspace, results)


def _clone_new_repos(
    workspace: Path,
    jobs: Collection[CloneJob]
) -> list[CloneResult]:
    if not jobs:
        return []

    log.info(
        "%s %s",
        Text(">>>", fg="blue", bold=True),
        Text("Cloning {} repositor{}...".format(len(jobs), "y" if len(jobs) == 1 else "ies"), bold=True),
    )

    results: list[CloneResult] = []

    for remote_repo, path, _ in jobs:
        log.info(
            "Cloning '%s' (%s)",
            Text(path.relative_to(workspace), fg="cyan"),
            Text(remote_repo.url),
        )

        try:
            # repo = GitRepository.clone(remote_repo.url, path)

            # TODO: remove test code
            sleep(random() * 0.5 + 0.5)
            if random() < 0.75:
                repo = GitRepository(path, is_main_worktree=True)
            else:
                raise GitException(path, "Failed to clone: test exception")
        except GitException as exc:
            log.error("%s %s", Text("ERROR:", fg="red", bold=True), exc)
            results.append(CloneResult(remote_repo, path, None, exc))
            continue

        results.append(CloneResult(remote_repo, path, repo, None))
        log.debug("Cloned '%s'", repo.path)

    return results


def _create_job(
    remote_repo: RemoteRepository,
    path: Path,
) -> CloneJob:
    try:
        gitdir = (path / ".git").stat().st_mode
    except FileNotFoundError:
        return CloneJob(remote_repo, path, False)

    if S_ISDIR(gitdir):
        repo = GitRepository(path, is_main_worktree=True)
    elif S_ISREG(gitdir):
        repo = GitRepository(path, is_main_worktree=False)
    else:
        raise GrmException("Path '{}' is not empty".format(path))

    exists = False
    for remote in repo.list_remotes():
        if remote_repo.url == remote.url:
            exists = True
            break

    if exists:
        return CloneJob(remote_repo, path, True)

    raise GrmException("Another repository exists at '{}'".format(path))


def _log_jobs(
    workspace: Path,
    new_repos: Collection[CloneJob],
    existing_repos: Collection[CloneJob],
):
    if new_repos and log.isEnabledFor(logging.INFO):
        output = [_format_job(workspace, job) for job in new_repos]
        output.sort()

        log.info(
            "%s %s \n%s",
            Text(">>>", fg="green", bold=True),
            Text("Found {} new remote repositor{} (will be cloned):".format(len(new_repos), "y" if len(new_repos) == 1 else "ies"), bold=True),
            Text("\n").join(output),
        )

    if existing_repos and log.isEnabledFor(logging.DEBUG):
        output = [_format_job(workspace, job) for job in existing_repos]
        output.sort()

        log.debug(
            "%s %s \n%s",
            Text(">>>", fg="magenta", bold=True),
            Text("Found {} existing local respositor{} (already cloned):".format(len(existing_repos), "y" if len(existing_repos) == 1 else "ies")),
            Text("\n").join(output),
        )


def _log_results(workspace: Path, results: Collection[CloneResult]):
    if not results:
        return

    success = [r for r in results if r.exc is None]
    failed = [r for r in results if r.repo is None]

    if log.isEnabledFor(logging.INFO):
        success = [_format_result(workspace, r) for r in results if r.repo]
        if success:
            success.sort()
            log.info(
                "%s %s %s%s: \n%s",
                Text(">>>", fg="green", bold=True),
                Text("Successfully cloned", bold=True),
                Text(f"{len(success)}", fg="green", bold=True),
                Text(
                    "/{} new repositor{}".format(len(results), "y" if len(success) == 1 else "ies"),
                    bold=True,
                ),
                Text("\n").join(success),
            )

    if log.isEnabledFor(logging.ERROR):
        failed = [_format_result(workspace, r) for r in results if r.exc]
        if failed:
            failed.sort()
            log.error(
                "%s %s %s%s: \n%s",
                Text(">>>", fg="red", bold=True),
                Text("Failed to clone", bold=True),
                Text(f"{len(failed)}", fg="red", bold=True),
                Text(
                    "/{} repositor{}".format(len(results), "y" if len(failed) == 1 else "ies"),
                    bold=True,
                ),
                Text("\n").join(failed),
            )


def _format_job(workspace: Path, job: CloneJob) -> Text:
    return Text(
                job.path.relative_to(workspace),
                fg="cyan",
            ) \
            + Text(" (") \
            + Text(job.remote_repo.url) \
            + Text(")")


def _format_result(workspace: Path, result: CloneResult):
    if result.exc:  # failed
        return Text(result.path.relative_to(workspace), fg="red") \
                + Text(" (") \
                + Text(result.remote_repo.url) \
                + Text(")")
    elif result.repo:
        return Text(result.repo.path.relative_to(workspace), fg="green") \
                + Text(" (") \
                + Text(result.remote_repo.url) \
                + Text(")")

    raise ValueError(f"Invalid result: {result}")  # shouldn't happen


def list_remote_repos(
    owner: str,
    provider: RemoteProvider,
    hostname: str,
    filters: list[str],
) -> Iterator[RemoteRepository]:
    _hostname = hostname or DEFAULT_HOSTNAME[provider]

    if provider == RemoteProvider.GITHUB:
        provider_name = "GitHub"
        repos = github_list_repos(owner, hostname=_hostname)
    else:
        raise ValueError("Unsupported provider: " + provider.name)

    log.info(
        "%s %s%s%s",
        Text(">>>", fg="blue", bold=True),
        Text(f"Listing {provider_name} repositories of '", bold=True),
        Text(owner, fg="cyan", bold=True),
        Text("'...", bold=True),
    )

    for repo in repos:
        if not filters or matches_globs(repo.name, filters):
            yield repo
