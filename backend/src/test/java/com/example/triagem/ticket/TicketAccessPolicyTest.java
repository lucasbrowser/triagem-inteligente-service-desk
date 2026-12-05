package com.example.triagem.ticket;

import com.example.triagem.security.CurrentUser;
import com.example.triagem.security.Role;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.util.Arrays;
import java.util.List;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;

/** Spec 002 — RF-07, RF-09, Q1 (plano §2.4): tabela da política de visibilidade. */
class TicketAccessPolicyTest {

    static Ticket ticket(String requesterId, String teams) {
        Ticket t = new Ticket();
        t.setRequesterId(requesterId.equals("-") ? null : requesterId);
        t.setAccessTeams(teams.equals("-") ? null : teams.isEmpty() ? List.of() : Arrays.asList(teams.split("\\+")));
        return t;
    }

    static CurrentUser user(String id, Role role, String teams) {
        return new CurrentUser(id, id, role, teams.isEmpty() ? Set.of() : Set.of(teams.split("\\+")));
    }

    @ParameterizedTest(name = "{0} {1} [{2}] vê chamado de {3} [{4}]? {5}")
    @CsvSource(delimiter = '|', value = {
            // leitor | papel | equipes do leitor | solicitante | equipes do chamado | vê?
            "ana   | CLIENTE    |                          | ana   |                        | true",
            "ana   | CLIENTE    |                          | bruno |                        | false",
            "ana   | CLIENTE    |                          | -     | -                      | false",  // legado
            "ana   | CLIENTE    |                          | carla | infraestrutura         | false",
            "carla | ATENDENTE  | infraestrutura           | ana   |                        | true",   // chamado de cliente
            "carla | ATENDENTE  | infraestrutura           | -     | -                      | true",   // legado
            "carla | ATENDENTE  | infraestrutura           | carla | infraestrutura         | true",
            "diego | ATENDENTE  | aplicacoes               | carla | infraestrutura         | false",
            "carla | ATENDENTE  | infraestrutura           | eva   | infraestrutura+acessos | false",  // cobertura parcial
            "x     | ATENDENTE  | infraestrutura+acessos   | eva   | infraestrutura+acessos | true",
            "x     | ATENDENTE  |                          | ana   |                        | true",
            "x     | ATENDENTE  |                          | carla | infraestrutura         | false",
            "eva   | SUPERVISOR |                          | carla | infraestrutura         | true",   // cobre todas
            "eva   | SUPERVISOR | acessos                  | -     | -                      | true",
    })
    void tabela(String reader, Role role, String readerTeams, String requester, String ticketTeams, boolean expected) {
        CurrentUser u = user(reader, role, readerTeams == null ? "" : readerTeams);
        Ticket t = ticket(requester, ticketTeams == null ? "" : ticketTeams);
        assertThat(TicketAccessPolicy.canView(u, t)).isEqualTo(expected);
    }
}
