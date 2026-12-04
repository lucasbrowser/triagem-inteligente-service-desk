package com.example.triagem.security;

import com.example.triagem.ai.AiClient;
import com.example.triagem.audit.AuditEventRepository;
import com.example.triagem.messaging.TicketPublisher;
import com.example.triagem.support.SecurityTestSupport;
import com.example.triagem.ticket.ReviewCommitter;
import com.example.triagem.ticket.Ticket;
import com.example.triagem.ticket.TicketController;
import com.example.triagem.ticket.TicketRepository;
import com.example.triagem.ticket.TicketService;
import com.example.triagem.ticket.TicketStatus;
import com.example.triagem.ticket.TicketWrites;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.time.Instant;
import java.util.List;
import java.util.Optional;

import static com.example.triagem.support.Users.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Spec 002 — RNF-03, CA-26 (plano §2.11, "Logs"): negações viram eventos de segurança com sub, papel e
 * motivo; nunca com texto do chamado nem token.
 */
@WebMvcTest(TicketController.class)
@Import({SecurityTestSupport.class, TicketService.class, TicketWrites.class, ReviewCommitter.class})
@ExtendWith(OutputCaptureExtension.class)
class SecurityEventsLogTest {

    @Autowired MockMvc mvc;
    @MockBean TicketRepository repository;
    @MockBean TicketPublisher publisher;
    @MockBean AiClient ai;
    @MockBean AuditEventRepository audit;

    @BeforeEach
    void setUp() {
        Ticket t = new Ticket();
        t.setId("T-bruno");
        t.setSubject("ASSUNTO-SIGILOSO");
        t.setBody("CORPO-SIGILOSO");
        t.setRequesterId(BRUNO);
        t.setAccessTeams(List.of());
        t.setStatus(TicketStatus.AWAITING_REVIEW);
        t.setCreatedAt(Instant.now());
        t.setUpdatedAt(Instant.now());
        when(repository.findById(anyString())).thenReturn(Optional.empty());
        when(repository.findById("T-bruno")).thenReturn(Optional.of(t));
    }

    @Test
    void chamadoNaoVisivelRegistraNotVisibleSemConteudo(CapturedOutput output) throws Exception {
        String token = clienteAna();
        mvc.perform(get("/api/tickets/T-bruno").header("Authorization", bearer(token)))
                .andExpect(status().isNotFound());
        assertThat(output.getAll())
                .contains("access_denied user=" + ANA + " role=CLIENTE ticket=T-bruno reason=not_visible")
                .doesNotContain("ASSUNTO-SIGILOSO", "CORPO-SIGILOSO", token);
    }

    @Test
    void chamadoInexistenteNaoEhNegacaoDeAcesso(CapturedOutput output) throws Exception {
        mvc.perform(get("/api/tickets/T-nao-existe").header("Authorization", bearer(clienteAna())))
                .andExpect(status().isNotFound());
        assertThat(output.getAll()).doesNotContain("access_denied");
    }

    @Test
    void negacaoPorPapelRegistraOPapel(CapturedOutput output) throws Exception {
        String token = clienteAna();
        mvc.perform(post("/api/tickets/T-bruno/review").header("Authorization", bearer(token))
                        .contentType(MediaType.APPLICATION_JSON).content("{\"action\":\"approve\"}"))
                .andExpect(status().isForbidden());
        assertThat(output.getAll())
                .contains("access_denied user=" + ANA + " role=CLIENTE path=/api/tickets/T-bruno/review reason=route")
                .doesNotContain(token);
    }

    @Test
    void semPapelValidoRegistraRoleDesconhecido(CapturedOutput output) throws Exception {
        mvc.perform(get("/api/tickets").header("Authorization", bearer(doisPapeis())))
                .andExpect(status().isForbidden());
        assertThat(output.getAll()).contains("role=- path=/api/tickets reason=role");
    }
}
