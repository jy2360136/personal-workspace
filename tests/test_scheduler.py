from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.agent_jobs import AgentJob, Checkpoint, JobStatus, OwnershipLost, now_beijing  # noqa: E402
from phase0_agent.agent_runner import AgentRunner  # noqa: E402
from phase0_agent.config import AgentAppConfig  # noqa: E402
from phase0_agent.device import DeviceIdentity  # noqa: E402
from phase0_agent.simulation_executor import SimulationExecutor  # noqa: E402


def make_config() -> AgentAppConfig:
    return AgentAppConfig.from_file(ROOT / "config" / "example.json")


def make_job(*, input_content: str = '{"stages":[{"name":"a","seconds":0.01},{"name":"b","seconds":0.01}]}') -> AgentJob:
    return AgentJob(record_id="rec1", job_id="job-1", job_type="其他", title="simulation", input_content=input_content, status=JobStatus.PENDING.value, priority="P1", claimed_by="", claim_token="", claim_count=0, lease_expires_at=None, last_heartbeat_at=None, current_stage="", progress=0, checkpoint={}, result_document="", error_message="", retry_count=0, max_retry=3, started_at=None, completed_at=None)


class FakeRepo:
    def __init__(self, job: AgentJob) -> None:
        self.job = job
        self.device_updates = 0

    def register_device(self, device: DeviceIdentity) -> None:
        del device

    def heartbeat_device(self, device: DeviceIdentity, current_job_id: str = "") -> None:
        del device, current_job_id
        self.device_updates += 1

    def find_claimable(self) -> list[AgentJob]:
        return [self.job] if self.job.claimable else []

    def get_job(self, record_id: str) -> AgentJob:
        if record_id != self.job.record_id:
            raise AssertionError("wrong record")
        return self.job

    def claim(self, job: AgentJob, device: DeviceIdentity, ttl_seconds: int) -> AgentJob:
        if not self.job.claimable:
            raise AssertionError("job not claimable")
        token = f"token-{self.job.claim_count + 1}"
        self.job = replace(self.job, status=JobStatus.PROCESSING.value, claimed_by=device.device_id, claim_token=token, claim_count=self.job.claim_count + 1, lease_expires_at=now_beijing() + timedelta(seconds=ttl_seconds), current_stage="starting")
        return self.job

    def heartbeat(self, job: AgentJob, stage: str, progress: int, ttl_seconds: int) -> AgentJob:
        self._assert_owner(job)
        self.job = replace(self.job, current_stage=stage, progress=progress, lease_expires_at=now_beijing() + timedelta(seconds=ttl_seconds), last_heartbeat_at=now_beijing())
        return self.job

    def checkpoint(self, job: AgentJob, checkpoint: Checkpoint) -> AgentJob:
        self._assert_owner(job)
        self.job = replace(self.job, checkpoint=checkpoint.__dict__ | {"metadata": checkpoint.metadata}, current_stage=checkpoint.stage, progress=checkpoint.progress)
        return self.job

    def complete(self, job: AgentJob, result_document: str, checkpoint: Checkpoint) -> AgentJob:
        self._assert_owner(job)
        self.job = replace(self.job, status=JobStatus.COMPLETED.value, result_document=result_document, checkpoint=checkpoint.__dict__ | {"metadata": checkpoint.metadata}, progress=100, completed_at=now_beijing())
        return self.job

    def fail(self, job: AgentJob, error: str, retryable: bool) -> AgentJob:
        self._assert_owner(job)
        status = JobStatus.RETRY_PENDING.value if retryable and self.job.can_retry else JobStatus.FAILED.value
        self.job = replace(self.job, status=status, error_message=error, retry_count=self.job.retry_count + (1 if retryable else 0), claim_token="", claimed_by="")
        return self.job

    def is_cancelled(self, job: AgentJob) -> bool:
        return self.job.claim_token != job.claim_token or self.job.status == JobStatus.CANCELLED.value

    def _assert_owner(self, job: AgentJob) -> None:
        if self.job.claim_token != job.claim_token:
            raise OwnershipLost("token changed")


class AgentRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = make_config()
        self.device = DeviceIdentity("device-a", "home-pc", "host-a")

    def test_simulation_job_completes(self) -> None:
        repo = FakeRepo(make_job())
        runner = AgentRunner(config=self.config, device=self.device, repository=repo, executor=SimulationExecutor())
        report = runner.run_once()
        self.assertTrue(report["ok"])
        self.assertEqual(JobStatus.COMPLETED.value, repo.job.status)
        self.assertEqual(["a", "b"], repo.job.checkpoint["metadata"]["completed_stages"])

    def test_retryable_failure_moves_to_retry_pending(self) -> None:
        repo = FakeRepo(make_job(input_content='{"stages":["a","b"],"fail_stage":"b"}'))
        runner = AgentRunner(config=self.config, device=self.device, repository=repo, executor=SimulationExecutor())
        report = runner.run_once()
        self.assertFalse(report["ok"])
        self.assertEqual(JobStatus.RETRY_PENDING.value, repo.job.status)
        self.assertEqual(1, repo.job.retry_count)

    def test_old_device_cannot_write_after_new_claim(self) -> None:
        repo = FakeRepo(make_job())
        old_job = repo.claim(repo.job, self.device, 1)
        repo.job = replace(repo.job, lease_expires_at=now_beijing() - timedelta(seconds=1))
        new_device = DeviceIdentity("device-b", "office-pc", "host-b")
        new_job = repo.claim(repo.job, new_device, 30)
        self.assertNotEqual(old_job.claim_token, new_job.claim_token)
        with self.assertRaises(OwnershipLost):
            repo.heartbeat(old_job, "old-stage", 10, 30)

    def test_expired_job_resumes_existing_checkpoint(self) -> None:
        job = make_job(input_content='{"stages":["a","b"]}')
        checkpoint = {"stage": "a", "status": "completed", "progress": 50, "metadata": {"completed_stages": ["a"]}}
        repo = FakeRepo(replace(job, status=JobStatus.PROCESSING.value, claim_token="old", claimed_by="old", lease_expires_at=now_beijing() - timedelta(seconds=1), checkpoint=checkpoint))
        new_device = DeviceIdentity("device-b", "office-pc", "host-b")
        runner = AgentRunner(config=self.config, device=new_device, repository=repo, executor=SimulationExecutor())
        report = runner.run_once()
        self.assertTrue(report["ok"])
        self.assertEqual(JobStatus.COMPLETED.value, repo.job.status)
        self.assertEqual(["a", "b"], repo.job.checkpoint["metadata"]["completed_stages"])

class CancellingExecutor:
    def execute(self, context):
        context.mark_cancelled()
        context.ensure_active()
        raise AssertionError("unreachable")


class CancellationTests(unittest.TestCase):
    def test_cancellation_does_not_mark_job_failed(self) -> None:
        config = make_config()
        repo = FakeRepo(make_job())
        runner = AgentRunner(config=config, device=DeviceIdentity("device-a", "home-pc", "host-a"), repository=repo, executor=CancellingExecutor())
        report = runner.run_once()
        self.assertFalse(report["ok"])
        self.assertEqual("cancelled", report["status"])
        self.assertEqual(JobStatus.PROCESSING.value, repo.job.status)

if __name__ == "__main__":
    unittest.main()