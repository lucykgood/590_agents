---
title: Testing a Specialized Reviewer in Slaygent
---

COMP 590H Final Project · Fall 2026

## Question and hypothesis

Does one specialized reviewer pass help Slaygent catch and fix missed requirements on small Python repository tasks, and what does it cost in time and tokens?

Slaygent can edit files and run shell commands, then decide when its work is ready. I expected a second model call focused on review to catch mistakes the coder overlooked and give it a chance to fix them. My target was a 20-percentage-point gain in task pass rate. I expected the extra review and revision to increase runtime and token usage.

## Research motivation

Wei et al. describe how multi-agent systems for software engineering assign distinct roles for implementation and verification. Their discussion points to ChatDev, where Qian et al. use a reviewer–programmer exchange for code review and a separate phase for system testing. I adapted the review exchange to Slaygent as one read-only review followed by one chance to revise. [Wei et al., §5.1.2](https://arxiv.org/html/2601.12538v1) · [Qian et al., §§3–4](https://aclanthology.org/2024.acl-long.810/)

## Method

I ran the original and reviewer versions once on the same ten Harbor tasks using `gpt-5.6-luna`. The set covered small Python fixes, changes that had to preserve existing behavior, and Git workflows involving Python files. I chose the tasks before the baseline run and used separate development tasks to check the harness. A submission passed when it satisfied the task's automated verifier. This measure fit the small repositories because their expected behavior could be checked directly.

Both versions gave the coder up to ten model requests for its first draft. The reviewer version then sent the task instructions, the coder's summary, and a snapshot of the task files to a fresh instance of the same model. The reviewer had no shell tools. The coder received its feedback and had up to three model requests in one revision phase. Both runs used identical per-task timeouts of 120 seconds for eight tasks and 180 seconds for the two Git tasks. I measured actual input and output tokens across all phases and used Harbor's agent execution timestamps for runtime. [Run commands and revisions](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/README.md#slaygent-reviewer-experiment) · [Reviewer implementation](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/src/agents590/lucykgood_slaygent/__init__.py)

## Results

| Metric | Original Slaygent | With reviewer |
| --- | ---: | ---: |
| Tasks passed | 9/10 | 9/10 |
| Median agent runtime | 6.88 s | 11.06 s |
| Total input and output tokens | 22,263 | 37,654 |

The pass rate stayed at 90%. Median runtime increased by 4.18 seconds, and the reviewer workflow used 69% more tokens. The original target was a gain of 20 percentage points. Once the baseline reached 90%, the largest possible gain on this set was 10 points.

One task improved and one regressed across runs. The original Slaygent missed the rename from `raw_text` to `rawText`. In the reviewer run, the coder had already done the rename before the reviewer saw the draft. The regression was a Git rebase task with a dirty working tree. [Per-task results](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/reviewer-comparison.csv)

## What the trace taught me

On the rebase task, the coder imported `calculator.py` to check the four calculator functions. The import created an untracked `__pycache__/` directory. The reviewer checked the source snapshot and reported no actionable issue. The verifier then failed the submission because `git status --porcelain` returned `?? __pycache__/`. The verifier expected a clean working tree, while the task instructions asked for a completed rebase and the right branch without explicitly requiring a clean tree. [Rebase trace excerpt](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/reviewer-rebase-trace.txt)

I replayed the same failed draft with the same reviewer prompt and model. I ran three calls with the original evidence and three with the final Git status added. The reviewer flagged the untracked directory in **0 of 3** calls without the status and **1 of 3** calls with it. In another call, it saw the status line but focused on whether that line could prove which branch was checked out. The replay kept the task wording fixed. An explicit clean-tree instruction is a separate change I could test. [Follow-up inputs and responses](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/reviewer-git-status-followup.json)

## Limitations and next step

One run per version on ten tasks with one model leaves room for variation in the coder's first draft. The comparison measures the combined effect of adding a reviewer and a revision opportunity. The follow-up was selected after seeing the results and measured detection on one saved draft. It ended at the reviewer response, so I did not measure whether revision would then pass the verifier.

A next experiment would use fresh tasks with explicit requirements for repository state and compare reviews of the same saved draft with and without observations such as Git status. I would score both whether the reviewer catches the defect and whether one revision fixes it. [Project repository](https://github.com/lucykgood/590_agents/tree/slaygent-reviewer)
