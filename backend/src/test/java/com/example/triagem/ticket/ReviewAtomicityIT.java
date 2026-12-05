package com.example.triagem.ticket;

import com.example.triagem.ai.AiClient.ReviewResult;
import com.example.triagem.audit.AuditEventRepository;
import com.example.triagem.audit.AuditEventType;
import com.example.triagem.security.CurrentUser;
import com.example.triagem.security.Role;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.boot.test.mock.mockito.SpyBean;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.utility.DockerImageName;

import java.time.Instant;
import java.util.List;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doThrow;

/**
 * Spec 002 — RNF-05, CA-12 (plano §2.8): status do chamado e auditoria da revisão são gravados
 * juntos, num Postgres REAL. Roda só no perfil Maven {@code it} (requer Docker).
 *
 * <p>Sem transação envolvendo o teste: cada leitura vem do banco, depois do commit ou da reversão.
 */
@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Testcontainers
@Import(ReviewCommitter.class)
@Transactional(propagation = Propagation.NOT_SUPPORTED)
class ReviewAtomicityIT {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> PG = new PostgreSQLContainer<>(
            DockerImageName.parse("pgvector/pgvector:pg16").asCompatibleSubstituteFor("postgres"));

    static final CurrentUser CARLA = new CurrentUser("sub-carla", "atendente.carla", Role.ATENDENTE,
            Set.of("infraestrutura"));

    @Autowired TicketRepository tickets;
    @Autowired ReviewCommitter committer;
    @SpyBean AuditEventRepository audit;

    Ticket awaitingReview(String id) {
        Ticket t = new Ticket();
        t.setId(id);
        t.setSubject("VPN");
        t.setBody("não conecta");
        t.setRequesterId("sub-ana");
        t.setRequesterUsername("cliente.ana");
        t.setRequesterRole("CLIENTE");
        t.setAccessTeams(List.of());
        t.setStatus(TicketStatus.AWAITING_REVIEW);
        t.setSuggestedReply("Reinicie o cliente VPN.");
        t.setCreatedAt(Instant.now());
        t.setUpdatedAt(Instant.now());
        return tickets.save(t);
    }

    @Test
    void falhaAoGravarAuditoriaRevertOStatusDoChamado() {  // CA-12
        awaitingReview("T-ATOM-1");
        doThrow(new DataIntegrityViolationException("falha simulada")).when(audit).save(any());

        Ticket loaded = tickets.findById("T-ATOM-1").orElseThrow();
        assertThatThrownBy(() -> committer.commit(loaded, "approve",
                new ReviewResult("T-ATOM-1", "RESOLVED", "Reinicie o cliente VPN."), CARLA))
                .isInstanceOf(DataIntegrityViolationException.class);

        Ticket inDb = tickets.findById("T-ATOM-1").orElseThrow();
        assertThat(inDb.getStatus()).isEqualTo(TicketStatus.AWAITING_REVIEW);
        assertThat(inDb.getReviewerId()).isNull();
        assertThat(inDb.getFinalReply()).isNull();
        assertThat(audit.findByTicketIdOrderByOccurredAtAscIdAsc("T-ATOM-1")).isEmpty();
    }

    @Test
    void controlePositivoStatusEAuditoriaGravadosJuntos() {
        awaitingReview("T-ATOM-2");
        Ticket loaded = tickets.findById("T-ATOM-2").orElseThrow();
        committer.commit(loaded, "approve", new ReviewResult("T-ATOM-2", "RESOLVED", "ok"), CARLA);

        Ticket inDb = tickets.findById("T-ATOM-2").orElseThrow();
        assertThat(inDb.getStatus()).isEqualTo(TicketStatus.RESOLVED);
        assertThat(inDb.getReviewerUsername()).isEqualTo("atendente.carla");
        assertThat(audit.findByTicketIdOrderByOccurredAtAscIdAsc("T-ATOM-2"))
                .extracting(e -> e.getType()).containsExactly(AuditEventType.REVIEW_APPROVED);
    }
}
