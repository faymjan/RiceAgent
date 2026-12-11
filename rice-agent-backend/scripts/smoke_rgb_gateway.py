from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import httpx


def _print_jsonish(title: str, payload: Any) -> None:
    print(f"\n== {title} ==")
    print(payload)


def _check_file(path: str, label: str) -> Path:
    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        raise SystemExit(f"{label} not found: {path}")
    return file_path


def _post_rgb(
    url: str,
    image_path: Path,
    boundary_path: Path | None,
    *,
    fertilizer_type: str,
    ns: float,
    dat: int,
    crop_type: str,
) -> dict[str, Any]:
    data = {
        "fertilizer_type": fertilizer_type,
        "Ns": str(ns),
        "DAT": str(dat),
        "crop_type": crop_type,
    }
    with image_path.open("rb") as image_fh:
        files: list[tuple[str, tuple[str, Any, str]]] = [
            ("image", (image_path.name, image_fh, "image/tiff")),
        ]
        if boundary_path:
            with boundary_path.open("rb") as boundary_fh:
                files.append(("boundary", (boundary_path.name, boundary_fh, "application/zip")))
                resp = httpx.post(url, data=data, files=files, timeout=60)
        else:
            resp = httpx.post(url, data=data, files=files, timeout=60)
    try:
        raw = resp.json()
    except ValueError:
        raw = {"text": resp.text}
    return {"http_status": resp.status_code, "raw": raw}


def _extract_task_id(payload: dict[str, Any]) -> str | None:
    raw = payload.get("raw")
    if not isinstance(raw, dict):
        return None
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    for source in (raw, data):
        for key in ("task_id", "taskId", "id"):
            value = source.get(key)
            if value:
                return str(value)
    return None


def _extract_status(payload: dict[str, Any]) -> str:
    raw = payload.get("raw")
    if not isinstance(raw, dict):
        return ""
    data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    return str(data.get("status") or raw.get("status") or "").lower()


def _poll_gateway(backend_url: str, task_id: str, *, interval: float, max_attempts: int) -> dict[str, Any]:
    progress_url = f"{backend_url.rstrip('/')}/api/algorithms/tasks/rgb/{task_id}"
    result_url = f"{progress_url}/result"
    last: dict[str, Any] = {}
    with httpx.Client(timeout=60) as client:
        for attempt in range(1, max_attempts + 1):
            resp = client.get(progress_url)
            last = {"http_status": resp.status_code, "raw": resp.json()}
            _print_jsonish(f"gateway progress attempt {attempt}", last)
            status = str(last["raw"].get("status") or "").lower()
            if status == "finished":
                result_resp = client.get(result_url)
                result = {"http_status": result_resp.status_code, "raw": result_resp.json()}
                _print_jsonish("gateway result", result)
                return result
            if status == "error":
                return last
            time.sleep(interval)
    return last


def _poll_direct(direct_url: str, task_id: str, *, interval: float, max_attempts: int) -> dict[str, Any]:
    base_url = direct_url.rstrip("/").removesuffix("/api/start-prescription")
    progress_url = f"{base_url}/api/progress/{task_id}"
    last: dict[str, Any] = {}
    with httpx.Client(timeout=60) as client:
        for attempt in range(1, max_attempts + 1):
            resp = client.get(progress_url)
            try:
                raw = resp.json()
            except ValueError:
                raw = {"text": resp.text}
            last = {"http_status": resp.status_code, "raw": raw}
            _print_jsonish(f"direct progress attempt {attempt}", last)
            status = _extract_status(last)
            if status in {"finished", "success", "succeeded", "done", "complete", "completed", "error", "failed", "fail"}:
                return last
            time.sleep(interval)
    return last


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test RGB fertilizer upload through rice-agent-backend gateway.")
    parser.add_argument("--image", required=True, help="Path to a known-good RGB GeoTIFF")
    parser.add_argument("--boundary", default="", help="Optional boundary shapefile zip")
    parser.add_argument("--backend-url", default="http://127.0.0.1:57194")
    parser.add_argument("--direct-url", default="https://rgb.rice.vin/api/start-prescription")
    parser.add_argument("--skip-direct", action="store_true")
    parser.add_argument("--fertilizer-type", default="urea")
    parser.add_argument("--ns", type=float, default=100)
    parser.add_argument("--dat", type=int, default=30)
    parser.add_argument("--crop-type", default="rice")
    parser.add_argument("--interval", type=float, default=2)
    parser.add_argument("--max-attempts", type=int, default=60)
    args = parser.parse_args()

    image_path = _check_file(args.image, "image")
    boundary_path = _check_file(args.boundary, "boundary") if args.boundary else None

    if not args.skip_direct:
        direct = _post_rgb(
            args.direct_url,
            image_path,
            boundary_path,
            fertilizer_type=args.fertilizer_type,
            ns=args.ns,
            dat=args.dat,
            crop_type=args.crop_type,
        )
        _print_jsonish("direct start", direct)
        direct_task_id = _extract_task_id(direct)
        if direct_task_id:
            _poll_direct(args.direct_url, direct_task_id, interval=args.interval, max_attempts=args.max_attempts)
        else:
            print("direct call did not return task_id")

    gateway_url = f"{args.backend_url.rstrip('/')}/api/algorithms/rgb-fertilizer"
    gateway = _post_rgb(
        gateway_url,
        image_path,
        boundary_path,
        fertilizer_type=args.fertilizer_type,
        ns=args.ns,
        dat=args.dat,
        crop_type=args.crop_type,
    )
    _print_jsonish("gateway start", gateway)
    raw = gateway.get("raw")
    if isinstance(raw, dict) and raw.get("status") == "error":
        _print_jsonish("gateway error raw", raw.get("raw"))
        return 1
    gateway_task_id = _extract_task_id(gateway)
    if not gateway_task_id and isinstance(raw, dict):
        gateway_task_id = raw.get("task_id")
    if not gateway_task_id:
        print("gateway call did not return task_id")
        return 1
    result = _poll_gateway(args.backend_url, str(gateway_task_id), interval=args.interval, max_attempts=args.max_attempts)
    result_raw = result.get("raw")
    if isinstance(result_raw, dict) and result_raw.get("status") == "error":
        _print_jsonish("gateway error raw", result_raw.get("raw"))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
