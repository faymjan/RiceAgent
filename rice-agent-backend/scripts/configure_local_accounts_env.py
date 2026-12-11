from __future__ import annotations

import os
import re
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = BACKEND_ROOT / ".env"
EXAMPLE_PATH = BACKEND_ROOT / ".env.example"
BACKUP_KEY = "RICE_AGENT_PREVIOUS_DATABASE_URL"
LOCAL_VALUES = {
    "RICE_AGENT_ENVIRONMENT": "development",
    "RICE_AGENT_DATABASE_URL": "sqlite:///data/rice_agent_local_accounts.sqlite3",
    "RICE_AGENT_SQLITE_PATH": "data/rice_agent_local_accounts.sqlite3",
    "V1_DATABASE_AUTH_ENABLED": "true",
    "AUTH_COOKIE_SECURE": "false",
    "AUTH_COOKIE_SAMESITE": "lax",
}


def _read_lines() -> list[str]:
    source = ENV_PATH if ENV_PATH.exists() else EXAMPLE_PATH
    if not source.exists():
        raise SystemExit("Neither .env nor .env.example exists")
    return source.read_text(encoding="utf-8").splitlines()


def _value(lines: list[str], key: str) -> str | None:
    pattern = re.compile(rf"^\s*{re.escape(key)}=(.*)$")
    for line in reversed(lines):
        match = pattern.match(line)
        if match:
            return match.group(1).strip()
    return None


def _set(lines: list[str], key: str, value: str) -> None:
    pattern = re.compile(rf"^\s*{re.escape(key)}=")
    indexes = [index for index, line in enumerate(lines) if pattern.match(line)]
    if indexes:
        lines[indexes[-1]] = f"{key}={value}"
    else:
        lines.extend(["", f"{key}={value}"])


def configure() -> None:
    lines = _read_lines()
    current_database_url = _value(lines, "RICE_AGENT_DATABASE_URL")
    if current_database_url and not current_database_url.startswith("sqlite") and _value(lines, BACKUP_KEY) is None:
        _set(lines, BACKUP_KEY, current_database_url)
    for key, value in LOCAL_VALUES.items():
        _set(lines, key, value)

    temporary = ENV_PATH.with_name(".env.tmp")
    temporary.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    os.replace(temporary, ENV_PATH)
    print("LOCAL_ACCOUNT_ENV_CONFIGURED=true")
    print(f"ENV_PATH={ENV_PATH}")
    print("PREVIOUS_DATABASE_URL_PRESERVED=true")
    print("PLAINTEXT_LOGIN_PASSWORD_WRITTEN=false")


if __name__ == "__main__":
    configure()
