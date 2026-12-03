import asyncio
import logging
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
from pathlib import Path
from fastapi import Request
import secrets
from starlette.middleware.sessions import SessionMiddleware
from routes.cadastro_usuario import router as cadastro_router
from routes.login import router as login_router
from routes.cadastro_mesa import router as cadastro_mesa_router
from routes.cadastro_setor import router as cadastro_setor_router
from routes.processos import router as processos_router
from routes.processos_preview import router as processos_preview_router
from routes.marcadores import router as marcadores_router
from routes.blocos_assinatura import router as blocos_assinatura_router
from repositories.processos_repository import expirar_sobrestamentos_vencidos
from migrations import run_migrations
app = FastAPI()
BASE_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)


async def _monitorar_sobrestamentos():
    while True:
        try:
            await asyncio.to_thread(expirar_sobrestamentos_vencidos)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Falha ao encerrar sobrestamentos vencidos.")
        await asyncio.sleep(15)


@app.on_event("startup")
async def iniciar_monitoramento_sobrestamentos():
    await asyncio.to_thread(run_migrations)
    app.state.sobrestamento_task = asyncio.create_task(_monitorar_sobrestamentos())


@app.on_event("shutdown")
async def parar_monitoramento_sobrestamentos():
    task = getattr(app.state, "sobrestamento_task", None)
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app.mount("/protocolo", StaticFiles(directory=BASE_DIR / "protocolo-digital"), name="protocolo")

@app.get("/", include_in_schema=False)
def pagina_login(request: Request):
    request.session.clear()
    return FileResponse(BASE_DIR / "protocolo-digital" / "templates" / "login.html")

@app.get("/sistema", include_in_schema=False)
@app.get("/sistema/{path:path}", include_in_schema=False)
def pagina_sistema(request: Request):
    if request.session.get("user_id") is None:
        return RedirectResponse(url="/", status_code=303)
    return FileResponse(BASE_DIR / "protocolo-digital" / "index.html")

app.add_middleware(
    SessionMiddleware,
    secret_key=secrets.token_urlsafe(32),
    max_age=None
)

app.include_router(cadastro_router)

app.include_router(login_router)

app.include_router(cadastro_mesa_router)

app.include_router(cadastro_setor_router)

app.include_router(processos_router)

app.include_router(processos_preview_router)

app.include_router(marcadores_router)

app.include_router(blocos_assinatura_router)

