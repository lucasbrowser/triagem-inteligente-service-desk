package com.example.triagem.ticket;

import com.example.triagem.audit.AuditEvent;
import com.example.triagem.audit.AuditEventRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/**
 * Gravações que precisam ir juntas ao banco (spec 002, plano §2.8). Bean separado para que o proxy
 * transacional funcione quando chamado pelo {@link TicketService}.
 */
@Component
public class TicketWrites {

    private final TicketRepository tickets;
    private final AuditEventRepository audit;

    public TicketWrites(TicketRepository tickets, AuditEventRepository audit) {
        this.tickets = tickets;
        this.audit = audit;
    }

    /** Chamado novo e o registro {@code TICKET_CREATED} na mesma transação. */
    @Transactional
    public Ticket saveWithAudit(Ticket ticket, AuditEvent event) {
        Ticket saved = tickets.save(ticket);
        audit.save(event);
        return saved;
    }

    /** Participa da transação de quem chama, se houver. */
    @Transactional
    public void record(AuditEvent event) {
        audit.save(event);
    }
}
