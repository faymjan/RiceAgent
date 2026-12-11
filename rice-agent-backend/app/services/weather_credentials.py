"""Environment indirection. Public status contains no credential value or hash."""
import os
import re

CREDENTIAL_REF = 'env:VISUAL_CROSSING_API_KEY'
PROVIDER_URL = 'https://weather.visualcrossing.com/VisualCrossingWebServices/rest/services/timeline'


def status():
    revision = os.environ.get('RICE_WEATHER_CREDENTIAL_VERSION', '')
    revision = revision if re.fullmatch(r'[a-z][a-z0-9._-]{0,63}', revision) else 'unprovisioned'
    if revision == os.environ.get('VISUAL_CROSSING_API_KEY'):
        revision = 'unprovisioned'
    present = bool(os.environ.get('VISUAL_CROSSING_API_KEY', '').strip())
    configured = (
        os.environ.get('WEATHER_PROVIDER', '').lower() == 'visualcrossing'
        and os.environ.get('VISUAL_CROSSING_BASE_URL', PROVIDER_URL).rstrip('/') == PROVIDER_URL
        and os.environ.get('VISUAL_CROSSING_UNIT_GROUP', 'metric') == 'metric'
        and not os.environ.get('VISUAL_CROSSING_TIMEZONE', '').strip()
        and os.environ.get('WEATHER_COVERAGE_BUFFER_DAYS', '12') == '12'
        and revision != 'unprovisioned'
    )
    return {'credential_ref': CREDENTIAL_REF, 'credential_present': present,
            'credential_revision': revision, 'runtime_policy_matches': configured}


def redact(value):
    """Sanitize native errors before they enter persistent task/result records."""
    if isinstance(value, dict):
        return {k: ('[REDACTED]' if re.search(r'(?i)^(api_?key|key|token|secret|authorization|signed_url)$', str(k))
                    else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        secret = os.environ.get('VISUAL_CROSSING_API_KEY', '').strip()
        if secret:
            from urllib.parse import quote, quote_plus
            for candidate in {secret, quote(secret, safe=''), quote_plus(secret)}:
                value = value.replace(candidate, '[REDACTED]')
        return re.sub(r'(?i)([?&](?:key|api_key|token|signature)=)[^\s&#"\']+', r'\1[REDACTED]', value)
    return value


def reject_secret_metadata(value):
    # Reject a known runtime secret even if disguised as a source identifier.
    import json
    serialized = json.dumps(value, default=str)
    if redact(serialized) != serialized:
        from fastapi import HTTPException
        raise HTTPException(422, 'WEATHER_REFERENCE_ONLY')
