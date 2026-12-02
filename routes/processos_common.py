"""Dependências e utilitários compartilhados pelas rotas de processos."""

from pathlib import Path

from fastapi import HTTPException, Request

from config import TIPO_ADMIN, TIPO_FUNCIONARIO, TIPO_GERENTE
from repositories.login_repository import get_usuario_by_id
from services.security.auth_services import get_current_user


def _nome_com_extensao(titulo, extensao):
    titulo_path = Path(titulo)
    if not extensao or titulo_path.suffix.lower() == extensao.lower():
        return titulo
    return f"{titulo_path.stem if titulo_path.suffix else titulo}{extensao}"


def require_operador(request: Request):
    user_id = get_current_user(request)
    usuario = get_usuario_by_id(user_id)
    if usuario is None or usuario[3] not in (TIPO_FUNCIONARIO, TIPO_GERENTE, TIPO_ADMIN):
        raise HTTPException(status_code=403, detail="Acesso permitido somente a usuários do setor.")
    return user_id

