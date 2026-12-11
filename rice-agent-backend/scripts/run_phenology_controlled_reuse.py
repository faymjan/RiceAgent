"""One isolated authority-to-HTTP-to-Java run; no production database or new values."""
from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tarfile
import time

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db.models import SourceAuthority
from app.services import phenology_parameter_authority_service as authority


def run(repository: Path, output: Path) -> dict:
    # Refuse to reuse a directory or touch an existing database/previous evidence.
    recovered = authority.recover(repository)
    output.mkdir(parents=True, exist_ok=False)
    reference = json.loads(authority.REFERENCE.read_text(encoding="utf-8"))
    export = output / "canonical"
    export.mkdir()
    archive = subprocess.check_output([
        "git", "-C", str(repository), "archive", reference["source_commit"],
        "algorithm_runtime", "rice_phenology_algorithm", "fixtures/external_api_examples",
        "fixtures/algorithm_golden_cases/phenology", "docs/algorithm_integration_handoff/phenology.md",
    ])
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(export, filter="data")
    assert authority.recover(export) == recovered
    engine = create_engine(f"sqlite:///{(output / 'controlled_authority.sqlite3').as_posix()}")
    SourceAuthority.__table__.create(engine)
    try:
        with Session(engine, info={"phenology_controlled_runtime": True}) as db:
            row = authority.register_existing(db, export)
            version = row.version
            snapshot = json.loads(row.payload_json)
            confirmation_time = row.confirmed_at.isoformat()
            request = authority.resolve_request(db, export, version)
        with socket.socket() as port_socket:
            port_socket.bind(("127.0.0.1", 0))
            port = port_socket.getsockname()[1]
        env = os.environ.copy()
        # Native optional logging must not discover any ambient runtime DB.
        env["RICE_ALGORITHMS_DATABASE_URL"] = ""
        env["PYTHONPATH"] = str(export)
        env["PYTHONIOENCODING"] = "utf-8"
        base = f"http://127.0.0.1:{port}"
        with (output / "native.log").open("w", encoding="utf-8") as log:
            proc = subprocess.Popen([
                sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1",
                "--port", str(port),
            ], cwd=export / "rice_phenology_algorithm", env=env, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                deadline = time.monotonic() + 40
                with httpx.Client(base_url=base, timeout=35, trust_env=False) as client:
                    while True:
                        if proc.poll() is not None:
                            raise RuntimeError("isolated native process exited; inspect native.log")
                        try:
                            if client.get("/api/health").status_code == 200:
                                break
                        except httpx.TransportError:
                            pass
                        if time.monotonic() >= deadline:
                            raise RuntimeError("isolated native startup timed out")
                        time.sleep(0.2)
                    # Recheck persisted source immediately before the single prediction.
                    with Session(engine, info={"phenology_controlled_runtime": True}) as db:
                        request = authority.resolve_request(db, export, version)
                    response = client.post("/api/predict", json=request)
                    raw = response.json()
                    (output / "native_response.json").write_text(
                        json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
                    response.raise_for_status()
                    if raw.get("code") != 200 or raw.get("data", {}).get("parameter_status") != authority.PARAMETER_STATUS:
                        raise RuntimeError("native response did not preserve unconfirmed parameter status")
                    report = {
                        "PHENOLOGY_CONTROLLED_RUNTIME": "PASS",
                        "PHENOLOGY_PRODUCTION_READY": authority.PRODUCTION_BLOCKER,
                        "historical_two_run_evidence": reference["history_ref"],
                        "new_prediction_count": 1,
                        "purpose": "verify_existing_fixture_authority_reuse",
                        "authority_version": version,
                        "recorded_by": row.confirmed_by,
                        "recorded_at": confirmation_time,
                        "authority": snapshot,
                        "http_status": response.status_code,
                        "request_hash": authority.authorities.digest(request),
                        "native_response": raw,
                        "native_source": "isolated_git_archive",
                        "source_commit": reference["source_commit"],
                    }
                    (output / "controlled_runtime_report.json").write_text(
                        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                    return report
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.repository.resolve(), args.output.resolve())
    print(json.dumps({key: result[key] for key in (
        "PHENOLOGY_CONTROLLED_RUNTIME", "PHENOLOGY_PRODUCTION_READY", "http_status", "authority_version")}, indent=2))
