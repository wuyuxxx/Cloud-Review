"""认证路由 — 登录、注册、Token验证。"""
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field

from app.services.auth_service import (
    generate_access_token,
    get_refresh_token,
    invalidate_refresh_token,
    login_user,
    register_user,
    verify_token,
)

logger = logging.getLogger("uvicorn")
router = APIRouter(prefix="/api/auth")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    nickname: str = Field(default="")
    captcha: str = Field(default="")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    captcha: str = Field(default="")


class TokenRefreshRequest(BaseModel):
    refresh_token: str


@router.post("/register")
async def register(request: RegisterRequest):
    result = register_user(request.email, request.password, request.nickname)
    if not result["success"]:
        raise HTTPException(400, result["message"])
    return {"success": True, "message": "注册成功"}


@router.post("/login")
async def login(request: LoginRequest):
    result = login_user(request.email, request.password)
    if not result["success"]:
        raise HTTPException(400, result["message"])
    return result


@router.post("/refresh")
async def refresh_token(request: TokenRefreshRequest):
    try:
        import jwt
        payload = jwt.decode(request.refresh_token, "report_scorer_jwt_secret_key_2026", algorithms=["HS256"])
        if payload.get("type") != "refresh":
            raise HTTPException(400, "无效的refresh token")
        
        user_id = payload.get("user_id")
        stored_token = get_refresh_token(user_id)
        
        if not stored_token or stored_token != request.refresh_token:
            raise HTTPException(400, "refresh token已失效")
        
        new_access_token = generate_access_token(user_id, payload.get("email", ""))
        return {"access_token": new_access_token}
    
    except jwt.ExpiredSignatureError:
        raise HTTPException(400, "refresh token已过期")
    except jwt.InvalidTokenError:
        raise HTTPException(400, "无效的token")


@router.post("/logout")
async def logout(user_id: int):
    invalidate_refresh_token(user_id)
    return {"message": "登出成功"}


@router.get("/verify")
async def verify(token: str):
    user_id, email = verify_token(token)
    if not user_id:
        raise HTTPException(401, "token无效或已过期")
    return {"user_id": user_id, "email": email}