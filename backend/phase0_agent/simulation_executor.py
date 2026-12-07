from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from .agent_runner import ExecutionContext, ExecutionResult, JobExecutor


@dataclass(frozen=True)
class SimulationStage:
    name: str
    seconds: float = 1.0


class SimulationExecutor(JobExecutor):
    def execute(self, context: ExecutionContext) -> ExecutionResult:
        stages, fail_stage = self._parse_input(context.job.input_content)
        checkpoint = context.job.checkpoint or {}
        completed_stages = checkpoint.get("metadata", {}).get("completed_stages", [])
        completed = set(str(item) for item in completed_stages if item)
        total = max(1, len(stages))
        results: list[dict[str, Any]] = []

        for index, stage in enumerate(stages):
            if stage.name in completed:
                results.append({"stage": stage.name, "status": "reused"})
                continue
            context.ensure_active()
            base = int(index / total * 85)
            context.update_stage(stage.name, base)
            self._sleep_active(context, stage.seconds)
            if fail_stage and stage.name == fail_stage:
                raise RuntimeError(f"simulated recoverable failure at stage: {stage.name}")
            completed.add(stage.name)
            progress = int((index + 1) / total * 85)
            context.checkpoint(
                stage.name,
                progress,
                artifact_type="simulation",
                artifact=f"simulation://{context.job.job_id}/{stage.name}",
                metadata={
                    "completed_stages": sorted(completed),
                    "stage_index": index,
                    "stage_seconds": stage.seconds,
                },
            )
            results.append({"stage": stage.name, "status": "completed"})

        context.update_stage("simulation_completed", 95)
        return ExecutionResult(
            result_document=f"https://simulation.local/{context.job.job_id}",
            metadata={"stages": results},
        )

    @staticmethod
    def _parse_input(value: str) -> tuple[list[SimulationStage], str | None]:
        try:
            payload = json.loads(value) if value.strip().startswith("{") else None
        except json.JSONDecodeError:
            payload = None
        if not isinstance(payload, dict):
            return [
                SimulationStage("probe", 1.0),
                SimulationStage("transcribe", 1.0),
                SimulationStage("summarize", 1.0),
            ], None
        raw_stages = payload.get("stages")
        stages: list[SimulationStage] = []
        if isinstance(raw_stages, list):
            for item in raw_stages:
                if isinstance(item, str):
                    stages.append(SimulationStage(item, 1.0))
                elif isinstance(item, dict) and item.get("name"):
                    stages.append(
                        SimulationStage(
                            str(item["name"]),
                            max(0.05, float(item.get("seconds") or 1.0)),
                        )
                    )
        if not stages:
            stages = [SimulationStage("probe", 0.5), SimulationStage("summarize", 0.5)]
        fail_stage = str(payload.get("fail_stage") or "").strip() or None
        return stages, fail_stage

    @staticmethod
    def _sleep_active(context: ExecutionContext, seconds: float) -> None:
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            context.ensure_active()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(0.2, remaining))