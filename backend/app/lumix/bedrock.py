"""Bedrock answers via LiteLLM. Credentials: STS assume-role (BEDROCK_ROLE_ARN) or static AWS_* env."""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

from backend.app.config import get_settings
from backend.app.lumix.bedrock_auth import assume_bedrock_credentials, resolve_role_arn

log = logging.getLogger(__name__)

_down_until = 0.0  # monotonic time until which the model is skipped after every configured model failed
_last_invoke_error: str = ""


def last_invoke_error() -> str:
    return _last_invoke_error


def _parse_steps(text: str) -> list[str]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    steps = []
    for ln in lines:
        ln = re.sub(r"^[\d\-\*•]+\s*", "", ln)
        if len(ln) > 8:
            steps.append(ln)
    return steps[:6] if steps else [text.strip()[:500]]


def _uses_assume_role(settings) -> bool:
    return bool(settings.bedrock_role_arn.strip() or settings.bedrock_role_arn_ssm_param.strip())


def _profile_credentials_present() -> bool:
    """Credentials from ~/.aws/credentials (aws configure), not .env AWS_*."""
    try:
        import boto3

        creds = boto3.Session().get_credentials()
        return creds is not None and bool(creds.access_key)
    except Exception:
        return False


def _configure_aws(settings) -> None:
    """Bedrock: assume BEDROCK_ROLE_ARN using aws-configure identity; set temp keys for LiteLLM."""
    region = settings.effective_bedrock_region()
    os.environ["AWS_REGION_NAME"] = region
    os.environ["AWS_DEFAULT_REGION"] = region
    # Never use long-lived keys from .env when assume-role is configured (use shared credentials file).
    for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        os.environ.pop(k, None)

    role = resolve_role_arn(
        role_arn=settings.bedrock_role_arn,
        ssm_param=settings.bedrock_role_arn_ssm_param,
        region=region,
    )
    if role:
        if not _profile_credentials_present():
            raise RuntimeError(
                "BEDROCK_ROLE_ARN is set but no base AWS credentials were found. "
                "Run: aws configure (do not put AWS_ACCESS_KEY_ID in .env)."
            )
        creds = assume_bedrock_credentials(role_arn=role, region=region)
        if not creds:
            raise RuntimeError(f"Could not assume Bedrock role {role}")
        os.environ["AWS_ACCESS_KEY_ID"] = creds["aws_access_key_id"]
        os.environ["AWS_SECRET_ACCESS_KEY"] = creds["aws_secret_access_key"]
        os.environ["AWS_SESSION_TOKEN"] = creds["aws_session_token"]
        log.info("Bedrock invoke model: %s (region %s)", settings.bedrock_model_id, region)
        return

    # Legacy path only when no BEDROCK_ROLE_ARN (discouraged for local demo).
    if settings.aws_access_key_id:
        os.environ["AWS_ACCESS_KEY_ID"] = settings.aws_access_key_id
    if settings.aws_secret_access_key:
        os.environ["AWS_SECRET_ACCESS_KEY"] = settings.aws_secret_access_key
    if settings.aws_session_token:
        os.environ["AWS_SESSION_TOKEN"] = settings.aws_session_token


def llm_available() -> bool:
    s = get_settings()
    if s.lumix_mode != "real":
        return False
    if not s.effective_bedrock_region():
        return False
    if _uses_assume_role(s):
        return _profile_credentials_present()
    return bool(
        s.aws_access_key_id
        or s.aws_session_token
        or _profile_credentials_present()
    )


async def generate_answer(
    *,
    intent: str,
    question: str,
    context_blob: str,
    citations: list[dict[str, Any]],
) -> dict[str, Any] | None:
    settings = get_settings()
    if not llm_available():
        return None
    try:
        import litellm
    except ImportError:
        return None

    _configure_aws(settings)
    model = settings.bedrock_litellm_model()
    system = (
        "You are LumiX, G10X Store Operations assistant. "
        "Answer clearly for store staff. Use only facts in CONTEXT. "
        "Never tell the user to approve, publish, cancel orders, or override the plan. "
        "If CONTEXT is placeholder SOP text, say guidance may be updated when official SOPs are loaded."
    )
    user = f"INTENT: {intent}\nQUESTION: {question}\n\nCONTEXT:\n{context_blob}"

    try:
        resp = await litellm.acompletion(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=min(700, settings.bedrock_max_tokens),
            temperature=0.2,
            timeout=settings.lumix_timeout_seconds,
        )
        text = (resp.choices[0].message.content or "").strip()
        if not text:
            return None
        return {
            "status": "answered",
            "blocks": [
                {"kind": "paragraph", "text": text.split("\n\n")[0][:800]},
                {"kind": "steps", "items": _parse_steps(text)},
            ],
            "citations": citations,
            "model_id": model,
        }
    except Exception:
        return None


