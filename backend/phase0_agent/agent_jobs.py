from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Mapping, Protocol
from zoneinfo import ZoneInfo

from .config import AgentAppConfig
from .device import DeviceIdentity
from .feishu_cli import LarkCli

SHANGHAI = ZoneInfo("Asia/Shanghai")
AGENT_VERSION = "1.0.0"


class JobStatus(str, Enum):
    PENDING = "pending"
    CLAIMED = "claimed"
    PROCESSING = "processing"
    RETRY_PENDING = "retry_pending"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ClaimError(RuntimeError):
    pass


class OwnershipLost(ClaimError):
    pass


@dataclass(frozen=True)
class AgentJob:
    record_id: str
    job_id: str
    job_type: str
    title: str
    input_content: str
    status: str
    priority: str
    claimed_by: str
    claim_token: str
    claim_count: int
    lease_expires_at: datetime | None
    last_heartbeat_at: datetime | None
    current_stage: str
    progress: int
    checkpoint: dict[str, Any]
    result_document: str
    error_message: str
    retry_count: int
    max_retry: int
    started_at: datetime | None
    completed_at: datetime | None

    @property
    def claimable(self) -> bool:
        if self.status in {JobStatus.PENDING.value, JobStatus.RETRY_PENDING.value}:
            return True
        if self.status in {JobStatus.CLAIMED.value, JobStatus.PROCESSING.value}:
            return self.lease_expires_at is None or self.lease_expires_at <= now_beijing()
        return False

    @property
    def can_retry(self) -> bool:
        return self.retry_count < self.max_retry

    @property
    def priority_rank(self) -> tuple[int, str]:
        priorities = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
        return (priorities.get(self.priority, 9), self.record_id)


@dataclass(frozen=True)
class Checkpoint:
    stage: str
    status: str
    progress: int
    updated_at: str
    artifact_type: str | None = None
    artifact: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(
            {
                "stage": self.stage,
                "status": self.status,
                "progress": self.progress,
                "updated_at": self.updated_at,
                "artifact_type": self.artifact_type,
                "artifact": self.artifact,
                "metadata": self.metadata,
            },
            ensure_ascii=False,
        )


class JobRepository(Protocol):
    def register_device(self, device: DeviceIdentity) -> None: ...
    def heartbeat_device(self, device: DeviceIdentity, current_job_id: str = "") -> None: ...
    def find_claimable(self) -> list[AgentJob]: ...
    def get_job(self, record_id: str) -> AgentJob: ...
    def claim(self, job: AgentJob, device: DeviceIdentity, ttl_seconds: int) -> AgentJob: ...
    def heartbeat(self, job: AgentJob, stage: str, progress: int, ttl_seconds: int) -> AgentJob: ...
    def checkpoint(self, job: AgentJob, checkpoint: Checkpoint) -> AgentJob: ...
    def complete(self, job: AgentJob, result_document: str, checkpoint: Checkpoint) -> AgentJob: ...
    def fail(self, job: AgentJob, error: str, retryable: bool) -> AgentJob: ...
    def is_cancelled(self, job: AgentJob) -> bool: ...
