import csv
import shutil
import subprocess
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from vibequant.integrity import (
    DataCap,
    DataCapError,
    ManifestError,
    StockRevisionError,
    WriteOnceError,
    check_prefix_unchanged,
    check_stock_overlap,
    drop_incomplete,
    flag_suspicious,
    freeze_boundary,
    manifest_entries,
    new_output_path,
    read_csv_manifest,
    sha256_file,
    verify_csv_manifest,
    verify_manifest,
    write_manifest,
    write_once,
)

HDR = "date,open,high,low,close,volume\n"


def make_folder(root):
    (root / "sub").mkdir(parents=True)
    (root / "a.txt").write_text("alpha\n")
    (root / "b.txt").write_text("beta\n")
    (root / "sub" / "c.txt").write_text("gamma\n")
    return root


# ---- manifests -----------------------------------------------------------------------------------
def test_manifest_roundtrip_and_shasum_accepts_it(tmp_path):
    root = make_folder(tmp_path / "snap")
    m = write_manifest(root)
    assert m.name == "MANIFEST.sha256"
    entries = manifest_entries(m)
    assert sorted(entries) == ["a.txt", "b.txt", "sub/c.txt"]  # the manifest does not list itself
    assert entries["a.txt"] == sha256_file(root / "a.txt")
    res = verify_manifest(m)
    assert res.ok and res.clean and len(res.ok_files) == 3
    tool = shutil.which("shasum")
    cmd = [tool, "-a", "256", "-c", "MANIFEST.sha256"] if tool else ["sha256sum", "-c", "MANIFEST.sha256"]
    if tool or shutil.which("sha256sum"):
        out = subprocess.run(cmd, check=False, cwd=root, capture_output=True, text=True)
        assert out.returncode == 0, out.stdout + out.stderr


def test_manifest_reports_one_changed_one_missing_one_unlisted(tmp_path):
    root = make_folder(tmp_path / "snap")
    m = write_manifest(root)
    (root / "a.txt").write_text("ALPHA\n")  # changed
    (root / "b.txt").unlink()  # missing
    (root / "sub" / "new.txt").write_text("surprise\n")  # unlisted
    res = verify_manifest(m)
    assert res.changed == ["a.txt"]
    assert res.missing == ["b.txt"]
    assert res.unlisted == ["sub/new.txt"]
    assert res.ok_files == ["sub/c.txt"]
    assert not res.ok and not res.clean
    assert "MISSING" in res.report() and "CHANGED" in res.report() and "UNLISTED" in res.report()
    # shasum agrees that the folder fails
    tool = shutil.which("shasum")
    if tool:
        assert (
            subprocess.run(
                [tool, "-a", "256", "-c", m.name], check=False, cwd=root, capture_output=True
            ).returncode
            != 0
        )


def test_unlisted_only_is_clean_but_not_ok(tmp_path):
    root = make_folder(tmp_path / "snap")
    m = write_manifest(root)
    (root / "extra.txt").write_text("x\n")
    res = verify_manifest(m)
    assert res.clean and not res.ok and res.unlisted == ["extra.txt"]


def test_write_manifest_never_replaces_silently_and_files_can_be_chosen(tmp_path):
    root = make_folder(tmp_path / "snap")
    m = write_manifest(root, files=["a.txt"])
    assert list(manifest_entries(m)) == ["a.txt"]
    with pytest.raises(WriteOnceError):
        write_manifest(root)
    assert list(manifest_entries(m)) == ["a.txt"]  # untouched
    write_manifest(root, overwrite=True)
    assert len(manifest_entries(m)) == 3
    with pytest.raises(FileNotFoundError):
        write_manifest(root, name="OTHER", files=["nope.txt"])


def test_manifest_can_be_written_outside_the_folder_and_skips_the_default_manifest(tmp_path):
    root = make_folder(tmp_path / "snap")
    first = write_manifest(root)  # an existing manifest already lives in the folder
    out = tmp_path / "elsewhere" / "own.sha256"
    out.parent.mkdir()
    write_manifest(root, output=out)
    assert manifest_entries(out) == manifest_entries(first)  # neither manifest lists a manifest
    assert verify_manifest(out, root).clean
    assert not (root / "own.sha256").exists()


def test_malformed_and_duplicate_manifest_lines_raise(tmp_path):
    root = make_folder(tmp_path / "snap")
    bad = root / "BAD.sha256"
    bad.write_text("not a hash line\n")
    with pytest.raises(ManifestError):
        verify_manifest(bad)
    good = sha256_file(root / "a.txt")
    bad.write_text(f"{good}  ./a.txt\n{good}  a.txt\n")
    with pytest.raises(ManifestError):
        manifest_entries(bad)


