"""Valores oficiais de situação usados pelo fluxo de processos."""

from enum import Enum


class StatusProcesso(str, Enum):
    EM_ANALISE = "Em análise"
    EM_ANDAMENTO = "Em andamento"
    AGUARDANDO_SOLICITACAO = "Aguardando solicitação"
    SOBRESTADO = "Sobrestado"
    CONCLUIDO = "Concluído"
    TRAMITADO = "Tramitado"
    AGUARDANDO_ASSINATURA = "Aguardando assinatura"
    ASSINADO = "Assinado"


class StatusEditavel(str, Enum):
    EM_ANALISE = StatusProcesso.EM_ANALISE.value
    EM_ANDAMENTO = StatusProcesso.EM_ANDAMENTO.value
    AGUARDANDO_SOLICITACAO = StatusProcesso.AGUARDANDO_SOLICITACAO.value