def generate_answer_sync(**kwargs: Any) -> dict[str, Any] | None:
    import asyncio

    return asyncio.run(generate_answer(**kwargs))


_STORE_CHAT_SYSTEM = (
    "You are LumiX, the store copilot for G10X Store Operations. "
    "Answer the manager's question using ONLY the STORE DATA below, which comes live from the store database. "
    "Format: first line is a one-sentence direct answer. Then up to 6 short lines, each starting with '- ', "
    "with specific names, numbers, times and order IDs from the data. "
    "Do not invent facts, do not mention SOPs, systems, or data you were not given, and do not give generic advice. "
    "If the data does not answer the question, say exactly what is missing in one sentence. "
    "Never approve, publish, cancel orders, or change the plan."
)


def _clean_line(line: str) -> str:
    line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line)
    return line.replace("**", "").replace("### ", "").strip()


def complete_sync(
    *, system: str, messages: list[dict[str, str]], max_tokens: int = 500, temperature: float = 0.0, timeout: float | None = None
) -> str | None:
    """One blocking chat completion through LiteLLM/Bedrock. Returns None on any failure."""
    global _down_until, _last_invoke_error
    if not llm_available():
        _last_invoke_error = "bedrock_not_configured"
        return None
    if time.monotonic() < _down_until:
        _last_invoke_error = "bedrock_cooldown"
        return None
    settings = get_settings()
    try:
        import litellm
    except ImportError:
        _last_invoke_error = "litellm_missing"
        return None
    try:
        _configure_aws(settings)
    except Exception:
        log.exception("Bedrock credential setup failed")
        _last_invoke_error = "assume_role_failed"
        return None

    cap = settings.bedrock_max_tokens
    tokens = min(max_tokens, cap) if max_tokens else cap
    primary = settings.bedrock_litellm_model()
    fallback = settings.bedrock_litellm_fallback()
    models = [primary] + ([fallback] if fallback and fallback != primary else [])

    for model in dict.fromkeys(models):
        try:
            resp = litellm.completion(
                model=model,
                messages=[{"role": "system", "content": system}, *messages],
                max_tokens=tokens,
                temperature=temperature,
                timeout=timeout or settings.lumix_timeout_seconds,
            )
            text = (resp.choices[0].message.content or "").strip()
            if text:
                _last_invoke_error = ""
                return text
        except Exception as exc:  # noqa: BLE001
            _last_invoke_error = str(exc)[:240]
            log.exception("Bedrock completion failed (%s)", model)
    _down_until = time.monotonic() + 45.0
    log.warning("LumiX model unavailable; using grounded fallback answers for 45s")
    return None


async def summarize_store_data(*, question: str, store_data: str) -> list[str] | None:
    settings = get_settings()
    if not llm_available():
        return None
    try:
        import litellm
    except ImportError:
        return None

    _configure_aws(settings)
    model = settings.bedrock_litellm_fallback() or settings.bedrock_litellm_model()
    try:
        resp = await litellm.acompletion(
            model=model,
            messages=[
                {"role": "system", "content": _STORE_CHAT_SYSTEM},
                {"role": "user", "content": f"QUESTION: {question}\n\nSTORE DATA:\n{store_data}"},
            ],
            max_tokens=min(450, settings.bedrock_max_tokens),
            temperature=0.1,
            timeout=settings.lumix_timeout_seconds,
        )
        text = (resp.choices[0].message.content or "").strip()
    except Exception:
        return None
    lines = [_clean_line(ln) for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    return lines[:7] or None


def summarize_store_data_sync(**kwargs: Any) -> list[str] | None:
    import asyncio

    return asyncio.run(summarize_store_data(**kwargs))