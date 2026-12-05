export type TicketStatus = 'NEW' | 'TRIAGING' | 'AWAITING_REVIEW' | 'ESCALATED' | 'RESOLVED';

export interface Source {
  docId: string;
  title: string;
  snippet: string;
  score: number;
}

/**
 * Chamado como o servidor o devolve. A visão do cliente (spec 002, D4) não traz os campos internos;
 * na visão da equipe, `customerId` e `reviewerId` são os NOMES de solicitante e revisor (só leitura).
 */
export interface Ticket {
  id: string;
  subject: string;
  body: string;
  customerId?: string;
  channel?: string;
  status: TicketStatus;
  category?: string;
  priority?: string;
  sentiment?: string;
  suggestedReply?: string;
  confidence?: number;
  sources?: Source[];
  finalReply?: string;
  reviewerId?: string;
  createdAt: string;
  updatedAt: string;
}

/** Abertura: sem identidade; o solicitante vem do token, no servidor (spec 002, C1, CA-24). */
export interface CreateTicket {
  subject: string;
  body: string;
}

/** Revisão: sem revisor; ele vem do token, no servidor (spec 002, C4, CA-24). */
export interface ReviewRequest {
  action: 'approve' | 'edit' | 'reject';
  text?: string;
}

export type AuditEventType =
  | 'TICKET_CREATED' | 'TRIAGED' | 'ESCALATED_AUTO' | 'REVIEW_APPROVED' | 'REVIEW_EDITED' | 'REVIEW_REJECTED';

export interface AuditEntry {
  type: AuditEventType;
  actorUsername: string;
  actorRole: string;
  edited: boolean;
  occurredAt: string;
}

/** Métricas do supervisor (spec 002, RF-24, Q4). Taxas null quando não há denominador. */
export interface Metrics {
  from: string;
  to: string;
  triaged: number;
  reviewed: number;
  approvedAsIs: number;
  edited: number;
  rejected: number;
  escalatedAuto: number;
  escalatedByRejection: number;
  approvalRate: number | null;
  editRate: number | null;
  rejectionRate: number | null;
  escalationRate: number | null;
}
