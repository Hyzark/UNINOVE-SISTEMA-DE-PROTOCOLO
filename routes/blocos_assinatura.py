import sqlite3
import secrets
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from config import TIPO_GERENTE
from domain.process_status import StatusProcesso
from repositories.login_repository import get_usuario_by_id

from repositories.blocos_assinatura_repository import (
    adicionar_documentos_ao_bloco,
    criar_bloco_assinatura,
    criar_marcador_bloco,
    definir_marcadores_documento_bloco,
    excluir_marcador_bloco,
    listar_blocos_assinatura,
    listar_documentos_bloco,
    listar_documentos_para_bloco,
    listar_marcadores_bloco,
    obter_bloco_assinatura,
    dados_documento_para_assinar,
    reservar_assinatura_documento,
    cancelar_reserva_assinatura,
    finalizar_assinatura_documento,
    verificar_codigo_assinatura,
    remover_documento_do_bloco,
)
from repositories.processos_repository import obter_mesa_do_usuario, obter_processo
from routes.processos import exigir_edicao_processo, require_operador
from services.documentos_editoriais_services import assinar_documento_editorial, ErroDocumentoEditorial

router = APIRouter()
logger = logging.getLogger(__name__)


class NovoBloco(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nome: str = Field(min_length=1, max_length=100)
    descricao: str = Field(default="", max_length=500)


class DocumentosNoBloco(BaseModel):
    documento_editorial_ids: list[int] = Field(min_length=1, max_length=100)


class DocumentosParaAssinar(BaseModel):
    documento_bloco_ids: list[int] = Field(min_length=1, max_length=100)


class CodigoAssinatura(BaseModel):
    codigo: str = Field(min_length=14, max_length=14, pattern=r"^[0-9]{14}$")


class NovoMarcadorBloco(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nome: str = Field(min_length=1, max_length=40)
    cor: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class MarcadoresDocumentoBloco(BaseModel):
    marcador_ids: list[int] = Field(max_length=100)


def _mesa_atual(request: Request, user_id: int):
    mesa_id = request.session.get("mesa_id")
    if mesa_id is None:
        raise HTTPException(status_code=400, detail="Selecione uma mesa para acessar os blocos de assinatura.")
    mesa = obter_mesa_do_usuario(user_id, mesa_id)
    if mesa is None:
        request.session.pop("mesa_id", None)
        raise HTTPException(status_code=403, detail="A mesa selecionada não pertence ao seu setor ou está inativa.")
    return mesa


def _bloco_na_mesa(user_id, request, block_id):
    mesa = _mesa_atual(request, user_id)
    block = obter_bloco_assinatura(mesa[0], block_id)
    if block is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado nesta mesa.")
    return mesa, block


@router.get("/blocos-assinatura")
def obter_blocos(request: Request, user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    return {"mesa": {"id": mesa[0], "nome": mesa[1]},
            "blocos": listar_blocos_assinatura(mesa[0])}


@router.post("/blocos-assinatura", status_code=201)
def criar_bloco(bloco: NovoBloco, request: Request, user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    try:
        block_id = criar_bloco_assinatura(user_id, mesa[0], bloco.nome, bloco.descricao)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Já existe um bloco com esse nome nesta mesa.") from exc
    result = obter_bloco_assinatura(mesa[0], block_id)
    if result["gerente_id"] is None:
        result["aviso"] = "Esta mesa não tem gerente cadastrado. Você ainda pode adicionar documentos ao bloco."
    return {"mensagem": "Bloco de assinatura criado.", "bloco": result}


@router.get("/blocos-assinatura/{block_id}")
def obter_bloco(block_id: int, request: Request, user_id: int = Depends(require_operador)):
    mesa, block = _bloco_na_mesa(user_id, request, block_id)
    if block["gerente_id"] is None:
        block["aviso"] = "Esta mesa não tem gerente cadastrado. Você ainda pode adicionar documentos ao bloco."
    block["mesa_nome"] = mesa[1]
    return block


@router.get("/blocos-assinatura/{block_id}/documentos")
def documentos_do_bloco(block_id: int, request: Request, user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    rows = listar_documentos_bloco(mesa[0], block_id)
    if rows is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado nesta mesa.")
    return rows


@router.get("/processos/{processo_id}/documentos-para-bloco")
def documentos_para_bloco(processo_id: int, request: Request,
                          user_id: int = Depends(require_operador)):
    dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
    return listar_documentos_para_bloco(dados[0][10], processo_id)


@router.get("/processos/{processo_id}/blocos-assinatura")
def blocos_do_processo(processo_id: int, request: Request,
                       user_id: int = Depends(require_operador)):
    dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
    processo = dados[0]
    return {"mesa": {"id": processo[10], "nome": processo[11]},
            "blocos": listar_blocos_assinatura(processo[10])}


@router.post("/processos/{processo_id}/blocos-assinatura", status_code=201)
def criar_bloco_do_processo(processo_id: int, bloco: NovoBloco, request: Request,
                            user_id: int = Depends(require_operador)):
    dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
    mesa_id = dados[0][10]
    try:
        block_id = criar_bloco_assinatura(user_id, mesa_id, bloco.nome, bloco.descricao)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Já existe um bloco com esse nome nesta mesa.") from exc
    block = obter_bloco_assinatura(mesa_id, block_id)
    return {"mensagem": "Bloco de assinatura criado na mesa do processo.", "bloco": block}


@router.post("/processos/{processo_id}/blocos-assinatura/{block_id}/documentos", status_code=201)
def adicionar_documentos_ao_bloco_do_processo(processo_id: int, block_id: int,
                                               documentos: DocumentosNoBloco,
                                               request: Request,
                                               user_id: int = Depends(require_operador)):
    dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
    mesa_id = dados[0][10]
    result = adicionar_documentos_ao_bloco(
        user_id, mesa_id, block_id, documentos.documento_editorial_ids, processo_id
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado na mesa do processo.")
    if result == "duplicado":
        raise HTTPException(status_code=409, detail="Um ou mais documentos já foram adicionados a um bloco.")
    if isinstance(result, dict) and result.get("indisponivel"):
        raise HTTPException(status_code=409, detail=f"Este documento já está no bloco {result['bloco_nome']}.")
    if isinstance(result, dict) and result.get("assinada"):
        raise HTTPException(status_code=409, detail="Este documento já foi assinado e não pode ser enviado novamente.")
    if isinstance(result, dict) and result.get("concluido"):
        raise HTTPException(status_code=423, detail="Não é possível adicionar documentos de processos concluídos a um bloco de assinatura.")
    if result is False:
        raise HTTPException(status_code=422, detail="Só é possível adicionar documentos deste processo a um bloco da mesa atual dele.")
    return {"mensagem": f"{result} documento(s) incluído(s) no bloco de assinatura.", "quantidade": result}


@router.delete("/processos/{processo_id}/blocos-assinatura/{block_id}/documentos/{block_document_id}")
def remover_documento_do_bloco_do_processo(processo_id: int, block_id: int,
                                            block_document_id: int, request: Request,
                                            user_id: int = Depends(require_operador)):
    dados, _tipo_acesso = exigir_edicao_processo(request, user_id, processo_id)
    result = remover_documento_do_bloco(
        user_id, dados[0][10], block_id, block_document_id, processo_id
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado na mesa do processo.")
    if result is False:
        raise HTTPException(status_code=404, detail="Documento não encontrado neste bloco.")
    return {"mensagem": "Documento removido do bloco de assinatura."}


@router.post("/blocos-assinatura/{block_id}/documentos", status_code=201)
def adicionar_documentos(block_id: int, documentos: DocumentosNoBloco,
                        request: Request, user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    result = adicionar_documentos_ao_bloco(
        user_id, mesa[0], block_id, documentos.documento_editorial_ids
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado nesta mesa.")
    if result == "duplicado":
        raise HTTPException(status_code=409, detail="Um ou mais documentos já foram adicionados a um bloco.")
    if isinstance(result, dict) and result.get("indisponivel"):
        raise HTTPException(status_code=409, detail=f"Este documento já está no bloco {result['bloco_nome']}.")
    if isinstance(result, dict) and result.get("assinada"):
        raise HTTPException(status_code=409, detail="Este documento já foi assinado e não pode ser enviado novamente.")
    if result is False:
        raise HTTPException(status_code=422, detail="Só é possível adicionar documentos do tipo Despacho ou Termo de encerramento desta mesa.")
    return {"mensagem": f"{result} documento(s) incluído(s) no bloco de assinatura.", "quantidade": result}


@router.post("/blocos-assinatura/{block_id}/documentos/assinar")
def assinar_documentos(block_id: int, selecao: DocumentosParaAssinar, request: Request,
                       user_id: int = Depends(require_operador)):
    usuario = get_usuario_by_id(user_id)
    if usuario is None or usuario[3] != TIPO_GERENTE:
        raise HTTPException(status_code=403, detail="Somente o gerente da mesa pode assinar documentos.")
    mesa, bloco = _bloco_na_mesa(user_id, request, block_id)
    if bloco["gerente_id"] != user_id:
        raise HTTPException(status_code=403, detail="Somente o gerente responsável por este bloco pode assinar os documentos.")
    documento_ids = list(dict.fromkeys(selecao.documento_bloco_ids))
    resultados = []
    for block_document_id in documento_ids:
        documento = dados_documento_para_assinar(mesa[0], block_id, block_document_id)
        if documento is None:
            raise HTTPException(status_code=404, detail="Um dos documentos selecionados não pertence a este bloco.")
        if documento.get("situacao") == StatusProcesso.CONCLUIDO.value:
            raise HTTPException(status_code=423, detail="Não é possível assinar documentos de processos concluídos.")
        if documento["confirmada"]:
            raise HTTPException(status_code=409, detail=f"O documento {documento['nome']} já foi assinado.")
        reserva_existente = bool(documento["assinada_em"] and documento["codigo_verificacao"])
        if reserva_existente:
            agora = datetime.fromisoformat(documento["assinada_em"])
            codigo = documento["codigo_verificacao"]
            nome_assinante = documento["gerente_nome"] or usuario[1]
        else:
            agora = datetime.now(timezone(timedelta(hours=-3)))
            codigo = None
            reserva = None
            for _ in range(100):
                codigo = str(secrets.randbelow(9 * 10**13) + 10**13)
                reserva = reservar_assinatura_documento(
                    mesa[0], block_id, block_document_id, user_id, usuario[1],
                    agora.isoformat(timespec="seconds"), codigo
                )
                if reserva == "codigo_duplicado":
                    continue
                break
            else:
                raise HTTPException(status_code=503, detail="Não foi possível gerar um código exclusivo. Tente novamente.")
            if reserva == "assinado":
                raise HTTPException(status_code=409, detail=f"O documento {documento['nome']} já foi assinado.")
            if reserva == "concluido":
                raise HTTPException(status_code=423, detail="O processo foi concluído e não permite assinatura.")
            if reserva is None:
                raise HTTPException(status_code=404, detail="Documento removido do bloco durante a assinatura.")
            nome_assinante = usuario[1]
        data_assinatura = agora.strftime("%d/%m/%Y")
        hora_assinatura = agora.strftime("%H:%M")
        try:
            assinar_documento_editorial(
                user_id, documento["documento_editorial_id"], nome_assinante,
                data_assinatura, hora_assinatura, codigo, mesa[0]
            )
        except ErroDocumentoEditorial as exc:
            if not reserva_existente:
                cancelar_reserva_assinatura(documento["documento_editorial_id"], codigo)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            if not reserva_existente:
                cancelar_reserva_assinatura(documento["documento_editorial_id"], codigo)
            logger.exception(
                "Falha ao gerar PDF assinado: processo=%s, documento_editorial=%s, bloco=%s, mesa=%s",
                documento["processo_id"], documento["documento_editorial_id"], block_id, mesa[0]
            )
            raise HTTPException(status_code=500, detail="Não foi possível gerar o PDF assinado.") from exc
        finalizada = finalizar_assinatura_documento(documento["documento_editorial_id"], codigo)
        if not finalizada:
            raise HTTPException(status_code=404, detail="Documento removido do bloco durante a assinatura.")
        resultados.append({"documento": documento["nome"], "codigo": codigo})
    return {"mensagem": f"{len(resultados)} documento(s) assinado(s) eletronicamente.", "assinaturas": resultados}


@router.post("/assinaturas/verificar")
def verificar_assinatura(codigo: CodigoAssinatura, user_id: int = Depends(require_operador)):
    resultado = verificar_codigo_assinatura(codigo.codigo)
    if resultado is None:
        raise HTTPException(status_code=404, detail="Código de assinatura inválido ou não encontrado.")
    instante = datetime.fromisoformat(resultado["assinada_em"])
    return {
        "nome": resultado["nome"],
        "data": instante.strftime("%d/%m/%Y"),
        "hora": instante.strftime("%H:%M"),
        "tipo_documento": resultado["tipo_documento"],
        "bloco": resultado["bloco"],
        "processo": resultado["processo"],
    }


@router.delete("/blocos-assinatura/{block_id}/documentos/{block_document_id}")
def remover_documento(block_id: int, block_document_id: int, request: Request,
                      user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    result = remover_documento_do_bloco(user_id, mesa[0], block_id, block_document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado nesta mesa.")
    if result == "concluido":
        raise HTTPException(status_code=423, detail="Documentos de processos concluídos não podem ser removidos do bloco.")
    if not result:
        raise HTTPException(status_code=404, detail="Documento não encontrado neste bloco.")
    return {"mensagem": "Documento removido do bloco. O processo e o documento original foram mantidos."}


@router.get("/blocos-assinatura/{block_id}/marcadores")
def marcadores_do_bloco(block_id: int, request: Request, user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    result = listar_marcadores_bloco(mesa[0], block_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado nesta mesa.")
    return result


@router.post("/blocos-assinatura/{block_id}/marcadores", status_code=201)
def criar_marcador(block_id: int, marcador: NovoMarcadorBloco,
                   request: Request, user_id: int = Depends(require_operador)):
    mesa, _ = _bloco_na_mesa(user_id, request, block_id)
    result = criar_marcador_bloco(user_id, mesa[0], block_id, marcador.nome, marcador.cor)
    if result is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado nesta mesa.")
    if result is False:
        raise HTTPException(status_code=409, detail="Já existe um marcador com esse nome neste bloco.")
    return {"id": result, "mensagem": "Marcador do bloco criado."}


@router.delete("/blocos-assinatura/{block_id}/marcadores/{marker_id}")
def excluir_marcador(block_id: int, marker_id: int, request: Request,
                     user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    result = excluir_marcador_bloco(mesa[0], block_id, marker_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Bloco de assinatura não encontrado nesta mesa.")
    if not result:
        raise HTTPException(status_code=404, detail="Marcador não encontrado neste bloco.")
    return {"mensagem": "Marcador removido do bloco."}


@router.put("/blocos-assinatura/{block_id}/documentos/{block_document_id}/marcadores")
def definir_marcadores_documento(block_id: int, block_document_id: int,
                                  marcadores: MarcadoresDocumentoBloco,
                                  request: Request, user_id: int = Depends(require_operador)):
    mesa = _mesa_atual(request, user_id)
    result = definir_marcadores_documento_bloco(
        mesa[0], block_id, block_document_id, marcadores.marcador_ids
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Documento ou bloco de assinatura não encontrado nesta mesa.")
    if result is False:
        raise HTTPException(status_code=422, detail="Um ou mais marcadores não pertencem a este bloco.")
    return {"mensagem": "Marcadores do documento atualizados."}
