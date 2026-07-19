"""用户服务 — 用户信息管理。"""
import logging

from app.services.auth_service import hash_password, verify_password
from app.services.database import get_user_by_id, update_user

logger = logging.getLogger("uvicorn")


def get_user_info(user_id: int) -> dict | None:
    user = get_user_by_id(user_id)
    if not user:
        return None
    
    return {
        "id": user["id"],
        "email": user["email"],
        "nickname": user.get("nickname", ""),
        "avatar": user.get("avatar", ""),
        "role": user.get("role", "user"),
        "credits": user.get("credits", 0),
        "status": user.get("status", 1),
        "created_at": user.get("created_at"),
        "last_login_at": user.get("last_login_at"),
    }


def update_user_info(user_id: int, **kwargs) -> dict:
    allowed_fields = ["nickname", "avatar"]
    update_data = {k: v for k, v in kwargs.items() if k in allowed_fields}
    
    if not update_data:
        return {"success": False, "message": "没有可更新的字段"}
    
    update_user(user_id, **update_data)
    return {"success": True}


def change_password(user_id: int, old_password: str, new_password: str) -> dict:
    user = get_user_by_id(user_id)
    if not user:
        return {"success": False, "message": "用户不存在"}
    
    if not verify_password(old_password, user.get("password", "")):
        return {"success": False, "message": "旧密码不正确"}
    
    if len(new_password) < 6:
        return {"success": False, "message": "新密码长度至少为6位"}
    
    hashed_pwd = hash_password(new_password)
    update_user(user_id, password=hashed_pwd)
    return {"success": True}


def get_user_credits(user_id: int) -> int:
    user = get_user_by_id(user_id)
    return user.get("credits", 0) if user else 0