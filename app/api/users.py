"""用户路由 — 用户信息管理。"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.services.user_service import (
    change_password,
    get_user_credits,
    get_user_info,
    update_user_info,
)

logger = logging.getLogger("uvicorn")
router = APIRouter(prefix="/api/users")


class UpdateUserRequest(BaseModel):
    nickname: str = Field(default="")
    avatar: str = Field(default="")


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6)


async def get_current_user(request: Request) -> int:
    token = request.headers.get("Authorization")
    if not token:
        raise HTTPException(401, "未登录")
    
    if token.startswith("Bearer "):
        token = token[7:]
    
    try:
        import jwt
        payload = jwt.decode(token, "report_scorer_jwt_secret_key_2026", algorithms=["HS256"])
        if payload.get("type") != "access":
            raise HTTPException(401, "无效的token")
        return payload.get("user_id")
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "token已过期")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "无效的token")


@router.get("/me")
async def get_me(request: Request):
    user_id = await get_current_user(request)
    user = get_user_info(user_id)
    if not user:
        raise HTTPException(404, "用户不存在")
    return user


@router.put("/me")
async def update_me(request: Request, data: UpdateUserRequest):
    user_id = await get_current_user(request)
    result = update_user_info(user_id, **data.dict())
    if not result["success"]:
        raise HTTPException(400, result["message"])
    return {"message": "更新成功"}


@router.post("/me/change-password")
async def change_pwd(request: Request, data: ChangePasswordRequest):
    user_id = await get_current_user(request)
    result = change_password(user_id, data.old_password, data.new_password)
    if not result["success"]:
        raise HTTPException(400, result["message"])
    return {"message": "密码修改成功"}


@router.get("/me/credits")
async def get_credits(request: Request):
    user_id = await get_current_user(request)
    credits = get_user_credits(user_id)
    return {"credits": credits}