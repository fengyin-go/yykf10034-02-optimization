"""跨模块固定路径接口：必须早于 /api/{module}/{entry_id} 注册，否则会被动态路径抢先匹配。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.schemas import ActionPayload

router = APIRouter(prefix="/api", tags=["跨模块"])


@router.get("/_cross/snapshot")
def cross_module_snapshot() -> dict[str, object]:
    """跨模块联动快照：返回所有模块间联动的当前状态。"""
    from app.services.cross_module import cross_module_snapshot as get_snapshot
    return get_snapshot()


@router.post("/_cross/dataflow")
def execute_data_flow(payload: ActionPayload) -> dict[str, object]:
    """执行跨模块数据流编排。payload.action 为数据流名称，payload.remark 为参数。"""
    from app.services.data_flow import execute_flow
    result = execute_flow(payload.action, payload.remark)
    return {"ok": True, "flow": payload.action, "result": result}
