import hashlib
import hmac
from typing import Annotated

from fastapi import Header, HTTPException

from app.config import inbox_settings


def token_matches(provided: str, expected: str) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(
        hashlib.sha256(provided.encode()).digest(),
        hashlib.sha256(expected.encode()).digest(),
    )


async def require_inbox_token(authorization: Annotated[str | None, Header()] = None) -> None:
    provided = ""
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    if not token_matches(provided, inbox_settings.INBOX_TOKEN):
        raise HTTPException(
            status_code=401,
            detail="Inbox token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
