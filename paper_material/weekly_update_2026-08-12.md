# Weekly Update: Persona-Conditioned Code Agent Evaluation

## Goal

- Build an evaluation pipeline for coding agents focused on **personalized user experience**, not benchmark ranking.
- Evaluate whether a code agent gives a satisfying experience to different simulated users, even when the final code is correct.
- Keep **tasks** and **personas** decoupled:
  - tasks define the coding problem and objective verifier;
  - personas define user background, preferences, trust, expertise, and interaction style.

## What We Have Done

- Defined the core evaluation pipeline:
  - task + persona
  - simulated user opens the interaction
  - code agent works on the task
  - simulated user observes visible agent output and diff
  - simulated user can interject
  - task verifier checks correctness
  - same simulated user judges satisfaction

- Implemented the simulated-user loop:
  - persona-conditioned opening message
  - mid-interaction user feedback
  - final satisfaction judge
  - evolving persona-specific rubric
  - human-visible observation only

- Validated the full chain on early cases:
  - first with small benchmark-style tasks,
  - then with the SymPy Morse-code case,
  - confirmed that correct solutions can still receive different satisfaction scores across personas.

- Integrated real task pools:
  - downloaded 500 SWE-bench Verified tasks,
  - downloaded 113 DeepSWE tasks,
  - adopted lazy local validation because full Docker validation is too heavy on the laptop.

- Redesigned task selection:
  - removed oracle patch size as a selection signal,
  - focused on feasibility and user-experience gap,
  - prioritized tasks where correctness and user satisfaction may diverge.

- Built task-persona matching:
  - matched personas based on who is likely to encounter the task at work,
  - down-weighted evaluator-only traits such as low trust or strict testing preference,
  - generated full task-persona matching artifacts.

- Added top-200 rule-based persona recall:
  - scanned 100,000 personas,
  - produced 200 candidate personas per task,
  - covered 613 total tasks from SWE-bench Verified + DeepSWE.

- Added LLM verification for persona-task fit:
  - implemented `gpt-5.6-sol` verifier through CAPI Responses API,
  - verifier checks whether a persona would realistically encounter/request/own the task at work,
  - verifier can return no match if none of the 200 candidates are suitable.

- Confirmed a working sample:
  - task: `httpx-multipart-response-parsing`,
  - input: 200 recalled personas,
  - output: 5 verified realistic personas,
  - model: `responses:gpt-5.6-sol`.

## Current Artifacts

- Rule-based top-200 recall:
  - `paper_material/task_persona_pair_recall_top200.json`
  - `paper_material/task_persona_pair_recall_top200.csv`
  - `paper_material/task_persona_pair_recall_top200.md`

- Sample verified output:
  - `paper_material/task_persona_pair_verified_sample_responses_gpt56.json`
  - `paper_material/task_persona_pair_verified_sample_responses_gpt56.md`

- Progress and prompt materials:
  - `paper_material/project_progress_summary.md`
  - `paper_material/important_prompts.md`

## Current Status

- End-to-end evaluation design is in place.
- Simulated user and satisfaction judge are persona-conditioned.
- Actual interaction runs will continue to use `claude-code` as the simulated-user harness.
- Simulator model for actual runs: `claude-opus-4-8`.
- The simulated user will drive the real GitHub Copilot CLI through CAPI as the code agent.
- SWE-bench Verified and DeepSWE task pools are locally available.
- Rule-based task-persona recall works for all 613 tasks.
- `gpt-5.6-sol` Responses API verifier works on a sample task.
- Next work is scaling the verifier and selecting the first experimental batch.

## Next Steps

- Run `gpt-5.6-sol` verifier on a larger batch:
  - start with 20-50 tasks,
  - inspect how often no suitable persona is returned.

- Manually audit verifier quality:
  - web/framework tasks,
  - security/tooling tasks,
  - testing-tool tasks,
  - data/math tasks,
  - DeepSWE long-horizon tasks.

- Select the first experiment batch:
  - realistic task-persona fit,
  - feasible local verifier,
  - high potential for correctness vs. satisfaction gap.

- Run full interactions with code agents:
  - same task,
  - different personas,
  - different code agents.

- Analyze results:
  - correctness pass/fail,
  - satisfaction score,
  - persona-specific rubric,
  - user interjections,
  - agent explanation and evidence quality.

- Prepare presentation-ready examples:
  - correct code but different satisfaction across personas,
  - clear trajectory showing why personalized UX evaluation matters.
