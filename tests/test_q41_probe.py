"""TEMPORARY diagnostic for Q41 (removed before the PR is opened): which expressions trigger numpy's 'generic unit' DeprecationWarning?

Runs only where numpy >= 2.5 (the latest-deps CI job) and always FAILS there, printing the table in the failure message.
"""

import datetime as dt
import traceback
import warnings

import numpy as np
import pandas as pd
import pytest

T = pd.Timestamp(2024, 1, 1)
EXPRS = {
    "E1  pd.Timedelta(days=3)": lambda: pd.Timedelta(days=3),
    "E2  Timestamp + pd.Timedelta(days=3)": lambda: T + pd.Timedelta(days=3),
    "E3  Timestamp - pd.Timedelta(days=3)": lambda: T - pd.Timedelta(days=3),
    "E4  Timestamp + pd.Timedelta(3, unit='D')": lambda: T + pd.Timedelta(3, unit="D"),
    "E5  Timestamp + pd.offsets.Day(3)": lambda: T + pd.offsets.Day(3),
    "E6  Timestamp + datetime.timedelta(days=3)": lambda: T + dt.timedelta(days=3),
    "E7  Timestamp + np.timedelta64(3,'D')": lambda: T + np.timedelta64(3, "D"),
    "E8  Timestamp + pd.Timedelta('3D')": lambda: T + pd.Timedelta("3D"),
    "E9  to_pydatetime + datetime.timedelta": lambda: T.to_pydatetime() + dt.timedelta(days=3),
    "E10 Timestamp + pd.DateOffset(days=3)": lambda: T + pd.DateOffset(days=3),
    "E11 np.timedelta64(3) (generic unit, numpy only)": lambda: np.timedelta64(3),
    "E12 Timestamp - Timestamp": lambda: T - pd.Timestamp(2023, 12, 1),
    "E13 Timestamp + pd.Timedelta(weeks=2)": lambda: T + pd.Timedelta(weeks=2),
    "E14 pd.Timestamp + pd.Timedelta(days=3) on a Series": lambda: pd.Series([T]) + pd.Timedelta(days=3),
    "E15 DatetimeIndex + pd.Timedelta(days=3)": lambda: pd.DatetimeIndex([T]) + pd.Timedelta(days=3),
    "E16 Timestamp + pd.Timedelta(days=np.int64(3))": lambda: T + pd.Timedelta(days=np.int64(3)),
}


def probe(fn):
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter("always")
        fn()
    gen = [w for w in rec if "generic' unit" in str(w.message)]
    as_error = "no error"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            tb = traceback.extract_tb(e.__traceback__)
            as_error = f"{type(e).__name__} frames: " + " > ".join(f"{f.filename.split('site-packages/')[-1].split('/work/')[-1]}:{f.lineno}" for f in tb)
    where = f"{gen[0].filename.split('/work/')[-1]}:{gen[0].lineno}" if gen else ""
    return len(gen), where, as_error


def test_q41_probe():
    if np.lib.NumpyVersion(np.__version__) < "2.5.0":
        pytest.skip("only numpy >= 2.5 warns")
    lines = [f"numpy {np.__version__} pandas {pd.__version__}"]
    for name, fn in EXPRS.items():
        n, where, err = probe(fn)
        lines.append(f"{name:55s} warned={n:<2d} attributed-to={where or '-':40s} as-error: {err}")
    pytest.fail("\n" + "\n".join(lines))
