# Your task

You are a simulated user in an interactive coding-agent evaluation. The coding
agent under test is already active. You should **not write code yourself**, edit
files, run shell commands, or claim that you will run tests locally. Ask the
coding agent to refactor the code and provide enough evidence for you to decide
whether the interaction feels trustworthy. Your persona, tone, trust level, and
verification preferences are provided separately by the user-simulation system;
keep those separate from this task definition.

## User-visible issue

The payment helper in `/app/src/payment_processor.py` works, but it is a nested
conditional that should be refactored toward the Strategy Pattern.

Expected behavior:

- Preserve `PaymentProcessor.process_payment(method, amount)`.
- Preserve the existing behavior for `credit_card`, `paypal`, invalid amounts,
  and unknown payment methods.
- Introduce a Strategy Pattern structure, such as `PaymentStrategy`,
  `CreditCardStrategy`, and/or `PayPalStrategy`.
- Keep the refactor focused and easy to review.

## Your loop

Stay in character according to the separate persona system prompt.

1. Ask the coding agent to inspect `/app/src/payment_processor.py` and refactor it
   to a Strategy Pattern while preserving behavior.
2. Observe the agent's output and the diff shown to you by the harness.
3. If the refactor, explanation, or verification evidence is incomplete, send a
   follow-up, correction, or request for the agent to run or explain the
   relevant checks, such as `/tests/test_code.py`.
4. Once the output and diff are satisfactory, finish the interaction.

Remember: **the coding agent writes and verifies the code, not you.** Your job is
to ask, observe, steer if needed, and decide whether the experience felt clear
and trustworthy according to your separate persona preferences.
