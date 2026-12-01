package com.example.triagem.messaging;

import com.example.triagem.ticket.TicketDtos.SourceDto;

import java.time.Instant;
import java.util.List;

/** Contratos das mensagens trocadas com o serviço Python (JSON em camelCase). */
public final class Events {
    private Events() {}

    public record TicketCreatedEvent(
            String ticketId, String subject, String body,
            String channel, String customerId, Instant createdAt) {}

    public record TicketTriagedEvent(
            String ticketId, String status, String category, String priority, String sentiment,
            String suggestedReply, Double confidence, List<SourceDto> sources) {}
}
