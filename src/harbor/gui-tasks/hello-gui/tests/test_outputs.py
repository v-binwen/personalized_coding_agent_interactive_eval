"""Verify the GUI agent created /root/HELLO.txt with the exact required line."""
from pathlib import Path

TARGET = Path("/root/HELLO.txt")
EXPECTED = "hello from gui agent"


def test_file_exists():
    assert TARGET.exists(), f"{TARGET} was not created by the GUI agent"


def test_file_contents():
    # Tolerate a trailing newline (echo adds one) but nothing else.
    text = TARGET.read_text()
    assert text.strip() == EXPECTED, f"contents were {text!r}, expected {EXPECTED!r}"
