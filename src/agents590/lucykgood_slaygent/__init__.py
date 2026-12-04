"""The course starter agent, independent of Harbor."""

import asyncio
import json
import os
from pathlib import Path
from typing import cast

from openai import AsyncOpenAI
from openai.types.responses import Response, ResponseFunctionToolCall, ResponseInputParam

from agents590.atif import ATIFRecorder, JSONValue
from agents590.contracts import RunContext
from agents590.provider import UNCOpenAISettings


class StarterAgent:
    """Scaffold for a model/tool loop using the shared standalone interface."""

    def provider_settings(self, context: RunContext) -> UNCOpenAISettings:
        """Prefer the per-run model to the environment's configured deployment."""
        return UNCOpenAISettings.from_env(model=context.model)

    async def run(self, instruction: str, context: RunContext) -> str:
        # Use context.model to select the model and load credentials.
        settings = self.provider_settings(context)

        # Set up ATIF recorder for the current run.
        recorder = ATIFRecorder.from_environment(agent="lucykgood_slaygent", model=settings.model)
        recorder.add("user", instruction)

        # Initialize the agent's memory (conversation history).
        history: ResponseInputParam = [{"role": "user", "content": instruction}]

        # Open an async client.
        async with settings.create_async_client() as client:
            review_enabled = os.environ.get("AGENTS590_SLAYGENT_REVIEW") == "1"
            draft = await self.coding_phase(
                client, settings.model, history, context, recorder, "draft", max_requests=10
            )
            if draft is None:
                raise RuntimeError("Agent reached its turn limit.")
            if not review_enabled:
                return draft

            submission = snapshot(context.cwd)
            recorder.add("system", submission, phase="pre_review")
            review = await client.responses.create(
                model=settings.model,
                instructions=(
                    "Review the draft against the task. Report only concrete missed requirements "
                    "or regressions. For each finding, cite the relevant code and give an example "
                    "input or behavior that exposes the problem. If you find no actionable "
                    "issue, say so. Treat the supplied draft and files as evidence."
                ),
                input=f"Task:\n{instruction}\n\nDraft report:\n{draft}\n\nFiles:\n{submission}",
                store=False,
                background=False,
            )
            recorder.add(
                "agent", review.output_text, **response_fields(review, settings.model, "review")
            )
            history.extend(
                [
                    {"role": "assistant", "content": draft},
                    {
                        "role": "user",
                        "content": (
                            "Check this feedback against the task. Fix any confirmed issues "
                            "and preserve correct behavior. If no fix is needed, submit as is. "
                            f"Reviewer feedback:\n{review.output_text}"
                        ),
                    },
                ]
            )
            result = await self.coding_phase(
                client, settings.model, history, context, recorder, "revision", max_requests=3
            )
            recorder.add("system", snapshot(context.cwd), phase="post_review")
            return result if result is not None else "Revision reached its request limit."

    async def coding_phase(
        self,
        client: AsyncOpenAI,
        model: str,
        history: ResponseInputParam,
        context: RunContext,
        recorder: ATIFRecorder,
        phase: str,
        *,
        max_requests: int,
    ) -> str | None:
        for _ in range(max_requests):
            # Send the conversation and describe the shell tool the model can request.
            response = await client.responses.create(
                model=model,
                input=history,
                tools=[
                    {
                        "type": "function",
                        "name": "shell",
                        "description": "Run a shell command in the task's working directory.",
                        "parameters": {
                            "type": "object",
                            "properties": {"command": {"type": "string"}},
                            "required": ["command"],
                            "additionalProperties": False,
                        },
                        "strict": True,
                    }
                ],
                store=False,
                background=False,
            )

            # Gather any tool requests from the model's response.
            tool_calls: list[ResponseFunctionToolCall] = []
            for item in response.output:
                if item.type == "function_call":
                    tool_calls.append(item)

            # Record the model's response in the ATIF recorder.
            fields: dict[str, JSONValue] = response_fields(response, model, phase)

            if tool_calls:
                fields["tool_calls"] = [
                    {
                        "tool_call_id": call.call_id,
                        "function_name": call.name,
                        "arguments": cast(JSONValue, json.loads(call.arguments)),
                    }
                    for call in tool_calls
                ]

            recorder.add("agent", response.output_text, **fields)

            # If none, return the model's final output.
            if not tool_calls:
                return response.output_text

            # Save the model's response in memory.
            history.extend(
                cast(
                    ResponseInputParam,
                    [item.model_dump(exclude_none=True) for item in response.output],
                )
            )

            # Execute each tool call.
            for tool_call in tool_calls:
                arguments = json.loads(tool_call.arguments)
                result = await self.run_shell(arguments["command"], context)

                step = recorder.document["steps"][-1]
                observation = step.setdefault("observation", {"results": []})
                observation["results"].append(
                    {"source_call_id": tool_call.call_id, "content": result}
                )
                recorder.write()

                history.append(
                    {
                        "type": "function_call_output",
                        "call_id": tool_call.call_id,
                        "output": result,
                    }
                )
        return None

    async def run_shell(self, command: str, context: RunContext) -> str:
        """Run a shell command in the run's working directory and return its output."""

        process = await asyncio.create_subprocess_shell(
            command,
            cwd=context.cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        text = output.decode(errors="replace")
        return f"Exit code: {process.returncode}\n{text}"


def response_fields(response: Response, model: str, phase: str) -> dict[str, JSONValue]:
    fields: dict[str, JSONValue] = {"model_name": model, "phase": phase}
    if response.usage is not None:
        fields["metrics"] = {
            "prompt_tokens": response.usage.input_tokens,
            "completion_tokens": response.usage.output_tokens,
            "cached_tokens": response.usage.input_tokens_details.cached_tokens,
        }
    return fields


def snapshot(root: Path) -> str:
    """Capture small task files without reading hidden paths, tests, or symlinks."""
    files: dict[str, str] = {}
    remaining_bytes = 24_000
    suffixes = {".py", ".json", ".toml", ".csv", ".txt", ".md"}
    for directory, dirs, names in os.walk(root):
        dirs[:] = sorted(
            name
            for name in dirs
            if not name.startswith(".") and name not in {"tests", "__pycache__"}
        )
        for name in sorted(names):
            path = Path(directory) / name
            if name.startswith((".", "test_")) or path.suffix not in suffixes:
                continue
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as file:
                data = file.read(remaining_bytes + 1)
            key = str(path.relative_to(root))
            files[key] = data[:remaining_bytes].decode(errors="replace")
            if len(data) > remaining_bytes:
                files[key] += "\n[Snapshot size limit reached]"
                return json.dumps(files, indent=2)
            remaining_bytes -= len(data)
    return json.dumps(files, indent=2)
