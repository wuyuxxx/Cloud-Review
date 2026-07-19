"""LLM 模块入口 — 仅做 re-export 保持向后兼容。"""
from app.llm.adapter import RoleBasedAdapter as ZhipuAdapter, get_llm_adapter

__all__ = ["ZhipuAdapter", "get_llm_adapter"]
