from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import BinaryIO


CHUNK_SIZE = 1024 * 1024


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_filename(filename: str, fallback: str) -> str:
    name = Path(filename or fallback).name
    return name or fallback


def copy_stream_with_hash(source: BinaryIO, target: Path) -> tuple[str, int]:
    ensure_dir(target.parent)
    digest = hashlib.sha256()
    size = 0
    with target.open("wb") as out:
        while True:
            chunk = source.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
            out.write(chunk)
    return digest.hexdigest(), size


def copy_stream_with_hash_limited(
    source: BinaryIO,
    target: Path,
    *,
    max_size_bytes: int,
) -> tuple[str, int]:
    """Stream a file to private storage while hashing and enforcing a hard limit."""
    ensure_dir(target.parent)
    digest = hashlib.sha256()
    size = 0
    try:
        with target.open("wb") as out:
            while True:
                chunk = source.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_size_bytes:
                    raise ValueError("file_size_limit_exceeded")
                digest.update(chunk)
                out.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return digest.hexdigest(), size


def move_file(source: Path, target: Path) -> None:
    ensure_dir(target.parent)
    shutil.move(str(source), str(target))
