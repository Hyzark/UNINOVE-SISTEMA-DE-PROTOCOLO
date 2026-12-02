from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator, model_validator

from services.login_services import (
    alterar_senha_usuario,
    auth_password,
    CredenciaisInvalidasException,
    SenhaAtualInvalidaException,
)
from repositories.login_repository import get_painel_usuario
from config import TIPO_ADMIN, TIPO_GERENTE
from services.security.auth_services import get_current_user
from services.security.password import validar_politica_senha

router = APIRouter()

@router.get("/sessao")
def consultar_sessao(request: Request):
    user_id = request.session.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Sessão encerrada.")
    dados = get_painel_usuario(user_id)
    if dados is None:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Usuário não encontrado.")
    usuario, mesas = dados
    admin = usuario[3] == TIPO_ADMIN
    perfil = "admin" if admin else "gerente" if usuario[3] == TIPO_GERENTE else "funcionario"
    return {"id": usuario[0], "nome": usuario[1], "email": usuario[2],
            "perfil": perfil, "nivel_acesso": usuario[3], "setor_id": usuario[4],
            "setor": usuario[5], "mesas": mesas}

@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"mensagem": "Logout realizado."}


class Usuarios(BaseModel):
    email: str = Field(min_length=1)
    senha: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def validar_email_empresa(cls, value):
        value = value.strip().lower()
        dominios_permitidos = ("@empresa.sp.gov.br", "@admin.sp.gov.br")
        if value.count("@") != 1 or not value.endswith(dominios_permitidos):
            raise ValueError("Use um e-mail @empresa.sp.gov.br ou @admin.sp.gov.br.")
        return value


class AlteracaoSenha(BaseModel):
    senha_atual: str = Field(min_length=1)
    nova_senha: str = Field(min_length=1)
    confirmacao_senha: str = Field(min_length=1)

    @field_validator("nova_senha")
    @classmethod
    def validar_nova_senha(cls, value):
        return validar_politica_senha(value)

    @model_validator(mode="after")
    def validar_confirmacao(self):
        if self.nova_senha != self.confirmacao_senha:
            raise ValueError("A confirmação não corresponde à nova senha.")
        return self


@router.post("/login")
def create_login_route(request: Request, usuario: Usuarios):
    try:
        user_id, nome, primeiro_login = auth_password(
            usuario.email,
            usuario.senha
        )

        request.session["user_id"] = user_id

        return {
            "message": f"Bem-vindo, {nome}!",
            "primeiro_login": primeiro_login,
        }

    except CredenciaisInvalidasException:
        raise HTTPException(
            status_code=401,
            detail="Email ou senha inválidos."
        )


@router.post("/senha")
def trocar_senha(dados: AlteracaoSenha, user_id: int = Depends(get_current_user)):
    try:
        alterar_senha_usuario(user_id, dados.senha_atual, dados.nova_senha)
    except SenhaAtualInvalidaException as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"mensagem": "Senha alterada com sucesso."}
