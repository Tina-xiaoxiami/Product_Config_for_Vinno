"""
FastAPI 主入口
"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import engine, init_db
from app.integrations.release_workbench import install_release_workbench
from app.api import series, models, config, versions, drafts, import_export, enums, version_cleanup
from app.api import probe_categories, probe_models as probe_models_api, applications, features, template_features, probe_config, probe_import
from app.api import probe_workspace
from app.api import knowledge, knowledge_release_history, knowledge_parameters
from app.api import knowledge_document_answer
from app.api import feature_import
from app.api import feature_standards
from app.api import release
from app.api import competitor_bridge
from app.api import registration
from app.api import measurements, measurement_workspace

app = FastAPI(
    title="产品配置管理系统",
    description="产品配置数据的版本管理和对比分析",
    version="1.0.0"
)

# CORS配置 - 从环境变量读取允许的域名
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3006,http://127.0.0.1:3006").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(series.router, prefix="/api/series", tags=["产品系列"])
app.include_router(models.router, prefix="/api/models", tags=["产品型号"])
app.include_router(config.router, prefix="/api/config", tags=["配置数据"])
app.include_router(versions.router, prefix="/api/versions", tags=["版本管理"])
app.include_router(drafts.router, prefix="/api/drafts", tags=["草稿管理"])
app.include_router(import_export.router, prefix="/api/import-export", tags=["导入导出"])
app.include_router(enums.router, prefix="/api/enums", tags=["枚举值"])
app.include_router(version_cleanup.router, prefix="/api/version-cleanup", tags=["版本清理"])
app.include_router(probe_categories.router, prefix="/api/probe-categories", tags=["探头类别"])
app.include_router(probe_models_api.router, prefix="/api/probe-models", tags=["探头型号"])
app.include_router(applications.router, prefix="/api/applications", tags=["应用定义"])
app.include_router(features.router, prefix="/api/features", tags=["功能管理"])
app.include_router(feature_import.router, prefix="/api/features/import", tags=["功能主数据导入"])
app.include_router(feature_standards.router, prefix="/api/features/standards", tags=["功能名称标准"])
app.include_router(template_features.router, prefix="/api/template-features", tags=["模板配置"])
app.include_router(probe_workspace.router, prefix="/api/probes/workspaces", tags=["探头发布工作区"])
app.include_router(probe_config.router, prefix="/api/probes/config", tags=["探头配置"])
app.include_router(probe_import.router, prefix="/api/probes", tags=["探头导入"])
app.include_router(knowledge.router, prefix="/api/knowledge", tags=["产品知识库"])
app.include_router(competitor_bridge.router, prefix="/api/competitor-bridge", tags=["竞品只读接口"])
app.include_router(knowledge_release_history.router, prefix="/api/knowledge")
app.include_router(knowledge_parameters.router, prefix="/api/knowledge")
app.include_router(knowledge_document_answer.router, prefix="/api/knowledge")
app.include_router(measurements.router, prefix="/api/measurements", tags=["测量库"])
app.include_router(measurement_workspace.router, prefix="/api/measurement-workspace", tags=["测量库版本工作区"])
app.include_router(release.router, prefix="/api/release", tags=["功能发布"])
app.include_router(
    registration.router,
    prefix="/api/registrations",
    tags=["注册主数据与产品策略"],
)

if engine.url.get_backend_name() != "sqlite" or not engine.url.database:
    raise RuntimeError("发布工作区当前仅支持从同一 SQLite 配置主库只读查询。")
release_workbench_app = install_release_workbench(
    app,
    canonical_database=engine.url.database,
)


@app.on_event("startup")
async def startup():
    """启动时初始化数据库"""
    await init_db()


@app.get("/")
async def root():
    return {"message": "产品配置管理系统 API"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8086)
