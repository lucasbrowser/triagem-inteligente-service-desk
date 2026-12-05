package com.example.triagem.ticket;

import com.example.triagem.ai.AiClient;
import com.example.triagem.ai.AiClient.ReviewCall;
import com.example.triagem.ai.AiClient.ReviewResult;
import com.example.triagem.audit.AuditEvent;
import com.example.triagem.audit.AuditEventRepository;
import com.example.triagem.audit.AuditEventType;
import com.example.triagem.messaging.TicketPublisher;
import com.example.triagem.support.SecurityTestSupport;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.web.client.HttpServerErrorException;
import org.springframework.web.client.HttpClientErrorException;

import java.util.List;
import java.util.Optional;

import static com.example.triagem.support.Users.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Spec 002 — RF-10, RF-11, RF-12, C4, C5; CA-10, CA-11 (plano §2.4 e §2.8). */
@WebMvcTest(TicketController.class)
@Import({SecurityTestSupport.class, TicketService.class, TicketWrites.class, ReviewCommitter.class})
class ReviewTest {

    static final String SUGGESTED = "Reinicie o cliente VPN.";

    @Autowired MockMvc mvc;
    @MockBean TicketRepository repository;
    @MockBean TicketPublisher publisher;
    @MockBean AiClient ai;
    @MockBean AuditEventRepository audit;

    Ticket ticket;

    @BeforeEach
    void setUp() {
        ticket = TicketReadTest.ticket("T-1", ANA, "cliente.ana", List.of(), TicketStatus.AWAITING_REVIEW);
        ticket.setSuggestedReply(SUGGESTED);
        ticket.setReviewerId(null);
        when(repository.findById(anyString())).thenReturn(Optional.empty());
        when(repository.findById("T-1")).thenReturn(Optional.of(ticket));
        when(repository.save(any(Ticket.class))).thenAnswer(i -> i.getArgument(0));
        when(audit.save(any())).thenAnswer(i -> i.getArgument(0));
    }

    ResultActions review(String token, String id, String json) throws Exception {
        return mvc.perform(post("/api/tickets/" + id + "/review").header(HttpHeaders.AUTHORIZATION, bearer(token))
                .contentType(MediaType.APPLICATION_JSON).content(json));
    }

    void aiReturns(String status, String finalReply) {
        when(ai.review(eq("T-1"), any())).thenReturn(new ReviewResult("T-1", status, finalReply));
    }

    AuditEvent auditEvent() {
        ArgumentCaptor<AuditEvent> c = ArgumentCaptor.forClass(AuditEvent.class);
        verify(audit).save(c.capture());
        return c.getValue();
    }

    @Test
    void clienteRecebe403EChamadoNaoMuda() throws Exception {  // CA-10
        review(clienteAna(), "T-1", "{\"action\":\"approve\"}")
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.error").value("sem permissão"));
        verifyNoInteractions(ai, audit);
        verify(repository, never()).save(any());
        assertThat(ticket.getStatus()).isEqualTo(TicketStatus.AWAITING_REVIEW);
    }

    @Test
    void revisorVemDoTokenENuncaDoCorpo() throws Exception {  // CA-11
        aiReturns("RESOLVED", "Texto novo.");
        review(atendenteCarla(), "T-1", """
                {"action":"edit","text":"Texto novo.","reviewerId":"carlos","reviewerUsername":"carlos"}""")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.reviewerId").value("atendente.carla"));

        ArgumentCaptor<ReviewCall> call = ArgumentCaptor.forClass(ReviewCall.class);
        verify(ai).review(eq("T-1"), call.capture());
        assertThat(call.getValue()).isEqualTo(new ReviewCall("edit", "Texto novo.", CARLA));

        assertThat(ticket.getReviewerId()).isEqualTo(CARLA);
        assertThat(ticket.getReviewerUsername()).isEqualTo("atendente.carla");
        assertThat(ticket.getStatus()).isEqualTo(TicketStatus.RESOLVED);
        assertThat(ticket.getFinalReply()).isEqualTo("Texto novo.");

        AuditEvent e = auditEvent();
        assertThat(e.getType()).isEqualTo(AuditEventType.REVIEW_EDITED);
        assertThat(e.getActorId()).isEqualTo(CARLA);
        assertThat(e.getActorUsername()).isEqualTo("atendente.carla");
        assertThat(e.getActorRole()).isEqualTo("ATENDENTE");
        assertThat(e.isEdited()).isTrue();
    }

