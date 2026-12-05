package com.example.triagem.audit;

import com.example.triagem.security.CurrentUser;
import com.example.triagem.security.Role;
import com.example.triagem.support.SecurityTestSupport;
import com.example.triagem.ticket.Ticket;
import com.example.triagem.ticket.TicketNotFoundException;
import com.example.triagem.ticket.TicketService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Import;
import org.springframework.test.web.servlet.MockMvc;

import java.util.List;
import java.util.Set;

import static com.example.triagem.support.Users.*;
import static org.hamcrest.Matchers.hasSize;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Spec 002 — RF-13, CA-13: trilha de auditoria só para o supervisor. */
@WebMvcTest(AuditController.class)
@Import(SecurityTestSupport.class)
class AuditControllerTest {

    @Autowired MockMvc mvc;
    @MockBean TicketService tickets;
    @MockBean AuditEventRepository audit;

    @Test
    void supervisorRecebeATrilhaEmOrdemCronologica() throws Exception {
        Ticket t = new Ticket();
        t.setId("T-1");
        when(tickets.get(eq("T-1"), any())).thenReturn(t);
        CurrentUser carla = new CurrentUser(CARLA, "atendente.carla", Role.ATENDENTE, Set.of("infraestrutura"));
        when(audit.findByTicketIdOrderByOccurredAtAscIdAsc("T-1")).thenReturn(List.of(
                AuditEvent.bySystem("T-1", AuditEventType.TRIAGED),
                AuditEvent.byUser("T-1", AuditEventType.REVIEW_EDITED, carla, true)));

        mvc.perform(get("/api/tickets/T-1/audit").header("Authorization", bearer(supervisorEva())))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$", hasSize(2)))
                .andExpect(jsonPath("$[0].type").value("TRIAGED"))
                .andExpect(jsonPath("$[0].actorUsername").value("system"))
                .andExpect(jsonPath("$[1].type").value("REVIEW_EDITED"))
                .andExpect(jsonPath("$[1].actorUsername").value("atendente.carla"))
                .andExpect(jsonPath("$[1].actorRole").value("ATENDENTE"))
                .andExpect(jsonPath("$[1].edited").value(true))
                .andExpect(jsonPath("$[1].occurredAt").exists())
                .andExpect(jsonPath("$[1].actorId").doesNotExist())
                .andExpect(jsonPath("$[1].ticketId").doesNotExist());
    }

    @Test
    void atendenteEClienteRecebem403() throws Exception {
        for (String token : List.of(atendenteCarla(), clienteAna())) {
            mvc.perform(get("/api/tickets/T-1/audit").header("Authorization", bearer(token)))
                    .andExpect(status().isForbidden());
        }
        verifyNoInteractions(tickets, audit);
    }

    @Test
    void chamadoInexistenteE404() throws Exception {
        when(tickets.get(eq("T-x"), any())).thenThrow(new TicketNotFoundException());
        mvc.perform(get("/api/tickets/T-x/audit").header("Authorization", bearer(supervisorEva())))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.error").value("chamado não encontrado"));
        verifyNoInteractions(audit);
    }

    @Test
    void semTokenE401() throws Exception {
        mvc.perform(get("/api/tickets/T-1/audit")).andExpect(status().isUnauthorized());
    }
}
