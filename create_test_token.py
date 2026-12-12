
import os
import jwt
from datetime import datetime, timedelta, timezone

payload = {
    "sub": "101",
    "exp": datetime.now(timezone.utc) + timedelta(minutes=30)
}

token = jwt.encode(
    payload,
    os.environ["HR_JWT_SECRET"],
    algorithm="HS256"
)

print(token)
