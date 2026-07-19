"""认证中间件 — Token验证和用户上下文注入。"""
import logging

from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("uvicorn")

PUBLIC_PATHS = {
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/verify",
    "/api/auth/refresh",
    "/api/auth/captcha",
}


async def auth_middleware(request: Request, call_next):
    path = request.url.path
    
    if not path.startswith("/api/"):
        return await call_next(request)
    
    if path in PUBLIC_PATHS or path.startswith("/api/auth/"):
        return await call_next(request)
    
    token = request.headers.get("Authorization")
    if not token:
        return JSONResponse({"detail": "未登录，请先登录"}, status_code=401)
    
    if token.startswith("Bearer "):
        token = token[7:]
    
    try:
        import jwt
        payload = jwt.decode(token, "report_scorer_jwt_secret_key_2026", algorithms=["HS256"])
        
        if payload.get("type") != "access":
            return JSONResponse({"detail": "无效的token"}, status_code=401)
        
        request.state.user_id = payload.get("user_id")
        request.state.email = payload.get("email")
        
    except jwt.ExpiredSignatureError:
        return JSONResponse({"detail": "token已过期，请重新登录"}, status_code=401)
    except jwt.InvalidTokenError:
        return JSONResponse({"detail": "无效的token"}, status_code=401)
    
    response = await call_next(request)
    return response