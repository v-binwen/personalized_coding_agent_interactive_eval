# SWE-bench Verified Local Validation Plan

Goal: use SWE-bench Verified as the source pool for persona-conditioned user-simulation evaluation, without treating this project as a full benchmark run.

## Local Strategy

1. Download the raw SWE-bench Verified tasks locally.
   - Current local source: `src/harbor/swebench-verified-raw/swe-bench-verified`
   - Current task count: `500`

2. Do static filtering before Docker execution.
   - Selector: `src/scripts/select_swebench_verified_candidates.py`
   - Output: `paper_material/swebench_verified_candidate_cases.md`
   - Output: `paper_material/swebench_verified_candidate_cases.json`
   - This scans issue text, repo family, verifier config size, and likely user-visible behavior.
   - The main selection score is `feasibility_score + ux_gap_score`.
   - `ux_gap_score` prioritizes cases where factual task success and user experience rating may diverge.
   - `infra_risk_score` is recorded for laptop validation planning, not for rejecting research-worthy cases.
   - It does not use the oracle solution patch as a filtering signal.

3. Prefer the balanced shortlist for planning.
   - The raw top-ranked cases are Django-heavy because SWE-bench Verified itself is Django-heavy.
   - The balanced shortlist keeps case diversity across Django, SymPy, pytest, scikit-learn, Sphinx, matplotlib, requests, and pylint.
   - For local execution, use the separate laptop validation order, which reorders the balanced shortlist by validation convenience.

4. Validate candidate tasks lazily.
   - Do not pre-pull all 500 Docker images on a laptop.
   - Run only one candidate, or a very small batch, with `--n-concurrent 1`.
   - Use both Python package mirror env vars because some verifiers use `uv` and some use `pip`.

5. Adapt only validated candidates.
   - Keep task and persona decoupled.
   - Use the original SWE-bench issue as the task seed.
   - Let the simulated user observe human-visible agent output and diff, then interject using the selected persona's preferences.
   - Let the same simulator produce the final experience evaluation and persona-conditioned rubric.

## Recommended Raw Validation Command

```bash
harbor run --path src/harbor/swebench-verified-raw/swe-bench-verified/<task_id> \
  --jobs-dir data/jobs \
  --job-name swebench-raw-<task_id>-oracle-<date> \
  --n-concurrent 1 \
  --agent oracle \
  --verifier-env UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
  --verifier-env PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
  --yes
```

## Current Conclusion

The overall logic is sound. The laptop is not a good place for full 500-task execution because that requires many large Docker images and long verifier runs. Local work should focus on selecting and validating a small candidate set, then moving successful cases into the persona-conditioned interaction pipeline.
