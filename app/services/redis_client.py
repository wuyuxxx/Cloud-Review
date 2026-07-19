"""Redis 客户端 — Spec §2.2 缓存层 + §3.3 任务队列。

提供：
- 块状态哈希 (block:{block_id})
- 批次进度哈希 (batch:{batch_id})
- 任务队列流 (stream:scoring_tasks, 消费者组 scorers)
- 版本锁机制 (lock:{block_id}, TTL=120s)
- 维度向量索引 (dimension:embedding:{dimension_id})
"""
import json
import logging
from typing import Optional

import redis
import redis.asyncio as aioredis

from app.core.config import (
    REDIS_HOST,
    REDIS_PORT,
    REDIS_DB,
    REDIS_PASSWORD,
    REDIS_TTL,
)

logger = logging.getLogger("uvicorn")

# ── 全局连接池 ────────────────────────────────────────────────

_pool: Optional[aioredis.ConnectionPool] = None
_sync_pool: Optional[redis.ConnectionPool] = None


def _get_pool() -> aioredis.ConnectionPool:
    global _pool
    if _pool is None:
        _pool = aioredis.ConnectionPool(
            host=REDIS_HOST,
            port=REDIS_PORT,
            db=REDIS_DB,
            password=REDIS_PASSWORD or None,
            decode_responses=True,
        )
    return _pool


def _get_sync_pool() -> redis.ConnectionPool:
    global _sync_pool
    if _sync_pool is None:
        _sync_pool = redis.ConnectionPool(
            host=REDIS_HOST,
            port=REDIS_PORT,
            db=REDIS_DB,
            password=REDIS_PASSWORD or None,
            decode_responses=True,
        )
    return _sync_pool


async def get_redis() -> aioredis.Redis:
    return aioredis.Redis(connection_pool=_get_pool())


def get_redis_sync() -> redis.Redis:
    return redis.Redis(connection_pool=_get_sync_pool())


# ── 键名前缀 ──────────────────────────────────────────────────

_PREFIX_BLOCK = "block:"
_PREFIX_BATCH = "batch:"
_PREFIX_STREAM = "stream:scoring_tasks"
_PREFIX_LOCK = "lock:"
_PREFIX_EMBEDDING = "dimension:embedding:"
_CONSUMER_GROUP = "scorers"
_LOCK_TTL = 120  # 锁 TTL（秒）


# ═══════════════════════════════════════════════════════════════
# §2.2 块状态哈希
# ═══════════════════════════════════════════════════════════════

async def set_block_state(block_id: str, **fields) -> None:
    """写入块状态哈希。空值字段跳过。"""
    r = await get_redis()
    key = f"{_PREFIX_BLOCK}{block_id}"
    filtered = {k: v for k, v in fields.items() if v is not None}
    if filtered:
        await r.hset(key, mapping=filtered)
        await r.expire(key, REDIS_TTL)


async def get_block_state(block_id: str) -> dict:
    """读取块状态哈希。"""
    r = await get_redis()
    key = f"{_PREFIX_BLOCK}{block_id}"
    data = await r.hgetall(key)
    return data or {}


# ═══════════════════════════════════════════════════════════════
# §2.2 批次进度哈希
# ═══════════════════════════════════════════════════════════════

async def set_batch_progress(batch_id: str, total: Optional[int] = None,
                              completed: Optional[int] = None) -> None:
    """更新批次进度。"""
    r = await get_redis()
    key = f"{_PREFIX_BATCH}{batch_id}"
    mapping = {}
    if total is not None:
        mapping["total_blocks"] = str(total)
    if completed is not None:
        mapping["completed_blocks"] = str(completed)
    if mapping:
        await r.hset(key, mapping=mapping)
        await r.expire(key, REDIS_TTL)


async def get_batch_progress(batch_id: str) -> dict:
    """读取批次进度。"""
    r = await get_redis()
    key = f"{_PREFIX_BATCH}{batch_id}"
    data = await r.hgetall(key)
    return {
        "total_blocks": int(data.get("total_blocks", 0)),
        "completed_blocks": int(data.get("completed_blocks", 0)),
    }


# ═══════════════════════════════════════════════════════════════
# §3.3 任务队列（Redis Streams）
# ═══════════════════════════════════════════════════════════════

async def ensure_consumer_group():
    """确保流和消费者组存在（幂等）。"""
    r = await get_redis()
    try:
        await r.xgroup_create(
            _PREFIX_STREAM, _CONSUMER_GROUP, id="0", mkstream=True,
        )
    except aioredis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise


