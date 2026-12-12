
import os
import jwt

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jwt.exceptions import InvalidTokenError

security = HTTPBearer(auto_error=False)


def get_current_employee(
    credentials: HTTPAuthorizationCredentials | None = Depends(security)
) -> int:

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Missing access token"
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            os.environ["HR_JWT_SECRET"],
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]}
        )

        employee_id = int(payload["sub"])
        return employee_id

    except (InvalidTokenError, ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid access token"
        )