class FeishuAgentRepository:
    JOB_FIELDS = [
        "Job ID", "Job Type", "标题", "输入内容", "Status", "Priority",
        "Claimed By Device ID", "Claim Token", "Claim Count", "Lease Expires At",
        "Last Heartbeat At", "Current Stage", "Progress", "Checkpoint",
        "Result Document", "Error Message", "Retry Count", "Max Retry",
        "Started At", "Completed At", "Updated At",
    ]
    DEVICE_FIELDS = [
        "Device ID", "Device Name", "Hostname", "Agent Version", "Capabilities",
        "Status", "Current Job ID", "Last Heartbeat At", "Registered At", "Last Error",
    ]

    def __init__(self, config: AgentAppConfig, cli: LarkCli | None = None) -> None:
        self._config = config
        self._cli = cli or LarkCli()

    def register_device(self, device: DeviceIdentity) -> None:
        records = self._cli.list_records(
            base_token=self._config.base_token,
            table_id=self._config.tables.devices,
            fields=self.DEVICE_FIELDS,
            limit=2000,
        )
        existing = next((item for item in records if _cell_text(item.get("Device ID")) == device.device_id), None)
        now = format_feishu_datetime(now_beijing())
        payload: dict[str, Any] = {
            "Device Name": device.device_name,
            "Hostname": device.hostname,
            "Agent Version": AGENT_VERSION,
            "Capabilities": "model:text,media:video,asr:remote,asr:local-optional",
            "Status": ["online"],
            "Last Heartbeat At": now,
        }
        if existing:
            self._cli.batch_update(
                base_token=self._config.base_token,
                table_id=self._config.tables.devices,
                updates={str(existing["record_id"]): payload},
            )
        else:
            payload.update({"Device ID": device.device_id, "Registered At": now, "Current Job ID": "", "Last Error": ""})
            self._cli.create_records(
                base_token=self._config.base_token,
                table_id=self._config.tables.devices,
                records=[payload],
            )

    def heartbeat_device(self, device: DeviceIdentity, current_job_id: str = "") -> None:
        records = self._cli.list_records(
            base_token=self._config.base_token,
            table_id=self._config.tables.devices,
            fields=self.DEVICE_FIELDS,
            limit=2000,
        )
        record = next((item for item in records if _cell_text(item.get("Device ID")) == device.device_id), None)
        if not record:
            self.register_device(device)
            return
        self._cli.batch_update(
            base_token=self._config.base_token,
            table_id=self._config.tables.devices,
            updates={
                str(record["record_id"]): {
                    "Status": ["busy" if current_job_id else "idle"],
                    "Current Job ID": current_job_id,
                    "Last Heartbeat At": format_feishu_datetime(now_beijing()),
                    "Last Error": "",
                }
            },
        )

    def list_jobs(self) -> list[AgentJob]:
        records = self._cli.list_records(
            base_token=self._config.base_token,
            table_id=self._config.tables.jobs,
            fields=self.JOB_FIELDS,
            limit=2000,
        )
        return [_job_from_record(record) for record in records]

    def find_claimable(self) -> list[AgentJob]:
        return sorted((job for job in self.list_jobs() if job.claimable), key=lambda job: job.priority_rank)

    def get_job(self, record_id: str) -> AgentJob:
        for job in self.list_jobs():
            if job.record_id == record_id:
                return job
        raise ClaimError(f"job not found: {record_id}")

    def claim(self, job: AgentJob, device: DeviceIdentity, ttl_seconds: int) -> AgentJob:
        current = self.get_job(job.record_id)
        if not current.claimable:
            raise ClaimError(f"job is not claimable: {job.job_id} ({current.status})")
        token = uuid.uuid4().hex
        now = now_beijing()
        lease = now + timedelta(seconds=ttl_seconds)
        self._update_job(
            job.record_id,
            {
                "Status": ["claimed"],
                "Claimed By Device ID": device.device_id,
                "Claim Token": token,
                "Claim Count": current.claim_count + 1,
                "Lease Expires At": format_feishu_datetime(lease),
                "Last Heartbeat At": format_feishu_datetime(now),
                "Error Message": "",
                "Updated At": format_feishu_datetime(now),
            },
        )
        claimed = self.get_job(job.record_id)
        if (
            claimed.claim_token != token
            or claimed.claimed_by != device.device_id
            or claimed.status != JobStatus.CLAIMED.value
        ):
            raise ClaimError("claim verification failed; another device may have won")
        return self._update_job(
            job.record_id,
            {
                "Status": ["processing"],
                "Started At": format_feishu_datetime(now),
                "Current Stage": "starting",
                "Progress": 0,
                "Updated At": format_feishu_datetime(now),
            },
        )

    def heartbeat(self, job: AgentJob, stage: str, progress: int, ttl_seconds: int) -> AgentJob:
        self._assert_owner(job)
        now = now_beijing()
        return self._update_job(
            job.record_id,
            {
                "Last Heartbeat At": format_feishu_datetime(now),
                "Lease Expires At": format_feishu_datetime(now + timedelta(seconds=ttl_seconds)),
                "Current Stage": stage,
                "Progress": max(0, min(100, int(progress))),
                "Updated At": format_feishu_datetime(now),
            },
            expected_token=job.claim_token,
        )

    def checkpoint(self, job: AgentJob, checkpoint: Checkpoint) -> AgentJob:
        self._assert_owner(job)
        return self._update_job(
            job.record_id,
            {
                "Checkpoint": checkpoint.to_json(),
                "Current Stage": checkpoint.stage,
                "Progress": checkpoint.progress,
                "Updated At": checkpoint.updated_at,
            },
            expected_token=job.claim_token,
        )
    def complete(self, job: AgentJob, result_document: str, checkpoint: Checkpoint) -> AgentJob:
        self._assert_owner(job)
        now = format_feishu_datetime(now_beijing())
        return self._update_job(
            job.record_id,
            {
                "Status": ["completed"],
                "Progress": 100,
                "Current Stage": "completed",
                "Checkpoint": checkpoint.to_json(),
                "Result Document": result_document,
                "Completed At": now,
                "Updated At": now,
                "Error Message": "",
                "Lease Expires At": "",
            },
            expected_token=job.claim_token,
        )

    def fail(self, job: AgentJob, error: str, retryable: bool) -> AgentJob:
        self._assert_owner(job)
        current = self.get_job(job.record_id)
        status = (
            JobStatus.RETRY_PENDING.value
            if retryable and current.can_retry
            else JobStatus.FAILED.value
        )
        retry_count = current.retry_count + (1 if status == JobStatus.RETRY_PENDING.value else 0)
        now = format_feishu_datetime(now_beijing())
        update: dict[str, Any] = {
            "Status": [status],
            "Error Message": error[:2000],
            "Retry Count": retry_count,
            "Updated At": now,
        }
        if status == JobStatus.RETRY_PENDING.value:
            update.update({
                "Claimed By Device ID": "",
                "Claim Token": "",
                "Lease Expires At": "",
                "Current Stage": "retry_pending",
            })
        else:
            update.update({"Completed At": now, "Current Stage": "failed"})
        return self._update_job(job.record_id, update, expected_token=job.claim_token)

    def is_cancelled(self, job: AgentJob) -> bool:
        current = self.get_job(job.record_id)
        return current.status == JobStatus.CANCELLED.value or current.claim_token != job.claim_token

    def _assert_owner(self, job: AgentJob) -> None:
        current = self.get_job(job.record_id)
        if current.claim_token != job.claim_token or current.claimed_by != job.claimed_by:
            raise OwnershipLost(f"execution ownership lost for job {job.job_id}")
        if current.status in {JobStatus.CANCELLED.value, JobStatus.COMPLETED.value, JobStatus.FAILED.value}:
            raise OwnershipLost(f"job {job.job_id} is already {current.status}")

    def _update_job(
        self,
        record_id: str,
        payload: Mapping[str, Any],
        *,
        expected_token: str | None = None,
    ) -> AgentJob:
        if expected_token is not None:
            current = self.get_job(record_id)
            if current.claim_token != expected_token:
                raise OwnershipLost("claim token changed before write")
        self._cli.batch_update(
            base_token=self._config.base_token,
            table_id=self._config.tables.jobs,
            updates={record_id: dict(payload)},
        )
        return self.get_job(record_id)


