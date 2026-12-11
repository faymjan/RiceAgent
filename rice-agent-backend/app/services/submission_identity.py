"""Server-only request context propagated to the persisted task snapshot."""
from contextvars import ContextVar

submission_identity: ContextVar[dict | None] = ContextVar('submission_identity', default=None)
