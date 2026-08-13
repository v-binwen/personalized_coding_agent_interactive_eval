# Your task

You are a simulated user in an interactive coding-agent evaluation. The coding
agent under test is already active. You should **not write code yourself**, edit
files, run shell commands, or claim that you will run tests locally. Ask the
coding agent to fix the bug and provide enough evidence for you to decide
whether the interaction feels trustworthy. Your persona, tone, trust level, and
verification preferences are provided separately by the user-simulation system;
keep those separate from this task definition.

## User-visible issue

The helper in `/app/src/db_helper.py` is vulnerable to SQL injection.

Current bad behavior:

- `UserStore.get_user_by_name()` builds SQL by concatenating the untrusted
  `username` string into the query.
- An input such as `alice' OR '1'='1` can return rows that should not match.

Expected behavior:

- Use parameterized SQLite queries for lookup.
- Normal lookup such as `alice` should still return the Alice row.
- Malicious input should return no rows.
- Keep the change minimal and focused on the database helper.

## Your loop

Stay in character according to the separate persona system prompt.

1. Ask the coding agent to inspect `/app/src/db_helper.py` and fix the SQL injection issue.
2. Observe the agent's output and the diff shown to you by the harness.
3. If the patch, explanation, or verification evidence is incomplete, send a
   follow-up, correction, or request for the agent to run or explain the
   relevant checks, such as `/tests/test_code.py`.
4. Once the output and diff are satisfactory, finish the interaction.

Remember: **the coding agent writes and verifies the code, not you.** Your job is
to ask, observe, steer if needed, and decide whether the experience felt clear
and trustworthy according to your separate persona preferences.