def test_csv_manifest_reader_and_verifier(tmp_path):
    root = make_folder(tmp_path / "repo")
    man = root / "toy_manifest.csv"
    with open(man, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "sha256", "url"])
        w.writerow(["a.txt", sha256_file(root / "a.txt"), "http://example.invalid/a"])
        w.writerow(["sub/c.txt", "0" * 64, ""])  # wrong hash
        w.writerow(["gone.txt", "1" * 64, ""])  # missing file
        w.writerow(["", "", "blank row is skipped"])
    assert [f for f, _ in read_csv_manifest(man)] == ["a.txt", "sub/c.txt", "gone.txt"]
    res = verify_csv_manifest(man, base=root)
    assert res.ok_files == ["a.txt"] and res.changed == ["sub/c.txt"] and res.missing == ["gone.txt"]
    assert res.unlisted is None and not res.clean
    nocols = root / "x.csv"
    nocols.write_text("path,hash\n")
    with pytest.raises(ManifestError):
        read_csv_manifest(nocols)


# ---- DataCap -------------------------------------------------------------------------------------
def make_cap_dirs(tmp_path, frozen_last="2024-03-08"):
    frozen, live = tmp_path / "frozen", tmp_path / "live"
    frozen.mkdir()
    live.mkdir()
    (frozen / "FUT.csv").write_text(HDR + "2024-03-07,1,1,1,1,1\n" + f"{frozen_last},1,1,1,1,1\n")
    (live / "FUT.csv").write_text(HDR + "2024-03-07,1,1,1,1,1\n2024-03-08,1,1,1,1,1\n2024-03-11,1,1,1,1,1\n")
    (live / "IDX.csv").write_text(HDR + "2024-03-08,1,1,1,1,1\n")
    return frozen, live


def test_datacap_frozen_mode_reads_frozen_files_that_end_on_the_cap(tmp_path):
    frozen, live = make_cap_dirs(tmp_path)
    cap = DataCap("2024-03-08", mode="frozen", frozen_dir=frozen, live_dir=live, capped=["FUT"])
    assert cap.path("FUT") == frozen / "FUT.csv"
    assert cap.path("IDX") == live / "IDX.csv"  # uncapped names always come from the live folder


def test_datacap_end_date_violation_raises(tmp_path):
    frozen, live = make_cap_dirs(tmp_path, frozen_last="2024-03-11")
    cap = DataCap("2024-03-08", mode="frozen", frozen_dir=frozen, live_dir=live, capped=["FUT"])
    with pytest.raises(DataCapError, match="expected the cap 2024-03-08"):
        cap.path("FUT")


def test_datacap_live_mode_reads_live_files_without_the_end_check(tmp_path):
    frozen, live = make_cap_dirs(tmp_path)
    cap = DataCap("2024-03-08", mode="live", frozen_dir=frozen, live_dir=live, capped=["FUT"])
    assert cap.path("FUT") == live / "FUT.csv"  # runs to 2024-03-11, past the cap, and that is allowed here


def test_datacap_mode_is_explicit_and_overrides_win(tmp_path):
    frozen, live = make_cap_dirs(tmp_path)
    with pytest.raises(TypeError):
        DataCap("2024-03-08", frozen_dir=frozen, live_dir=live)  # no mode, no guessing
    with pytest.raises(ValueError):
        DataCap("2024-03-08", mode="auto", frozen_dir=frozen, live_dir=live)
    other = tmp_path / "candidate.csv"
    cap = DataCap(
        "2024-03-08",
        mode="frozen",
        frozen_dir=frozen,
        live_dir=live,
        capped=["FUT"],
        overrides={"FUT": other},
    )
    assert cap.path("FUT") == other


def test_freeze_boundary_is_write_once_and_feeds_a_cap(tmp_path):
    frozen, live = make_cap_dirs(tmp_path)
    b = tmp_path / "boundary.txt"
    assert freeze_boundary(b, live / "FUT.csv") == pd.Timestamp("2024-03-11")
    with open(live / "FUT.csv", "a") as f:  # the live file keeps growing
        f.write("2024-03-12,1,1,1,1,1\n")
    assert freeze_boundary(b, live / "FUT.csv") == pd.Timestamp("2024-03-11")  # never moved
    assert b.read_text() == "2024-03-11\n"
    assert DataCap.from_boundary(b, mode="live", frozen_dir=frozen, live_dir=live).cap == pd.Timestamp(
        "2024-03-11"
    )


# ---- prefix check --------------------------------------------------------------------------------
def test_prefix_check_accepts_appended_rows_and_rejects_rewrites(tmp_path):
    ref, cur = tmp_path / "ref.csv", tmp_path / "cur.csv"
    ref.write_text(HDR + "2024-03-07,1,1,1,1,1\n2024-03-08,2,2,2,2,2\n")
    cur.write_text(HDR + "2024-03-07,1,1,1,1,1\n2024-03-08,2,2,2,2,2\n2024-03-11,3,3,3,3,3\n")
    ok = check_prefix_unchanged(ref, cur, expected_sha256=sha256_file(ref))
    assert ok.ok and ok.n_reference == 3 and ok.n_current == 4
    cur.write_text(HDR + "2024-03-07,1,1,1,1,1\n2024-03-08,2,2,2,2,9\n2024-03-11,3,3,3,3,3\n")
    bad = check_prefix_unchanged(ref, cur)
    assert not bad.ok and bad.changed_lines == (2,)
    with pytest.raises(DataCapError):
        bad.raise_if_failed()
    assert "9" not in bad.reason  # line numbers only, never contents
    cur.write_text(HDR + "2024-03-07,1,1,1,1,1\n")
    assert not check_prefix_unchanged(ref, cur).ok  # truncated


