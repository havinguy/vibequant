"""Where your data comes from: a ``DataSource`` protocol and a CSV reader with a declared schema.

Bring your own files. This module has no fetchers and no vendor adapters, and it never guesses a column or a type:
you declare the columns, their types and how dates are written, and anything else is an error.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

import pandas as pd

__all__ = ["CSVSource", "DataSource", "SchemaError"]

_DTYPES = {"float": "float64", "int": "int64", "str": "object", "bool": "bool"}


class SchemaError(ValueError):
    """A file does not match its declared schema."""


@runtime_checkable
class DataSource(Protocol):
    """Anything that can return a named daily series or table as a DataFrame."""

    def load(self, name: str) -> pd.DataFrame: ...


class CSVSource:
    """Daily files in one folder, ``<folder>/<name><suffix>``, read against a declared schema.

    ``schema`` maps column name to one of ``float``, ``int``, ``str``, ``bool`` or ``date``. Every declared column must
    be present; undeclared columns are an error unless ``allow_extra`` is set (they are then dropped). ``date`` columns
    are parsed with ``date_format`` (a ``strptime`` format, default ISO ``%Y-%m-%d``); a value that does not match is an
    error. ``int`` and ``bool`` columns may not contain blanks. If ``date_col`` is set the frame is sorted by it and
    duplicate dates are an error. Nothing is filled, rounded or converted silently.
    """

    def __init__(
        self,
        folder: str | Path,
        schema: Mapping[str, str],
        *,
        date_col: str | None = "date",
        date_format: str = "%Y-%m-%d",
        suffix: str = ".csv",
        allow_extra: bool = False,
    ) -> None:
        bad = {c: t for c, t in schema.items() if t not in (*_DTYPES, "date")}
        if bad:
            raise ValueError(f"unknown dtype(s) in schema: {bad}; use float, int, str, bool or date")
        if date_col is not None and schema.get(date_col) != "date":
            raise ValueError(f"date_col {date_col!r} must be declared as 'date' in the schema")
        self.folder = Path(folder)
        self.schema = dict(schema)
        self.date_col = date_col
        self.date_format = date_format
        self.suffix = suffix
        self.allow_extra = allow_extra

    def path(self, name: str) -> Path:
        return self.folder / f"{name}{self.suffix}"

    def load(self, name: str) -> pd.DataFrame:
        p = self.path(name)
        if not p.is_file():
            raise FileNotFoundError(p)
        head = pd.read_csv(p, nrows=0)
        have = list(head.columns)
        if missing := [c for c in self.schema if c not in have]:
            raise SchemaError(f"{p.name}: missing column(s) {missing}")
        if (extra := [c for c in have if c not in self.schema]) and not self.allow_extra:
            raise SchemaError(f"{p.name}: undeclared column(s) {extra}")
        dtypes = {c: _DTYPES[t] for c, t in self.schema.items() if t in _DTYPES}
        try:
            df = pd.read_csv(p, usecols=list(self.schema), dtype=dtypes)
        except (ValueError, TypeError) as e:
            raise SchemaError(f"{p.name}: a column does not fit its declared type ({e})") from e
        for c, t in self.schema.items():
            if t == "date":
                try:
                    df[c] = pd.to_datetime(df[c], format=self.date_format, errors="raise")
                except (ValueError, TypeError) as e:
                    raise SchemaError(
                        f"{p.name}: column {c!r} does not match date format {self.date_format!r}"
                    ) from e
        df = df[list(self.schema)]
        if self.date_col is not None:
            if df[self.date_col].isna().any():
                raise SchemaError(f"{p.name}: empty date(s) in {self.date_col!r}")
            if df[self.date_col].duplicated().any():
                raise SchemaError(f"{p.name}: duplicate dates in {self.date_col!r}")
            df = df.sort_values(self.date_col).reset_index(drop=True)
        return df
