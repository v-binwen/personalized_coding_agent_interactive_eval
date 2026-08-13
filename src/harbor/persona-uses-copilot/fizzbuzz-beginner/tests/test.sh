#!/bin/bash
# Verifier entrypoint. Runs pytest against the deliverable the persona produced
# and writes the reward (1 pass / 0 fail) where Harbor expects it.
set -u

mkdir -p /logs/verifier
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true

# Need pip + pytest. The task image is python:3.12-slim, so python3 is present.
python3 -m pip install --quiet --disable-pip-version-check \
    pytest==8.4.1 pytest-json-ctrf==0.3.5 2>/dev/null

python3 -m pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA
rc=$?
(cd /app && git add -N fizzbuzz.py 2>/dev/null || true && git diff --no-color > /logs/verifier/diff.patch) 2>/dev/null || true

if [ $rc -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
exit $rc
