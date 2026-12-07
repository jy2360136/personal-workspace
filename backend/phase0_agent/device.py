from __future__ import annotations

import json
import socket
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class DeviceIdentity:
    device_id: str
    device_name: str
    hostname: str

    @classmethod
    def load_or_create(cls, path: Path, device_name: str | None = None) -> "DeviceIdentity":
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict) or not value.get("device_id"):
                raise ValueError(f"invalid device identity file: {path}")
            resolved_name = device_name or str(value.get("device_name") or socket.gethostname())
            identity = cls(
                device_id=str(value["device_id"]),
                device_name=resolved_name,
                hostname=socket.gethostname(),
            )
            if value.get("device_name") != identity.device_name:
                cls._write(path, identity)
            return identity

        identity = cls(
            device_id=str(uuid.uuid4()),
            device_name=device_name or socket.gethostname(),
            hostname=socket.gethostname(),
        )
        cls._write(path, identity)
        return identity

    @staticmethod
    def _write(path: Path, identity: "DeviceIdentity") -> None:
        path.write_text(
            json.dumps(
                {
                    "device_id": identity.device_id,
                    "device_name": identity.device_name,
                    "hostname": identity.hostname,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )