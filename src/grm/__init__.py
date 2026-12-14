__version__ = "0.2.0"

import logging
import typer
from typing import Annotated, Optional

from grm.console import ConsoleHandler, Table, Text
from grm.clone import app as clone_app
from grm.status import app as status_app
from grm.util import GrmException, UserAbort


PROG = "grm"
DESCRIPTION = "Git Repository Manager"

app = typer.Typer()
app.add_typer(clone_app)
app.add_typer(status_app)

log = logging.getLogger(__name__)


@app.callback()
def callback(
    debug: Annotated[bool, typer.Option(
        "--debug",
        envvar="GRM_DEBUG",
        hidden=True,
        help="Enable debug logging",
    )] = False,
    color: Annotated[Optional[bool], typer.Option(
        envvar="GRM_COLOR",
        show_default="auto",
        help="Always/never enable colors in all output",
    )] = None,
):
    handler = ConsoleHandler(styles_disabled=color is False)
    if debug:
        log.setLevel(logging.DEBUG)
        handler.setFormatter(logging.Formatter(fmt="[%(name)s] %(message)s"))
    else:
        log.setLevel(logging.INFO)
    log.addHandler(handler)

    if color is False:
        Text.g_styles_disabled = True
        Table.g_styles_disabled = True


def main():
    try:
        app()
    except KeyboardInterrupt:
        raise SystemExit(130)
    except UserAbort:
        log.warning(
            "%s Operation aborted by user",
            Text("WARNING:", fg="yellow", bold=True)
        )
        raise SystemExit(1)
    except GrmException as exc:
        log.error(
            "%s %s",
            Text("ERROR:", fg="red", bold=True),
            exc,
            exc_info=log.isEnabledFor(logging.DEBUG),
        )
        raise SystemExit(1)
    except Exception as exc:
        log.error(
            "%s %s",
            Text("ERROR:", fg="red", bold=True),
            exc,
            exc_info=True,
        )
        raise SystemExit(1)
