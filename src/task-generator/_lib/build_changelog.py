#!/usr/bin/env python3
"""build_changelog.py — build a "Changelog" Harbor task (taxonomy E3, family E-Communication).

Environment strategy: REAL GIT REPO WITH COMMIT HISTORY AND RELEASE TAGS. The persona reads
git commits between two release tags and generates a professional changelog entry. We create a
real git repo with multiple commits organized logically (features, fixes, docs, refactors) and
release tags marking boundaries. The persona's task is to read the diff/log and write a clear,
well-organized changelog entry.

The repo and commits are encoded as setup commands baked into the Dockerfile so the
container rebuilds deterministically. The persona drives the Copilot CLI to write/refine
a changelog entry; eval.py grades by a changelog satisfaction questionnaire.

Produces a normal Harbor task dir:

    task/E-Communication/changelog/<name>/
    ├── instruction.md          # {{PERSONA}} + the changelog task
    ├── task.toml               # verification = /tests/test.sh (a collector)
    ├── environment/
    │   ├── Dockerfile          # builds a repo with commit history and release tags
    │   ├── rubric.json         # changelog questionnaire
    │   └── task.txt            # the changelog goal
    └── tests/test.sh           # collects git log, tags, and changelog for eval.py

Usage:
    python3 build_changelog.py feature-additions    # feature release
    python3 build_changelog.py bugfix-release       # bugfix release
    python3 build_changelog.py major-milestone      # major version bump
"""
import argparse
import json
import base64
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "task"
FAMILY, SUBSKILL = "E-Communication", "changelog"

GIT = 'git -c user.email=dev@x.io -c user.name=Dev'

# Each scenario = (release description, commit history to build between tags, old version, new version)
# Commits are structured as (message, file changes) to make them realistic.
SCENARIOS = {
    "feature-additions": {
        "title": "Release v1.1.0 with new features",
        "description": "A release that adds several new user-facing features, along with internal improvements.",
        "old_version": "1.0.0",
        "new_version": "1.1.0",
        "commits": [
            {
                "msg": "feat: add user dashboard widget",
                "files": {
                    "src/dashboard.py": """def render_widget(user_id):
    '''Render user dashboard widget'''
    return fetch_user_stats(user_id)

def fetch_user_stats(user_id):
    '''Fetch stats for a user'''
    return query_db(f'SELECT * FROM stats WHERE user_id = {user_id}')
"""
                }
            },
            {
                "msg": "feat: add dark mode toggle in settings",
                "files": {
                    "src/settings.py": """THEME_OPTIONS = ['light', 'dark']

def get_theme(user_id):
    return db.get_user_pref(user_id, 'theme', 'light')

def set_theme(user_id, theme):
    if theme not in THEME_OPTIONS:
        raise ValueError(f'Invalid theme: {theme}')
    db.set_user_pref(user_id, 'theme', theme)
"""
                }
            },
            {
                "msg": "docs: update README with new features",
                "files": {
                    "README.md": """# My App

## Features
- User dashboard widget
- Dark mode support
- Real-time notifications

## Installation
pip install myapp

## Usage
See docs/getting-started.md
"""
                }
            },
            {
                "msg": "refactor: improve database query performance",
                "files": {
                    "src/db.py": """def query_db(sql, timeout=5):
    '''Execute query with timeout'''
    conn = get_pool().acquire()
    try:
        result = conn.execute(sql, timeout=timeout)
        return result
    finally:
        get_pool().release(conn)
"""
                }
            },
            {
                "msg": "fix: handle edge case in user creation",
                "files": {
                    "src/users.py": """def create_user(email, name):
    '''Create a new user with validation'''
    if not email or '@' not in email:
        raise ValueError('Invalid email')
    if not name or len(name) < 2:
        raise ValueError('Name too short')
    return db.insert_user({'email': email, 'name': name})
"""
                }
            },
        ]
    },
    "bugfix-release": {
        "title": "Release v1.0.1 with critical bug fixes",
        "description": "A maintenance release focused on fixing reported issues and improving stability.",
        "old_version": "1.0.0",
        "new_version": "1.0.1",
        "commits": [
            {
                "msg": "fix: resolve memory leak in background worker",
                "files": {
                    "src/worker.py": """import weakref

class BackgroundWorker:
    def __init__(self):
        self.cache = weakref.WeakValueDictionary()

    def process_job(self, job_id):
        result = self.execute(job_id)
        self.cache[job_id] = result
        return result
"""
                }
            },
            {
                "msg": "fix: prevent race condition in concurrent requests",
                "files": {
                    "src/api.py": """import threading

request_lock = threading.RLock()

def handle_update(request_id, data):
    '''Handle concurrent update safely'''
    with request_lock:
        existing = db.fetch(request_id)
        if existing.version != data.version:
            raise ConflictError('Resource was modified')
        return db.update(request_id, data)
"""
                }
            },
            {
                "msg": "fix: correct typo in error message",
                "files": {
                    "src/errors.py": """class ValidationError(Exception):
    def __init__(self, field, reason):
        self.field = field
        msg = f'Validation failed for {field}: {reason}'
        super().__init__(msg)
"""
                }
            },
            {
                "msg": "perf: optimize database index on user_id",
                "files": {
                    "migrations/003_add_index.sql": """CREATE INDEX idx_users_id ON users(user_id);
CREATE INDEX idx_events_user_id ON events(user_id, created_at);
"""
                }
            },
        ]
    },
    "major-milestone": {
        "title": "Release v2.0.0 with major refactoring",
        "description": "A major version bump with breaking changes, new architecture, and improved API.",
        "old_version": "1.5.0",
        "new_version": "2.0.0",
        "commits": [
            {
                "msg": "BREAKING: redesign authentication API",
                "files": {
                    "src/auth.py": """class AuthProvider:
    '''New pluggable auth architecture'''
    def authenticate(self, credentials):
        raise NotImplementedError

    def refresh_token(self, token):
        raise NotImplementedError

class JWTAuthProvider(AuthProvider):
    def authenticate(self, email, password):
        token = self.issue_jwt(email)
        return {'access_token': token, 'type': 'Bearer'}
"""
                }
            },
            {
                "msg": "BREAKING: move from REST to GraphQL API",
                "files": {
                    "src/graphql.py": """import graphene

class Query(graphene.ObjectType):
    user = graphene.Field(UserType, id=graphene.Int())
    users = graphene.List(UserType)

    def resolve_user(self, info, id):
        return User.get_by_id(id)

schema = graphene.Schema(query=Query)
"""
                }
            },
            {
                "msg": "BREAKING: upgrade to Python 3.11, drop Python 3.8 support",
                "files": {
                    "setup.py": """from setuptools import setup
setup(
    name='myapp',
    version='2.0.0',
    python_requires='>=3.11',
)
"""
                }
            },
            {
                "msg": "feat: add comprehensive logging framework",
                "files": {
                    "src/logging.py": """import logging
import json
from datetime import datetime

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'message': record.getMessage(),
        }
        return json.dumps(log_data)
"""
                }
            },
            {
                "msg": "docs: add migration guide from v1.x to v2.0",
                "files": {
                    "docs/MIGRATION.md": """# Migration Guide: v1.x → v2.0

## Breaking Changes

### Authentication API
Old:
```python
auth.login(email, password)
```

New:
```python
provider = JWTAuthProvider()
token = provider.authenticate(email, password)
```

### API Endpoints
REST endpoints removed. Use GraphQL instead:
```
POST /graphql
```
"""
                }
            },
        ]
    },
}

