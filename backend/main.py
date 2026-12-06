from contextlib import asynccontextmanager
from pathlib import Path
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from backend.api.audit import router as audit_router
from backend.api.results import router as results_router
from backend.api.cases import router as cases_router
from backend.api import repairs
from backend.services.jobs import jobs


@asynccontextmanager
async def lifespan(app):
    # Apple Silicon 容器中旧版 solc 的 x86_64 运行时前缀；不影响原生编译器。
    if Path('/usr/x86_64-linux-gnu').is_dir():
        os.environ.setdefault('QEMU_LD_PREFIX', '/usr/x86_64-linux-gnu')
    jobs.recover()
    repairs.recover()
    yield


app = FastAPI(title='SmartContract-Audit', version='0.2.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware,
                   allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
                   allow_methods=['*'], allow_headers=['*'])
app.include_router(audit_router)
app.include_router(results_router)
app.include_router(cases_router)
app.include_router(repairs.router)


@app.get('/health')
def health():
    return {'status': 'ok'}


# 构建完成后同源访问，API 路由优先，前端使用 hash 路由支持直接刷新。
frontend = Path(__file__).resolve().parents[1]/'frontend/dist'
if frontend.is_dir():
    app.mount('/', StaticFiles(directory=frontend, html=True), name='frontend')
