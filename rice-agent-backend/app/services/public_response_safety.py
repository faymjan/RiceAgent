"""Public JSON boundary; internal registry records remain unchanged for audit."""
import re
from urllib.parse import urlsplit, parse_qsl

from starlette.responses import JSONResponse
from app.services.weather_credentials import redact

_PRIVATE_KEYS = {'storage_path', 'metadata_path', 'process_cwd', 'working_directory',
                 'source_root', 'local_path', 'absolute_path', 'traceback',
                 'api_key', 'apikey', 'password', 'secret', 'authorization', 'signed_url', 'access_token'}
_SIGNED_KEYS = {'sig', 'signature', 'token', 'key', 'api_key', 'access_token',
                'x-amz-signature', 'x-amz-credential', 'x-goog-signature'}
_PATH = re.compile(r'(?i)(?<![\w])(?:[a-z]:[\\/]|\\\\)[^\s\"\'<>]*|(?<![:\w/])/(?:home|Users|root|tmp|var|opt|srv|app|workspace|mnt|data)/[^\s\"\'<>]*')
_URL = re.compile(r'https?://[^\s\"\'<>]+', re.I)


def public_value(value):
    if isinstance(value, dict):
        return {k: ('[REDACTED]' if k.lower() in _PRIVATE_KEYS else public_value(v))
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [public_value(v) for v in value]
    if isinstance(value, str):
        def safe_url(match):
            url = match.group(0)
            try:
                parsed = urlsplit(url)
                if parsed.username or parsed.password or any(k.lower() in _SIGNED_KEYS for k, _ in parse_qsl(parsed.query)):
                    return '[REDACTED_URL]'
            except ValueError:
                return '[REDACTED_URL]'
            return url
        return _PATH.sub('[REDACTED_PATH]', _URL.sub(safe_url, redact(value)))
    return value


class PublicJSONResponse(JSONResponse):
    def render(self, content):
        return super().render(public_value(content))
