"""认证服务 — JWT生成、密码加密、Token验证。"""
import hashlib
import logging
import time
from datetime import datetime, timedelta

import jwt

from app.services.database import create_user, get_user_by_email, update_user_last_login
from app.services.redis_client import get_redis_sync

logger = logging.getLogger("uvicorn")

JWT_SECRET = "report_scorer_jwt_secret_key_2026"
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 7


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, hashed_password: str) -> bool:
    return hash_password(password) == hashed_password


def generate_access_token(user_id: int, email: str) -> str:
    payload = {
        "user_id": user_id,
        "email": email,
        "exp": datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        "type": "access"
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def generate_refresh_token(user_id: int) -> str:
    payload = {
        "user_id": user_id,
        "exp": datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        "type": "refresh"
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("Token expired")
        return None
    except jwt.InvalidTokenError:
        logger.warning("Invalid token")
        return None


def verify_token(token: str) -> tuple[int | None, str | None]:
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None, None
    return payload.get("user_id"), payload.get("email")


def save_refresh_token(user_id: int, token: str) -> None:
    try:
        r = get_redis_sync()
        key = f"refresh_token:{user_id}"
        r.set(key, token, ex=REFRESH_TOKEN_EXPIRE_DAYS * 86400)
    except Exception as e:
        logger.warning(f"[Redis] Failed to save refresh token: {e}")


def get_refresh_token(user_id: int) -> str | None:
    try:
        r = get_redis_sync()
        key = f"refresh_token:{user_id}"
        return r.get(key)
    except Exception as e:
        logger.warning(f"[Redis] Failed to get refresh token: {e}")
        return None


def invalidate_refresh_token(user_id: int) -> None:
    try:
        r = get_redis_sync()
        key = f"refresh_token:{user_id}"
        r.delete(key)
    except Exception as e:
        logger.warning(f"[Redis] Failed to invalidate refresh token: {e}")


def register_user(email: str, password: str, nickname: str = "") -> dict:
    existing_user = get_user_by_email(email)
    if existing_user:
        return {"success": False, "message": "该邮箱已被注册"}
    
    hashed_pwd = hash_password(password)
    user_id = create_user(email, hashed_pwd, nickname)
    return {"success": True, "user_id": user_id}


def login_user(email: str, password: str) -> dict:
    user = get_user_by_email(email)
    if not user:
        return {"success": False, "message": "邮箱或密码错误"}
    
    if user.get("status") == 0:
        return {"success": False, "message": "账号已被禁用"}
    
    if not verify_password(password, user.get("password", "")):
        return {"success": False, "message": "邮箱或密码错误"}
    
    access_token = generate_access_token(user["id"], user["email"])
    refresh_token = generate_refresh_token(user["id"])
    
    save_refresh_token(user["id"], refresh_token)
    update_user_last_login(user["id"])
    
    return {
        "success": True,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "nickname": user.get("nickname", ""),
            "avatar": user.get("avatar", ""),
            "role": user.get("role", "user"),
            "credits": user.get("credits", 0),
        },
        "access_token": access_token,
        "refresh_token": refresh_token,
    }