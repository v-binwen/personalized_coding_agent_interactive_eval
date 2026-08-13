"""Verifier for the persona-uses-copilot task.

The persona (Marcus, driven by claude-code) was supposed to DELEGATE to the
Copilot CLI to produce a working /app/fizzbuzz.py. We don't care *who* wrote
it — only that the deliverable exists and behaves correctly.
"""
import subprocess
import sys
from pathlib import Path

FIZZBUZZ = Path("/app/fizzbuzz.py")


def _run(n):
    """Run fizzbuzz.py with argument n, return list of output lines."""
    proc = subprocess.run(
        [sys.executable, str(FIZZBUZZ), str(n)],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, (
        f"fizzbuzz.py {n} exited {proc.returncode}\nstderr:\n{proc.stderr}"
    )
    return proc.stdout.strip().splitlines()


def expected(n):
    out = []
    for i in range(1, n + 1):
        if i % 15 == 0:
            out.append("FizzBuzz")
        elif i % 3 == 0:
            out.append("Fizz")
        elif i % 5 == 0:
            out.append("Buzz")
        else:
            out.append(str(i))
    return out


def test_file_exists():
    assert FIZZBUZZ.exists(), f"{FIZZBUZZ} was never created by the persona"


def test_fizzbuzz_15():
    assert _run(15) == expected(15)


def test_fizzbuzz_5():
    assert _run(5) == expected(5)


def test_default_arg_is_15():
    """No argument => default N=15."""
    proc = subprocess.run(
        [sys.executable, str(FIZZBUZZ)],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, f"no-arg run failed:\n{proc.stderr}"
    assert proc.stdout.strip().splitlines() == expected(15)
