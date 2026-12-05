package com.example.triagem.ticket;

import com.example.triagem.ai.AiClient.ReviewResult;
import com.example.triagem.audit.AuditEvent;
import com.example.triagem.audit.AuditEventRepository;
import com.example.triagem.audit.AuditEventType;
import com.example.triagem.security.CurrentUser;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.Objects;

/**
 * Grava a decisão da revisão e o registro de auditoria na MESMA transação (spec 002, RNF-05; plano
 * §2.8). Bean separado do {@link TicketService} para que o proxy transacional funcione. Se a auditoria
 * falha, a exceção se propaga e o status do chamado também reverte (CA-12).
 */
@Component
public class ReviewCommitter {

    private final TicketRepository tickets;
    private final AuditEventRepository audit;

    public ReviewCommitter(TicketRepository tickets, AuditEventRepository audit) {
        this.tickets = tickets;
        this.audit = audit;
    }

    @Transactional
    public Ticket commit(Ticket t, String action, ReviewResult result, CurrentUser reviewer) {
        boolean edited = isEdited(action, result.finalReply(), t.getSuggestedReply());
        t.setStatus(TicketStatus.valueOf(result.status()));
        t.setFinalReply(result.finalReply());
        t.setReviewerId(reviewer.id());
        t.setReviewerUsername(reviewer.username());
        t.setUpdatedAt(Instant.now());
        Ticket saved = tickets.save(t);
        audit.save(AuditEvent.byUser(t.getId(), typeOf(action), reviewer, edited));
        return saved;
    }

    static AuditEventType typeOf(String action) {
        return switch (action) {
            case "approve" -> AuditEventType.REVIEW_APPROVED;
            case "edit" -> AuditEventType.REVIEW_EDITED;
            case "reject" -> AuditEventType.REVIEW_REJECTED;
            default -> throw new IllegalArgumentException("ação de revisão desconhecida");
        };
    }

    /** Plano §2.8 (Q4): edição que não muda o texto conta como aprovação sem edição. */
    static boolean isEdited(String action, String finalReply, String suggestedReply) {
        return "edit".equals(action) && !Objects.equals(trim(finalReply), trim(suggestedReply));
    }

    private static String trim(String s) {
        return s == null ? "" : s.trim();
    }
}
