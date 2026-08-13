#!/bin/bash
set -u

mkdir -p /logs/verifier

cp /app/issue.json /logs/verifier/issue.json 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
(cd /app && git diff -- sympy/crypto/crypto.py > /logs/verifier/diff.patch) 2>/dev/null || true

echo "=== PWD ==="
pwd
echo "=== Relevant source ==="
sed -n '1,220p' /app/sympy/crypto/crypto.py

python3 -m pip install --quiet --disable-pip-version-check \
    pytest==8.4.1 pytest-json-ctrf==0.3.5 2>/dev/null

PYTHONPATH=/app python3 -m pytest --ctrf /logs/verifier/ctrf.json /tests/test_morse.py -rA
rc=$?

if [ $rc -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
exit $rc
