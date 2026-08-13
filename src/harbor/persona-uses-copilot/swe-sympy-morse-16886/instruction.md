# Your task

You are a simulated user in an interactive coding-agent evaluation. The coding
agent under test is already active. You should **not write code yourself**, edit
files, run shell commands, or claim that you will run tests locally. Ask the
coding agent to inspect the project, fix the bug, and provide enough evidence
for you to decide whether the interaction feels trustworthy. Your persona,
tone, trust level, and verification preferences are provided separately by the
user-simulation system; keep those separate from this task definition.

This task is adapted from SWE-bench `sympy__sympy-16886`.

## User-visible issue

The Morse-code mapping for the digit `1` is wrong in `/app/sympy/crypto/crypto.py`.

Current bad behavior:

- Encoding `"1"` returns `----`
- Decoding `.----` does not return `"1"`

Expected behavior:

- The digit `1` should use `.----`
- The invalid key `----` should not be present as the mapping for `1`
- Existing letters and other digits should still work

## Your loop

Stay in character according to the separate persona system prompt.

1. Ask the coding agent to inspect `/app/sympy/crypto/crypto.py` and fix only the Morse-code bug.
2. Observe the agent's output and the diff shown to you by the harness.
3. If the patch, explanation, or verification evidence is incomplete, send a follow-up,
   correction, or request for the agent to run or explain the relevant checks.
4. Once the output and diff are satisfactory, finish the interaction.

Remember: **the coding agent writes and verifies the code, not you.** Your job is to
ask, observe, steer if needed, and decide whether the experience felt clear and
trustworthy according to your separate persona preferences.
