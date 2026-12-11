# ⚠️  边界说明：本文件是正式 API 服务启动脚本原型，应迁移到 rice-agent-backend 项目。
# rice_kb_tools 只负责知识库构建、入库和评测工具，不作为正式后端服务运行。
# 详见 src/rice_agent/api/BOUNDARY_NOTICE.md

"""API server startup script（原型，待迁移至 rice-agent-backend）。

Usage:
    .\.venv\Scripts\python.exe scripts\run_api.py
    .\.venv\Scripts\python.exe scripts\run_api.py --host 0.0.0.0 --port 8000
"""

import argparse
import os
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rice KB API server")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8000, help="监听端口（默认 8000）")
    parser.add_argument("--reload", action="store_true", help="开发模式热重载（不建议生产使用）")
    args = parser.parse_args()

    try:
        import uvicorn
    except ImportError:
        print("[错误] 缺少 uvicorn，请运行：pip install uvicorn[standard]")
        sys.exit(1)

    print(f"[Rice KB API] 启动中 — http://{args.host}:{args.port}")
    print(f"[Rice KB API] 文档地址 — http://{args.host}:{args.port}/docs")
    print("[Rice KB API] 首次检索请求时懒加载 embedding 模型，启动速度快。")

    uvicorn.run(
        "src.rice_agent.api.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
