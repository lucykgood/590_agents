---
title: Testing a Specialized Reviewer in Slaygent
---

COMP 590H Final Project · Fall 2026

## Research question and hypothesis

Does introducing a specialized reviewer subagent improve Slaygent's ability to catch and correct mistakes on small programming tasks? If so, what additional costs does it introduce in terms of runtime and token usage?

In its original implementation, Slaygent is able to edit files, execute shell commands, and ultimately determine when it has sufficiently completed a task. I was curious whether separating the responsibilities of writing and reveiwing code would allow the agent to catch mistakes that it might otherwise overlook. 

My initial hypothesis was that introducing a reviewer would improve the task pass rate by 20 percentage points. I anticipated, however, that this improvement would come at the expense of additional time and token consumption.

## Research motivation

One of the aspects of multi-agent systems that I found particularly interesting in Wei et al.'s paper was the assignment of specialized roles to individual agents. In their discussion of multi-agent systems for software engineering, the authors reference ChatDev, a system developed by Qian et al. in which separate agents assume responsibilites such as programming, code review, and testing. 

I wanted to explore this idea on a much smaller scale. Rather than developing an entirely new multi-agent system, I introduced a specialized reviewer into my existing coding agent, Slaygent. The reviewer is responsible for identifyiing potential issues with the coder's work but cannot make changes itself. Instead, its feedback is passed to the original coding agent, which is given an opportuntiy to revise its solution. [Wei et al., §5.1.2](https://arxiv.org/html/2601.12538v1) · [Qian et al., §§3–4](https://aclanthology.org/2024.acl-long.810/)

## Experimental design

I evaluated both versions of Slaygent on the same ten tasks from our course's Harbor evaluation repository using the `gpt-5.6-luna` model. I selected these tasks before running the baseline experiment and used a separate set of tasks during development. The selected tasks varied in nature, ranging from relatively simple Python modifications to Git operations involving Python repositories.

Both versions of Slaygent were given up to ten model requests to complete an initial solution. In the reviewer version, the original task instructions, a summary of the coder's work, and a snapshot of the task files were then passed to a fresh instance of the same model. The reviewer did not have access to shell tools and was therefore limited to evaluating the information it received. Its feedback was passed back to the coding agent, which was given up to three additional model requests to make revisions. 

I initially intended to constrain both versions of the agent to a fixed token budget. In practice, I instead used identical time constraints for both versions: 120 seconds for eight of the tasks and 180 seconds for the two Git tasks. This allowed me to measure the additional token consumption associated with introducing the reviewer while still requiring both agents to complete each task within the same amount of time.

I evaluated the two versions using three metrics:
- *Task pass rate:* Whether the agent's final submission satisfied the automated Harbor verifier.
- *Runtime* The amount of time spent executing the agent, as recorded by Harbor.
- *Token usage* The total number of input and output tokens consumed across all stages of the agent's execution.

[Run commands and revisions](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/README.md#slaygent-reviewer-experiment) · [Reviewer implementation](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/src/agents590/lucykgood_slaygent/__init__.py)

## Results

| Metric | Original Slaygent | With reviewer |
| --- | ---: | ---: |
| Tasks passed | 9/10 | 9/10 |
| Median agent runtime | 6.88 s | 11.06 s |
| Total input and output tokens | 22,263 | 37,654 |

Introducing the reviewer did not improve Slaygent's overall pass rate. Both versions successfully completed nine of the ten tasks. As anticipated, however, the reviewer version was more expensive to run. Its median runtime increased by 4.18 seconds, and it consumed approximately 69% more tokens.

One issue with my initial hypothesis became apparent after running the baseline experiment. Because the original Slaygent achieved a pass rate of 90%, there was considerably less room for improvement than I had anticipated. A 20-percentage-point improvement was no longer possible on this particular set of tasks.

Although the overall pass rate remained the same, the two versions did not fail the same task. The original Slaygent failed to rename a variable from `raw_text` to `rawText`. While the reviewer version successfully completed this task, an examination of its execution trace revealed that the coder had already made the correct change before the reviewer became involved. I therefore cannot attribute this improvement to the introduction of the reviewer. 

The reviewer version instead failed a Git rebase task, so I chose to investigate it further.

[Per-task results](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/reviewer-comparison.csv)

## Investigating the reviewer's failure

While completing the Git rebase task, Slaygent imported `calculator.py` to verify the functionality of the four calculator functions. In doing so, it unintentionally created an untracked `__pycache__/` directory. 

The reviewer examined the snapshot of the task files and did not identify any issues that required revision. Although the calculator functions worked correctly, the automated verifier failed the submission because the Git working tree was not clean.

There were two aspects of this failure that I found interesting. First, the reviewer was expected to evaluate the coder's work without having access to all of the information available to the coder. Second, the task instructions did not explicitly state that the working tree needed to be clean, even though this was a requirement of the verifier.

I was curious whether simply providing the reviewer with more information about the state of the repository would allow it to identify the issue. To investigate this, I took the same failed draft and ran the reviewer six additional times. In three of these runs, I provided the reviewer with the original information. In the remaining three, I also provided the output of the final git status command. The model, reviewer prompt, task instructions, and draft remained the same.

| Information available to reviewer | Untracked directory flagged |
| --------------------------------- | --------------------------: |
| Original information              |                         0/3 |
| Original information + Git status |                         1/3 |

Without the additional information, the reviewer never flagged the untracked directory. With access to the Git status, it identified the issue in one of the three runs. In another run, the reviewer acknowledged the status output but focused instead on whether it provided sufficient evidence that the correct branch was checked out.

What I found interesting about this result was that giving the reviewer access to relevant information did not necessarily mean that it would recognize the significance of that information. While the additional context appeared to help in one instance, it did not consistently lead the reviewer to identify the defect.

 [Rebase trace excerpt](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/reviewer-rebase-trace.txt) [Follow-up inputs and responses](https://github.com/lucykgood/590_agents/blob/slaygent-reviewer/reviewer-git-status-followup.json)

## Limitations and future work

One of the most significant limitations of my experiment is that I only evaluated each version of Slaygent once on a relatively small set of tasks. Because the initial solutions were generated independently, it is difficult to distinguish the effects of introducing a reviewer from the natural variability in the coding agent's responses. Additionally, because the reviewer version was given extra model requests for revision, the experiment does not isolate the benefits of specialization from those of additional opportunities to reason.

My follow-up experiment addressed some of this variability by evaluating the reviewer on the same initial solution. However, I selected this particular case after observing the results, and six review calls on one draft are not sufficient to draw a broader conclusion. I also only evaluated whether the reviewer identified the issue, not whether its feedback would have enabled the coder to successfully resolve it.

If I were to continue this project, I would be interested in exploring how the information made available to a reviewer affects its ability to perform its assigned role. I would use a new set of tasks with more explicit requirements concerning repository state, generate a set of initial solutions, and evaluate reviewers on those same solutions with varying levels of access to relevant information. I would measure both their ability to identify mistakes and the coding agent's ability to correct those mistakes in response to their feedback.

Ultimately, while introducing a specialized reviewer did not improve Slaygent's overall performance in this experiment, it raised a more specific question for me about the design of multi-agent systems: to what extent does the effectiveness of assigning an agent a specialized role depend on the information we make available to it?

[Project repository](https://github.com/lucykgood/590_agents/tree/slaygent-reviewer)
