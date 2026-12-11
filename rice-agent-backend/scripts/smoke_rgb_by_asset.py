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


def _print_kv(title: str, values: dict[str, Any]) -> None:
    print(f"\n== {title} ==")
    for key, value in values.items():
        print(f"{key}: {value}")


def _check_file(path: str, label: str) -> Path:
    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        raise SystemExit(f"{label} not found: {path}")
    return file_path


def _json(resp: httpx.Response) -> dict[str, Any]:
    try:
        raw = resp.json()
    except ValueError:
        raw = {"text": resp.text}
    return {"http_status": resp.status_code, "raw": raw}


def _create_context(client: httpx.Client, backend_url: str) -> tuple[str, str, str]:
    base = backend_url.rstrip("/")
    farm = client.post(
        f"{base}/api/imagery/farms",
        json={"farm_name": "RGB by asset smoke farm", "region_name": "江苏南京"},
    )
    farm_payload = _json(farm)
    _print_jsonish("create farm", farm_payload)
    farm_id = farm_payload["raw"]["farm_id"]

    field = client.post(
        f"{base}/api/imagery/fields",
        json={"farm_id": farm_id, "field_name": "RGB by asset smoke field", "area_mu": 10},
    )
    field_payload = _json(field)
    _print_jsonish("create field", field_payload)
    field_id = field_payload["raw"]["field_id"]

    season = client.post(
        f"{base}/api/imagery/seasons",
        json={
            "farm_id": farm_id,
            "field_id": field_id,
            "season_name": "2026 smoke rice",
            "year": 2026,
            "crop": "rice",
        },
    )
    season_payload = _json(season)
    _print_jsonish("create season", season_payload)
    season_id = season_payload["raw"]["season_id"]
    return farm_id, field_id, season_id


def _upload_asset(
    client: httpx.Client,
    backend_url: str,
    image_path: Path,
    boundary_path: Path | None,
) -> str:
    farm_id, field_id, season_id = _create_context(client, backend_url)
    data = {
        "farm_id": farm_id,
        "field_id": field_id,
        "season_id": season_id,
        "asset_name": f"RGB smoke {image_path.name}",
        "crop": "rice",
        "capture_date": "2026-05-24",
        "sensor_type": "rgb",
        "file_type": "geotiff",
    }
    with image_path.open("rb") as image_fh:
        files: list[tuple[str, tuple[str, Any, str]]] = [
            ("image", (image_path.name, image_fh, "image/tiff")),
        ]
        if boundary_path:
            with boundary_path.open("rb") as boundary_fh:
                files.append(("boundary", (boundary_path.name, boundary_fh, "application/zip")))
                resp = client.post(
                    f"{backend_url.rstrip('/')}/api/imagery/assets/upload",
                    data=data,
                    files=files,
                )
        else:
            resp = client.post(
                f"{backend_url.rstrip('/')}/api/imagery/assets/upload",
                data=data,
                files=files,
            )
    payload = _json(resp)
    _print_jsonish("upload asset", payload)
    if payload["http_status"] >= 400:
        raise SystemExit("asset upload failed")
    return str(payload["raw"]["asset_id"])


def _start_by_asset(
    client: httpx.Client,
    backend_url: str,
    *,
    asset_id: str,
    fertilizer_type: str,
    nitrogen_percent: float | None,
    ns: float,
    dat: int,
    crop_type: str,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "asset_id": asset_id,
        "fertilizer_type": fertilizer_type,
        "Ns": ns,
        "DAT": dat,
        "crop_type": crop_type,
        "boundary_asset_id": None,
    }
    if nitrogen_percent is not None:
        body["nitrogen_percent"] = nitrogen_percent
    resp = client.post(
        f"{backend_url.rstrip('/')}/api/algorithms/rgb-fertilizer/by-asset",
        json=body,
    )
    return _json(resp)


def _poll_registry_task(
    client: httpx.Client,
    backend_url: str,
    registry_task_id: str,
    *,
    interval: float,
    max_attempts: int,
) -> dict[str, Any]:
    progress_url = f"{backend_url.rstrip('/')}/api/algorithms/tasks/{registry_task_id}"
    last: dict[str, Any] = {}
    for attempt in range(1, max_attempts + 1):
        resp = client.get(progress_url)
        last = _json(resp)
        _print_jsonish(f"gateway progress attempt {attempt}", last)
        raw = last.get("raw")
        status = str(raw.get("status") if isinstance(raw, dict) else "").lower()
        if status in {"finished", "error"}:
            return last
        time.sleep(interval)
    return last


