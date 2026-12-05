package com.example.triagem.ticket;

import com.example.triagem.ai.AiClient;
import com.example.triagem.audit.AuditEvent;
import com.example.triagem.audit.AuditEventType;
import com.example.triagem.messaging.Events.AccessContext;
import com.example.triagem.messaging.Events.TicketCreatedEvent;
import com.example.triagem.security.CurrentUser;
import com.example.triagem.security.Role;
import com.example.triagem.messaging.Events.TicketTriagedEvent;
import com.example.triagem.messaging.TicketPublisher;
import com.example.triagem.ticket.TicketDtos.CreateTicketRequest;
import com.example.triagem.ticket.TicketDtos.ReviewRequest;
import com.example.triagem.ai.AiClient.ReviewCall;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.server.ResponseStatusException;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

@Service
public class TicketService {

    private static final Logger SECURITY = LoggerFactory.getLogger("triagem.security");

    private final TicketRepository repository;
    private final TicketPublisher publisher;
    private final AiClient ai;
    private final TicketWrites writes;
    private final ReviewCommitter reviews;

    public TicketService(TicketRepository repository, TicketPublisher publisher, AiClient ai, TicketWrites writes,
                         ReviewCommitter reviews) {
        this.repository = repository;
        this.publisher = publisher;
        this.ai = ai;
        this.writes = writes;
        this.reviews = reviews;
    }

    /**
     * Não é @Transactional de propósito: o save() confirma antes da publicação, então a resposta da IA
     * nunca chega antes de o chamado existir. Em produção, use o padrão Outbox para atomicidade.
     * O chamado e o registro {@code TICKET_CREATED} vão juntos ({@link TicketWrites}, spec 002 RF-12).
     */
    public Ticket create(CreateTicketRequest req, CurrentUser user) {
        Instant now = Instant.now();
        Ticket t = new Ticket();
        t.setId("T-" + UUID.randomUUID().toString().substring(0, 8));
        t.setSubject(req.subject());
        t.setBody(req.body());
        // Identidade e contexto de acesso SÓ do token (spec 002, RF-03/RF-06, D5).
        List<String> teams = user.teams().stream().sorted().toList();
        t.setRequesterId(user.id());
        t.setRequesterUsername(user.username());
        t.setRequesterRole(user.role().name());
        t.setAccessTeams(teams);
        t.setCustomerId(user.id());
        t.setChannel(req.channel() != null ? req.channel() : "portal");
        t.setStatus(TicketStatus.TRIAGING);
        t.setCreatedAt(now);
        t.setUpdatedAt(now);
        writes.saveWithAudit(t, AuditEvent.byUser(t.getId(), AuditEventType.TICKET_CREATED, user, false));

        publisher.publishCreated(new TicketCreatedEvent(
                t.getId(), t.getSubject(), t.getBody(), t.getChannel(), t.getCustomerId(), now,
                new AccessContext(user.role().name(), teams)));
        return t;
    }

    /** Só os chamados que o usuário pode ver (spec 002, RF-07/RF-09): mesma regra do {@link #get}. */
    public List<Ticket> list(TicketStatus status, CurrentUser user) {
        List<Ticket> base;
        if (user.role() == Role.CLIENTE) {
            base = repository.findByRequesterIdOrderByCreatedAtDesc(user.id());
        } else if (status == null) {
            base = repository.findAllByOrderByCreatedAtDesc();
        } else {
            base = repository.findByStatusOrderByCreatedAtDesc(status);
        }
        return base.stream()
                .filter(t -> status == null || t.getStatus() == status)
                .filter(t -> TicketAccessPolicy.canView(user, t))
                .toList();
    }

    /** Inexistente ou não visível: a mesma exceção (404 idêntico, D1). */
    public Ticket get(String id, CurrentUser user) {
        Ticket t = repository.findById(id).orElseThrow(TicketNotFoundException::new);
        if (!TicketAccessPolicy.canView(user, t)) {
            // evento de segurança só no servidor; o cliente recebe o mesmo 404 de inexistente (RNF-03)
            SECURITY.warn("access_denied user={} role={} ticket={} reason=not_visible", user.id(), user.role(), t.getId());
            throw new TicketNotFoundException();
        }
        return t;
    }

    @Transactional
    public void applyTriage(TicketTriagedEvent e) {
        Ticket t = repository.findById(e.ticketId()).orElse(null);
        if (t == null) {
            return; // mensagem de um chamado desconhecido: ignora
        }
        t.setStatus(TicketStatus.valueOf(e.status()));
        t.setCategory(e.category());
        t.setPriority(e.priority());
        t.setSentiment(e.sentiment());
        t.setSuggestedReply(e.suggestedReply());
        t.setConfidence(e.confidence());
        t.setSources(e.sources());
        t.setUpdatedAt(Instant.now());
        // Mesma transação da mudança de status (plano §2.8).
        writes.record(AuditEvent.bySystem(t.getId(), AuditEventType.TRIAGED));
        if (t.getStatus() == TicketStatus.ESCALATED) {
            writes.record(AuditEvent.bySystem(t.getId(), AuditEventType.ESCALATED_AUTO));
        }
    }

    /**
     * O papel (ATENDENTE/SUPERVISOR) já foi exigido no controller; aqui vale a visibilidade (404, D1). O
     * revisor é SEMPRE o usuário do token (RF-11). O Python é chamado fora da transação; status e
     * auditoria são gravados juntos pelo {@link ReviewCommitter} (plano §2.8).
     */
    public Ticket review(String id, ReviewRequest req, CurrentUser reviewer) {
        Ticket t = get(id, reviewer);
        if (t.getStatus() != TicketStatus.AWAITING_REVIEW) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "chamado não está aguardando revisão");
        }
        AiClient.ReviewResult result;
        try {
            result = ai.review(id, new ReviewCall(req.action(), req.text(), reviewer.id()));
        } catch (RestClientResponseException ex) {
            HttpStatus status = ex.getStatusCode().value() == 409 ? HttpStatus.CONFLICT : HttpStatus.BAD_GATEWAY;
            throw new ResponseStatusException(status, "falha ao retomar a triagem: " + ex.getStatusText());
        }
        return reviews.commit(t, req.action(), result, reviewer);
    }
}
