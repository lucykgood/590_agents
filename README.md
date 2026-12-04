# 590 agents

Standalone Python 3.12 CLI agents for COMP 590. Each implementation lives in its
own package under `src/agents590/`; all share one CLI and typed interface. This
project owns model configuration and agent logic. The sibling `evals/` project
owns Harbor tasks and adapters. Harbor is not a dependency of this package.

## Setup and usage

```sh
uv sync --locked
uv run agents590 --list
uv run agents590 krisj_echo -i "Hello from the CLI"
uv run python -m agents590 krisj_echo --instruction "The same shared entry point"
```

`-i` / `--instruction` passes one instruction. `--cwd` selects an existing working
directory, `--model` overrides the agent's model, and `--env-file` explicitly loads
configuration without overriding variables already exported in the shell.

The `krisj_echo` agent returns the instruction without tools or API requests. The
`krisj_starter` agent is the migrated course scaffold: its model/tool loop intentionally
raises `NotImplementedError` until implemented. Its settings already support
per-run model overrides through `RunContext.model`.

For use outside this checkout:

```sh
uv tool install --editable /absolute/path/to/590_agents
agents590 krisj_echo -i "An instruction from another project"
```

Changes to implementation source are picked up by new invocations. Reinstall or
run `uv sync` after changing entry-point registrations in `pyproject.toml`.

## Add an agent

1. Create a package such as `src/agents590/lucykgood_slaygent/`.
2. Implement a no-argument class with `async run(instruction: str, context:
   RunContext) -> str`. Honor `context.cwd` when executing tools and use
   `context.model` for the explicit model override.
3. Register `lucykgood_slaygent = "agents590.lucykgood_slaygent:MyAgent"` under
   `[project.entry-points."agents590.agents"]`, then run `uv sync`.
4. Add pytest tests and run `make check` and `make test`.

`agents590 lucykgood_slaygent -i "..."` and `python -m agents590 lucykgood_slaygent -i "..."`
then use the same implementation. Entry points also allow separately installed
packages to register additional agents. Duplicate names produce an error.

## UNC Azure configuration

```sh
cp .env.example .env
# Fill in your UNC subscription key and an enabled deployment alias.
uv run agents590 krisj_starter --env-file .env --model openai/YOUR_DEPLOYMENT -i "..."
```

The coding loop remains a scaffold. To explicitly make one billable connectivity
request through the migrated smoke command, run `make smoke`.

| Setting | Azure alias (takes precedence) | Meaning |
| --- | --- | --- |
| `OPENAI_API_KEY` | `AZURE_OPENAI_API_KEY` | UNC subscription key |
| `OPENAI_MODEL` | `AZURE_OPENAI_DEPLOYMENT` | Default deployment alias |
| `OPENAI_ENDPOINT` | `AZURE_OPENAI_ENDPOINT` | HTTPS origin; defaults to `https://azureaiapi.cloud.unc.edu` |

The explicit `--model` wins over environment defaults. The provider removes an
optional `openai/` prefix, preserves the deployment alias, and sends standard
OpenAI SDK requests to the UNC `/openai/v1/` gateway with bearer authentication.
Requests use `store=False` and `background=False`. Blank explicit settings fail;
public OpenAI endpoints are rejected. `OPENAI_BASE_URL` is ignored because the
client sets its base URL explicitly. Keep `.env` private; it is excluded from
Git and built wheels.

This configuration was migrated from `evals/src/coding_agent/provider.py`, whose
UNC routing was checked against LearnWithAI revision
`5c239db1b27abdb28c1969fbb1046ee0d700ea53`. Tests use mocked HTTP transports.

## Development

```sh
make check  # Ruff lint/format and Pyright static type checking
make test   # pytest, with no live model requests
```

