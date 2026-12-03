package com.example.triagem.security;

import com.example.triagem.ai.AiClient;
import com.example.triagem.ai.AiClient.ReviewResult;
import com.example.triagem.audit.AuditEventRepository;
import com.example.triagem.messaging.TicketPublisher;
import com.example.triagem.support.SecurityTestSupport;
import com.example.triagem.support.Users;
import com.example.triagem.ticket.ReviewCommitter;
import com.example.triagem.ticket.Ticket;
import com.example.triagem.ticket.TicketRepository;
import com.example.triagem.ticket.TicketService;
import com.example.triagem.ticket.TicketStatus;
import com.example.triagem.ticket.TicketWrites;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import org.springframework.web.servlet.mvc.method.RequestMappingInfo;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.TreeSet;
import java.util.function.Supplier;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.request;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Spec 002 — RNF-08, CA-28: TODOS os endpoints × TODOS os perfis de ator → status esperado, sem
 * Postgres, RabbitMQ nem Keycloak. A lista de endpoints vem do {@link RequestMappingHandlerMapping}:
 * um endpoint novo sem linha na matriz faz {@link #todoEndpointTemLinhaNaMatriz()} falhar.
 */
@WebMvcTest
@Import({SecurityTestSupport.class, TicketService.class, TicketWrites.class, ReviewCommitter.class,
        AuthorizationMatrixTest.FixedClock.class})
class AuthorizationMatrixTest {

    @TestConfiguration
    static class FixedClock {
        @Bean
        Clock clock() {
            return Clock.fixed(Instant.parse("2026-12-03T12:00:00Z"), ZoneOffset.UTC);
        }
    }

    // ------------------------------------------------------------------ atores
    static final List<String> ACTORS = List.of("anonimo", "cliente-dono", "cliente-nao-dono", "atendente-cobre",
            "atendente-nao-cobre", "supervisor", "sem-papel", "dois-papeis");

    static final Map<String, Supplier<String>> TOKENS = Map.of(
            "cliente-dono", Users::clienteAna,
            "cliente-nao-dono", Users::clienteBruno,
            "atendente-cobre", Users::atendenteCarla,         // infraestrutura
            "atendente-nao-cobre", Users::atendenteDiego,     // aplicacoes
            "supervisor", Users::supervisorEva,
            "sem-papel", Users::semPapel,
            "dois-papeis", Users::doisPapeis);

    // ------------------------------------------------------------------ matriz
    record Row(String body, int... statuses) {}

    /** Ordem dos status = ordem de {@link #ACTORS}. */
    static final Map<String, Row> MATRIX = new LinkedHashMap<>();
    static {
        String newTicket = "{\"subject\":\"VPN\",\"body\":\"não conecta\"}";
        String approve = "{\"action\":\"approve\"}";
        //                                                              anon dono não  cobre ñcobre sup  s/papel 2papéis
        MATRIX.put("GET /api/me",                       new Row(null,      401, 200, 200, 200, 200, 200, 403, 403));
        MATRIX.put("POST /api/tickets",                 new Row(newTicket, 401, 201, 201, 201, 201, 201, 403, 403));
        MATRIX.put("GET /api/tickets",                  new Row(null,      401, 200, 200, 200, 200, 200, 403, 403));
        MATRIX.put("GET /api/tickets/{id}",             new Row(null,      401, 200, 404, 200, 404, 200, 403, 403));
        MATRIX.put("POST /api/tickets/{id}/review",     new Row(approve,   401, 403, 403, 200, 404, 200, 403, 403));
        MATRIX.put("GET /api/tickets/{id}/audit",       new Row(null,      401, 403, 403, 403, 403, 200, 403, 403));
        MATRIX.put("GET /api/metrics",                  new Row(null,      401, 403, 403, 403, 403, 200, 403, 403));
    }

    static Stream<Arguments> cases() {
        List<Arguments> out = new ArrayList<>();
        MATRIX.forEach((endpoint, row) -> {
            assertThat(row.statuses()).hasSize(ACTORS.size());
            for (int i = 0; i < ACTORS.size(); i++) {
                out.add(Arguments.of(endpoint, ACTORS.get(i), row.statuses()[i]));
            }
        });
        return out.stream();
    }

    // ------------------------------------------------------------------ infraestrutura
    @Autowired MockMvc mvc;
    @Autowired @Qualifier("requestMappingHandlerMapping") RequestMappingHandlerMapping mappings;
    @MockBean TicketRepository repository;
    @MockBean AuditEventRepository audit;
    @MockBean TicketPublisher publisher;
    @MockBean AiClient ai;

    /**
     * Um único chamado: solicitante cliente.ana e contexto de acesso da equipe infraestrutura. É um
     * dado artificial (chamado de cliente tem contexto vazio), escolhido para que as duas dimensões da
     * policy, dono e cobertura de equipe, sejam exercitadas sobre o mesmo recurso.
     */
    @BeforeEach
    void setUp() {
        Ticket t = new Ticket();
        t.setId("T-1");
        t.setSubject("VPN");
        t.setBody("não conecta");
        t.setRequesterId(Users.ANA);
        t.setRequesterUsername("cliente.ana");
        t.setRequesterRole("CLIENTE");
        t.setCustomerId(Users.ANA);
        t.setAccessTeams(List.of("infraestrutura"));
        t.setStatus(TicketStatus.AWAITING_REVIEW);
        t.setSuggestedReply("sugestão");
        t.setCreatedAt(Instant.parse("2026-12-01T00:00:00Z"));
        t.setUpdatedAt(t.getCreatedAt());
        when(repository.findById(anyString())).thenReturn(Optional.empty());
        when(repository.findById("T-1")).thenReturn(Optional.of(t));
        when(repository.findAllByOrderByCreatedAtDesc()).thenReturn(List.of(t));
        when(repository.findByRequesterIdOrderByCreatedAtDesc(anyString())).thenReturn(List.of());
        when(repository.save(any(Ticket.class))).thenAnswer(i -> i.getArgument(0));
        when(audit.save(any())).thenAnswer(i -> i.getArgument(0));
        when(audit.findByTicketIdOrderByOccurredAtAscIdAsc("T-1")).thenReturn(List.of());
        when(audit.findByOccurredAtGreaterThanEqualAndOccurredAtLessThanOrderByOccurredAtAsc(any(), any()))
                .thenReturn(List.of());
        when(ai.review(eq("T-1"), any())).thenReturn(new ReviewResult("T-1", "RESOLVED", "sugestão"));
    }

    @ParameterizedTest(name = "{0} como {1} -> {2}")
    @MethodSource("cases")
    void matriz(String endpoint, String actor, int expected) throws Exception {
        String[] parts = endpoint.split(" ", 2);
        MockHttpServletRequestBuilder req = request(HttpMethod.valueOf(parts[0]), parts[1].replace("{id}", "T-1"));
        String body = MATRIX.get(endpoint).body();
        if (body != null) {
            req.contentType(MediaType.APPLICATION_JSON).content(body);
        }
        if (TOKENS.containsKey(actor)) {
            req.header("Authorization", Users.bearer(TOKENS.get(actor).get()));
        }
        mvc.perform(req).andExpect(status().is(expected));
    }

    @Test
    void todoEndpointTemLinhaNaMatriz() {
        Set<String> mapped = new TreeSet<>();
        for (RequestMappingInfo info : mappings.getHandlerMethods().keySet()) {
            Set<String> methods = info.getMethodsCondition().getMethods().isEmpty() ? Set.of("*")
                    : info.getMethodsCondition().getMethods().stream().map(Enum::name)
                    .collect(java.util.stream.Collectors.toSet());
            for (String pattern : info.getPatternValues()) {
                if (pattern.equals("/error")) {
                    continue; // despacho interno de erro; chamado direto é negado (teste abaixo)
                }
                methods.forEach(m -> mapped.add(m + " " + pattern));
            }
        }
        assertThat(mapped).isEqualTo(new TreeSet<>(MATRIX.keySet()));
    }

    @Test
    void rotaDeErroChamadaDiretamenteENegada() throws Exception {
        mvc.perform(request(HttpMethod.GET, "/error")).andExpect(status().isUnauthorized());
        mvc.perform(request(HttpMethod.GET, "/error").header("Authorization", Users.bearer(Users.supervisorEva())))
                .andExpect(status().isForbidden());
    }
}