    @Test
    void supervisorPodeRevisar() throws Exception {
        aiReturns("RESOLVED", SUGGESTED);
        review(supervisorEva(), "T-1", "{\"action\":\"approve\"}").andExpect(status().isOk());
        assertThat(auditEvent().getActorRole()).isEqualTo("SUPERVISOR");
    }

    @ParameterizedTest(name = "{0} -> {3} edited={4}")
    @CsvSource(delimiter = '|', value = {
            "approve | ''                         | RESOLVED  | REVIEW_APPROVED | false",
            "edit    | '  Reinicie o cliente VPN. ' | RESOLVED  | REVIEW_EDITED   | false",
            "edit    | Reinicie o cliente VPN agora. | RESOLVED  | REVIEW_EDITED   | true",
            "reject  | ''                         | ESCALATED | REVIEW_REJECTED | false"})
    void tipoEEditadoSeguemOPlano(String action, String text, String status, AuditEventType type, boolean edited)
            throws Exception {  // plano §2.8, Q4
        String finalReply = "reject".equals(action) ? null : (text.isEmpty() ? SUGGESTED : text);
        aiReturns(status, finalReply);
        String body = text.isEmpty() ? "{\"action\":\"%s\"}".formatted(action)
                : "{\"action\":\"%s\",\"text\":\"%s\"}".formatted(action, text);
        review(atendenteCarla(), "T-1", body).andExpect(status().isOk());
        AuditEvent e = auditEvent();
        assertThat(e.getType()).isEqualTo(type);
        assertThat(e.isEdited()).isEqualTo(edited);
    }

    @Test
    void chamadoQueOAtendenteNaoVeE404() throws Exception {  // D1
        ticket.setAccessTeams(List.of("infraestrutura"));
        review(atendenteDiego(), "T-1", "{\"action\":\"approve\"}")
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.error").value("chamado não encontrado"));
        verifyNoInteractions(ai, audit);
    }

    @Test
    void foraDeRevisaoContinua409() throws Exception {
        ticket.setStatus(TicketStatus.RESOLVED);
        review(atendenteCarla(), "T-1", "{\"action\":\"approve\"}").andExpect(status().isConflict());
        verifyNoInteractions(ai, audit);
    }

    @Test
    void falhaDoServicoDeIaContinua502E409() throws Exception {
        when(ai.review(eq("T-1"), any())).thenThrow(new HttpServerErrorException(HttpStatus.INTERNAL_SERVER_ERROR));
        review(atendenteCarla(), "T-1", "{\"action\":\"approve\"}").andExpect(status().isBadGateway());
        reset(ai);
        when(ai.review(eq("T-1"), any())).thenThrow(new HttpClientErrorException(HttpStatus.CONFLICT));
        review(atendenteCarla(), "T-1", "{\"action\":\"approve\"}").andExpect(status().isConflict());
        verifyNoInteractions(audit);
        assertThat(ticket.getStatus()).isEqualTo(TicketStatus.AWAITING_REVIEW);
    }

    @Test
    void falhaAoGravarAuditoriaPropagaE500() throws Exception {  // CA-12 (reversão real: T23)
        aiReturns("RESOLVED", SUGGESTED);
        when(audit.save(any())).thenThrow(new DataIntegrityViolationException("falha simulada"));
        review(atendenteCarla(), "T-1", "{\"action\":\"approve\"}")
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.error").value("erro interno"));
    }

    @Test
    void chamadoAnteriorAImplantacaoERevisadoComORevisorDoToken() throws Exception {  // CA-31
        ticket.setRequesterId(null);       // legado: sem solicitante nem contexto de acesso
        ticket.setRequesterUsername(null);
        ticket.setRequesterRole(null);
        ticket.setAccessTeams(null);
        ticket.setCustomerId("texto-livre-antigo");
        aiReturns("RESOLVED", SUGGESTED);
        review(atendenteDiego(), "T-1", "{\"action\":\"approve\",\"reviewerId\":\"atendente\"}")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.reviewerId").value("atendente.diego"));
        ArgumentCaptor<ReviewCall> call = ArgumentCaptor.forClass(ReviewCall.class);
        verify(ai).review(eq("T-1"), call.capture());
        assertThat(call.getValue().reviewerId()).isEqualTo(DIEGO);
        assertThat(ticket.getReviewerId()).isEqualTo(DIEGO);
        assertThat(auditEvent().getActorUsername()).isEqualTo("atendente.diego");
    }
}
