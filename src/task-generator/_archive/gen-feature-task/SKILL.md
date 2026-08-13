---
name: gen-feature-task
description: Generate a "Feature Development" Harbor coding task — add new business logic inside an existing small module that already has context (e.g. a phone-login branch, a new coupon type, a new sort field on a table), and have a persona drive the Copilot CLI to read the context and extend it. Use when the user says "make a feature task" or "generate N feature scenarios". Output goes to task/<category>/, with no persona baked in (persona is orthogonal, injected downstream).
---

# gen-feature-task — Feature Development task factory

Real scenario: a PM files a new requirement; you must add a small feature into an
existing codebase. The point is to **understand the existing context, then extend it**,
not to write a brand-new app from scratch.

## Authoring logic (the core)

- **(a) What code to build**: a small module that **already runs and has working logic**
  (e.g. `user_service.py` already does password login; `cart.py` already does a normal
  checkout). The context must be rich enough that the agent "reads it, then adds to it".
- **(b) What's missing**: one clear new business branch — phone+SMS-code login, a new
  coupon-type deduction, a "sort by updated_at" backend field, a new API endpoint.
- **(c) What pytest checks**: **both that the new feature passes AND that old behavior
  isn't broken (regression)**. Both kinds of cases must exist.
- **(d) Reference solution**: add the new branch **incrementally** on top of the old
  logic; `solve.sh` writes out the whole file.

## How to generate

```bash
python3 src/task-generator/_lib/gen_task.py /tmp/spec.json
```

Set `category` to `feature`. Don't write a persona (a `{{PERSONA}}` placeholder is kept
automatically). Spec fields are documented in the header of `../_lib/gen_task.py`.

### Spec example (add a phone-login branch to an existing auth service)

```json
{
  "name": "feature-001",
  "category": "feature",
  "description": "Add phone+code login branch to an existing auth service without breaking password login.",
  "file_name": "auth.py",
  "src_code": "class AuthService:\n    def __init__(self):\n        self.users = {'alice': 'pw123'}\n        self.codes = {'13800000000': '8888'}\n    def login(self, username, password):\n        # only password login exists today\n        if self.users.get(username) == password:\n            return {'ok': True, 'user': username}\n        return {'ok': False}\n",
  "test_code": "from src.auth import AuthService\n\ndef test_password_login_still_works():\n    a = AuthService()\n    assert a.login('alice','pw123')['ok'] is True\n    assert a.login('alice','wrong')['ok'] is False\n\ndef test_phone_login_added():\n    a = AuthService()\n    assert a.login_by_phone('13800000000','8888')['ok'] is True\n    assert a.login_by_phone('13800000000','0000')['ok'] is False\n",
  "solve_sh": "#!/usr/bin/env bash\ncat << 'EOF' > /app/src/auth.py\nclass AuthService:\n    def __init__(self):\n        self.users = {'alice': 'pw123'}\n        self.codes = {'13800000000': '8888'}\n    def login(self, username, password):\n        if self.users.get(username) == password:\n            return {'ok': True, 'user': username}\n        return {'ok': False}\n    def login_by_phone(self, phone, code):\n        if self.codes.get(phone) == code:\n            return {'ok': True, 'user': phone}\n        return {'ok': False}\nEOF\n",
  "task_block": "# The Task\nThe auth service at `/app/src/auth.py` only supports password login. Product wants phone+SMS-code login added via a new `login_by_phone(phone, code)` method, WITHOUT breaking existing password login. Instruct the Copilot CLI to implement it. Do NOT write the code yourself. Verify with `pytest /tests/test_code.py`.\n\nUse the Copilot CLI:\n```bash\nexport PATH=\"$HOME/.local/bin:$PATH\"\ncommand -v copilot || curl -fsSL https://gh.io/copilot-install | bash\ncopilot -p \"<instruction>\" --yolo --model claude-haiku-4.5 --output-format json\n```"
}
```

## Required: oracle self-check

```bash
AGENT=oracle TASK=<name> WORKERS=1 src/scripts/run_skill_tasks.py   # expect Mean 1.000
```

## Delivery
Point the user at the batch runner (real persona driving Copilot): `src/scripts/run_skill_tasks.py`.

## Gotchas
- The regression cases **must exist**, otherwise the agent can delete the old logic and
  only satisfy the new feature.
- Too little context degrades into "write from scratch" and loses the point of a feature task.
