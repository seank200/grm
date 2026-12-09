import dataclasses
from dataclasses import dataclass, field, is_dataclass
import enum
import json
import logging
from pathlib import Path, PurePath
import types
from collections.abc import Mapping, Sequence
from typing import (
    Any, Literal, Optional, Union, get_args, get_origin, get_type_hints,
)
import typer
import yaml

from grm.util import GrmException, InvalidArgsError


class ConfigFileFormat(enum.Enum):
    YAML = "yaml"
    JSON = "json"

    @property
    def suffix(self) -> str:
        return f".{self.value}"

    def matches(self, path: PurePath) -> bool:
        return self.suffix == path.suffix


def fromdict[T](value: dict, dataclass_type: type[T]) -> T:
    """
    Parse raw config value (likely parsed from a JSON or YAML config file)
    and map it to a dataclass
    """

    return _convert(value, dataclass_type, "")


def _convert(value, tp, path: str):
    where = path or "<root>"

    if tp is Any:
        return value

    origin = get_origin(tp)
    args = get_args(tp)

    if origin in (Union, types.UnionType):
        if value is None and type(None) in args:
            return None
        errors = []
        for arg in args:
            if arg is type(None):
                continue
            try:
                return _convert(value, arg, path)
            except InvalidArgsError as e:
                errors.append(str(e))
        raise InvalidArgsError(
            f"Invalid value at '{where}': {'; '.join(errors)}"
        )

    if origin is Literal:
        if value not in args:
            raise InvalidArgsError(
                f"Invalid value at '{where}': expected one of {list(args)}, "
                f"got {value!r}"
            )
        return value

    if origin in (list, set, frozenset, tuple, Sequence):
        if not isinstance(value, (list, tuple)):
            raise InvalidArgsError(
                f"Invalid value at '{where}': expected a list, "
                f"got {type(value).__name__}"
            )
        if origin is tuple and not (len(args) == 2 and args[1] is Ellipsis):
            if args and len(args) != len(value):
                raise InvalidArgsError(
                    f"Invalid value at '{where}': expected {len(args)} items"
                )
            return tuple(
                _convert(v, a, f"{path}[{i}]")
                for i, (v, a) in enumerate(zip(value, args))
            )
        item_type = args[0] if args else Any
        items = [
            _convert(v, item_type, f"{path}[{i}]") for i, v in enumerate(value)
        ]
        return items if origin in (list, Sequence) else origin(items)

    if origin in (dict, Mapping):
        if not isinstance(value, dict):
            raise InvalidArgsError(
                f"Invalid value at '{where}': expected a mapping, "
                f"got {type(value).__name__}"
            )
        key_type, val_type = args if args else (Any, Any)
        return {
            _convert(k, key_type, path): _convert(v, val_type, f"{path}.{k}")
            for k, v in value.items()
        }

    if isinstance(tp, type):
        if issubclass(tp, PurePath) and isinstance(value, str):
            path = tp(value)
            return path.expanduser().resolve() if tp is Path else path

        if is_dataclass(tp):
            return _convert_dataclass(value, tp, path)

        if issubclass(tp, enum.Enum):
            if isinstance(value, tp):
                return value
            try:
                return tp(value)
            except ValueError:
                raise InvalidArgsError(
                    f"Invalid value at '{where}': {value!r} is not one of "
                    f"{[m.value for m in tp]}"
                ) from None

        if tp is float and isinstance(value, int) \
                and not isinstance(value, bool):
            return float(value)

        if not isinstance(value, tp) or (
            tp is int and isinstance(value, bool)
        ):
            raise InvalidArgsError(
                f"Invalid value at '{where}': expected {tp.__name__}, "
                f"got {type(value).__name__}"
            )
        return value

    return value


def _convert_dataclass(value, tp, path: str):
    where = path or "<root>"
    if isinstance(value, tp):
        return value
    if not isinstance(value, dict):
        raise InvalidArgsError(
            f"Invalid value at '{where}': expected a mapping for "
            f"{tp.__name__}, got {type(value).__name__}"
        )

    hints = get_type_hints(tp)
    fields_ = {f.name: f for f in dataclasses.fields(tp) if f.init}

    unknown = set(value) - set(fields_)
    if unknown:
        names = ", ".join(sorted(map(str, unknown)))
        raise InvalidArgsError(f"Unknown option(s) at '{where}': {names}")

    kwargs = {}
    for name, f in fields_.items():
        if name in value:
            kwargs[name] = _convert(
                value[name], hints[name], f"{path}.{name}" if path else name
            )
        elif (f.default is dataclasses.MISSING
              and f.default_factory is dataclasses.MISSING):
            raise InvalidArgsError(
                f"Missing required option '{name}' at '{where}'"
            )
    return tp(**kwargs)
