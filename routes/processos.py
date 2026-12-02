from pathlib import Path
import logging
from typing import Literal
from datetime import datetime, timezone
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree
import csv
import mimetypes
import posixpath
from itertools import islice
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict

from config import TIPO_ADMIN, TIPO_FUNCIONARIO, TIPO_GERENTE
from repositories.login_repository import get_usuario_by_id
from repositories.processos_repository import (
    listar_mesas_usuario, obter_mesa_do_usuario,
    listar_processos_da_mesa, buscar_processos_setor, obter_processo, obter_documento,
    listar_processos_disponibilizados, concluir_processo,
    listar_setores_destino_tramitacao, listar_mesas_destino_tramitacao, tramitar_processo,
    remover_documento, permissao_edicao_documento_editorial, atualizar_nivel_acesso_processo,
    listar_usuarios_para_acesso_exclusivo, listar_acessos_exclusivos,
    conceder_acesso_exclusivo, revogar_acesso_exclusivo,
    listar_comentarios_processo, adicionar_comentario_processo,
    listar_processos_anexaveis, listar_processos_anexados,
    obter_vinculo_processo, anexar_processo, desvincular_processo,
    listar_processos_relacionados, processo_relacionado_automaticamente,
    criar_processo_relacionado, sobrestar_processo, remover_sobrestamento
)
from services.processos_services import cadastrar_processo, ErroAoCriarProcesso
from services.documentos_services import salvar_documento, atualizar_documento, ErroDocumento
from services.documentos_editoriais_services import (
    salvar_documento_editorial, ErroDocumentoEditorial
)
from repositories.processos_repository import (
    obter_documento_editorial,
)
from repositories.processos_repository import atualizar_situacao_processo
from repositories.marcadores_repository import listar_marcadores_dos_processos
from services.security.auth_services import get_current_user

router = APIRouter()
logger = logging.getLogger(__name__)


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


def exigir_mesa_atual_do_processo(request: Request, user_id: int, processo_id: int,
                                 permitir_sobrestado: bool = False,
                                 permitir_concluido: bool = False):
    mesa_id = request.session.get("mesa_id")
    if mesa_id is None:
        raise HTTPException(status_code=400, detail="Selecione uma mesa antes de alterar o processo.")
    mesa = obter_mesa_do_usuario(user_id, mesa_id)
    if mesa is None:
        request.session.pop("mesa_id", None)
        raise HTTPException(status_code=403, detail="A mesa selecionada não está disponível para este usuário.")
    dados = obter_processo(user_id, processo_id, mesa_id)
    if dados is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado no seu setor.")
    if dados[0][10] != mesa[0]:
        raise HTTPException(status_code=403, detail="Processo de outra mesa disponível somente para consulta.")
    if dados[0][4] == "Sobrestado" and not permitir_sobrestado:
        raise HTTPException(status_code=423, detail="O processo está sobrestado e permite somente consulta ou remoção do sobrestamento.")
    if dados[0][4] == "Concluído" and not permitir_concluido:
        raise HTTPException(status_code=423, detail="O processo foi concluído e não permite mais alterações.")
    return dados


def exigir_edicao_processo(request: Request, user_id: int, processo_id: int):
    mesa_id = request.session.get("mesa_id")
    if mesa_id is None:
        raise HTTPException(status_code=400, detail="Selecione uma mesa antes de editar o processo.")
    mesa = obter_mesa_do_usuario(user_id, mesa_id)
    if mesa is None:
        request.session.pop("mesa_id", None)
        raise HTTPException(status_code=403, detail="A mesa selecionada não está disponível para este usuário.")
    dados = obter_processo(user_id, processo_id, mesa_id)
    if dados is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado ou sem acesso.")
    processo = dados[0]
    if processo[4] == "Sobrestado":
        raise HTTPException(status_code=423, detail="O processo está sobrestado e permite somente consulta ou remoção do sobrestamento.")
    if processo[4] == "Concluído":
        raise HTTPException(status_code=423, detail="O processo foi concluído e não permite mais alterações.")
    if processo[10] == mesa[0]:
        return dados, "mesa"
    if processo[15]:
        return dados, "exclusivo"
    raise HTTPException(status_code=403, detail="Este processo está disponível somente para consulta.")


class SelecaoMesa(BaseModel):
    mesa_id: int = Field(gt=0)


