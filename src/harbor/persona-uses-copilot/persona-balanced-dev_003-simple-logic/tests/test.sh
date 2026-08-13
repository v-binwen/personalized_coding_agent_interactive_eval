#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
echo "=== PWD ==="
pwd
echo "=== LS /app ==="
ls -R /app
echo "=== LS /tests ==="
ls -R /tests
echo "=== ENV ==="
env
export PYTHONPATH=/app
pytest /tests/test_code.py
rc=$?
(cd /app && git diff --no-color > /logs/verifier/diff.patch) 2>/dev/null || true
if [ $rc -eq 0 ]; then
  echo 1.0 > /logs/verifier/reward.txt
else
  echo 0.0 > /logs/verifier/reward.txt
fi
exit $rc
