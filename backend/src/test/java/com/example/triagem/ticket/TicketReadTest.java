package com.example.triagem.ticket;

import com.example.triagem.ai.AiClient;
import com.example.triagem.messaging.TicketPublisher;
import com.example.triagem.support.SecurityTestSupport;
import com.example.triagem.ticket.TicketDtos.SourceDto;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static com.example.triagem.support.Users.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Spec 002 — RF-07, RF-08, RF-09, D1, D4; CA-06, CA-07, CA-08, CA-09. */
@WebMvcTest(TicketController.class)
@Import({SecurityTestSupport.class, TicketService.class, TicketWrites.class, ReviewCommitter.class})
class TicketReadTest {

    @Autowired MockMvc mvc;
    @MockBean TicketRepository repository;
    @MockBean TicketPublisher publisher;
    @MockBean AiClient ai;
    @MockBean com.example.triagem.audit.AuditEventRepository auditRepository;

    final Map<String, Ticket> db = new java.util.LinkedHashMap<>();

    static Ticket ticket(String id, String requester, String username, List<String> teams, TicketStatus status) {
        Ticket t = new Ticket();
        t.setId(id);
        t.setSubject("assunto " + id);
        t.setBody("corpo " + id);
        t.setRequesterId(requester);
        t.setRequesterUsername(username);
        t.setCustomerId(requester);
        t.setAccessTeams(teams);
        t.setStatus(status);
        t.setSuggestedReply("SUGESTAO-" + id);
        t.setConfidence(0.9);
        t.setSources(List.of(new SourceDto("doc", "Doc", "trecho", 0.8)));
        t.setReviewerId("sub-revisor");
        t.setFinalReply(status == TicketStatus.RESOLVED ? "RESPOSTA-FINAL-" + id : null);
        t.setCreatedAt(Instant.parse("2026-12-01T00:00:00Z"));
        t.setUpdatedAt(Instant.parse("2026-12-01T00:00:00Z"));
        return t;
    }

    @BeforeEach
    void setUp() {
        db.put("T-ana", ticket("T-ana", ANA, "cliente.ana", List.of(), TicketStatus.AWAITING_REVIEW));
        db.put("T-ana-ok", ticket("T-ana-ok", ANA, "cliente.ana", List.of(), TicketStatus.RESOLVED));
        db.put("T-bruno", ticket("T-bruno", BRUNO, "cliente.bruno", List.of(), TicketStatus.AWAITING_REVIEW));
        db.put("T-infra", ticket("T-infra", CARLA, "atendente.carla", List.of("infraestrutura"), TicketStatus.AWAITING_REVIEW));
        db.put("T-duas", ticket("T-duas", EVA, "supervisor.eva", List.of("acessos", "infraestrutura"), TicketStatus.ESCALATED));
        db.put("T-legado", ticket("T-legado", null, null, null, TicketStatus.RESOLVED));
        db.get("T-legado").setCustomerId("texto-livre-antigo");

        when(repository.findAllByOrderByCreatedAtDesc()).thenAnswer(i -> new ArrayList<>(db.values()));
        when(repository.findByStatusOrderByCreatedAtDesc(org.mockito.ArgumentMatchers.any()))
                .thenAnswer(i -> db.values().stream().filter(t -> t.getStatus() == i.getArgument(0)).toList());
        when(repository.findByRequesterIdOrderByCreatedAtDesc(anyString()))
                .thenAnswer(i -> db.values().stream().filter(t -> i.getArgument(0).equals(t.getRequesterId())).toList());
        when(repository.findById(anyString())).thenAnswer(i -> Optional.ofNullable(db.get((String) i.getArgument(0))));
    }

    ResultActions get_(String token, String path) throws Exception {
        return mvc.perform(get(path).header("Authorization", bearer(token)));
    }

    List<String> ids(String token, String query) throws Exception {
        String json = get_(token, "/api/tickets" + query).andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        return com.jayway.jsonpath.JsonPath.read(json, "$[*].id");
    }

    @Test
    void clienteListaSoOsSeus() throws Exception {  // CA-06
        assertThat(ids(clienteAna(), "")).containsExactly("T-ana", "T-ana-ok");
        assertThat(ids(clienteBruno(), "")).containsExactly("T-bruno");
        assertThat(ids(clienteAna(), "?status=RESOLVED")).containsExactly("T-ana-ok");
    }

    @Test
    void chamadoAlheioERespondidoComoInexistente() throws Exception {  // CA-07, D1
        String alheio = get_(clienteAna(), "/api/tickets/T-bruno").andExpect(status().isNotFound())
                .andReturn().getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        String inexistente = get_(clienteAna(), "/api/tickets/T-nao-existe").andExpect(status().isNotFound())
                .andReturn().getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        assertThat(alheio).isEqualTo(inexistente).isEqualTo("{\"error\":\"chamado não encontrado\"}");
        assertThat(alheio).doesNotContain("T-bruno", "SUGESTAO");
        get_(clienteAna(), "/api/tickets/T-legado").andExpect(status().isNotFound());
    }

    @Test
    void clienteNaoVeArtefatosInternos() throws Exception {  // CA-08, D4
        for (String path : List.of("/api/tickets/T-ana", "/api/tickets")) {
            String json = get_(clienteAna(), path).andExpect(status().isOk()).andReturn().getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
            assertThat(json).doesNotContain("suggestedReply", "SUGESTAO", "sources", "confidence", "reviewerId",
                    "sub-revisor", "category", "priority", "sentiment");
        }
        get_(clienteAna(), "/api/tickets/T-ana")
                .andExpect(jsonPath("$.status").value("AWAITING_REVIEW"))
                .andExpect(jsonPath("$.finalReply").doesNotExist());
        get_(clienteAna(), "/api/tickets/T-ana-ok")
                .andExpect(jsonPath("$.finalReply").value("RESPOSTA-FINAL-T-ana-ok"));
    }

    @Test
    void atendenteSoVeOQueSuaVisibilidadeCobre() throws Exception {  // CA-09
        assertThat(ids(atendenteDiego(), "")).containsExactly("T-ana", "T-ana-ok", "T-bruno", "T-legado");
        assertThat(ids(atendenteCarla(), "")).containsExactly("T-ana", "T-ana-ok", "T-bruno", "T-infra", "T-legado");
        get_(atendenteDiego(), "/api/tickets/T-infra").andExpect(status().isNotFound());
        get_(atendenteCarla(), "/api/tickets/T-duas").andExpect(status().isNotFound());
        get_(atendenteCarla(), "/api/tickets/T-infra")
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.suggestedReply").value("SUGESTAO-T-infra"))
                .andExpect(jsonPath("$.sources[0].docId").value("doc"));
    }

    @Test
    void supervisorVeTudo() throws Exception {
        assertThat(ids(supervisorEva(), "")).hasSize(db.size());
        get_(supervisorEva(), "/api/tickets/T-duas").andExpect(status().isOk());
    }

    @Test
    void equipeVeSolicitantePeloNomeELegadoPeloCampoAntigo() throws Exception {
        get_(atendenteCarla(), "/api/tickets/T-ana").andExpect(jsonPath("$.customerId").value("cliente.ana"));
        get_(atendenteCarla(), "/api/tickets/T-legado").andExpect(jsonPath("$.customerId").value("texto-livre-antigo"));
    }
}
