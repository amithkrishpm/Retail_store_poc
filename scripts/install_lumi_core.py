"""Install lumi-core production deps and verify import (no secrets printed)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


def _pip_install(args: list[str]) -> None:
    subprocess.check_call([sys.executable, "-m", "pip", "install", *args])


def main() -> int:
    print("Installing LiteLLM + boto3 (Bedrock)...")
    _pip_install(["litellm>=1.55", "boto3>=1.34"])

    from backend.app.config import get_settings

    settings = get_settings()
    token = (settings.lumi_registry_token or "").strip()

    if token:
        print("LUMI_REGISTRY_TOKEN is set — run:")
        print("  pip install -r requirements-lumix.txt --extra-index-url <your GitLab PyPI index URL>")
        print("(Index URL is project-specific; not hard-coded in this script.)")

    from backend.app.lumix.service import lumi_available

    if lumi_available():
        print("OK  lumi-core import available (lumi package)")
        return 0

    candidate = (
        REPO.parent.parent
        / "ai-supply-chain-assistant"
        / "venv"
        / "Lib"
        / "site-packages"
    )
    if (candidate / "lumi" / "runtime" / "executor.py").is_file():
        print(f"OK  use LUMI_CORE_SITE_PACKAGES={candidate}")
        print("     (set in .env or shell; run_backend.ps1 auto-detects this path)")
        return 0

    print("MISSING lumi-core: not on PYTHONPATH and private pip install did not succeed.")
    print("  • pip install -r requirements-lumix.txt with LUMI_REGISTRY_TOKEN in .env, or")
    print("  • set LUMI_CORE_SITE_PACKAGES to a venv that already has lumi-core 0.1.0")
    return 1


if __name__ == "__main__":
    sys.exit(main())