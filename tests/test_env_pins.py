"""The v0.1 dependency spec and the dev/gate lockfile keep the pins Harry set (2026-12-08)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def lock_pins():
    pins = {}
    for line in (ROOT / "requirements-dev.lock").read_text().splitlines():
        m = re.match(r"^([A-Za-z0-9_.-]+)==([^\s;]+)$", line.strip())
        if m:
            pins[m.group(1).lower().replace("_", "-")] = m.group(2)
    return pins


def test_lock_pins_match_overnight_effect_environment():
    pins = lock_pins()
    assert pins["pandas"] == "2.3.3"
    assert pins["numpy"] == "2.2.6"


def test_python_minor_locked():
    assert (ROOT / ".python-version").read_text().strip() == "3.13"


def test_declared_floors_are_what_ci_tests():
    text = (ROOT / "pyproject.toml").read_text()
    assert '"pandas>=2.3,<3"' in text  # pandas 2.x only; the floor is the locked 2.3.x
    assert '"numpy>=2.2"' in text  # the locked numpy is 2.2.6


def test_python_floor_is_3_11():
    assert 'requires-python = ">=3.11"' in (ROOT / "pyproject.toml").read_text()


def test_mit_license_present():
    text = (ROOT / "pyproject.toml").read_text()
    assert 'license = "MIT"' in text
    assert (ROOT / "LICENSE").read_text().startswith("MIT License")
