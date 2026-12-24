from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from passlib.context import CryptContext
from .core.config import settings

pwd = CryptContext(schemes=['bcrypt'], deprecated='auto')
ALGORITHM = 'HS256'
def hash_password(value: str) -> str: return pwd.hash(value)
def verify_password(value: str, hashed: str) -> bool: return pwd.verify(value, hashed)
def create_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({'sub': str(user_id), 'exp': exp}, settings.secret_key, algorithm=ALGORITHM)
def token_user(token: str) -> int:
    try: return int(jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])['sub'])
    except (JWTError, ValueError, KeyError) as exc: raise ValueError('Invalid or expired token') from exc
