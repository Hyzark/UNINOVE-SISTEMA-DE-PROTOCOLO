from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from repositories.login_repository import get_painel_usuario
from repositories.processos_repository import obter_mesa_do_usuario, obter_vinculo_processo
from repositories.marcadores_repository import (
    atualizar_marcadores_processo,
    excluir_marcador,
    listar_historico_marcadores,
    listar_marcadores,
    listar_marcadores_processo,
    listar_processos_marcadores,
    salvar_marcador,
)
from routes.processos import exigir_mesa_atual_do_processo, require_operador

router = APIRouter()


class Marcador(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nome: str = Field(min_length=1, max_length=40)
    icone: str = Field(min_length=1, max_length=8)
    cor: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    descricao: str = Field(default="", max_length=100)


class AssociacaoMarcadores(BaseModel):
    marcador_ids: list[int] = Field(max_length=100)


def _sector_id(user_id):
    painel = get_painel_usuario(user_id)
    if painel is None or painel[0][4] is None:
        raise HTTPException(status_code=403, detail="Usuário sem setor ativo.")
    return painel[0][4]


def _mesa_id(request, user_id):
    mesa_id = request.session.get("mesa_id")
    if mesa_id is None:
        raise HTTPException(status_code=400, detail="Selecione uma mesa antes de acessar os marcadores.")
    if obter_mesa_do_usuario(user_id, mesa_id) is None:
        request.session.pop("mesa_id", None)
        raise HTTPException(status_code=403, detail="A mesa selecionada não está disponível para este usuário.")
    return mesa_id


@router.get("/marcadores")
def obter_marcadores(request: Request, user_id: int = Depends(require_operador)):
    return listar_marcadores(_mesa_id(request, user_id))


@router.get("/marcadores/processos")
def obter_processos_com_marcadores(request: Request, user_id: int = Depends(require_operador)):
    return listar_processos_marcadores(user_id, _mesa_id(request, user_id))


@router.get("/marcadores/historico")
def obter_historico_marcadores(request: Request, user_id: int = Depends(require_operador)):
    return [{"criado_em": row[0], "acao": row[1], "descricao": row[2],
             "usuario": row[3], "processo": row[4]}
            for row in listar_historico_marcadores(user_id, _mesa_id(request, user_id))]


@router.get("/processos/{processo_id}/marcadores/dados")
def obter_marcadores_processo(processo_id: int, request: Request,
                              user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    if obter_vinculo_processo(user_id, processo_id, request.session.get("mesa_id")):
        raise HTTPException(status_code=403, detail="Processos vinculados não possuem marcadores próprios.")
    result = listar_marcadores_processo(user_id, processo_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado no seu setor.")
    return result


@router.post("/marcadores", status_code=201)
def criar_marcador(marcador: Marcador, request: Request, user_id: int = Depends(require_operador)):
    marker_id = salvar_marcador(user_id, _sector_id(user_id), _mesa_id(request, user_id), marcador.nome,
                                marcador.icone, marcador.cor, marcador.descricao)
    if marker_id is None:
        raise HTTPException(status_code=409, detail="Já existe um marcador com esse nome.")
    return {"id": marker_id, "mensagem": "Marcador criado."}


@router.put("/marcadores/{marcador_id}")
def atualizar_marcador(marcador_id: int, marcador: Marcador,
                       request: Request,
                       user_id: int = Depends(require_operador)):
    result = salvar_marcador(user_id, _sector_id(user_id), _mesa_id(request, user_id), marcador.nome,
                             marcador.icone, marcador.cor, marcador.descricao, marcador_id)
    if result is None:
        raise HTTPException(status_code=409, detail="Já existe um marcador com esse nome.")
    if result is False:
        raise HTTPException(status_code=404, detail="Marcador não encontrado.")
    return {"mensagem": "Marcador atualizado."}


@router.delete("/marcadores/{marcador_id}")
def remover_marcador(marcador_id: int, request: Request, user_id: int = Depends(require_operador)):
    if not excluir_marcador(user_id, _sector_id(user_id), _mesa_id(request, user_id), marcador_id):
        raise HTTPException(status_code=404, detail="Marcador não encontrado.")
    return {"mensagem": "Marcador excluído."}


@router.put("/processos/{processo_id}/marcadores")
def definir_marcadores_processo(processo_id: int, associacao: AssociacaoMarcadores,
                                request: Request,
                                user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    if obter_vinculo_processo(user_id, processo_id, request.session.get("mesa_id")):
        raise HTTPException(status_code=403, detail="Processos vinculados não possuem marcadores próprios.")
    result = atualizar_marcadores_processo(
        user_id, _sector_id(user_id), processo_id, associacao.marcador_ids
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado no seu setor.")
    if result is False:
        raise HTTPException(status_code=422, detail="Um ou mais marcadores não existem.")
    return {"mensagem": "Marcadores do processo atualizados."}