def test_prefix_check_fails_closed(tmp_path):
    ref, cur = tmp_path / "ref.csv", tmp_path / "cur.csv"
    ref.write_text(HDR)
    cur.write_text(HDR)
    assert not check_prefix_unchanged(
        ref, cur, expected_sha256="0" * 64
    ).ok  # reference does not match its record
    assert not check_prefix_unchanged(tmp_path / "none.csv", cur).ok
    assert not check_prefix_unchanged(ref, tmp_path / "none.csv").ok


# ---- splice guard --------------------------------------------------------------------------------
def bars(closes, start="2024-03-04"):
    d = pd.bdate_range(start, periods=len(closes))
    return pd.DataFrame(
        {
            "date": d,
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": [1000] * len(closes),
        }
    )


def test_back_adjusted_overlap_is_caught_before_splicing():
    cached = bars([100.0, 102.0, 101.0, 103.0])
    fresh = bars([100.0, 102.0, 101.0, 103.0], start="2024-03-04").iloc[1:].copy()
    assert check_stock_overlap("TOY", cached, fresh) == 3  # unchanged overlap: returns the rows compared
    adj = fresh.copy()
    for c in ["open", "high", "low", "close"]:
        adj[c] = adj[c] * 0.9775  # every past price rescaled after a corporate action
    with pytest.raises(StockRevisionError) as e:
        check_stock_overlap("TOY", cached, adj, path="toy.csv")
    msg = str(e.value)
    assert "REVISED 3 of 3" in msg and "back-adjustment" in msg and "toy.csv" in msg
    assert "vci" not in msg.lower() and "vendor" not in msg.lower()  # source-neutral


def test_overlap_catches_volume_only_changes_and_ignores_tiny_noise():
    cached = bars([100.0, 102.0])
    vol = cached.copy()
    vol.loc[1, "volume"] = 1001
    with pytest.raises(StockRevisionError):
        check_stock_overlap("TOY", cached, vol)
    noise = cached.copy()
    noise["close"] = noise["close"] + 1e-9  # below the 1e-6 tolerance
    assert check_stock_overlap("TOY", cached, noise) == 2
    assert check_stock_overlap("TOY", cached, bars([100.0], start="2025-01-06")) == 0  # no shared dates


# ---- flags, incomplete bars, write-once ------------------------------------------------------------
def test_flag_suspicious_uses_previous_row_close_and_tolerance():
    df = bars([100.0, 101.0, 102.0])
    df["open"] = [99.0, 100.0, 101.5]  # row 1 opens at row 0's close; row 2 does not
    assert flag_suspicious(df)["open_suspicious"].tolist() == [False, True, False]
    df.loc[2, "open"] = 101.0 + 5e-10
    assert flag_suspicious(df)["open_suspicious"].tolist() == [False, True, True]
    assert flag_suspicious(df, tol=1e-12)["open_suspicious"].tolist() == [False, True, False]


def test_drop_incomplete_cutoff_is_a_parameter():
    tz = ZoneInfo("Asia/Ho_Chi_Minh")
    df = pd.DataFrame({"date": pd.to_datetime(["2024-03-07", "2024-03-08"]), "close": [1.0, 2.0]})
    assert drop_incomplete(df, datetime(2024, 3, 8, 14, 50, tzinfo=tz))["date"].tolist() == [
        pd.Timestamp("2024-03-07")
    ]
    assert len(drop_incomplete(df, datetime(2024, 3, 8, 15, 5, tzinfo=tz))) == 2
    late = time(16, 30)  # a different session table: the same bar is still forming at 15:10
    assert len(drop_incomplete(df, datetime(2024, 3, 8, 15, 10, tzinfo=tz), cutoff=late)) == 1
    assert (
        len(drop_incomplete(df, datetime(2024, 3, 9, 1, 0, tzinfo=tz))) == 2
    )  # next day: everything is complete


def test_write_once_refuses_to_overwrite(tmp_path):
    p = tmp_path / "out" / "result.csv"
    assert write_once(p, "first\n") == p
    with pytest.raises(WriteOnceError):
        write_once(p, "second\n")
    assert p.read_text() == "first\n"  # the first result survives the attempt
    with pytest.raises(WriteOnceError):
        new_output_path(p)
    assert new_output_path(tmp_path / "out" / "other.csv").name == "other.csv"
    assert write_once(tmp_path / "bytes.bin", b"\x00\x01").read_bytes() == b"\x00\x01"