def _load_registry_result(client: httpx.Client, backend_url: str, registry_task_id: str) -> dict[str, Any]:
    result_url = f"{backend_url.rstrip('/')}/api/algorithms/tasks/{registry_task_id}/result"
    result = _json(client.get(result_url))
    _print_jsonish("registry result", result)
    return result


def _summarize_result(result: dict[str, Any]) -> None:
    raw = result.get("raw")
    if not isinstance(raw, dict):
        return
    result_record = raw.get("result") if isinstance(raw.get("result"), dict) else {}
    result_files = raw.get("result_files") if isinstance(raw.get("result_files"), list) else []
    file_types = sorted(
        {
            str(item.get("file_type"))
            for item in result_files
            if isinstance(item, dict) and item.get("file_type")
        }
    )
    _print_kv(
        "smoke summary",
        {
            "final_status": raw.get("status"),
            "result_status": raw.get("status"),
            "result_id": result_record.get("id"),
            "result_files_count": len(result_files),
            "result_file_types": ", ".join(file_types) if file_types else "-",
            "numeric_result_allowed": raw.get("numeric_result_allowed"),
            "numeric_result_allowed_note": (
                "false is the conservative remote-sensing safety policy; it does not mean the algorithm task failed"
                if raw.get("numeric_result_allowed") is False
                else "-"
            ),
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test RGB fertilizer by registered imagery asset_id.")
    parser.add_argument("--backend-url", default="http://127.0.0.1:57194")
    parser.add_argument("--asset-id", default="", help="Existing Imagery Asset Registry asset_id")
    parser.add_argument("--image", default="", help="Optional RGB GeoTIFF to upload before by-asset call")
    parser.add_argument("--boundary", default="", help="Optional boundary shapefile zip used when --image is provided")
    parser.add_argument("--fertilizer-type", default="urea")
    parser.add_argument("--nitrogen-percent", type=float, default=46)
    parser.add_argument("--ns", type=float, default=120)
    parser.add_argument("--dat", type=int, default=45)
    parser.add_argument("--crop-type", default="rice")
    parser.add_argument("--interval", type=float, default=2)
    parser.add_argument("--max-attempts", type=int, default=60)
    parser.add_argument("--timeout", type=float, default=900)
    args = parser.parse_args()

    if not args.asset_id and not args.image:
        raise SystemExit("provide --asset-id or --image")

    with httpx.Client(timeout=args.timeout) as client:
        asset_id = args.asset_id
        if not asset_id:
            image_path = _check_file(args.image, "image")
            boundary_path = _check_file(args.boundary, "boundary") if args.boundary else None
            asset_id = _upload_asset(client, args.backend_url, image_path, boundary_path)

        started = _start_by_asset(
            client,
            args.backend_url,
            asset_id=asset_id,
            fertilizer_type=args.fertilizer_type,
            nitrogen_percent=args.nitrogen_percent,
            ns=args.ns,
            dat=args.dat,
            crop_type=args.crop_type,
        )
        _print_jsonish("gateway by-asset start", started)
        raw = started.get("raw")
        if not isinstance(raw, dict) or started["http_status"] >= 400:
            return 1
        if raw.get("status") == "error":
            _print_jsonish("gateway error raw", raw.get("raw"))
            return 1
        downstream_task_id = raw.get("task_id")
        registry_task_id = raw.get("registry_task_id")
        if not registry_task_id:
            registry_task_id = raw.get("raw", {}).get("algorithm_task_id") if isinstance(raw.get("raw"), dict) else None
        _print_kv(
            "task ids",
            {
                "asset_id": asset_id,
                "registry_task_id": registry_task_id,
                "downstream_task_id": downstream_task_id,
            },
        )
        if not downstream_task_id:
            print("gateway by-asset call did not return downstream task_id")
            return 1
        if not registry_task_id:
            print("gateway by-asset call did not return registry_task_id")
            return 1
        progress = _poll_registry_task(
            client,
            args.backend_url,
            str(registry_task_id),
            interval=args.interval,
            max_attempts=args.max_attempts,
        )
        progress_raw = progress.get("raw")
        final_status = progress_raw.get("status") if isinstance(progress_raw, dict) else None
        _print_kv(
            "final task status",
            {
                "asset_id": asset_id,
                "registry_task_id": registry_task_id,
                "downstream_task_id": downstream_task_id,
                "final_status": final_status,
            },
        )
        if final_status == "finished":
            result = _load_registry_result(client, args.backend_url, str(registry_task_id))
            _summarize_result(result)
        if isinstance(progress_raw, dict) and progress_raw.get("status") == "error":
            _print_jsonish("gateway error raw", progress_raw.get("raw_progress_json"))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
