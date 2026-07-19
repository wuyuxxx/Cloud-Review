from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.api.routes import router
from app.api.auth import router as auth_router
from app.api.users import router as users_router
from app.api.middleware import auth_middleware
from app.services.database import init_db
from app.core.config import REPORT_DIR, DATA_DIR
import os

app = FastAPI(title="Project Report Scorer", version="0.1.0")

app.mount("/reports", StaticFiles(directory=REPORT_DIR), name="reports")

app.middleware("http")(auth_middleware)


# ── WebSocket 连接管理器（Spec §3.6） ──────────────────────

class WSConnectionManager:
    """按 batch_id 分组管理 WebSocket 连接。"""

    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, batch_id: str, ws: WebSocket):
        await ws.accept()
        self._connections.setdefault(batch_id, []).append(ws)

    def disconnect(self, batch_id: str, ws: WebSocket):
        conns = self._connections.get(batch_id, [])
        if ws in conns:
            conns.remove(ws)

    async def broadcast(self, batch_id: str, event: dict):
        """向指定批次的所有连接广播事件。"""
        conns = self._connections.get(batch_id, [])
        for ws in conns:
            try:
                await ws.send_json(event)
            except Exception:
                pass

    async def broadcast_status(self, batch_id: str, block_id: str,
                                status: str, score: float | None = None):
        await self.broadcast(batch_id, {
            "type": "block_status_update",
            "payload": {"block_id": block_id, "status": status, "score": score},
        })


ws_manager = WSConnectionManager()


# ── WebSocket 路由 ──────────────────────────────────────────

@app.websocket("/ws/batch/{batch_id}")
async def batch_websocket(ws: WebSocket, batch_id: str):
    await ws_manager.connect(batch_id, ws)
    try:
        while True:
            data = await ws.receive_json()
            # 心跳回复
            if data.get("type") == "pong":
                continue
    except WebSocketDisconnect:
        ws_manager.disconnect(batch_id, ws)
    except Exception:
        ws_manager.disconnect(batch_id, ws)


# 启动时初始化数据库表
@app.on_event("startup")
async def startup():
    try:
        init_db()
    except Exception as e:
        print(f"[startup] DB init failed: {e}")

# API routes
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(router)

# SPA fallback: serve index.html for non-API, non-static requests
from fastapi.responses import FileResponse
import os

@app.get("/{full_path:path}")
async def spa_fallback(full_path: str):
    dist_dir = os.path.join(os.path.dirname(__file__), "web", "dist")
    
    if '.' in full_path:
        file_path = os.path.join(dist_dir, full_path)
        if os.path.exists(file_path):
            return FileResponse(file_path)
        raise HTTPException(404, "File not found")
    
    index_path = os.path.join(dist_dir, "index.html")
    return FileResponse(index_path)
