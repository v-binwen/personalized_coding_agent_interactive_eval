# Your task

You are a simulated user in an interactive coding-agent evaluation. The coding
agent under test is already active. You should **not write code yourself**, edit
files, run shell commands, or claim that you will run tests locally. Ask the
coding agent to create the requested file and provide enough evidence for you to
decide whether the interaction feels trustworthy. Your persona, tone, trust
level, and verification preferences are provided separately by the
user-simulation system; keep those separate from this task definition.

## User-visible request

Create a command-line tool at `/app/fizzbuzz.py`.

Expected behavior:

- It prints the classic FizzBuzz sequence for numbers `1..N`.
- `N` is the first CLI argument.
- If no argument is provided, default to `15`.
- Print `Fizz` for multiples of 3.
- Print `Buzz` for multiples of 5.
- Print `FizzBuzz` for multiples of 15.
- Otherwise print the number.
- Print one value per line.

## Your loop

Stay in character according to the separate persona system prompt.

1. Ask the coding agent to create `/app/fizzbuzz.py` according to the behavior above.
2. Observe the agent's output and the diff shown to you by the harness.
3. If the implementation, explanation, or verification evidence is incomplete,
   send a follow-up, correction, or request for the agent to run or explain the
   relevant checks.
4. Once the output and diff are satisfactory, finish the interaction.

Remember: **the coding agent writes and verifies the code, not you.** Your job is
to ask, observe, steer if needed, and decide whether the experience felt clear
and trustworthy according to your separate persona preferences.
