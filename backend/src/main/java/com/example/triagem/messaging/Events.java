package com.example.triagem.messaging;

import com.example.triagem.ticket.TicketDtos.SourceDto;

import java.time.Instant;
import java.util.List;

/** Contratos das mensagens trocadas com o serviço Python (JSON em camelCase). */
public final class Events {
    private Events() {}

    /**
     * {@code customerId} = {@code sub} do solicitante; {@code accessContext} derivado do token na abertura
     * (spec 002, C1). O ai-service trata a ausência do contexto como "só público".
     */
    public record TicketCreatedEvent(
            String ticketId, String subject, String body,
            String channel, String customerId, Instant createdAt, AccessContext accessContext) {}

    /** Papel e equipes do solicitante (spec 002, plano §2.5). */
    public record AccessContext(String role, List<String> teams) {}

    public record TicketTriagedEvent(
            String ticketId, String status, String category, String priority, String sentiment,
            String suggestedReply, Double confidence, List<SourceDto> sources) {}
}
