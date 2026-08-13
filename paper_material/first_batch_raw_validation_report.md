# First-Batch Raw Validation Report

Date: 2026-08-11

## Goal

Run the first selected SWE-bench Verified cases through the raw oracle/verifier path before adapting them into persona-conditioned interaction tasks.

This run only checks whether each raw task/verifier is locally usable. It does not run the full simulated-user/code-agent interaction pipeline yet.

## Planned First Batch

```text
django__django-11790
django__django-16612
django__django-16899
sympy__sympy-21930
pytest-dev__pytest-7571
pylint-dev__pylint-4661
```

## Results

| Task | UX Theme | Raw Oracle Result | Runtime | Status | Notes |
|---|---|---:|---:|---|---|
| `django__django-11790` | Form HTML attribute / rendering detail | `1.0` | `1m42s` | Usable | Raw verifier passed. This is ready for interaction-task adaptation. |
| `django__django-16612` | Redirect/query-string workflow continuity | N/A | `28s` | Blocked by raw verifier setup | Verifier failed before reward generation. `git checkout 55bcbd8... tests/admin_views/tests.py` failed because the commit is missing in `/testbed`. |
| `django__django-16899` | Error message quality | N/A | `25s` | Blocked by raw verifier setup | Same failure mode. `git checkout d3d1734... tests/admin_checks/tests.py` failed because the commit is missing in `/testbed`. |
| `sympy__sympy-21930` | LaTeX/math rendering correctness | `1.0` | `3m53s` | Usable | Raw verifier passed. This is a strong non-Django candidate for interaction-task adaptation. |
| `pytest-dev__pytest-7571` | Logging fixture isolation / developer experience | N/A | `2m03s` | Needs rerun after Docker recovery | Core verifier stdout shows `15 passed`, but the verifier parser failed writing `/logs/verifier/report.json` with `Input/output error`, likely caused by local Docker disk state. |
| `pylint-dev__pylint-4661` | Developer environment cleanliness / XDG behavior | N/A | `2s` | Blocked by Docker state | Docker failed during environment build: `failed to create lease: read-only file system`. The verifier did not start. |

## Job Paths

```text
data/jobs/swebench-firstbatch-django-11790-oracle-20260811
data/jobs/swebench-firstbatch-django-16612-oracle-20260811
data/jobs/swebench-firstbatch-django-16899-oracle-20260811
data/jobs/swebench-firstbatch-sympy-21930-oracle-20260811
data/jobs/swebench-firstbatch-pytest-7571-oracle-20260811
data/jobs/swebench-firstbatch-pylint-4661-oracle-20260811
```

## Environment Notes

The local machine ran out of disk during the pytest case:

```text
OSError: [Errno 28] No space left on device
```

After cleanup, Docker still reported read-only filesystem errors when trying to remove additional images:

```text
read-only file system
```

Cleanup performed:

- Removed unused pre-pulled Astropy SWE-bench Docker images.
- Removed one unused anonymous Docker volume with `0` links and about `8.4GB` Docker-reported size.

Post-cleanup host free space eventually recovered to about:

```text
9.4GiB
```

However, Docker continued to report read-only filesystem errors, so Docker Desktop likely needs to be restarted before additional Harbor runs.

## Interpretation

The first batch produced two immediately usable cases:

```text
django__django-11790
sympy__sympy-21930
```

`pytest-dev__pytest-7571` is likely also usable, because the verifier stdout reached `15 passed`; however, it should be rerun after Docker Desktop is restarted and more disk is available.

The two Django cases below remain good UX-gap candidates, but their raw verifier scripts need investigation before local adaptation:

```text
django__django-16612
django__django-16899
```

Both failed because the verifier tried to `git checkout` commits that were not present in `/testbed`.

`pylint-dev__pylint-4661` remains a good UX-gap candidate, but it needs a rerun after Docker recovers.

## Recommended Next Step

Use the two confirmed passing cases first:

```text
django__django-11790
sympy__sympy-21930
```

Then recover Docker and rerun:

```text
pytest-dev__pytest-7571
pylint-dev__pylint-4661
```

For `django__django-16612` and `django__django-16899`, inspect the raw verifier scripts and image commit history before adapting them.
