"""业务路由汇总：固定路径路由先注册，动态路径的通用资源路由最后兜底。"""
from __future__ import annotations

from app.routers import cross, resource, venue_flow

ROUTERS = [cross, venue_flow, resource]