class AtualizacaoSituacao(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    situacao: Literal["Em análise", "Em andamento", "Aguardando solicitação"]


class AtualizacaoNivelAcesso(BaseModel):
    nivel_acesso: Literal["publico", "restrito", "privado"]


class UsuarioAcessoExclusivo(BaseModel):
    usuario_id: int = Field(gt=0)


class ComentarioProcesso(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    texto: str = Field(min_length=1, max_length=5000)


class TramitacaoProcesso(BaseModel):
    mesa_destino_id: int = Field(gt=0)


class AnexoProcesso(BaseModel):
    processo_anexado_id: int = Field(gt=0)


class NovoProcessoRelacionado(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    assunto: str = Field(min_length=1, max_length=200)
    descricao: str = Field(default="", max_length=5000)
    nivel_acesso: Literal["publico", "restrito", "privado"] = "restrito"


class SobrestamentoProcesso(BaseModel):
    sobrestado_ate: datetime


class ConfirmacaoConclusao(BaseModel):
    confirmacao: str = Field(min_length=1, max_length=30)


class Processo(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    assunto: str = Field(min_length=1, max_length=200)
    descricao: str = Field(default="", max_length=5000)
    nivel_acesso: Literal["publico", "restrito", "privado"] = "restrito"


class DocumentoEditorial(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nome: str = Field(min_length=1, max_length=200)
    conteudo_html: str = Field(min_length=1, max_length=10 * 1024 * 1024)
    margem_horizontal: float = Field(default=0.0529166667, ge=0, le=5)
    margem_vertical: float = Field(default=0.0529166667, ge=0, le=5)
    tipo_documento: Literal["Arquivo", "Despacho", "Termo de encerramento"] = "Arquivo"


@router.get("/minhas-mesas")
def minhas_mesas(user_id: int = Depends(require_operador)):
    return [{"id": mesa[0], "nome": mesa[1], "setor_id": mesa[2], "setor": mesa[3]}
            for mesa in listar_mesas_usuario(user_id)]


@router.post("/mesa-atual")
def selecionar_mesa(selecao: SelecaoMesa, request: Request, user_id: int = Depends(require_operador)):
    mesa = obter_mesa_do_usuario(user_id, selecao.mesa_id)
    if mesa is None:
        raise HTTPException(status_code=403, detail="A mesa não pertence ao seu setor ou está inativa.")
    request.session["mesa_id"] = mesa[0]
    return {"id": mesa[0], "nome": mesa[1], "setor_id": mesa[2], "setor": mesa[3]}


@router.post("/processos")
def criar_processo_route(processo: Processo, request: Request, user_id: int = Depends(require_operador)):
    mesa_id = request.session.get("mesa_id")
    if mesa_id is None:
        raise HTTPException(status_code=400, detail="Selecione uma mesa antes de criar um processo.")
    mesa = obter_mesa_do_usuario(user_id, mesa_id)
    if mesa is None:
        request.session.pop("mesa_id", None)
        raise HTTPException(status_code=403, detail="A mesa selecionada não está mais disponível.")
    try:
        processo_id, numero = cadastrar_processo(
            processo.assunto, processo.descricao, mesa[0], mesa[2], user_id, processo.nivel_acesso
        )
    except ErroAoCriarProcesso as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"mensagem": "Processo criado com sucesso!", "id": processo_id, "numero": numero}


@router.get("/mesas/{mesa_id}/processos")
def processos_da_mesa(mesa_id: int, request: Request, user_id: int = Depends(require_operador)):
    mesa = obter_mesa_do_usuario(user_id, mesa_id)
    if mesa is None:
        raise HTTPException(status_code=403, detail="A mesa não pertence ao seu setor ou está inativa.")
    request.session["mesa_id"] = mesa_id
    processos = listar_processos_da_mesa(user_id, mesa_id)
    marcadores = listar_marcadores_dos_processos([p[0] for p in processos])
    return [{"id": p[0], "numero": p[1], "assunto": p[2], "situacao": p[3],
             "marcadores": marcadores.get(p[0], []),
             "criado_em": p[4], "criado_por": p[5], "atualizado_em": p[6],
             "nivel_acesso": p[7], "mesa_id": p[8], "sobrestado_ate": p[9]} for p in processos]


@router.get("/mesas/{mesa_id}/processos/concluidos")
def processos_concluidos_da_mesa(mesa_id: int, request: Request,
                                 user_id: int = Depends(require_operador)):
    mesa = obter_mesa_do_usuario(user_id, mesa_id)
    if mesa is None:
        raise HTTPException(status_code=403, detail="A mesa não pertence ao seu setor ou está inativa.")
    request.session["mesa_id"] = mesa_id
    processos = listar_processos_da_mesa(user_id, mesa_id, concluidos=True)
    marcadores = listar_marcadores_dos_processos([p[0] for p in processos])
    return [{"id": p[0], "numero": p[1], "assunto": p[2], "situacao": p[3],
             "marcadores": marcadores.get(p[0], []), "criado_em": p[4],
             "criado_por": p[5], "atualizado_em": p[6], "nivel_acesso": p[7],
             "mesa_id": p[8], "mesa": mesa[1], "sobrestado_ate": p[9]} for p in processos]


@router.get("/processos/busca")
def buscar_processos(request: Request,
                     termo: str = Query(..., min_length=1, max_length=200),
                     user_id: int = Depends(require_operador)):
    termo = termo.strip()
    if not termo:
        raise HTTPException(status_code=422, detail="Digite um número ou assunto para pesquisar.")
    processos = buscar_processos_setor(user_id, termo, request.session.get("mesa_id"))
    return [{"id": p[0], "numero": p[1], "assunto": p[2], "situacao": p[3],
             "atualizado_em": p[4], "mesa": p[5], "criado_por": p[6]} for p in processos]


@router.get("/processos/disponibilizados")
def processos_disponibilizados(user_id: int = Depends(require_operador)):
    processos = listar_processos_disponibilizados(user_id)
    return [{"id": p[0], "numero": p[1], "assunto": p[2], "situacao": p[3],
             "criado_em": p[4], "atualizado_em": p[5], "mesa": p[6], "sobrestado_ate": p[7]} for p in processos]


@router.get("/processos/{processo_id}/setores-destino")
def setores_destino_tramitacao(processo_id: int, request: Request,
                               termo: str = Query(..., min_length=1, max_length=100),
                               user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    mesa_origem_id = request.session.get("mesa_id")
    setores = listar_setores_destino_tramitacao(processo_id, user_id, mesa_origem_id, termo)
    return [{"id": row[0], "nome": row[1], "mesas_disponiveis": row[2]} for row in setores]


@router.get("/processos/{processo_id}/setores-destino/{setor_id}/mesas")
def mesas_destino_tramitacao(processo_id: int, setor_id: int, request: Request,
                             user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    mesas = listar_mesas_destino_tramitacao(
        processo_id, user_id, request.session.get("mesa_id"), setor_id
    )
    return [{"id": row[0], "nome": row[1]} for row in mesas]


@router.post("/processos/{processo_id}/tramitacoes")
def tramitar_processo_route(processo_id: int, tramitacao: TramitacaoProcesso,
                            request: Request, user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    resultado = tramitar_processo(
        user_id, processo_id, request.session.get("mesa_id"), tramitacao.mesa_destino_id
    )
    if resultado is None:
        raise HTTPException(status_code=404, detail="Processo ou mesa de destino não encontrado.")
    if resultado.get("erro"):
        raise HTTPException(status_code=422, detail=resultado["erro"])
    mensagem = f"Processo {resultado['numero']} tramitado para a mesa {resultado['mesa_destino']}."
    if resultado.get("vinculos_desfeitos"):
        total = resultado["vinculos_desfeitos"]
        mensagem += f" {total} vínculo(s) de dossiê foram desfeito(s) e registrados no histórico."
    return {
        "mensagem": mensagem,
        **resultado,
    }


@router.get("/processos/{processo_id}")
def detalhes_processo(processo_id: int, request: Request, user_id: int = Depends(require_operador)):
    dados = obter_processo(user_id, processo_id, request.session.get("mesa_id"))
    if dados is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado no seu setor.")
    p, eventos, documentos, documentos_editoriais = dados
    mesa_selecionada = request.session.get("mesa_id")
    mesmo_mesa = mesa_selecionada is not None and int(mesa_selecionada) == p[10]
    acesso_exclusivo = bool(p[15]) and not mesmo_mesa and mesa_selecionada is not None
    somente_leitura = not mesmo_mesa and not acesso_exclusivo
    processo_relacionado = processo_relacionado_automaticamente(processo_id)
    processos_anexados = listar_processos_anexados(user_id, processo_id, mesa_selecionada)
    vinculo = obter_vinculo_processo(user_id, processo_id, mesa_selecionada)
    marcador_rows = [] if vinculo else listar_marcadores_dos_processos([processo_id]).get(processo_id, [])
    processos_relacionados = listar_processos_relacionados(user_id, processo_id, mesa_selecionada)
    return {
        "id": p[0], "numero": p[1], "assunto": p[2], "descricao": p[3],
        "situacao": p[4], "criado_em": p[5], "atualizado_em": p[6],
        "criado_por_id": p[7], "criado_por": p[8], "setor": p[9],
        "mesa_id": p[10], "mesa": p[11],
        "somente_leitura": somente_leitura, "acesso_exclusivo": acesso_exclusivo,
        "nivel_acesso": p[12], "gerente_nome": p[13], "gerente_cargo": p[14],
        "sobrestado_ate": p[16],
        "marcadores": marcador_rows,
        "processo_relacionado": processo_relacionado,
        "processos_relacionados": [{"id": row[0], "numero": row[1]} for row in processos_relacionados],
        "processos_anexados": [{"id": row[0], "numero": row[1]} for row in processos_anexados],
        "vinculo_processo": {"processo_principal_id": vinculo[0], "processo_principal": vinculo[1]} if vinculo else None,
        "historico": [{"acao": e[0], "descricao": e[1], "criado_em": e[2], "usuario": e[3]}
                      for e in eventos],
        "documentos": [{"id": d[0], "nome": d[1], "tipo": d[2], "tamanho_bytes": d[3],
                        "criado_em": d[4], "enviado_por": d[5], "criado_por_id": d[6],
                        "documento_editorial_id": d[7], "assinado": bool(d[9]),
                        "pode_editar": not somente_leitura and (acesso_exclusivo or (d[8] if d[7] is not None else d[6]) == user_id) and not bool(d[9]),
                        "pode_remover": not somente_leitura and (acesso_exclusivo or (d[8] if d[7] is not None else d[6]) == user_id) and not bool(d[9])}
                       for d in documentos],
        "documentos_editoriais": [{"id": d[0], "nome": d[1], "criado_em": d[2],
                                   "atualizado_em": d[3], "pdf_documento_id": d[4],
                                   "tipo_documento": d[5], "criado_por_id": d[6],
                                   "assinado": bool(d[7]), "pode_editar": not somente_leitura and (acesso_exclusivo or d[6] == user_id) and not bool(d[7]),
                                   "pode_remover": not somente_leitura and (acesso_exclusivo or d[6] == user_id) and not bool(d[7])}
                                  for d in documentos_editoriais]
    }


@router.post("/processos/{processo_id}/sobrestamento")
def sobrestar_processo_route(processo_id: int, sobrestamento: SobrestamentoProcesso,
                             request: Request, user_id: int = Depends(require_operador)):
    prazo = sobrestamento.sobrestado_ate
    if prazo.tzinfo is None or prazo.utcoffset() is None:
        raise HTTPException(status_code=422, detail="Informe uma data e hora válidas para encerrar o sobrestamento.")
    prazo_utc = prazo.astimezone(timezone.utc)
    if prazo_utc <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="O prazo do sobrestamento deve estar no futuro.")
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    resultado = sobrestar_processo(
        user_id, processo_id, request.session.get("mesa_id"),
        prazo_utc.strftime("%Y-%m-%d %H:%M:%S")
    )
    if resultado is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado na mesa atual.")
    if resultado.get("erro"):
        raise HTTPException(status_code=409, detail=resultado["erro"])
    return {"mensagem": f"Processo {resultado['numero']} sobrestado até {prazo_utc.isoformat()}.",
            "sobrestado_ate": prazo_utc.isoformat()}


@router.post("/processos/{processo_id}/concluir")
def concluir_processo_route(processo_id: int, confirmacao: ConfirmacaoConclusao,
                            request: Request, user_id: int = Depends(require_operador)):
    if confirmacao.confirmacao.strip().casefold() != "concluir":
        raise HTTPException(status_code=422, detail='Digite exatamente "concluir" para confirmar.')
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    resultado = concluir_processo(user_id, processo_id, request.session.get("mesa_id"))
    if isinstance(resultado, dict) and resultado.get("erro"):
        raise HTTPException(status_code=409, detail=resultado["erro"])
    if resultado is None:
        raise HTTPException(status_code=409, detail="Não foi possível concluir este processo na mesa atual.")
    return {"mensagem": f"Processo {resultado['numero']} concluído. Ele ficará disponível na lista de concluídos."}


@router.delete("/processos/{processo_id}/sobrestamento")
def remover_sobrestamento_route(processo_id: int, request: Request,
                                user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id, permitir_sobrestado=True)
    resultado = remover_sobrestamento(user_id, processo_id, request.session.get("mesa_id"))
    if resultado is None:
        raise HTTPException(status_code=404, detail="Processo sobrestado não encontrado na mesa atual.")
    return {"mensagem": f"Sobrestamento do processo {resultado['numero']} removido. Status restaurado para {resultado['situacao']}.",
            **resultado}


@router.post("/processos/{processo_id}/relacionados", status_code=201)
def criar_processo_relacionado_route(processo_id: int, novo: NovoProcessoRelacionado,
                                     request: Request, user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id, permitir_concluido=True)
    resultado = criar_processo_relacionado(
        user_id, processo_id, request.session.get("mesa_id"),
        novo.assunto, novo.descricao, novo.nivel_acesso
    )
    if resultado is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado na mesa atual.")
    return {
        "id": resultado["id"], "numero": resultado["numero"],
        "mensagem": f"Processo relacionado {resultado['numero']} criado e registrado no histórico."
    }


@router.get("/processos/{processo_id}/anexaveis")
def processos_anexaveis(processo_id: int, request: Request,
                        user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id, permitir_concluido=True)
    mesa_id = request.session.get("mesa_id")
    return [{"id": row[0], "numero": row[1], "assunto": row[2]}
            for row in listar_processos_anexaveis(user_id, processo_id, mesa_id)]


@router.post("/processos/{processo_id}/anexados", status_code=201)
def anexar_processo_route(processo_id: int, anexo: AnexoProcesso, request: Request,
                          user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id, permitir_concluido=True)
    resultado = anexar_processo(
        user_id, processo_id, anexo.processo_anexado_id, request.session.get("mesa_id")
    )
    if resultado is None:
        raise HTTPException(status_code=404, detail="Os processos precisam pertencer à mesa atual.")
    if resultado.get("erro"):
        raise HTTPException(status_code=409, detail=resultado["erro"])
    return {"mensagem": f"Processo {resultado['processo_anexado']} anexado ao processo {resultado['processo_principal']} e registrado no histórico."}


@router.delete("/processos/{processo_id}/vinculo")
def desvincular_processo_route(processo_id: int, request: Request,
                               user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    resultado = desvincular_processo(user_id, processo_id, request.session.get("mesa_id"))
    if resultado is None:
        raise HTTPException(status_code=404, detail="Este processo não está anexado a outro processo nesta mesa.")
    return {"mensagem": f"Processo {resultado['processo_anexado']} desvinculado de {resultado['processo_principal']} e registrado no histórico.", **resultado}


@router.get("/processos/{processo_id}/comentarios")
def comentarios_processo(processo_id: int, request: Request,
                         user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    mesa_id = request.session.get("mesa_id")
    comentarios = listar_comentarios_processo(user_id, processo_id, mesa_id)
    return [{"id": row[0], "texto": row[1], "criado_em": row[2], "usuario": row[3]}
            for row in (comentarios or [])]


@router.post("/processos/{processo_id}/comentarios", status_code=201)
def adicionar_comentario(processo_id: int, comentario: ComentarioProcesso,
                         request: Request, user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    mesa_id = request.session.get("mesa_id")
    comentario_id = adicionar_comentario_processo(user_id, processo_id, mesa_id, comentario.texto)
    if comentario_id is None:
        raise HTTPException(status_code=403, detail="Não foi possível salvar o comentário nesta mesa.")
    return {"id": comentario_id, "mensagem": "Comentário salvo nesta mesa."}


@router.patch("/processos/{processo_id}/situacao")
def atualizar_situacao(processo_id: int, atualizacao: AtualizacaoSituacao,
                        request: Request,
                        user_id: int = Depends(require_operador)):
    _dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
    if not atualizar_situacao_processo(user_id, processo_id, atualizacao.situacao, request.session.get("mesa_id")):
        raise HTTPException(status_code=404, detail="Processo não encontrado no seu setor.")
    return {"mensagem": "Situação do processo atualizada.", "situacao": atualizacao.situacao}


@router.patch("/processos/{processo_id}/nivel-acesso")
def atualizar_nivel_acesso(processo_id: int, atualizacao: AtualizacaoNivelAcesso,
                           request: Request,
                           user_id: int = Depends(require_operador)):
    mesa_id = request.session.get("mesa_id")
    exigir_mesa_atual_do_processo(request, user_id, processo_id, permitir_concluido=True)
    resultado = atualizar_nivel_acesso_processo(user_id, processo_id, mesa_id, atualizacao.nivel_acesso)
    if resultado is None:
        raise HTTPException(status_code=404, detail="Processo não encontrado nesta mesa.")
    nivel_anterior, alterado = resultado
    return {
        "mensagem": "Privacidade atualizada e registrada no andamento." if alterado else "O processo já está com esse nível de acesso.",
        "nivel_acesso": atualizacao.nivel_acesso,
        "nivel_anterior": nivel_anterior,
        "alterado": alterado,
    }


@router.get("/processos/{processo_id}/acesso-exclusivo")
def obter_acessos_exclusivos(processo_id: int, request: Request,
                             user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    return listar_acessos_exclusivos(processo_id)


@router.get("/processos/{processo_id}/acesso-exclusivo/usuarios")
def buscar_usuarios_acesso_exclusivo(processo_id: int, request: Request,
                                     campo: Literal["nome", "email"] = "nome",
                                     termo: str = Query(..., min_length=1, max_length=100),
                                     user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    return [{"id": row[0], "nome": row[1], "email": row[2], "cargo": row[3],
             "perfil": {TIPO_ADMIN: "Administrador", TIPO_GERENTE: "Gestor", TIPO_FUNCIONARIO: "Funcionário"}.get(row[4], "Usuário"),
             "setor": row[5] or "Sem setor"}
            for row in listar_usuarios_para_acesso_exclusivo(processo_id, user_id, campo, termo)]


@router.post("/processos/{processo_id}/acesso-exclusivo")
def conceder_acesso_exclusivo_route(processo_id: int, acesso: UsuarioAcessoExclusivo,
                                    request: Request, user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    result = conceder_acesso_exclusivo(
        user_id, processo_id, request.session.get("mesa_id"), acesso.usuario_id
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Processo ou usuário ativo não encontrado.")
    return {"mensagem": "Acesso exclusivo concedido e registrado no andamento." if result["criado"] else "Este usuário já possui acesso ao processo.", **result}


@router.delete("/processos/{processo_id}/acesso-exclusivo/{usuario_id}")
def revogar_acesso_exclusivo_route(processo_id: int, usuario_id: int, request: Request,
                                  user_id: int = Depends(require_operador)):
    exigir_mesa_atual_do_processo(request, user_id, processo_id)
    result = revogar_acesso_exclusivo(
        user_id, processo_id, request.session.get("mesa_id"), usuario_id
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Acesso exclusivo não encontrado nesta mesa.")
    return {"mensagem": "Acesso exclusivo revogado e registrado no andamento.", **result}


@router.get("/documentos-editoriais/{documento_id}")
def detalhes_documento_editorial(documento_id: int, request: Request,
                                user_id: int = Depends(require_operador)):
    documento = obter_documento_editorial(user_id, documento_id, request.session.get("mesa_id"))
    if documento is None:
        raise HTTPException(status_code=404, detail="Documento não encontrado no seu setor.")
    return {"id": documento[0], "processo_id": documento[1], "nome": documento[2],
            "conteudo_html": documento[3], "margem_horizontal": documento[4],
            "margem_vertical": documento[5], "tipo_documento": documento[6]}


@router.post("/processos/{processo_id}/documentos-editoriais", status_code=201)
def criar_documento_editorial_route(processo_id: int, documento: DocumentoEditorial,
                                    request: Request,
                                    user_id: int = Depends(require_operador)):
    _dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
    try:
        resultado = salvar_documento_editorial(
            processo_id, None, documento.nome, documento.conteudo_html,
            documento.margem_horizontal, documento.margem_vertical,
            documento.tipo_documento, user_id
        )
    except ErroDocumentoEditorial as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Erro ao criar documento editorial no processo %s", processo_id)
        raise HTTPException(status_code=500, detail="Erro interno ao salvar o documento. Consulte o log do servidor.") from exc
    return {"mensagem": "Documento salvo e convertido em PDF.", "documento": resultado}


@router.put("/documentos-editoriais/{documento_id}")
def atualizar_documento_editorial_route(documento_id: int, documento: DocumentoEditorial,
                                        request: Request,
                                        user_id: int = Depends(require_operador)):
    existente = obter_documento_editorial(user_id, documento_id, request.session.get("mesa_id"))
    if existente is None:
        raise HTTPException(status_code=404, detail="Documento não encontrado no seu setor.")
    _dados, tipo_acesso = exigir_edicao_processo(request, user_id, existente[1])
    pode_editar_documento = permissao_edicao_documento_editorial(user_id, documento_id, request.session.get("mesa_id"))
    if not (pode_editar_documento or (tipo_acesso == "exclusivo" and not existente[8])):
        raise HTTPException(status_code=403, detail="Este documento assinado ou criado por outro usuário não pode ser editado.")
    try:
        resultado = salvar_documento_editorial(
            existente[1], documento_id, documento.nome, documento.conteudo_html,
            documento.margem_horizontal, documento.margem_vertical,
            documento.tipo_documento, user_id,
            permitir_edicao_terceiros=tipo_acesso == "exclusivo"
        )
    except ErroDocumentoEditorial as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Erro ao atualizar documento editorial %s", documento_id)
        raise HTTPException(status_code=500, detail="Erro interno ao atualizar o documento. Consulte o log do servidor.") from exc
    return {"mensagem": "Documento atualizado e PDF substituído.", "documento": resultado}


@router.post("/processos/{processo_id}/documentos", status_code=201)
async def anexar_documento(processo_id: int, request: Request,
                           titulo: str = Form(..., min_length=1, max_length=200),
                           arquivo: UploadFile = File(...),
                           user_id: int = Depends(require_operador)):
    try:
        _dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
        documento = await salvar_documento(processo_id, arquivo, user_id, titulo)
    except ErroDocumento as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await arquivo.close()
    return {"mensagem": "Documento anexado com sucesso!", "documento": documento}


@router.put("/documentos/{documento_id}")
async def atualizar_anexo(documento_id: int, request: Request,
                          titulo: str = Form(..., min_length=1, max_length=200),
                          arquivo: UploadFile | None = File(None),
                          user_id: int = Depends(require_operador)):
    try:
        documento_existente = obter_documento(user_id, documento_id, request.session.get("mesa_id"))
        if documento_existente is None:
            raise HTTPException(status_code=404, detail="Documento não encontrado no seu setor.")
        _dados, tipo_acesso = exigir_edicao_processo(request, user_id, documento_existente[7])
        documento_autor_id = documento_existente[10] if documento_existente[9] is not None else documento_existente[8]
        if (documento_autor_id != user_id and tipo_acesso != "exclusivo") or documento_existente[11]:
            raise HTTPException(status_code=403, detail="Só é possível editar documentos criados por você.")
        documento = await atualizar_documento(
            documento_existente, titulo, arquivo, user_id,
            permitir_edicao_terceiros=tipo_acesso == "exclusivo"
        )
    except ErroDocumento as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    finally:
        if arquivo:
            await arquivo.close()
    return {"mensagem": "Documento atualizado com sucesso.", "documento": documento}


@router.delete("/documentos/{documento_id}")
def remover_documento_route(documento_id: int, request: Request,
                            user_id: int = Depends(require_operador)):
    documento_existente = obter_documento(user_id, documento_id, request.session.get("mesa_id"))
    if documento_existente is None:
        raise HTTPException(status_code=404, detail="Documento não encontrado no seu setor.")
    _dados, tipo_acesso = exigir_edicao_processo(request, user_id, documento_existente[7])
    try:
        processo_id, caminho, nome = remover_documento(
            user_id, documento_id, permitir_edicao_terceiros=tipo_acesso == "exclusivo"
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    caminho_arquivo = Path(caminho).resolve()
    pastas_permitidas = [
        (Path(__file__).resolve().parent.parent / "uploads" / "documentos").resolve(),
        (Path(__file__).resolve().parent.parent / "uploads" / "documentos_editoriais").resolve(),
    ]
    if any(caminho_arquivo.is_relative_to(pasta) for pasta in pastas_permitidas):
        try:
            caminho_arquivo.unlink(missing_ok=True)
        except OSError:
            logger.warning("Não foi possível remover o arquivo físico do documento %s", documento_id)
    return {"mensagem": f'Documento "{nome}" removido.', "processo_id": processo_id}


@router.get("/documentos/{documento_id}/download")
def baixar_documento(documento_id: int, request: Request, user_id: int = Depends(require_operador)):
    documento = obter_documento(user_id, documento_id, request.session.get("mesa_id"))
    if documento is None:
        raise HTTPException(status_code=404, detail="Documento não encontrado no seu setor.")
    caminho = Path(documento[2])
    if not caminho.is_file():
        raise HTTPException(status_code=404, detail="O arquivo não está disponível no servidor.")
    nome_download = _nome_com_extensao(documento[1], caminho.suffix)
    return FileResponse(caminho, filename=nome_download, media_type=documento[3] or "application/octet-stream")


def _valor_celula(cell, shared_strings):
    value = cell.find("{*}v")
    if value is not None and value.text is not None:
        if cell.get("t") == "s":
            try:
                return shared_strings[int(value.text)]
            except (ValueError, IndexError):
                pass
        return value.text
    inline = cell.find("{*}is")
    if inline is not None:
        return "".join(node.text or "" for node in inline.iter() if node.tag.endswith("}t"))
    return ""


def _preview_xlsx(caminho):
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    with ZipFile(caminho) as workbook:
        shared = []
        if "xl/sharedStrings.xml" in workbook.namelist():
            root = ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in item.findall(".//m:t", ns)) for item in root.findall("m:si", ns)]
        book = ElementTree.fromstring(workbook.read("xl/workbook.xml"))
        sheets = book.findall("m:sheets/m:sheet", ns)
        if not sheets:
            return {"kind": "spreadsheet", "sheet": "Planilha", "rows": []}
        rels = ElementTree.fromstring(workbook.read("xl/_rels/workbook.xml.rels"))
        relation_map = {r.get("Id"): r.get("Target") for r in rels}
        target = relation_map.get(sheets[0].get(f"{{{ns['r']}}}id"), "worksheets/sheet1.xml")
        sheet_path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
        sheet = ElementTree.fromstring(workbook.read(sheet_path))
        rows = [[_valor_celula(cell, shared) for cell in row.findall("m:c", ns)[:20]]
                for row in sheet.findall(".//m:sheetData/m:row", ns)[:100]]
        return {"kind": "spreadsheet", "sheet": sheets[0].get("name", "Planilha"), "rows": rows,
                "message": "Prévia limitada às primeiras 100 linhas e 20 colunas da primeira aba."}


def _preview_zip(caminho):
    with ZipFile(caminho) as archive:
        items = [{"name": info.filename, "size": info.file_size, "compressed_size": info.compress_size}
                 for info in archive.infolist()[:300]]
        return {"kind": "archive", "entries": items,
                "message": f"Mostrando até 300 itens. Total no arquivo: {len(archive.infolist())}."}


def _preview_docx(caminho):
    with ZipFile(caminho) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs = ["".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
                  for paragraph in root.findall(".//w:p", ns)]
    return {"kind": "text", "text": "\n".join(paragraphs[:1000]), "message": "Prévia do texto do documento."}


def _preview_pptx(caminho):
    with ZipFile(caminho) as archive:
        slides = sorted(name for name in archive.namelist()
                        if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        text = []
        for index, slide in enumerate(slides[:50], start=1):
            root = ElementTree.fromstring(archive.read(slide))
            lines = [node.text or "" for node in root.findall(".//a:t", ns)]
            text.append(f"Slide {index}\n" + "\n".join(lines))
    return {"kind": "text", "text": "\n\n".join(text), "message": "Prévia do texto das primeiras 50 páginas."}


def _preview_ods(caminho):
    ns = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
          "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
    with ZipFile(caminho) as archive:
        root = ElementTree.fromstring(archive.read("content.xml"))
    sheets = root.findall(".//table:table", ns)
    if not sheets:
        return {"kind": "spreadsheet", "sheet": "Planilha", "rows": []}
    rows = []
    for row in sheets[0].findall("table:table-row", ns)[:100]:
        values = []
        for cell in row.findall("table:table-cell", ns):
            repeated = min(int(cell.get(f"{{{ns['table']}}}number-columns-repeated", "1")), 20 - len(values))
            text = " ".join("".join(node.itertext()) for node in cell.findall(".//text:p", ns))
            value = cell.get(f"{{{ns['table']}}}value") or cell.get(f"{{{ns['table']}}}date-value") or text
            values.extend([value] * max(0, repeated))
            if len(values) >= 20:
                break
        rows.append(values)
    return {"kind": "spreadsheet", "sheet": sheets[0].get(f"{{{ns['table']}}}name", "Planilha"),
            "rows": rows, "message": "Prévia limitada às primeiras 100 linhas e 20 colunas da primeira aba."}


@router.get("/documentos/{documento_id}/preview")
def visualizar_documento(documento_id: int, request: Request, user_id: int = Depends(require_operador)):
    documento = obter_documento(user_id, documento_id, request.session.get("mesa_id"))
    if documento is None:
        raise HTTPException(status_code=404, detail="Documento não encontrado no seu setor.")
    caminho = Path(documento[2])
    if not caminho.is_file():
        raise HTTPException(status_code=404, detail="O arquivo não está disponível no servidor.")
    extensao = caminho.suffix.lower()
    if extensao == ".pdf" or extensao in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
        media_type = "application/pdf" if extensao == ".pdf" else mimetypes.guess_type(caminho.name)[0]
        nome_preview = _nome_com_extensao(documento[1], extensao)
        return FileResponse(caminho, filename=nome_preview, media_type=media_type,
                            content_disposition_type="inline", headers={"X-Content-Type-Options": "nosniff"})
    try:
        if extensao == ".zip":
            preview = _preview_zip(caminho)
        elif extensao in {".xlsx", ".xlsm"}:
            preview = _preview_xlsx(caminho)
        elif extensao == ".docx":
            preview = _preview_docx(caminho)
        elif extensao == ".pptx":
            preview = _preview_pptx(caminho)
        elif extensao == ".ods":
            preview = _preview_ods(caminho)
        elif extensao == ".csv":
            with caminho.open("r", encoding="utf-8-sig", errors="replace", newline="") as arquivo:
                rows = list(islice(csv.reader(arquivo), 100))
            preview = {"kind": "spreadsheet", "sheet": "CSV", "rows": rows,
                       "message": "Prévia limitada às primeiras 100 linhas."}
        elif extensao in {".txt", ".log", ".json", ".xml", ".md"}:
            preview = {"kind": "text", "text": caminho.read_text(encoding="utf-8-sig", errors="replace")[:100000],
                       "message": "Prévia limitada a 100 mil caracteres."}
        else:
            preview = {"kind": "unsupported", "message": "Este formato não tem prévia disponível. Use o botão Baixar para abrir o arquivo no aplicativo adequado."}
    except (BadZipFile, KeyError, ElementTree.ParseError, OSError, ValueError, IndexError, csv.Error) as exc:
        logger.info("Falha ao gerar prévia do documento %s: %s", documento_id, exc)
        preview = {"kind": "unsupported", "message": "Não foi possível montar uma prévia deste arquivo. Baixe-o para abrir no aplicativo adequado."}
    return {"titulo": documento[1], "tipo": documento[3], "tamanho_bytes": documento[4], **preview}