VS Code recommends Python, Pylance, and Ruff. Pylance and the Pyright CLI share
the strict `[tool.pyright]` configuration in `pyproject.toml`; VS Code uses
`.venv/bin/python`. Python source is annotated and the distribution includes
`py.typed`. `make clean` removes generated caches and build output while keeping
the virtual environment and `.env`.

## Evaluate through Harbor

The sibling `evals/` repository supplies the generic installed-agent adapter:

```sh
cd ../evals
make agent AGENT=krisj_echo
make agent AGENT=lucykgood_slaygent MODEL=openai/YOUR_DEPLOYMENT ENV_FILE=../590_agents/.env
```

The second command requires that agent to be registered and implemented and may
make billable model requests. The adapter uploads a source snapshot containing
the package metadata, README, and `src/`, installs its locked runtime dependencies in an isolated sandbox
virtual environment, and invokes `python -m agents590 <agent> -i <instruction>`.
Credentials are read from the explicit environment file on the host and passed
as process environment values; the file itself is not uploaded. New agents need
no new Harbor adapter.

## Slaygent reviewer experiment

For my final project, I explored whether introducing a specialized reviewer
into Slaygent would improve its performance on small programming tasks.
I compared the original implementation of Slaygent with a modified version
in which a reviewer evaluates the coder's initial solution and provides
feedback for revision.

### Reproducing the experiment
- Baseline revision: `115dfcb34e2f9f06af8d8506cf50dad5e26602e0`
- Reviewer branch: `slaygent-reviewer`
- `agent_evals` revision: `5213e9b35284f18a83ce5023fb1849087b8b3e84`
- Harbor version: `0.24.0`
- Model: `gpt-5.6-luna`

Start Docker Desktop and configure your UNC credentials in the local `.env`.

From the root of `590_agents`, on the baseline revision, run:

```sh
TASKS='lucykgood_parse_numbers yitsui_add-input-validation leoa_snake-to-camel yewons_update_resource_path annabel9_remove_trailing_whitespace lucykgood_default_param calebhan_module_docstring kgbro_code_docstrings lucasdmo_feature_merge lucasdmo_rebase_conflicts'

make -C ../agent_evals agent AGENT=lucykgood_slaygent TASKS="$TASKS" \
  MODEL=openai/gpt-5.6-luna ENV_FILE=../590_agents/.env \
  ARGS='--ae AGENTS590_ATIF_PATH=/logs/agent/trajectory.json'
```

After the baseline job finishes, switch the agent checkout to
`slaygent-reviewer` and run this in the same shell with the same `TASKS`:

```sh
make -C ../agent_evals agent AGENT=lucykgood_slaygent TASKS="$TASKS" \
  MODEL=openai/gpt-5.6-luna ENV_FILE=../590_agents/.env \
  ARGS='--ae AGENTS590_ATIF_PATH=/logs/agent/trajectory.json --ae AGENTS590_SLAYGENT_REVIEW=1'
```
 
### Evaluation
Both versions were given up to ten model requests to complete an initial
solution. The reviewer version added one read-only review request and up
to three additional requests for revision. Rather than imposing a fixed
token budget, I used identical time limits for both versions: 120 seconds
for eight tasks and 180 seconds for the two Git tasks. I measured task success using Harbor's automated verifiers, runtime using
Harbor's agent execution timestamps, and total input and output tokens
across all phases.

### Results
Both versions passed nine of the ten tasks. Introducing the reviewer
increased median runtime from 6.88 to 11.06 seconds and total token
consumption by approximately 69%. Further investigation of a failed Git task led me to explore how the
information available to the reviewer affects its ability to identify
mistakes.

### Supporting materials:
- [comparison CSV:](reviewer-comparison.csv) Per-task rewards, runtimes, token totals, and trial paths relative to `agent_evals/jobs/`. 
- [Rebase trace excerpt:](reviewer-rebase-trace.txt) Execution trace from the failed Git rebase task.
- [Git-status follow-up:](reviewer-git-status-followup.json) Fixed-draft inputs, six reviewer responses, and scores.
