# Verify LumiX Bedrock: aws configure identity -> assume role -> model ping.
Set-Location $PSScriptRoot\..
$env:PYTHONPATH = (Get-Location).Path

Write-Host "`n=== AWS base identity (must be your IAM user, e.g. ashik.andrews@g10x.com) ===" -ForegroundColor Cyan
aws sts get-caller-identity
if (-not $?) { exit 1 }

Write-Host "`n=== LumiX Bedrock (assume role + BEDROCK_MODEL_ID from .env) ===" -ForegroundColor Cyan
python -c @"
from backend.app.config import get_settings
get_settings.cache_clear()
from backend.app.lumix.bedrock_auth import base_aws_identity, assume_bedrock_credentials, resolve_role_arn
from backend.app.lumix import bedrock

s = get_settings()
print('LUMIX_MODE', s.lumix_mode)
print('BEDROCK_MODEL_ID', s.bedrock_model_id)
print('base_arn', base_aws_identity())
role = resolve_role_arn(role_arn=s.bedrock_role_arn, ssm_param=s.bedrock_role_arn_ssm_param, region=s.effective_bedrock_region())
print('assume_role', role)
c = assume_bedrock_credentials(role_arn=role, region=s.effective_bedrock_region()) if role else None
print('assumed', 'ok' if c else 'FAILED')
t = bedrock.complete_sync(system='Reply with exactly: OK', messages=[{'role':'user','content':'ping'}], max_tokens=10)
print('bedrock_reply', repr(t))
print('composer_would_be', 'MODEL (llm)' if t else 'FALLBACK (facts)')
"@