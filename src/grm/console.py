from collections.abc import Collection, Sequence
import logging
import os
from tqdm.auto import tqdm
import sys
from typing import (
    Any,
    Callable,
    ClassVar,
    Literal,
    NamedTuple,
    Optional,
    Self,
    Union,
)


AnsiColor = Literal['black'] | Literal['red'] | Literal['green'] \
        | Literal['yellow'] | Literal['blue'] | Literal['magenta'] \
        | Literal['cyan'] | Literal['white'] | Literal['default']


class AnsiCode(NamedTuple):
    esc: str
    reset: str


class AnsiMode(NamedTuple):
    fg: AnsiColor
    bg: AnsiColor
    bold: bool
    dim: bool
    underline: bool
    inverse: bool


class TextStyle(NamedTuple):
    mode: AnsiMode
    start: int
    end: int


class Text:
    MODE_SEQ: str = "\033[{}m"  # ]

    FG: dict[AnsiColor, AnsiCode] = {
        "black": AnsiCode("30", "39"),
        "red": AnsiCode("31", "39"),
        "green": AnsiCode("32", "39"),
        "yellow": AnsiCode("33", "39"),
        "blue": AnsiCode("34", "39"),
        "magenta": AnsiCode("35", "39"),
        "cyan": AnsiCode("36", "39"),
        "white": AnsiCode("37", "39"),
        "default": AnsiCode("39", "39"),
    }

    BG: dict[AnsiColor, AnsiCode] = {
        "black": AnsiCode("40", "49",),
        "red": AnsiCode("41", "49",),
        "green": AnsiCode("42", "49",),
        "yellow": AnsiCode("43", "49"),
        "blue": AnsiCode("44", "49"),
        "magenta": AnsiCode("45", "49"),
        "cyan": AnsiCode("46", "49"),
        "white": AnsiCode("47", "49"),
        "default": AnsiCode("49", "49"),
    }

    RESET: str = "0"

    # (escape, reset)
    BOLD = AnsiCode("1", "22")
    DIM = AnsiCode("2", "22")
    UNDERLINE = AnsiCode("4", "24")
    INVERSE = AnsiCode("7", "27")

    always_disable_styles: ClassVar[bool] = False
    """Global flag to disable all control codes"""

    def __init__(
        self,
        value: Any = "",
        *,
        fg: AnsiColor = "default",
        bg: AnsiColor = "default",
        bold: bool = False,
        dim: bool = False,
        underline: bool = False,
        inverse: bool = False,
        styles: list[TextStyle] | None = None,
        disable_styles: bool = False,
    ):
        self.value: str = value if type(value) is str else str(value)
        self.styles: list[TextStyle] = styles or [
            TextStyle(
                mode=AnsiMode(
                    fg=fg,
                    bg=bg,
                    bold=bold,
                    dim=dim,
                    underline=underline,
                    inverse=inverse,
                ),
                start=0,
                end=len(self.value),
            )
        ]
        self.disable_styles: bool = disable_styles

    def join(self, texts: Collection[Union[str, "Text"]]) -> "Text":
        sep = Text(self.value, styles=self.styles)
        joined = Text()
        for i, v in enumerate(texts):
            joined += v
            if i < len(texts) - 1:
                joined += sep
        return joined

    def __eq__(self, value):
        if type(value) is str:
            return self.value == value

        return isinstance(value, Text) and self.value == value.value

    def __lt__(self, other):
        if type(other) is str:
            return self.value < other

        if isinstance(other, Text):
            return self.value < other.value

        return NotImplemented

    def __le__(self, other):
        if type(other) is str:
            return self.value <= other

        if isinstance(other, Text):
            return self.value <= other.value

        return NotImplemented

    def __gt__(self, other):
        if type(other) is str:
            return self.value > other

        if isinstance(other, Text):
            return self.value > other.value

        return NotImplemented

    def __ge__(self, other):
        if type(other) is str:
            return self.value >= other

        if isinstance(other, Text):
            return self.value >= other.value

        return NotImplemented

    def __hash__(self):
        return hash(self.value)

    def __bool__(self):
        return bool(self.value)

    def __len__(self):
        return len(self.value)

    def __getitem__(self, subscript):
        if type(subscript) is int:
            if subscript >= len(self.value):
                raise IndexError()

            for s in self.styles:
                if s.start <= subscript and subscript < s.end:
                    return Text(
                        self.value,
                        fg=s.mode.fg,
                        bg=s.mode.bg,
                        bold=s.mode.bold,
                        dim=s.mode.dim,
                        underline=s.mode.underline,
                        inverse=s.mode.inverse,
                        disable_styles=self.disable_styles,
                    )

            raise RuntimeError("Invalid style")

        if type(subscript) is slice:
            indices = range(len(self.value))[subscript]
            if not indices:
                return Text()

            reverse = indices.step < 0
            first = min(indices[0], indices[-1])
            stride = abs(indices.step)
            size = len(indices)
            styles = []
            source_styles = reversed(self.styles) if reverse else self.styles
            for style in source_styles:
                # Round each boundary up to the next selected source index.
                start = max(0, (style.start - first + stride - 1) // stride)
                end = min(size, (style.end - first + stride - 1) // stride)
                if start < end:
                    if reverse:
                        start, end = size - end, size - start
                    styles.append(TextStyle(style.mode, start, end))

            stop = None if reverse and indices.stop == -1 else indices.stop
            return Text(
                self.value[indices.start:stop:indices.step],
                styles=styles,
                disable_styles=self.disable_styles,
            )

        raise TypeError("Invalid subscript type: " + type(subscript).__name__)

    def __add__(self, other) -> "Text":
        if type(other) is str:
            styles = list(self.styles)
            if styles:
                s = styles.pop()
                styles.append(TextStyle(
                    mode=s.mode,
                    start=s.start,
                    end=s.end + len(other),
                ))

            return Text(
                self.value + other,
                styles=styles,
                disable_styles=self.disable_styles
            )

        if isinstance(other, Text):
            return self._add(other)

        return NotImplemented

    def __radd__(self, other) -> "Text":
        if type(other) is str:
            styles = [
                TextStyle(
                    mode=s.mode,
                    start=s.start + len(other) if s.start else 0,
                    end=s.end + len(other),
                )
                for s in self.styles
            ]

            return Text(
                other + self.value,
                styles=styles,
                disable_styles=self.disable_styles,
            )

        if isinstance(other, Text):
            return self._add(other)

        return NotImplemented

    def __iadd__(self, other) -> Self:
        if type(other) is str:
            if self.styles:
                s = self.styles.pop()
                self.styles.append(TextStyle(
                    mode=s.mode,
                    start=s.start,
                    end=s.end + len(other),
                ))
            self.value += other
            return self

        if isinstance(other, Text):
            for s in other.styles:
                self.styles.append(
                    TextStyle(
                        mode=s.mode,
                        start=s.start + len(self.value),
                        end=s.end + len(self.value),
                    )
                )
            self.value += other.value
            self.disable_styles = self.disable_styles or other.disable_styles
            return self

        return NotImplemented

    def _add(self, other: "Text") -> "Text":
        styles = list(self.styles)

        for s in other.styles:
            styles.append(TextStyle(
                mode=s.mode,
                start=s.start + len(self.value),
                end=s.end + len(self.value),
            ))

        return Text(
            self.value + other.value,
            styles=styles,
            disable_styles=self.disable_styles or other.disable_styles,
        )

    def __mul__(self, other):
        if type(other) is not int:
            return NotImplemented

        styles = []
        for i in range(other):
            for s in self.styles:
                styles.append(TextStyle(
                    mode=s.mode,
                    start=s.start + i * len(self.value),
                    end=s.end + i * len(self.value),
                ))

        return Text(
            self.value * other,
            styles=styles,
            disable_styles=self.disable_styles,
        )

    def __str__(self):
        if Text.always_disable_styles or self.disable_styles:
            return self.value

        if self.value == "":
            return ""

        s = ""

        for style in self.styles:
            args: list[AnsiCode] = []

            if style.mode.fg != "default":
                args.append(Text.FG[style.mode.fg])
            if style.mode.bg != "default":
                args.append(Text.BG[style.mode.bg])
            if style.mode.bold:
                args.append(Text.BOLD)
            if style.mode.dim:
                args.append(Text.DIM)
            if style.mode.underline:
                args.append(Text.UNDERLINE)
            if style.mode.inverse:
                args.append(Text.INVERSE)

            if args:
                s += Text.MODE_SEQ.format(";".join(c.esc for c in args))

            s += self.value[style.start:style.end]

            if args:
                s += Text.MODE_SEQ.format(";".join(c.reset for c in args))

        return s


class TableColumn(NamedTuple):
    name: str | Text


class Table:
    always_disable_styles: ClassVar[bool] = False

    def __init__(
        self,
        rows: list[Sequence] | None = None,
        *,
        disable_styles: bool = True,
    ):
        self.rows: list[Sequence] = rows or []
        self.columns: list[TableColumn] = []
        self.disable_styles: bool = disable_styles

    def add_column(self, name: str):
        self.columns.append(TableColumn(name=name))

    def add_row(self, row: Sequence):
        self.rows.append(row)

    def sort(
        self,
        *,
        key: Callable[[Sequence], bool],
        reverse: bool = False,
    ):
        self.rows.sort(key=key, reverse=reverse)

    def __str__(self):
        if not self.rows:
            return ""

        rows: tuple[tuple[str | Text, ...], ...] = tuple(
            tuple(self._prepare_cell(cell) for cell in row)
            for row in self.rows
        )

        n_cols: int = max(
            max(len(row) for row in self.rows),
            len(self.columns)
        )

        # Calculate column width (max size of all cells in a column)
        col_widths: list[int] = [0] * n_cols
        for i, col in enumerate(self.columns):
            col_widths[i] = max(len(col), col_widths[i])
        rows_col_sizes: tuple[tuple[int, ...], ...] = tuple(
            tuple(len(cell) for cell in row)
            for row in rows
        )
        for col_sizes in rows_col_sizes:
            for i, sz in enumerate(col_sizes):
                col_widths[i] = max(sz, col_widths[i])

        column_names: tuple[str | Text, ...] = tuple(
            self._prepare_cell(cell) for cell in self.columns
        )

        if column_names:
            header = " ".join(
                str(col) + (" " * (col_widths[i] - len(col)))
                for i, col in enumerate(column_names)
            ) + os.linesep
        else:
            header = ""

        return header + os.linesep.join(
            " ".join(
                str(cell) + (" " * (col_widths[i] - len(cell)))
                for i, cell in enumerate(row)
            )
            for row in rows
        )

    def _prepare_cell(self, cell: Any) -> str | Text:
        if type(cell) is str:
            return cell

        if isinstance(cell, Text):
            if Table.always_disable_styles or not self.disable_styles:
                return cell.value
            else:
                return cell

        return str(cell)


class TqdmWrapper:
    def __init__(
        self,
        desc: Optional[str],
        total: Optional[Union[int, float]],
        color: AnsiColor = "green",
    ):
        self.tqdm: Optional[tqdm] = None

        self.tqdm_initargs = {
            "desc": desc,
            "total": total,
            "leave": False,
            "ascii": os.name != "posix",
            "disable": not sys.stderr.isatty(),
            "bar_format": "{l_bar}{bar}|{n_fmt}/{total_fmt}",
            "colour": color,
        }

    def __enter__(self) -> tqdm:
        self.tqdm = tqdm(**self.tqdm_initargs)
        ConsoleHandler.redirect_tqdm += 1
        return self.tqdm

    def __exit__(self, exc_type, exc_value, traceback):
        if self.tqdm is not None:
            self.tqdm.close()

        ConsoleHandler.redirect_tqdm -= 1
        return False


class ConsoleHandler(logging.StreamHandler):
    redirect_tqdm: int = 0

    def __init__(self, stream=sys.stderr, color: bool | None = None):
        super().__init__(stream)
        self.color_preference = color
        self.style_enabled = self.should_enable_color()

    def emit(self, record: logging.LogRecord):
        if ConsoleHandler.redirect_tqdm == 0:
            return super().emit(record)

        try:
            tqdm.write(self.format(record), file=self.stream)
            self.flush()
        except (KeyboardInterrupt, SystemExit):
            raise
        except:  # noqa pylint: disable=bare-except
            self.handleError(record)

    def format(self, record: logging.LogRecord):
        if not self.style_enabled and record.args:
            for arg in record.args:
                if isinstance(arg, Text):
                    arg.disable_styles = True

        return super().format(record)

    def setStream(self, stream):
        result = super().setStream(stream)
        self.style_enabled = self.should_enable_color()
        return result

    def should_enable_color(self) -> bool:
        if self.color_preference is not None:
            return self.color_preference

        if os.name != "posix":
            return False

        isatty = getattr(self.stream, "isatty")

        try:
            return isatty and isatty()
        except Exception:
            return False
