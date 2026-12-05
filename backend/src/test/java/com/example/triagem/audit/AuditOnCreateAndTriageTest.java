package com.example.triagem.audit;

import com.example.triagem.ai.AiClient;
import com.example.triagem.messaging.Events.TicketTriagedEvent;
import com.example.triagem.messaging.TicketPublisher;
import com.example.triagem.security.CurrentUser;
import com.example.triagem.security.Role;
import com.example.triagem.ticket.Ticket;
import com.example.triagem.ticket.TicketDtos.CreateTicketRequest;
import com.example.triagem.ticket.TicketRepository;
import com.example.triagem.ticket.TicketService;
import com.example.triagem.ticket.TicketStatus;
import com.example.triagem.ticket.TicketWrites;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.data.repository.Repository;

import java.lang.reflect.Method;
import java.util.Arrays;
import java.util.List;
import java.util.Optional;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

/** Spec 002 — RF-12 (plano §2.8): abertura e triagem geram registros de auditoria. */
class AuditOnCreateAndTriageTest {

    TicketRepository tickets = mock(TicketRepository.class);
    AuditEventRepository audit = mock(AuditEventRepository.class);
    TicketService service = new TicketService(tickets, mock(TicketPublisher.class), mock(AiClient.class),
            new TicketWrites(tickets, audit), new com.example.triagem.ticket.ReviewCommitter(tickets, audit));

    @BeforeEach
    void setUp() {
        when(tickets.save(any())).thenAnswer(i -> i.getArgument(0));
        when(audit.save(any())).thenAnswer(i -> i.getArgument(0));
    }

    List<AuditEvent> saved(int times) {
        ArgumentCaptor<AuditEvent> c = ArgumentCaptor.forClass(AuditEvent.class);
        verify(audit, times(times)).save(c.capture());
        return c.getAllValues();
    }

    @Test
    void aberturaRegistraOSolicitanteDoToken() {
        CurrentUser ana = new CurrentUser("sub-ana", "cliente.ana", Role.CLIENTE, Set.of());
        Ticket t = service.create(new CreateTicketRequest("VPN", "não conecta", null), ana);
        AuditEvent e = saved(1).get(0);
        assertThat(e.getType()).isEqualTo(AuditEventType.TICKET_CREATED);
        assertThat(e.getTicketId()).isEqualTo(t.getId());
        assertThat(e.getActorId()).isEqualTo("sub-ana");
        assertThat(e.getActorUsername()).isEqualTo("cliente.ana");
        assertThat(e.getActorRole()).isEqualTo("CLIENTE");
        assertThat(e.isEdited()).isFalse();
        assertThat(e.getOccurredAt()).isNotNull();
    }

    private Ticket existing() {
        Ticket t = new Ticket();
        t.setId("T-1");
        t.setStatus(TicketStatus.TRIAGING);
        when(tickets.findById("T-1")).thenReturn(Optional.of(t));
        return t;
    }

    @Test
    void triagemParaRevisaoRegistraTriaged() {
        existing();
        service.applyTriage(new TicketTriagedEvent("T-1", "AWAITING_REVIEW", "REDE_VPN", "MEDIA", "NEUTRO", "s", 0.9, List.of()));
        List<AuditEvent> events = saved(1);
        assertThat(events).extracting(AuditEvent::getType).containsExactly(AuditEventType.TRIAGED);
        assertThat(events.get(0).getActorId()).isEqualTo("system");
        assertThat(events.get(0).getActorRole()).isEqualTo("SYSTEM");
    }

    @Test
    void escalonamentoAutomaticoRegistraTriagedEEscalatedAuto() {
        existing();
        service.applyTriage(new TicketTriagedEvent("T-1", "ESCALATED", null, null, null, null, 0.0, List.of()));
        assertThat(saved(2)).extracting(AuditEvent::getType)
                .containsExactly(AuditEventType.TRIAGED, AuditEventType.ESCALATED_AUTO);
    }

    @Test
    void chamadoDesconhecidoNaoGeraAuditoria() {
        when(tickets.findById("T-x")).thenReturn(Optional.empty());
        service.applyTriage(new TicketTriagedEvent("T-x", "ESCALATED", null, null, null, null, 0.0, List.of()));
        verify(audit, never()).save(any());
    }

    @Test
    void repositorioNaoPermiteApagarNemAtualizarEmLote() {
        assertThat(Repository.class).isAssignableFrom(AuditEventRepository.class);
        assertThat(org.springframework.data.repository.CrudRepository.class.isAssignableFrom(AuditEventRepository.class))
                .isFalse();
        List<String> names = Arrays.stream(AuditEventRepository.class.getMethods()).map(Method::getName).toList();
        assertThat(names).noneMatch(n -> n.startsWith("delete") || n.startsWith("remove") || n.equals("saveAll")
                || n.startsWith("update"));
    }

    @Test
    void entidadeImutavel() {
        assertThat(AuditEvent.class.isAnnotationPresent(org.hibernate.annotations.Immutable.class)).isTrue();
        assertThat(Arrays.stream(AuditEvent.class.getMethods()).map(Method::getName)).noneMatch(n -> n.startsWith("set"));
    }
}
