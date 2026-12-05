package com.example.triagem.ticket;

import com.example.triagem.security.CurrentUser;

import java.util.List;

/**
 * ÚNICA regra de visibilidade de chamados (spec 002, RF-07/RF-09, Q1; plano §2.4), usada pela leitura,
 * pela listagem, pela revisão e pela auditoria. Determinística: nunca lê texto do chamado.
 *
 * <ul>
 *   <li>CLIENTE: só os chamados que abriu (legados, sem solicitante, nunca);</li>
 *   <li>ATENDENTE: chamados cujas equipes de acesso estão TODAS entre as suas (chamado de cliente e
 *       legado não têm equipes, então todo atendente os vê);</li>
 *   <li>SUPERVISOR: cobre todas as equipes.</li>
 * </ul>
 */
public final class TicketAccessPolicy {

    private TicketAccessPolicy() {}

    public static boolean canView(CurrentUser user, Ticket ticket) {
        return switch (user.role()) {
            case CLIENTE -> ticket.getRequesterId() != null && ticket.getRequesterId().equals(user.id());
            case ATENDENTE -> user.teams().containsAll(teamsOf(ticket));
            case SUPERVISOR -> true;
        };
    }

    private static List<String> teamsOf(Ticket ticket) {
        return ticket.getAccessTeams() == null ? List.of() : ticket.getAccessTeams();
    }
}
