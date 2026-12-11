"""Retained legacy URLs must never create ungoverned or queued-only tasks."""
from fastapi import Depends, HTTPException
from app.services.auth_context_service import get_current_user_context


def require_formal_submission(current_user=Depends(get_current_user_context)):
    raise HTTPException(409, 'GOVERNED_SUBMISSION_REQUIRED')