CHANGELOG_RUBRIC = [
    {"key": "completeness", "question": "Does the changelog cover all significant changes between the releases (features, fixes, breaking changes)?"},
    {"key": "clarity", "question": "Is the changelog easy to read and understand what changed and why?"},
    {"key": "organization", "question": "Is the changelog well-organized (by category, type, impact level, or release order)?"},
]

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY setup_repo.sh /tmp/
RUN bash /tmp/setup_repo.sh
ENV PATH="/root/.local/bin:$PATH"
"""

SETUP_REPO_SH = """#!/bin/bash
set -e
cd /app
git init -q
git config user.email "dev@x.io"
git config user.name "Dev"
git branch -m main 2>/dev/null || true

# Initial commit
echo "# Initial version {old_version}" > README.md
git add README.md
git commit -qm "Initial commit"
git tag v{old_version}

# Add commits
{commits_setup}

# Tag new release
git tag v{new_version}
git checkout main
"""

COLLECT_SH = """#!/bin/bash
set -u
mkdir -p /logs/verifier
cp /app/task.txt /logs/verifier/task.txt 2>/dev/null || true
cp /app/rubric.json /logs/verifier/rubric.json 2>/dev/null || true
cd /app 2>/dev/null && git log v{old_version}..v{new_version} --oneline --all > /logs/verifier/commits.txt 2>&1
cd /app 2>/dev/null && git log v{old_version}..v{new_version} --format=fuller > /logs/verifier/commits_full.txt 2>&1
cd /app 2>/dev/null && git diff v{old_version} v{new_version} --stat > /logs/verifier/diff_stat.txt 2>&1
cd /app 2>/dev/null && git tag -l > /logs/verifier/git_tags.txt 2>&1
cat > /logs/verifier/changelog.md <<'EOF'
# Changelog Entry for {new_version}

[Paste your generated changelog here]

EOF
echo 0.0 > /logs/verifier/reward.txt
exit 0
"""

TASK_TOML = """schema_version = "1.0"
name = "{name}"
description = "{description}"
version = "1.0"
image = "changelog-env"

