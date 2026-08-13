---
name: gen-refactor-task
description: Generate a "Refactoring & Optimization" Harbor coding task — build a pile of messy code (deeply nested if-else / a god class / a slow loop) plus an existing behavior test, and have a persona drive the Copilot CLI to refactor it without changing input/output. Use when the user says "make a refactor task" or "generate N refactor/perf-optimization scenarios". Output goes to task/<category>/, with no persona baked in (persona is orthogonal, injected downstream).
---

# gen-refactor-task — Refactoring & Optimization task factory

Real scenario: too much tech debt / production perf can't keep up. The point is to
**improve readability, extensibility, or performance WITHOUT changing the business
input/output**.

## Authoring logic (the core)

- **(a) What code to build**: a "ball of mud" — deeply nested if-else, an oversized god
  class, duplicated branches, a serial slow loop.
- **(b) What's missing**: not functionality — structure/performance. The refactor
  direction is clear (introduce a Strategy pattern / parallelize with multiprocessing /
  split functions).
- **(c) What pytest checks**: **the existing behavior test** — it tests **input/output
  only**, never internal structure. After the refactor it must stay all green (behavior
  equivalence). For perf tasks you may add a rough time-budget cap or a weak "used
  multiprocessing" check.
- **(d) Reference solution**: the equivalent refactored implementation; `solve.sh` writes
  out the whole file.

> Key: the test checks behavior, not structure. Once a test asserts "must have a certain
> class name / a certain style", it's no longer a refactor — it's copying the answer.
> (The only exception: when "introduce a certain pattern" is required, you may weakly check
> that a key symbol exists, but the main grade is still behavior equivalence.)

## How to generate

```bash
python3 src/task-generator/_lib/gen_task.py /tmp/spec.json
```

Set `category` to `refactor`. Don't write a persona.

### Spec example (refactor nested if-else into a Strategy pattern)

```json
{
  "name": "refactor-001",
  "category": "refactor",
  "description": "Refactor nested payment conditionals into a Strategy pattern; behavior must stay identical.",
  "file_name": "payment.py",
  "src_code": "class PaymentProcessor:\n    def process(self, method, amount):\n        if method == 'credit_card':\n            if amount <= 0:\n                return False\n            return True\n        elif method == 'paypal':\n            if amount <= 0 or amount >= 10000:\n                return False\n            return True\n        else:\n            raise ValueError(f'Unknown method: {method}')\n",
  "test_code": "import pytest\nfrom src.payment import PaymentProcessor\n\ndef test_behavior_unchanged():\n    p = PaymentProcessor()\n    assert p.process('credit_card', 100.0) is True\n    assert p.process('credit_card', -5.0) is False\n    assert p.process('paypal', 500.0) is True\n    assert p.process('paypal', 15000.0) is False\n    with pytest.raises(ValueError):\n        p.process('bitcoin', 100.0)\n",
  "solve_sh": "#!/usr/bin/env bash\ncat << 'EOF' > /app/src/payment.py\nfrom abc import ABC, abstractmethod\n\nclass PaymentStrategy(ABC):\n    @abstractmethod\n    def pay(self, amount): ...\n\nclass CreditCard(PaymentStrategy):\n    def pay(self, amount): return amount > 0\n\nclass PayPal(PaymentStrategy):\n    def pay(self, amount): return 0 < amount < 10000\n\nclass PaymentProcessor:\n    def __init__(self):\n        self.s = {'credit_card': CreditCard(), 'paypal': PayPal()}\n    def process(self, method, amount):\n        st = self.s.get(method)\n        if not st:\n            raise ValueError(f'Unknown method: {method}')\n        return st.pay(amount)\nEOF\n",
  "task_block": "# The Task\n`/app/src/payment.py` has nested if-else that is hard to extend. Instruct the Copilot CLI to refactor it into the Strategy pattern. The external behavior (which method/amount pass or fail, and the ValueError on unknown methods) MUST stay identical. Do NOT write the code yourself. Verify with `pytest /tests/test_code.py`.\n\nUse the Copilot CLI:\n```bash\nexport PATH=\"$HOME/.local/bin:$PATH\"\ncommand -v copilot || curl -fsSL https://gh.io/copilot-install | bash\ncopilot -p \"<instruction>\" --yolo --model claude-haiku-4.5 --output-format json\n```"
}
```

## Required: oracle self-check
```bash
AGENT=oracle TASK=<name> WORKERS=1 src/scripts/run_skill_tasks.py   # expect Mean 1.000
```

## Delivery
Point the user at the batch runner (real persona driving Copilot): `src/scripts/run_skill_tasks.py`.

## Gotchas
- The behavior test must cover enough input branches, otherwise the "refactor" can cut corners.
- Perf tasks are hard to grade precisely — use weak signals (a time-budget cap / presence of
  a key API), don't make it too strict.
