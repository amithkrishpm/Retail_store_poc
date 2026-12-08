"""STS assume-role for Bedrock (cross-account). Base credentials come from the default AWS chain (aws configure)."""

from __future__ import annotations

import logging
import time
from typing import Any

log = logging.getLogger(__name__)

_cache: dict[str, Any] = {"expiry": 0.0, "creds": None, "role": None}


def resolve_role_arn(*, role_arn: str, ssm_param: str, region: str) -> str | None:
    if role_arn.strip():
        return role_arn.strip()
    if not ssm_param.strip():
        return None
    try:
        import boto3
    except ImportError:
        log.warning("boto3 not installed; cannot read Bedrock role ARN from SSM")
        return None
    client = boto3.client("ssm", region_name=region)
    resp = client.get_parameter(Name=ssm_param.strip(), WithDecryption=True)
    value = (resp.get("Parameter") or {}).get("Value", "").strip()
    return value or None


def base_aws_identity() -> str | None:
    """Who `aws configure` / default credential chain resolves to (before assume-role)."""
    try:
        import boto3
    except ImportError:
        return None
    try:
        sts = boto3.client("sts")
        return sts.get_caller_identity().get("Arn")
    except Exception:
        log.exception("Could not resolve base AWS identity (run aws configure)")
        return None


def assume_bedrock_credentials(*, role_arn: str, region: str, session_name: str = "lumix-store-ops") -> dict[str, str] | None:
    """Return temporary keys for LiteLLM/Bedrock, or None if assume-role fails."""
    global _cache
    now = time.time()
    if _cache["creds"] and _cache["role"] == role_arn and now < float(_cache["expiry"]) - 120:
        return _cache["creds"]
    try:
        import boto3
    except ImportError:
        log.warning("boto3 not installed; cannot assume Bedrock role")
        return None
    base_arn = base_aws_identity()
    if base_arn:
        log.info("Bedrock STS base identity (aws configure): %s", base_arn)
    sts = boto3.client("sts", region_name=region)
    try:
        resp = sts.assume_role(RoleArn=role_arn, RoleSessionName=session_name[:64], DurationSeconds=3600)
    except Exception:
        log.exception("STS assume_role failed for %s (base identity was %s)", role_arn, base_arn)
        return None
    c = resp["Credentials"]
    creds = {
        "aws_access_key_id": c["AccessKeyId"],
        "aws_secret_access_key": c["SecretAccessKey"],
        "aws_session_token": c["SessionToken"],
    }
    _cache = {"expiry": c["Expiration"].timestamp(), "creds": creds, "role": role_arn}
    log.info("Assumed Bedrock role %s (expires %s)", role_arn, c["Expiration"].isoformat())
    return creds