async def enqueue_block(block_id: str, batch_id: str) -> str:
    """将块入队到 scoring_tasks 流，返回消息 ID。"""
    r = await get_redis()
    msg_id = await r.xadd(
        _PREFIX_STREAM,
        fields={"block_id": block_id, "batch_id": batch_id, "retry_count": "0"},
        maxlen=100000,
    )
    logger.info("[RedisStream] enqueued block=%s batch=%s msg=%s", block_id, batch_id, msg_id)
    return msg_id


async def dequeue_block(consumer_id: str, timeout_ms: int = 2000) -> Optional[dict]:
    """从消费者组读取一个待处理块。返回 {message_id, block_id, batch_id, retry_count} 或 None。"""
    r = await get_redis()
    results = await r.xreadgroup(
        groupname=_CONSUMER_GROUP,
        consumername=consumer_id,
        streams={_PREFIX_STREAM: ">"},
        count=1,
        block=timeout_ms,
    )
    if not results:
        return None
    stream_name, messages = results[0]
    if not messages:
        return None
    msg_id, fields = messages[0]
    return {
        "message_id": msg_id,
        "block_id": fields.get("block_id"),
        "batch_id": fields.get("batch_id"),
        "retry_count": int(fields.get("retry_count", 0)),
    }


async def ack_block(message_id: str) -> None:
    """确认消息处理完成。"""
    r = await get_redis()
    await r.xack(_PREFIX_STREAM, _CONSUMER_GROUP, message_id)


async def nack_block(message_id: str, block_id: str, batch_id: str, retry_count: int) -> None:
    """处理失败，增加 retry_count 后重新入队（先 ACK 再 XADD）。超过 3 次则丢弃。"""
    r = await get_redis()
    # 先 ACK 从待处理列表移除
    await r.xack(_PREFIX_STREAM, _CONSUMER_GROUP, message_id)
    if retry_count >= 3:
        logger.warning("[RedisStream] block exceeded 3 retries, discarding msg=%s", message_id)
        return
    # 重新入队，retry_count + 1
    await r.xadd(
        _PREFIX_STREAM,
        fields={"block_id": block_id, "batch_id": batch_id, "retry_count": str(retry_count + 1)},
        maxlen=100000,
    )
    logger.info("[RedisStream] nack msg=%s block=%s retry=%d/3", message_id, block_id, retry_count + 1)


# ═══════════════════════════════════════════════════════════════
# §3.3 版本锁机制
# ═══════════════════════════════════════════════════════════════

async def acquire_lock(block_id: str, teacher_id: str) -> bool:
    """获取块锁（SET NX EX 120）。成功返回 True。"""
    r = await get_redis()
    key = f"{_PREFIX_LOCK}{block_id}"
    result = await r.set(key, teacher_id, nx=True, ex=_LOCK_TTL)
    return result is not None


async def release_lock(block_id: str) -> None:
    """释放块锁。"""
    r = await get_redis()
    key = f"{_PREFIX_LOCK}{block_id}"
    await r.delete(key)


async def get_lock_owner(block_id: str) -> Optional[str]:
    """获取锁持有者。"""
    r = await get_redis()
    key = f"{_PREFIX_LOCK}{block_id}"
    owner = await r.get(key)
    return owner


# ═══════════════════════════════════════════════════════════════
# §2.2 维度向量索引
# ═══════════════════════════════════════════════════════════════

async def store_embedding(dimension_id: str, vector: list[float]) -> None:
    """存储维度嵌入向量（JSON 序列化）。"""
    r = await get_redis()
    key = f"{_PREFIX_EMBEDDING}{dimension_id}"
    await r.set(key, json.dumps(vector, ensure_ascii=False))
    await r.expire(key, REDIS_TTL)


async def get_embedding(dimension_id: str) -> Optional[list[float]]:
    """读取维度嵌入向量。"""
    r = await get_redis()
    key = f"{_PREFIX_EMBEDDING}{dimension_id}"
    raw = await r.get(key)
    if raw is None:
        return None
    return json.loads(raw)


# ═══════════════════════════════════════════════════════════════
# §3.4.4 LangGraph Checkpointer 配置
# ═══════════════════════════════════════════════════════════════

try:
    from langgraph.checkpoint.redis import RedisSaver

    def get_checkpointer():
        """返回 LangGraph RedisSaver checkpointer。"""
        redis_url = (
            f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
            if REDIS_PASSWORD
            else f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
        )
        return RedisSaver.from_conn_string(redis_url)

except ImportError:
    logger.warning("[Redis] langgraph-checkpoint-redis not installed; checkpointer unavailable")

    def get_checkpointer():
        return None
