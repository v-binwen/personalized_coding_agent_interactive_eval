#!/bin/bash
# Reference solution — used only by the oracle agent to smoke-test the harness
# end to end (no CAPI cost). The persona/Copilot path must produce an equivalent
# /app/fizzbuzz.py on its own.
set -e

cat > /app/fizzbuzz.py <<'PY'
import sys


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    for i in range(1, n + 1):
        if i % 15 == 0:
            print("FizzBuzz")
        elif i % 3 == 0:
            print("Fizz")
        elif i % 5 == 0:
            print("Buzz")
        else:
            print(i)


if __name__ == "__main__":
    main()
PY

echo "wrote /app/fizzbuzz.py"
