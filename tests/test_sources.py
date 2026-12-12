import pandas as pd
import pytest

from vibequant.sources import CSVSource, DataSource, SchemaError

SCHEMA = {"date": "date", "open": "float", "close": "float", "volume": "int", "flag": "bool"}


def write(tmp_path, text, name="ABC"):
    (tmp_path / f"{name}.csv").write_text(text)
    return CSVSource(tmp_path, SCHEMA)


GOOD = "date,open,close,volume,flag\n2024-03-05,10.5,11.0,100,False\n2024-03-04,10.0,10.5,90,True\n"


def test_csv_source_reads_declared_types_and_sorts_by_date(tmp_path):
    src = write(tmp_path, GOOD)
    assert isinstance(src, DataSource)  # satisfies the protocol
    df = src.load("ABC")
    assert list(df.columns) == list(SCHEMA)
    assert df.date.tolist() == [pd.Timestamp("2024-03-04"), pd.Timestamp("2024-03-05")]
    assert df.dtypes["open"] == "float64" and df.dtypes["volume"] == "int64" and df.dtypes["flag"] == bool
    assert df.loc[0, "close"] == 10.5


@pytest.mark.parametrize(
    "text, why",
    [
        ("date,open,close,volume\n2024-03-04,1,2,3\n", "missing column"),
        ("date,open,close,volume,flag,extra\n2024-03-04,1,2,3,True,x\n", "undeclared column"),
        ("date,open,close,volume,flag\n2024-03-04,abc,2,3,True\n", "float column holds text"),
        ("date,open,close,volume,flag\n2024-03-04,1,2,3.5,True\n", "int column holds a decimal"),
        ("date,open,close,volume,flag\n2024-03-04,1,2,,True\n", "int column has a blank"),
        ("date,open,close,volume,flag\n04/03/2024,1,2,3,True\n", "wrong date format"),
        ("date,open,close,volume,flag\n2024-03-04,1,2,3,True\n2024-03-04,1,2,3,True\n", "duplicate dates"),
    ],
)
def test_csv_source_rejects_a_schema_mismatch(tmp_path, text, why):
    with pytest.raises(SchemaError):
        write(tmp_path, text).load("ABC")


def test_csv_source_options_and_errors(tmp_path):
    src = write(tmp_path, "date,open,close,volume,flag,extra\n2024-03-04,1,2,3,True,x\n")
    ok = CSVSource(tmp_path, SCHEMA, allow_extra=True).load("ABC")
    assert "extra" not in ok.columns
    with pytest.raises(SchemaError):
        src.load("ABC")
    with pytest.raises(FileNotFoundError):
        src.load("NOPE")
    with pytest.raises(ValueError, match="unknown dtype"):
        CSVSource(tmp_path, {"date": "date", "x": "decimal"})
    with pytest.raises(ValueError, match="date_col"):
        CSVSource(tmp_path, {"x": "float"})
    dmy = CSVSource(tmp_path, {"date": "date", "x": "float"}, date_format="%d/%m/%Y")
    (tmp_path / "D.csv").write_text("date,x\n04/03/2024,1.5\n")
    assert dmy.load("D").date.iloc[0] == pd.Timestamp("2024-03-04")
    nodate = CSVSource(tmp_path, {"x": "float"}, date_col=None)
    (tmp_path / "N.csv").write_text("x\n1.5\n")
    assert nodate.load("N").x.iloc[0] == 1.5
