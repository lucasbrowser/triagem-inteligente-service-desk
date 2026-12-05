import { AuditEventType, TicketStatus } from './models';

export const STATUS_LABEL: Record<TicketStatus, string> = {
  NEW: 'Novo',
  TRIAGING: 'Em análise',
  AWAITING_REVIEW: 'Aguardando revisão',
  ESCALATED: 'Escalado',
  RESOLVED: 'Resolvido',
};

export const AUDIT_LABEL: Record<AuditEventType, string> = {
  TICKET_CREATED: 'Chamado aberto',
  TRIAGED: 'Triado',
  ESCALATED_AUTO: 'Escalonado automaticamente',
  REVIEW_APPROVED: 'Aprovado',
  REVIEW_EDITED: 'Editado',
  REVIEW_REJECTED: 'Rejeitado',
};
