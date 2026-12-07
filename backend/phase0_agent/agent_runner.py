from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Protocol

from .agent_jobs import (
    AgentJob,
    Checkpoint,
    ClaimError,
    JobRepository,
    OwnershipLost,
    format_feishu_datetime,
    now_beijing,
)
from .device import DeviceIdentity


@dataclass
class ExecutionResult:
    result_document: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class JobExecutor(Protocol):
    def execute(self, context: "ExecutionContext") -> ExecutionResult: ...


class ExecutionContext:
    def __init__(
        self,
        *,
        job: AgentJob,
        device: DeviceIdentity,
        repository: JobRepository,
        checkpoint_version: str,
    ) -> None:
        self.job = job
        self.device = device
        self.repository = repository
        self.checkpoint_version = checkpoint_version
        self.stage = job.current_stage or "starting"
        self.progress = job.progress
        self._lock = threading.Lock()
        self._lost = threading.Event()
        self._cancelled = threading.Event()

    def update_stage(self, stage: str, progress: int) -> None:
        with self._lock:
            self.stage = stage
            self.progress = max(0, min(100, int(progress)))

    def snapshot(self) -> tuple[str, int]:
        with self._lock:
            return self.stage, self.progress

    def checkpoint(
        self,
        stage: str,
        progress: int,
        *,
        status: str = "completed",
        artifact_type: str | None = None,
        artifact: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AgentJob:
        self.ensure_active()
        checkpoint = Checkpoint(
            stage=stage,
            status=status,
            progress=max(0, min(100, int(progress))),
            updated_at=format_feishu_datetime(now_beijing()),
            artifact_type=artifact_type,
            artifact=artifact,
            metadata={"checkpoint_version": self.checkpoint_version, **(metadata or {})},
        )
        self.job = self.repository.checkpoint(self.job, checkpoint)
        self.update_stage(stage, progress)
        return self.job

    def ensure_active(self) -> None:
        if self._lost.is_set():
            raise OwnershipLost(f"execution ownership lost for job {self.job.job_id}")
        if self._cancelled.is_set():
            raise ClaimError(f"job cancelled: {self.job.job_id}")

    def mark_cancelled(self) -> None:
        self._cancelled.set()

    def mark_lost(self) -> None:
        self._lost.set()

    @property
    def lost(self) -> bool:
        return self._lost.is_set()
class AgentRunner:
    def __init__(
        self,
        *,
        config: AgentAppConfig,
        device: DeviceIdentity,
        repository: JobRepository,
        executor: JobExecutor,
    ) -> None:
        self._config = config
        self._device = device
        self._repository = repository
        self._executor = executor

    def run_once(self) -> dict[str, Any]:
        self._repository.register_device(self._device)
        self._repository.heartbeat_device(self._device)
        claimable = self._repository.find_claimable()
        if not claimable:
            return {"ok": True, "claimed": False, "message": "no claimable jobs"}

        claimed = None
        last_error: Exception | None = None
        for candidate in claimable:
            try:
                claimed = self._repository.claim(
                    candidate,
                    self._device,
                    self._config.agent.lease_ttl_seconds,
                )
                break
            except ClaimError as exc:
                last_error = exc
        if claimed is None:
            return {
                "ok": True,
                "claimed": False,
                "message": "claim race lost",
                "error": str(last_error) if last_error else "",
            }

        self._repository.heartbeat_device(self._device, claimed.job_id)
        context = ExecutionContext(
            job=claimed,
            device=self._device,
            repository=self._repository,
            checkpoint_version=self._config.agent.checkpoint_version,
        )
        stop_heartbeat = threading.Event()
        heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            args=(context, stop_heartbeat),
            daemon=True,
            name=f"job-heartbeat-{claimed.job_id}",
        )
        heartbeat_thread.start()

        try:
            context.ensure_active()
            result = self._executor.execute(context)
            context.ensure_active()
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=2)
            final_stage, _ = context.snapshot()
            final_checkpoint = Checkpoint(
                stage=final_stage,
                status="completed",
                progress=100,
                updated_at=format_feishu_datetime(now_beijing()),
                artifact_type="document",
                artifact=result.result_document or None,
                metadata={
                    **(context.job.checkpoint.get("metadata") if isinstance(context.job.checkpoint.get("metadata"), dict) else {}),
                    "checkpoint_version": self._config.agent.checkpoint_version,
                    **result.metadata,
                },
            )
            completed = self._repository.complete(context.job, result.result_document, final_checkpoint)
            return {
                "ok": True,
                "claimed": True,
                "job_id": claimed.job_id,
                "record_id": claimed.record_id,
                "status": completed.status,
                "result_document": result.result_document,
            }
        except OwnershipLost as exc:
            return {
                "ok": False,
                "claimed": True,
                "job_id": claimed.job_id,
                "status": "ownership_lost",
                "error": str(exc),
            }
        except ClaimError as exc:
            return {
                "ok": False,
                "claimed": True,
                "job_id": claimed.job_id,
                "status": "cancelled",
                "error": str(exc),
            }
        except Exception as exc:
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=2)
            retryable = bool(getattr(exc, "retryable", True))
            try:
                failed = self._repository.fail(context.job, str(exc), retryable)
                status = failed.status
            except OwnershipLost:
                status = "ownership_lost"
            return {
                "ok": False,
                "claimed": True,
                "job_id": claimed.job_id,
                "status": status,
                "error": str(exc),
                "retryable": retryable,
            }
        finally:
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=2)
            self._repository.heartbeat_device(self._device)

    def _heartbeat_loop(self, context: ExecutionContext, stop_event: threading.Event) -> None:
        interval = self._config.agent.heartbeat_interval_seconds
        while not stop_event.wait(interval):
            if context.lost:
                return
            try:
                if self._repository.is_cancelled(context.job):
                    context.mark_cancelled()
                    return
                stage, progress = context.snapshot()
                context.job = self._repository.heartbeat(
                    context.job,
                    stage,
                    progress,
                    self._config.agent.lease_ttl_seconds,
                )
                self._repository.heartbeat_device(self._device, context.job.job_id)
            except OwnershipLost:
                context.mark_lost()
                self._repository.heartbeat_device(self._device)
                return
            except Exception:
                continue