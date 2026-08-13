#!/bin/bash
# Reference solution — used ONLY by the oracle agent to smoke-test the harness
# (env build + verifier) with no CAPI / GUI cost. The real Computer-1 agent must
# produce this file by operating the desktop GUI itself.
set -e
echo 'hello from gui agent' > /root/HELLO.txt
echo "wrote /root/HELLO.txt"
