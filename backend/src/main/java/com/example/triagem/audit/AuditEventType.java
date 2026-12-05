package com.example.triagem.audit;

/** Tipos de registro da trilha de auditoria (spec 002, RF-12; plano §2.8). */
public enum AuditEventType {
    TICKET_CREATED, TRIAGED, ESCALATED_AUTO, REVIEW_APPROVED, REVIEW_EDITED, REVIEW_REJECTED
}
