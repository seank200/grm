from collections.abc import Iterable, Sequence
from copy import copy
import logging
import sys
from typing import (
    Any,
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


ELLIPSIS = "…"

ANSI_FG: dict[AnsiColor, AnsiCode] = {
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

ANSI_BG: dict[AnsiColor, AnsiCode] = {
    "black": AnsiCode("40", "49"),
    "red": AnsiCode("41", "49"),
    "green": AnsiCode("42", "49"),
    "yellow": AnsiCode("44", "49"),
    "blue": AnsiCode("44", "49"),
    "magenta": AnsiCode("45", "49"),
    "cyan": AnsiCode("46", "49"),
    "white": AnsiCode("47", "49"),
    "default": AnsiCode("49", "49"),
}

ANSI_BOLD = AnsiCode("1", "22")
ANSI_DIM = AnsiCode("2", "22")
ANSI_UNDERLINE = AnsiCode("4", "24")
ANSI_INVERSE = AnsiCode("7", "27")

ANSI_SEQ = "\033[{}m"  # ]


class TextMode(NamedTuple):
    fg: Optional[AnsiColor]
    bg: Optional[AnsiColor]
    bold: Optional[bool]
    dim: Optional[bool]
    underline: Optional[bool]
    inverse: Optional[bool]

    def merged(self, other: "TextMode") -> "TextMode":
        return TextMode(
            fg=self.fg if other.fg is None else other.fg,
            bg=self.bg if other.bg is None else other.bg,
            bold=self.bold if other.bold is None else other.bold,
            dim=self.dim if other.dim is None else other.dim,
            underline=self.underline if other.underline is None
            else other.underline,
            inverse=self.inverse if other.inverse is None
            else other.inverse,
        )

    def seq(self, m1: Optional["TextMode"] = None) -> str:
        # m1: previously applied mode (if available)

        args: list[str] = []

        if self.fg is not None and (m1 is None or (m1.fg != self.fg)):
            args.append(ANSI_FG[self.fg].esc)
        if self.bg is not None and (m1 is None or (m1.bg != self.bg)):
            args.append(ANSI_BG[self.bg].esc)

        # annoyances due to bold and dim sharing the same reset sequence
        set_bold = self.bold is not None and (m1 is None or (m1.bold != self.bold))
        set_dim = self.dim is not None and (m1 is None or (m1.dim != self.dim))

        if set_bold and self.bold:
            args.append(ANSI_BOLD.esc)

        if set_dim and self.dim:
            args.append(ANSI_DIM.esc)

        if (set_bold or set_dim) and (not self.bold and not self.dim):
            args.append(ANSI_BOLD.reset)

        if self.underline is not None and (m1 is None or (m1.underline != self.underline)):
            args.append(ANSI_UNDERLINE.esc if self.underline else ANSI_UNDERLINE.reset)
        if self.inverse is not None and (m1 is None or (m1.inverse != self.inverse)):
            args.append(ANSI_INVERSE.esc if self.inverse else ANSI_INVERSE.reset)

        return ANSI_SEQ.format(";".join(args)) if args else ""

    def reset_seq(self):
        reset_args: list[str] = []
        if self.fg is not None:
            reset_args.append(ANSI_FG[self.fg].reset)
        if self.bg is not None:
            reset_args.append(ANSI_BG[self.bg].reset)
        if self.bold is True:
            reset_args.append(ANSI_BOLD.reset)
        if self.dim is True:
            reset_args.append(ANSI_DIM.reset)
        if self.underline is True:
            reset_args.append(ANSI_UNDERLINE.reset)
        if self.inverse is True:
            reset_args.append(ANSI_INVERSE.reset)
        return ANSI_SEQ.format(";".join(reset_args)) if reset_args else ""


class TextStyle(NamedTuple):
    mode: TextMode
    start: int = -1
    end: int = -1


class Text:
    g_styles_disabled: ClassVar[bool] = False

    def __init__(
        self,
        value,
        *args,
        fg: Optional[AnsiColor] = "default",
        bg: Optional[AnsiColor] = "default",
        bold: Optional[bool] = False,
        dim: Optional[bool] = False,
        underline: Optional[bool] = False,
        inverse: Optional[bool] = False,
        _styles: Optional[list[TextStyle]] = None,
    ):
        _value = value if type(value) is str else str(value)
        self.value: str = _value.format(*args) if args else _value
        self.styles: list[TextStyle] = list(_styles) if _styles else [
            TextStyle(
                mode=TextMode(
                    fg=fg,
                    bg=bg,
                    bold=bold,
                    dim=dim,
                    underline=underline,
                    inverse=inverse,
                ),
                start=0,
                end=len(self.value),
            ),
        ]
        self.styles_disabled: bool = False
        assert self.styles_disabled or bool(self.styles)

    def join(self, iterable: Iterable[Union[str, "Text"]]) -> "Text":
        text = Text(
            "",
            fg=self.styles[0].mode.fg,
            bg=self.styles[0].mode.bg,
            bold=self.styles[0].mode.bold,
            dim=self.styles[0].mode.dim,
            underline=self.styles[0].mode.underline,
            inverse=self.styles[0].mode.inverse,
        )

        for i, t in enumerate(iterable):
            if i > 0:
                text += self
            text += t

        return text

    def render(self) -> str:
        if not self.value:
            return ""

        if Text.g_styles_disabled or self.styles_disabled:
            return self.value

        m1: TextMode = TextMode(
            fg=None,
            bg=None,
            bold=None,
            dim=None,
            underline=None,
            inverse=None,
        )

        s = ""
        for style in self.styles:
            m2 = style.mode

            s += m2.seq(m1)
            s += self.value[style.start:style.end]

            m1 = m1.merged(m2)

        s += m1.reset_seq()

        return s

    def set_style(
        self,
        start: int,
        end: int = -1,
        fg: Optional[AnsiColor] = "default",
        *,
        bg: Optional[AnsiColor] = "default",
        bold: Optional[bool] = False,
        dim: Optional[bool] = False,
        underline: Optional[bool] = False,
        inverse: Optional[bool] = False,
    ):
        if start < 0:
            start += len(self.value) + 1
        while start < 0:
            start += len(self.value)

        if end < 0:
            end += len(self.value) + 1
        while end < 0:
            end += len(self.value)

        style = TextStyle(
            mode=TextMode(
                fg=fg,
                bg=bg,
                bold=bold,
                dim=dim,
                underline=underline,
                inverse=inverse,
            ),
            start=start,
            end=end,
        )

        styles: list[TextStyle] = []
        for s in self.styles:
            starts_in = s.start <= start and start < s.end
            ends_in = s.start < end and end <= s.end
            contains = start < s.start and s.end <= end

            if starts_in:
                if s.start != start:
                    styles.append(s._replace(end=start))
                styles.append(style)

            if ends_in and end < len(self.value):
                styles.append(s._replace(start=end))

            if not starts_in and not ends_in and not contains:
                styles.append(s)

        self.styles = styles

    def __getitem__(self, subscript) -> "Text":
        if type(subscript) is int:
            while subscript < 0:
                subscript += len(self.value)

            for style in self.styles:
                if style.start <= subscript and subscript < style.end:
                    t = Text(
                        self.value[subscript],
                        _styles=[TextStyle(mode=style.mode, start=0, end=1)],
                    )
                    t.styles_disabled = self.styles_disabled
                    return t

            raise IndexError(f"{subscript}")

        if type(subscript) is not slice:
            raise TypeError(f"Invalid type '{type(subscript).__name__}'")

        value: str = self.value[subscript]
        if not value:
            return Text("")

        start = 0 if subscript.start is None else subscript.start
        stop = len(self.value) if subscript.stop is None else subscript.stop
        step = 1 if subscript.step is None else subscript.step

        while start < 0:
            start += len(self.value)
        if stop < 0:
            stop += len(self.value) + 1
        while stop < 0:
            stop += len(self.value)
        if stop > len(self.value):
            stop = len(self.value)

        styles: list[TextStyle] = []
        styles_i = 0
        style_start = 0
        style_end = 0

        m1: TextMode | None = None
        for value_i in range(start, stop, step):
            while not (self.styles[styles_i].start <= value_i
                       and value_i < self.styles[styles_i].end) \
                    and styles_i < len(self.styles):
                styles_i += 1

            if styles_i >= len(self.styles):
                break

            m2 = self.styles[styles_i].mode
            if m1 is None:
                m1 = m2

            if m1 == m2:
                style_end += 1
            else:
                styles.append(TextStyle(m1, style_start, style_end))
                style_start = style_end
                style_end += 1
                m1 = m2

        if (m1 is not None) and style_start < style_end:
            styles.append(TextStyle(m1, style_start, style_end))

        return Text(value, _styles=styles)

    def __bool__(self):
        return bool(self.value)

    def __len__(self):
        return len(self.value)

    def __hash__(self):
        return hash(self.value)

    def __str__(self) -> str:
        return self.render()

    def __add__(self, other) -> "Text":
        if type(other) is str:
            other = Text(
                other,
                fg=None,
                bg=None,
                bold=None,
                dim=None,
                underline=None,
                inverse=None
            )

        if not isinstance(other, Text):
            return NotImplemented

        t = Text(self.value, _styles=self.styles)
        t.styles_disabled = self.styles_disabled
        t += other
        return t

    def __radd__(self, other) -> "Text":
        if type(other) is str:
            other = Text(
                other,
                fg=None,
                bg=None,
                bold=None,
                dim=None,
                underline=None,
                inverse=None
            )

        if not isinstance(other, Text):
            return NotImplemented

        t = Text(other.value, _styles=other.styles)
        t.styles_disabled = self.styles_disabled
        t += self
        return t

    def __iadd__(self, other) -> Self:
        if type(other) is str:
            other = Text(
                other,
                fg=None,
                bg=None,
                bold=None,
                dim=None,
                underline=None,
                inverse=None
            )

        if not isinstance(other, Text):
            return NotImplemented

        for s in other.styles:
            self.styles.append(
                TextStyle(
                    mode=s.mode,
                    start=s.start + len(self.value),
                    end=s.end + len(self.value),
                )
            )
        self.value += other.value

        return self

    def __eq__(self, value):
        if type(value) is str:
            return self.value == value

        if isinstance(value, Text):
            return self.value == value.value

        return NotImplemented

    def __le__(self, other):
        if type(other) is str:
            return self.value <= other

        if isinstance(other, Text):
            return self.value <= other.value

        return NotImplemented

    def __lt__(self, other):
        if type(other) is str:
            return self.value < other

        if isinstance(other, Text):
            return self.value < other.value

        return NotImplemented

    def __ge__(self, other):
        if type(other) is str:
            return self.value >= other

        if isinstance(other, Text):
            return self.value >= other.value

        return NotImplemented

    def __gt__(self, other):
        if type(other) is str:
            return self.value > other

        if isinstance(other, Text):
            return self.value > other.value

        return NotImplemented


class TableColumn(NamedTuple):
    name: str
    max_width: int = -1


class Table:
    g_styles_disabled: ClassVar[bool] = False

    COLUMN_SEP = " "

    def __init__(self, *, styles_disabled: bool = False):
        self._rows: list[Sequence] = []
        self._columns: list[TableColumn] = []
        self.styles_disabled: bool = styles_disabled

    def __bool__(self):
        return bool(len(self._rows))

    def __str__(self):
        return self.render()

    def add_row(self, row: Sequence):
        self._rows.append(row)

    def add_column(self, name: str, max_width: int = -1):
        if max_width == 0:
            raise ValueError("Column max width must be a positive integer")

        self._columns.append(TableColumn(name, max_width))

    def sort(self, **kwargs):
        self._rows.sort(**kwargs)

    def render(self) -> str:
        n_cols = max(
            max(len(row) for row in self._rows) if self._rows else 0,
            len(self._columns),
        )

        if not n_cols:
            return ""

        sz_cols = [0] * n_cols

        for i, col in enumerate(self._columns):
            sz_cols[i] = max(len(col.name), sz_cols[i])

        rows: tuple[tuple[str | Text, ...], ...] = tuple(
            self._prepare_row(row) for row in self._rows
        )
        for row in rows:
            for i, cell in enumerate(row):
                sz_cols[i] = max(len(cell), sz_cols[i])

        if self._columns:
            table = self._render_header(sz_cols) + Text("\n")
        else:
            table = Text("")

        table += Text("\n").join(
            self._render_row(row, sz_cols) for row in rows
        )

        return str(table)

    def _render_header(self, sz_cols: Sequence[int]) -> Text:
        return Text(Table.COLUMN_SEP, underline=True).join(
            col.name + (" " * (sz_cols[i] - len(col.name)))
            for i, col in enumerate(self._columns)
        )

    def _render_row(self, row: Iterable[str | Text], sz_cols: Sequence[int]) -> Text:
        return Text(Table.COLUMN_SEP).join(
            cell + (" " * (sz_cols[i] - len(cell)))
            for i, cell in enumerate(row)
        )

    def _prepare_row(self, row: Sequence) -> tuple[str | Text, ...]:
        return tuple(
            self._prepare_cell(i, cell) for i, cell in enumerate(row)
        )

    def _prepare_cell(self, col_i: int, cell: Any) -> str | Text:
        try:
            max_width = self._columns[col_i].max_width
        except IndexError:
            max_width = -1

        if isinstance(cell, Text):
            if Table.g_styles_disabled or cell.styles_disabled:
                _cell: str | Text = cell.value
            else:
                _cell: str | Text = cell
        elif type(cell) is not str:
            _cell: str | Text = str(cell)
        else:
            _cell: str | Text = cell

        if len(_cell) > max_width:
            if max_width > len(ELLIPSIS):
                _cell = _cell[:max_width - len(ELLIPSIS)]
                _cell += ELLIPSIS
            elif max_width >= 0:
                _cell = _cell[:max_width]

        return _cell


class ConsoleHandler(logging.StreamHandler):
    def __init__(
        self,
        stream=sys.stderr,
        *,
        styles_disabled: bool = False,
    ):
        super().__init__(stream)
        self.styles_disabled: bool = styles_disabled

        self._is_plain_mode = self.styles_disabled \
            or self._auto_is_styles_disabled()

    def format(self, record: logging.LogRecord) -> str:
        if self._is_plain_mode:
            record = copy(record)
            record.args = tuple(
                arg.value if isinstance(arg, Text) else arg
                for arg in record.args
            ) if record.args else None

            return super().format(record)

        msg = super().format(record)
        try:
            style = getattr(record, "style")
            if not isinstance(style, TextStyle):
                raise TypeError(
                    "extra 'style' must be of type 'TextStyle', "
                    f"not '{type(style).__name__}'"
                )
            return f"{style.mode.seq()}{msg}{style.mode.reset_seq()}"
        except AttributeError:
            return msg

    def setStream(self, stream):
        res = super().setStream(stream)
        self._is_plain_mode = self.styles_disabled \
            or self._auto_is_styles_disabled()
        return res

    def _auto_is_styles_disabled(self):
        isatty = getattr(self.stream, "isatty")
        try:
            return not isatty() if callable(isatty) else True
        except Exception:
            return True
