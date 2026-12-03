package com.example.triagem.ticket;

import com.example.triagem.ai.AiClient;
import com.example.triagem.messaging.Events.TicketCreatedEvent;
import com.example.triagem.messaging.TicketPublisher;
import com.example.triagem.support.SecurityTestSupport;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.util.List;

import static com.example.triagem.support.Users.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Spec 002 — RF-03, RF-06, C1, C2, CA-05: o solicitante e o contexto de acesso vêm do token. */
@WebMvcTest(TicketController.class)
@Import({SecurityTestSupport.class, TicketService.class, TicketWrites.class, ReviewCommitter.class})
class TicketCreateTest {

    @Autowired MockMvc mvc;
    @MockBean TicketRepository repository;
    @MockBean TicketPublisher publisher;
    @MockBean AiClient ai;
    @MockBean com.example.triagem.audit.AuditEventRepository auditRepository;

    @BeforeEach
    void setUp() {
        when(repository.save(any(Ticket.class))).thenAnswer(i -> i.getArgument(0));
    }

    private Ticket create(String token, String json) throws Exception {
        mvc.perform(post("/api/tickets").header("Authorization", bearer(token))
                        .contentType(MediaType.APPLICATION_JSON).content(json))
                .andExpect(status().isCreated());
        ArgumentCaptor<Ticket> saved = ArgumentCaptor.forClass(Ticket.class);
        verify(repository).save(saved.capture());
        return saved.getValue();
    }

    private TicketCreatedEvent published() {
        ArgumentCaptor<TicketCreatedEvent> ev = ArgumentCaptor.forClass(TicketCreatedEvent.class);
        verify(publisher).publishCreated(ev.capture());
        return ev.getValue();
    }

    @Test
    void donoForjadoNoCorpoEIgnorado() throws Exception {  // CA-05
        Ticket t = create(clienteAna(), """
                {"subject":"VPN","body":"não conecta","customerId":"sub-cliente-bruno",
                 "requesterId":"sub-cliente-bruno","reviewerId":"x"}""");
        assertThat(t.getRequesterId()).isEqualTo(ANA);
        assertThat(t.getCustomerId()).isEqualTo(ANA);
        assertThat(t.getRequesterUsername()).isEqualTo("cliente.ana");
        assertThat(t.getRequesterRole()).isEqualTo("CLIENTE");
        assertThat(t.getAccessTeams()).isEmpty();
        assertThat(t.getReviewerId()).isNull();
    }

    @Test
    void eventoDeClienteLevaContextoSemEquipes() throws Exception {
        create(clienteAna(), "{\"subject\":\"VPN\",\"body\":\"não conecta\"}");
        TicketCreatedEvent e = published();
        assertThat(e.customerId()).isEqualTo(ANA);
        assertThat(e.accessContext().role()).isEqualTo("CLIENTE");
        assertThat(e.accessContext().teams()).isEmpty();
    }

    @Test
    void chamadoAbertoPorAtendenteLevaEquipesOrdenadas() throws Exception {
        Ticket t = create(supervisorEva(), "{\"subject\":\"Concentrador\",\"body\":\"sessões caindo\"}");
        assertThat(t.getAccessTeams()).containsExactly("acessos", "aplicacoes", "infraestrutura");
        TicketCreatedEvent e = published();
        assertThat(e.accessContext().role()).isEqualTo("SUPERVISOR");
        assertThat(e.accessContext().teams()).isEqualTo(List.of("acessos", "aplicacoes", "infraestrutura"));
    }

    @Test
    void semTokenNaoCriaNada() throws Exception {
        mvc.perform(post("/api/tickets").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"subject\":\"a\",\"body\":\"b\"}"))
                .andExpect(status().isUnauthorized());
        verify(repository, org.mockito.Mockito.never()).save(any());
    }
}
