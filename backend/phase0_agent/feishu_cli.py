from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / "tmp" / "agent-runtime"


class FeishuCliError(RuntimeError):
    pass


class LarkCli:
    """Small, testable wrapper around the official Lark/Feishu CLI."""

    def __init__(self, root: Path | None = None, timeout: int = 120) -> None:
        self.root = root or ROOT
        self.timeout = timeout

    def command_prefix(self) -> list[str]:
        configured = os.environ.get("LARK_CLI", "").strip()
        if configured:
            return [configured]
        run_js = (
            self.root
            / "node_modules"
            / "@larksuite"
            / "cli"
            / "scripts"
            / "run.js"
        )
        if run_js.exists():
            return ["node", str(run_js)]
        executable = shutil.which("lark-cli")
        if executable:
            return [executable]
        raise FeishuCliError(
            "lark-cli not found. Run the bootstrap script or npm install first."
        )

    def run(
        self,
        args: Sequence[str],
        *,
        input_text: str | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        completed = subprocess.run(
            [*self.command_prefix(), *args],
            cwd=self.root,
            input=input_text.encode("utf-8") if input_text is not None else None,
            capture_output=True,
            timeout=self.timeout,
            check=False,
        )
        if check and completed.returncode != 0:
            raw = completed.stderr or completed.stdout
            raise FeishuCliError(self._decode(raw)[:3000])
        return completed

    def run_json(self, args: Sequence[str]) -> dict[str, Any]:
        completed = self.run(args)
        raw = self._decode(completed.stdout or completed.stderr)
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise FeishuCliError(
                f"lark-cli returned non-JSON output: {raw[:1000]}"
            ) from exc
        if not isinstance(value, dict):
            raise FeishuCliError("lark-cli returned an unexpected JSON shape")
        if value.get("ok") is False:
            raise FeishuCliError(
                json.dumps(value.get("error", value), ensure_ascii=False)[:3000]
            )
        return value

    def auth_status(self) -> dict[str, Any]:
        try:
            return self.run_json(["auth", "status", "--json"])
        except FeishuCliError as exc:
            return {"ok": False, "error": str(exc)}

    def user_is_ready(self) -> bool:
        status = self.auth_status()
        identities = status.get("identities")
        if not isinstance(identities, dict):
            return False
        user = identities.get("user")
        return (
            isinstance(user, dict)
            and user.get("tokenStatus") == "valid"
            and user.get("status") == "ready"
        )

    def doctor(self) -> dict[str, Any]:
        return self.run_json(["doctor"])

    def list_records(
        self,
        *,
        base_token: str,
        table_id: str,
        fields: Sequence[str],
        limit: int = 200,
        as_identity: str = "user",
    ) -> list[dict[str, Any]]:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        stem = f"records-{uuid.uuid4().hex}"
        output = STATE_DIR / f"{stem}.ndjson"
        relative_output = output.relative_to(self.root).as_posix()
        args = [
            "base",
            "+record-list",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--format",
            "ndjson",
            "--output",
            relative_output,
            "--limit",
            str(max(1, min(limit, 2000))),
            "--as",
            as_identity,
        ]
        for field in fields:
            args.extend(["--field-id", field])
        try:
            self.run(args)
            if not output.exists():
                return []
            rows: list[dict[str, Any]] = []
            with output.open("r", encoding="utf-8") as stream:
                for line in stream:
                    line = line.strip()
                    if line:
                        value = json.loads(line)
                        if isinstance(value, dict):
                            rows.append(value)
            return rows
        finally:
            for path in (output, output.with_suffix(".manifest.json")):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    def batch_update(
        self,
        *,
        base_token: str,
        table_id: str,
        updates: dict[str, dict[str, Any]],
        as_identity: str = "user",
    ) -> dict[str, Any]:
        if not updates:
            return {"ok": True, "updated": 0}
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        update_file = STATE_DIR / f"updates-{uuid.uuid4().hex}.json"
        update_file.write_text(
            json.dumps({"update_records": updates}, ensure_ascii=False),
            encoding="utf-8",
        )
        relative_file = update_file.relative_to(self.root).as_posix()
        try:
            return self.run_json(
                [
                    "base",
                    "+record-batch-update",
                    "--base-token",
                    base_token,
                    "--table-id",
                    table_id,
                    "--json",
                    f"@{relative_file}",
                    "--as",
                    as_identity,
                ]
            )
        finally:
            try:
                update_file.unlink(missing_ok=True)
            except OSError:
                pass

    def create_records(
        self,
        *,
        base_token: str,
        table_id: str,
        records: Sequence[Mapping[str, Any]],
        as_identity: str = "user",
    ) -> list[str]:
        if not records:
            return []
        file_path = self._write_temp_json("create-records", {"create_records": list(records)})
        try:
            result = self.run_json(
                [
                    "base",
                    "+record-batch-create",
                    "--base-token",
                    base_token,
                    "--table-id",
                    table_id,
                    "--json",
                    f"@{file_path}",
                    "--as",
                    as_identity,
                ]
            )
        finally:
            file_path.unlink(missing_ok=True)
        data = result.get("data")
        ids = data.get("record_id_list") if isinstance(data, dict) else None
        return [str(item) for item in ids] if isinstance(ids, list) else []

    def reply_message(
        self,
        *,
        message_id: str,
        text: str,
        as_identity: str = "bot",
    ) -> dict[str, Any]:
        return self.run_json(
            [
                "im",
                "+messages-reply",
                "--message-id",
                message_id,
                "--text",
                text,
                "--format",
                "json",
                "--as",
                as_identity,
            ]
        )

    def send_message(
        self,
        *,
        user_id: str,
        text: str,
        as_identity: str = "bot",
    ) -> dict[str, Any]:
        return self.run_json(
            [
                "im",
                "+messages-send",
                "--user-id",
                user_id,
                "--text",
                text,
                "--format",
                "json",
                "--as",
                as_identity,
            ]
        )

    def create_table(
        self,
        *,
        base_token: str,
        name: str,
        fields: Sequence[Mapping[str, Any]],
        as_identity: str = "user",
    ) -> dict[str, Any]:
        return self.run_json(
            [
                "base",
                "+table-create",
                "--base-token",
                base_token,
                "--name",
                name,
                "--fields",
                json.dumps(list(fields), ensure_ascii=False),
                "--as",
                as_identity,
            ]
        )

    def create_fields(
        self,
        *,
        base_token: str,
        table_id: str,
        fields: Sequence[Mapping[str, Any]],
        as_identity: str = "user",
    ) -> dict[str, Any]:
        file_path = self._write_temp_json("create-fields", list(fields))
        try:
            return self.run_json(
                [
                    "base",
                    "+field-create",
                    "--base-token",
                    base_token,
                    "--table-id",
                    table_id,
                    "--json",
                    f"@{file_path}",
                    "--as",
                    as_identity,
                ]
            )
        finally:
            file_path.unlink(missing_ok=True)

    def create_view(
        self,
        *,
        base_token: str,
        table_id: str,
        name: str,
        view_type: str = "grid",
        as_identity: str = "user",
    ) -> dict[str, Any]:
        return self.run_json(
            [
                "base",
                "+view-create",
                "--base-token",
                base_token,
                "--table-id",
                table_id,
                "--json",
                json.dumps({"name": name, "type": view_type}, ensure_ascii=False),
                "--as",
                as_identity,
            ]
        )

    def set_view_filter(
        self,
        *,
        base_token: str,
        table_id: str,
        view_id: str,
        filter_config: Mapping[str, Any],
        as_identity: str = "user",
    ) -> dict[str, Any]:
        return self.run_json(
            [
                "base",
                "+view-set-filter",
                "--base-token",
                base_token,
                "--table-id",
                table_id,
                "--view-id",
                view_id,
                "--json",
                json.dumps(filter_config, ensure_ascii=False),
                "--as",
                as_identity,
            ]
        )

    def set_view_sort(
        self,
        *,
        base_token: str,
        table_id: str,
        view_id: str,
        sort_config: Sequence[Mapping[str, Any]],
        as_identity: str = "user",
    ) -> dict[str, Any]:
        return self.run_json(
            [
                "base",
                "+view-set-sort",
                "--base-token",
                base_token,
                "--table-id",
                table_id,
                "--view-id",
                view_id,
                "--json",
                json.dumps({"sort_config": list(sort_config)}, ensure_ascii=False),
                "--as",
                as_identity,
            ]
        )

    def create_document(
        self,
        *,
        title: str,
        content: str,
        doc_format: str = "markdown",
        parent_position: str | None = "my_library",
    ) -> dict[str, Any]:
        content_file = self._write_temp_text("doc-create", content)
        try:
            args = [
                "docs", "+create",
                "--title", title,
                "--doc-format", doc_format,
                "--content", f"@{content_file}",
                "--as", "user",
            ]
            if parent_position:
                args.extend(["--parent-position", parent_position])
            result = self.run_json(args)
        finally:
            content_file.unlink(missing_ok=True)
        document = result.get("data", {}).get("document")
        if not isinstance(document, dict):
            raise FeishuCliError("document create response missing document")
        return document

    def update_document(
        self,
        *,
        document: str,
        command: str,
        content: str,
        doc_format: str = "markdown",
    ) -> dict[str, Any]:
        content_file = self._write_temp_text("doc-update", content)
        try:
            result = self.run_json(
                [
                    "docs", "+update",
                    "--doc", document,
                    "--command", command,
                    "--doc-format", doc_format,
                    "--content", f"@{content_file}",
                    "--as", "user",
                ]
            )
        finally:
            content_file.unlink(missing_ok=True)
        return result.get("data", {})

    def fetch_document(self, *, document: str, doc_format: str = "markdown") -> dict[str, Any]:
        result = self.run_json(
            [
                "docs", "+fetch",
                "--doc", document,
                "--doc-format", doc_format,
                "--detail", "simple",
                "--as", "user",
            ]
        )
        value = result.get("data", {}).get("document")
        if not isinstance(value, dict):
            raise FeishuCliError("document fetch response missing document")
        return value

    def _write_temp_json(self, prefix: str, payload: Mapping[str, Any]) -> Path:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        path = STATE_DIR / f"{prefix}-{uuid.uuid4().hex}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def _write_temp_text(self, prefix: str, content: str) -> Path:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        path = STATE_DIR / f"{prefix}-{uuid.uuid4().hex}.md"
        path.write_text(content, encoding="utf-8")
        return path

    @staticmethod
    def _decode(raw: bytes) -> str:
        return raw.decode("utf-8", errors="replace").strip()