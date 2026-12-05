package com.example.triagem.metrics;

import com.example.triagem.audit.AuditEvent;
import com.example.triagem.audit.AuditEventType;

import java.time.LocalDate;
import java.util.List;

/** Função pura sobre os registros de auditoria do período (spec 002, plano §2.9). */
public final class MetricsCalculator {

    private MetricsCalculator() {}

    public static MetricsResponse compute(LocalDate from, LocalDate to, List<AuditEvent> events) {
        long triaged = count(events, AuditEventType.TRIAGED);
        long approved = count(events, AuditEventType.REVIEW_APPROVED);
        long editedEvents = count(events, AuditEventType.REVIEW_EDITED);
        long edited = events.stream().filter(e -> e.getType() == AuditEventType.REVIEW_EDITED && e.isEdited()).count();
        long rejected = count(events, AuditEventType.REVIEW_REJECTED);
        long escalatedAuto = count(events, AuditEventType.ESCALATED_AUTO);

        long reviewed = approved + editedEvents + rejected;
        long approvedAsIs = approved + (editedEvents - edited); // edição sem mudança = aprovação (Q4)
        return new MetricsResponse(from, to, triaged, reviewed, approvedAsIs, edited, rejected,
                escalatedAuto, rejected,
                rate(approvedAsIs, reviewed), rate(edited, reviewed), rate(rejected, reviewed),
                rate(escalatedAuto + rejected, triaged));
    }

    private static long count(List<AuditEvent> events, AuditEventType type) {
        return events.stream().filter(e -> e.getType() == type).count();
    }

    private static Double rate(long num, long den) {
        return den == 0 ? null : (double) num / den;
    }
}