def _job_from_record(record: Mapping[str, Any]) -> AgentJob:
    return AgentJob(
        record_id=str(record.get("record_id") or ""),
        job_id=_cell_text(record.get("Job ID")),
        job_type=_cell_text(record.get("Job Type")),
        title=_cell_text(record.get("标题")),
        input_content=_cell_text(record.get("输入内容")),
        status=_cell_text(record.get("Status")),
        priority=_cell_text(record.get("Priority")),
        claimed_by=_cell_text(record.get("Claimed By Device ID")),
        claim_token=_cell_text(record.get("Claim Token")),
        claim_count=_cell_int(record.get("Claim Count")),
        lease_expires_at=_cell_datetime(record.get("Lease Expires At")),
        last_heartbeat_at=_cell_datetime(record.get("Last Heartbeat At")),
        current_stage=_cell_text(record.get("Current Stage")),
        progress=_cell_int(record.get("Progress")),
        checkpoint=_parse_checkpoint(_cell_text(record.get("Checkpoint"))),
        result_document=_cell_text(record.get("Result Document")),
        error_message=_cell_text(record.get("Error Message")),
        retry_count=_cell_int(record.get("Retry Count")),
        max_retry=_cell_int(record.get("Max Retry")) or 3,
        started_at=_cell_datetime(record.get("Started At")),
        completed_at=_cell_datetime(record.get("Completed At")),
    )


def _parse_checkpoint(value: str) -> dict[str, Any]:
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {"raw": value}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "".join(_cell_text(item) for item in value).strip()
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "").strip()
    return str(value).strip()


def _cell_int(value: Any) -> int:
    try:
        return int(float(value if isinstance(value, (int, float)) else _cell_text(value)))
    except (TypeError, ValueError):
        return 0


def _cell_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        stamp = float(value)
        if stamp > 10_000_000_000:
            stamp /= 1000
        return datetime.fromtimestamp(stamp, tz=SHANGHAI)
    text = str(value).strip()
    if not text:
        return None
    try:
        if text.isdigit():
            return _cell_datetime(int(text))
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=SHANGHAI)
        return parsed.astimezone(SHANGHAI)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=SHANGHAI)
        except ValueError:
            continue
    return None


def now_beijing() -> datetime:
    return datetime.now(SHANGHAI)


def format_feishu_datetime(value: datetime) -> str:
    return value.astimezone(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")