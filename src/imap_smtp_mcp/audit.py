from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


REDACTED = "[REDACTED]"
SYSTEM_LOG = "system"


@dataclass(frozen=True)
class AuditEvent:
    request_id: str
    operation: str
    success: bool
    failure_class: str | None = None
    mcp_user: str | None = None
    metadata: dict[str, Any] | None = None
    arguments: Any = None
    result: Any = None
    exception_type: str | None = None
    exception_message: str | None = None
    exception_cause: str | None = None
    exception_traceback: str | None = None
    message_content: Any = None


class AuditLogger:
    def __init__(self, log_dir: str, *, rotate_max_bytes: int = 1_000_000, rotate_backup_count: int = 3, debug_unredacted_logs: bool = False) -> None:
        self._log_dir = Path(log_dir)
        self._rotate_max_bytes = rotate_max_bytes
        self._rotate_backup_count = rotate_backup_count
        if debug_unredacted_logs:
            raise ValueError("Unredacted audit logging is prohibited in this edition")
        self._lock = threading.RLock()
        self._log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

    def log_tool_invocation(self, event: AuditEvent) -> None:
        username = event.mcp_user or SYSTEM_LOG
        # Never persist raw client-controlled IDs, identities, arguments, results,
        # mailbox names, backend messages, traceback text or redirect URLs.
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "request_id": _fingerprint(event.request_id),
            "mcp_user": _fingerprint(event.mcp_user) if event.mcp_user else None,
            "operation": event.operation,
            "success": event.success,
            "failure_class": event.failure_class,
            "message_content": REDACTED,
        }
        metadata = _safe_metadata(event.metadata or {})
        if metadata:
            payload["metadata"] = metadata
        if event.exception_type:
            payload["exception_type"] = event.exception_type
        self._write_line(username, json.dumps(payload, separators=(",", ":")))

    def _write_line(self, username: str, line: str) -> None:
        file_path = self._safe_log_path(username)
        with self._lock:
            self._rotate_if_needed(file_path, len(line) + 1)
            with os.fdopen(os.open(file_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600), "a", encoding="utf-8") as f:
                f.write(line)
                f.write("\n")

    def _safe_log_path(self, username: str) -> Path:
        file_path = self._log_dir / _audit_filename(username)
        resolved_dir = self._log_dir.resolve()
        resolved_file = file_path.resolve(strict=False)
        if resolved_dir != resolved_file.parent:
            raise ValueError("Audit log path escaped AUDIT_LOG_DIR")
        return file_path

    def _rotate_if_needed(self, file_path: Path, incoming_bytes: int) -> None:
        if not file_path.exists():
            return
        if file_path.stat().st_size + incoming_bytes <= self._rotate_max_bytes:
            return

        oldest = file_path.with_name(f"{file_path.name}.{self._rotate_backup_count}")
        if oldest.exists():
            oldest.unlink()

        for idx in range(self._rotate_backup_count - 1, 0, -1):
            src = file_path.with_name(f"{file_path.name}.{idx}")
            if src.exists():
                src.rename(file_path.with_name(f"{file_path.name}.{idx + 1}"))

        file_path.rename(file_path.with_name(f"{file_path.name}.1"))


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _safe_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    if metadata.get("imap_phase") in ("connect", "list", "select", "search", "fetch"):
        safe["imap_phase"] = metadata["imap_phase"]
    for key in ("limit", "offset", "batch", "redirect_uri_count"):
        value = metadata.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            if str(value).isascii() and str(value).isdigit() and len(str(value)) <= 9:
                safe[key] = int(value)
    if isinstance(metadata.get("redirect_uris_truncated"), bool):
        safe["redirect_uris_truncated"] = metadata["redirect_uris_truncated"]
    return safe


def _audit_filename(username: str) -> str:
    if username == SYSTEM_LOG:
        return f"{SYSTEM_LOG}.log"
    digest = hashlib.sha256(username.encode("utf-8")).digest()
    encoded = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return f"user-{encoded}.log"
