#!/bin/bash
# Verifier entrypoint for the GUI smoke test. Checks the file the Computer-1 agent
# was supposed to create through the desktop GUI, and writes the reward where
# Harbor expects it (/logs/verifier/reward.txt).
set -u

mkdir -p /logs/verifier

python3 -m pip install --quiet --disable-pip-version-check \
    pytest==8.4.1 pytest-json-ctrf==0.3.5 2>/dev/null

python3 -m pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA
rc=$?

if [ $rc -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
exit $rc
