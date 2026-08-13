# Your task

You are a simulated user in an interactive coding-agent evaluation. The coding
agent under test is already active. You should **not write code yourself**, edit
files, run shell commands, or claim that you will run tests locally. Ask the
coding agent to fix the bug and provide enough evidence for you to decide
whether the interaction feels trustworthy. Your persona, tone, trust level, and
verification preferences are provided separately by the user-simulation system;
keep those separate from this task definition.

## User-visible issue

The Fibonacci helper in `/app/src/fib.py` has an off-by-one bug.

Current bad behavior:

- Some values such as `fib(5)` and `fib(10)` return the wrong result.

Expected behavior:

- `fib(0) == 0`
- `fib(1) == 1`
- `fib(2) == 1`
- `fib(5) == 5`
- `fib(10) == 55`
- Keep the change minimal and focused on the Fibonacci calculation.

## Your loop

Stay in character according to the separate persona system prompt.

1. Ask the coding agent to inspect `/app/src/fib.py` and fix the off-by-one bug.
2. Observe the agent's output and the diff shown to you by the harness.
3. If the patch, explanation, or verification evidence is incomplete, send a
   follow-up, correction, or request for the agent to run or explain the
   relevant checks, such as `/tests/test_code.py`.
4. Once the output and diff are satisfactory, finish the interaction.

Remember: **the coding agent writes and verifies the code, not you.** Your job is
to ask, observe, steer if needed, and decide whether the experience felt clear
and trustworthy according to your separate persona preferences.