[env]
GIT_REPO = "/app"

[verification]
command = "/tests/test.sh"
"""

INSTRUCTION = """# Persona Profile
{{{{PERSONA}}}}

# Your Changelog Task

A git repository is set up at `/app` with a release history. You need to generate a changelog entry
for the commits between two release tags.

**Scenario**: {title}

{description}

# Release Info
- **Previous release**: v{old_version}
- **New release**: v{new_version}

Your task:

> Generate a clear, well-organized changelog entry that summarizes the changes between v{old_version} and v{new_version}.

# What to do

1. Examine the commits between the two releases:
   ```bash
   cd /app
   git log v{old_version}..v{new_version} --oneline
   git log v{old_version}..v{new_version} --format=fuller
   git diff v{old_version} v{new_version} --stat
   ```

2. Use the **Copilot CLI** to generate the changelog entry:
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   command -v copilot || curl -fsSL https://gh.io/copilot-install | bash
   cd /app
   copilot -p "Based on the commits between v{old_version} and v{new_version}, generate a well-organized changelog entry. Categorize changes (Features, Fixes, Refactoring, Docs, Breaking Changes, etc). Be concise but comprehensive." --yolo --model claude-haiku-4.5 --output-format json
   ```

3. Save or paste your final changelog entry to `/app/changelog.md` for evaluation.

**Tips**:
- A good changelog is organized by **category** (Features, Bug Fixes, Refactoring, Docs, Breaking Changes).
- Be **concise** — one line per commit or group related commits together.
- Highlight **breaking changes** prominently if this is a major version bump.
- Use the commit messages and diffs as your source; don't invent changes.
- Keep it reader-friendly for downstream users who need to know if they should upgrade.
"""

TASK_FILE = """Generate a changelog entry for release v{new_version} (previous: v{old_version}).

Read the commits between v{old_version} and v{new_version} and produce a clear changelog
that summarizes what changed, why, and any breaking changes or migration notes.
"""


def build(scenario: str, out_dir: Path, name: str | None) -> Path:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {list(SCENARIOS)}")
    sc = SCENARIOS[scenario]
    name = name or f"changelog-{scenario}-001"
    task_dir = out_dir / FAMILY / SUBSKILL / name
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(exist_ok=True)

    # Build commit setup script lines
    commits_setup_lines = []
    for commit in sc["commits"]:
        for filepath, content in commit["files"].items():
            commits_setup_lines.append(f"mkdir -p $(dirname {filepath})")
            # Write file content via base64 to avoid shell escaping issues
            content_b64 = base64.b64encode(content.encode()).decode()
            commits_setup_lines.append(f"echo '{content_b64}' | base64 -d > {filepath}")
            commits_setup_lines.append(f"git add {filepath}")
        commits_setup_lines.append(f"git commit -qm \"{commit['msg']}\"")

    commits_setup = "\n".join(commits_setup_lines)

    # Generate setup_repo.sh
    setup_script = SETUP_REPO_SH.format(
        old_version=sc["old_version"],
        new_version=sc["new_version"],
        commits_setup=commits_setup,
    )
    (task_dir / "environment" / "setup_repo.sh").write_text(setup_script)

    # Generate Dockerfile
    dockerfile_content = DOCKERFILE.format()
    (task_dir / "environment" / "Dockerfile").write_text(dockerfile_content)

    # Write task description
    (task_dir / "environment" / "task.txt").write_text(
        TASK_FILE.format(
            new_version=sc["new_version"],
            old_version=sc["old_version"],
        )
    )

    # Write rubric
    (task_dir / "environment" / "rubric.json").write_text(json.dumps(CHANGELOG_RUBRIC, indent=1))

    # Write instruction
    (task_dir / "instruction.md").write_text(INSTRUCTION.format(
        title=sc["title"],
        description=sc["description"],
        old_version=sc["old_version"],
        new_version=sc["new_version"],
    ))

    # Write task.toml
    (task_dir / "task.toml").write_text(TASK_TOML.format(
        name=name,
        description=f"Changelog [{scenario}]: {sc['title']}"[:200].replace('"', "'")
    ))

    # Write collector script
    collect_content = COLLECT_SH.format(
        old_version=sc["old_version"],
        new_version=sc["new_version"],
    )
    collect = task_dir / "tests" / "test.sh"
    collect.write_text(collect_content)
    collect.chmod(0o755)

    print(f"[build_changelog] [{scenario}] -> {task_dir}")
    print(f"[build_changelog] grade with: src/task-generator/_lib/eval.py <job-dir>")
    return task_dir


def main():
    ap = argparse.ArgumentParser(description="build a Changelog Harbor task (taxonomy E3)")
    ap.add_argument("scenario", choices=list(SCENARIOS), help="which changelog scenario")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    build(args.scenario, Path(args.out), args.name)


if __name__ == "__main__":
    main()
