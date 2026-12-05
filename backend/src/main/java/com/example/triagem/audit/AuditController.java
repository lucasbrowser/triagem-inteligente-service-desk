package com.example.triagem.audit;

import com.example.triagem.security.CurrentUser;
import com.example.triagem.ticket.TicketService;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

import java.time.Instant;
import java.util.List;

/** Trilha de auditoria de um chamado, só para o supervisor (spec 002, RF-13; plano §2.8). */
@RestController
public class AuditController {

    private final TicketService tickets;
    private final AuditEventRepository audit;

    public AuditController(TicketService tickets, AuditEventRepository audit) {
        this.tickets = tickets;
        this.audit = audit;
    }

    @GetMapping("/api/tickets/{id}/audit")
    @PreAuthorize("hasRole('SUPERVISOR')")
    public List<AuditEntry> trail(@PathVariable String id, CurrentUser user) {
        tickets.get(id, user); // mesma regra de visibilidade: 404 se não existe ou não é visível (D1)
        return audit.findByTicketIdOrderByOccurredAtAscIdAsc(id).stream().map(AuditEntry::from).toList();
    }

    /** Sem identificadores internos (sub) nem texto do chamado. */
    public record AuditEntry(AuditEventType type, String actorUsername, String actorRole, boolean edited,
                             Instant occurredAt) {
        static AuditEntry from(AuditEvent e) {
            return new AuditEntry(e.getType(), e.getActorUsername(), e.getActorRole(), e.isEdited(), e.getOccurredAt());
        }
    }
}
