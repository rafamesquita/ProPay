import os
import re
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

token_hash_file = Path(os.environ.get("BOOKFLOW_TOKEN_HASH_FILE", ".secrets/api/bookflow_token.sha256"))
bearer = HTTPBearer(bearerFormat="Opaque", auto_error=False)


def require_token(
    response: Response,
    authorization: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    try:
        expected = token_hash_file.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        expected = ""
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise HTTPException(503, "O acesso à agenda ainda não foi configurado.")

    if authorization is not None:
        received = sha256(authorization.credentials.encode()).hexdigest()
        if compare_digest(received, expected):
            response.headers["Cache-Control"] = "no-store"
            return
    raise HTTPException(
        401, "Token de acesso ausente ou inválido.", headers={"WWW-Authenticate": "Bearer"},
    )
