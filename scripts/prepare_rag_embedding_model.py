from __future__ import annotations

import argparse
import sys
from pathlib import Path


DEFAULT_MODEL_NAME = "BAAI/bge-small-zh-v1.5"
REQUIRED_CONFIG_FILES = ("config.json",)
REQUIRED_TOKENIZER_ANY = ("vocab.txt", "tokenizer.json")
REQUIRED_WEIGHT_ANY = ("pytorch_model.bin", "model.safetensors", "tf_model.h5")


def _check_model_dir(path: Path) -> tuple[bool, list[str]]:
    missing: list[str] = []
    if not path.exists() or not path.is_dir():
        return False, ["model_directory"]
    for name in REQUIRED_CONFIG_FILES:
        if not (path / name).exists():
            missing.append(name)
    if not any((path / name).exists() for name in REQUIRED_TOKENIZER_ANY):
        missing.append("vocab.txt_or_tokenizer.json")
    if not any((path / name).exists() for name in REQUIRED_WEIGHT_ANY):
        missing.append("model_weights")
    return not missing, missing


def _print_env_hint(model_name: str, target_dir: Path, *, local_only: bool = True) -> None:
    print()
    print("Suggested rice-agent-backend/.env:")
    print(f"RAG_MODEL_NAME={model_name}")
    print(f"RAG_MODEL_LOCAL_PATH={target_dir.as_posix()}")
    print(f"RAG_MODEL_LOCAL_ONLY={'true' if local_only else 'false'}")
    print("RAG_PRELOAD_EMBEDDING_MODEL=true")
    print("RAG_EMBEDDING_DEVICE=cpu")


def _download_model(model_name: str, target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    try:
        from huggingface_hub import snapshot_download
    except Exception as exc:
        raise RuntimeError("huggingface_hub is not installed; install it or place model files manually.") from exc

    snapshot_download(
        repo_id=model_name,
        local_dir=str(target_dir),
        local_dir_use_symlinks=False,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare or validate the local RAG embedding model directory.")
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME, help="HuggingFace model id.")
    parser.add_argument("--target-dir", required=True, help="Directory outside the repo to store/check the model.")
    parser.add_argument("--check-only", action="store_true", help="Only check target-dir; do not download.")
    parser.add_argument("--download", action="store_true", help="Download model files into target-dir.")
    args = parser.parse_args()

    target_dir = Path(args.target_dir).expanduser().resolve()
    repo_root = Path(__file__).resolve().parents[1]
    try:
        target_dir.relative_to(repo_root)
    except ValueError:
        inside_repo = False
    else:
        inside_repo = True

    if inside_repo:
        print(f"ERROR: target-dir is inside this git repo: {target_dir}")
        print("Use a directory such as E:/A-PL/models/bge-small-zh-v1.5 so model files are not committed.")
        return 2

    if args.download:
        print(f"Downloading {args.model_name} to {target_dir} ...")
        try:
            _download_model(args.model_name, target_dir)
        except Exception as exc:
            print(f"ERROR: download failed: {exc}")
            print("Check network/proxy access, or manually place config/tokenizer/model weight files in target-dir.")
            return 3
    elif not args.check_only:
        print("No action selected; use --check-only or --download.")
        return 2

    ok, missing = _check_model_dir(target_dir)
    print(f"target_dir: {target_dir}")
    print(f"model_ready: {ok}")
    if missing:
        print("missing:")
        for item in missing:
            print(f"- {item}")
    else:
        print("required files: ok")
    _print_env_hint(args.model_name, target_dir, local_only=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
