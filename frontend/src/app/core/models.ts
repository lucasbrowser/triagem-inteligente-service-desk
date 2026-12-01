export type TicketStatus = 'NEW' | 'TRIAGING' | 'AWAITING_REVIEW' | 'ESCALATED' | 'RESOLVED';

export interface Source {
  docId: string;
  title: string;
  snippet: string;
  score: number;
}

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

export interface CreateTicket {
  subject: string;
  body: string;
  customerId?: string;
}

export interface ReviewRequest {
  action: 'approve' | 'edit' | 'reject';
  text?: string;
  reviewerId?: string;
}
