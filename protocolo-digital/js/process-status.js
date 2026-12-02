export const PROCESS_STATUS = Object.freeze({
  ANALYSIS: "Em análise",
  IN_PROGRESS: "Em andamento",
  WAITING_REQUEST: "Aguardando solicitação",
  SUSPENDED: "Sobrestado",
  COMPLETED: "Concluído",
  TRANSFERRED: "Tramitado",
  AWAITING_SIGNATURE: "Aguardando assinatura",
  SIGNED: "Assinado",
});

export const EDITABLE_PROCESS_STATUSES = Object.freeze([
  PROCESS_STATUS.ANALYSIS,
  PROCESS_STATUS.IN_PROGRESS,
  PROCESS_STATUS.WAITING_REQUEST,
]);
