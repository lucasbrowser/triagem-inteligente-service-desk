package com.example.triagem.ticket;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;

import java.time.Instant;
import java.util.List;

public final class TicketDtos {
    private TicketDtos() {}

    /** Sem campo de dono: o solicitante é a identidade do token (spec 002, C2, D2). */
    public record CreateTicketRequest(
            @NotBlank String subject,
            @NotBlank String body,
            String channel) {}

    public record ReviewRequest(
            @NotBlank @Pattern(regexp = "approve|edit|reject") String action,
            String text,
            String reviewerId) {}

    public record SourceDto(String docId, String title, String snippet, double score) {}

    public record TicketResponse(
            String id, String subject, String body, String customerId, String channel,
            TicketStatus status, String category, String priority, String sentiment,
            String suggestedReply, Double confidence, List<SourceDto> sources,
            String finalReply, String reviewerId, Instant createdAt, Instant updatedAt) {

        public static TicketResponse from(Ticket t) {
            return new TicketResponse(
                    t.getId(), t.getSubject(), t.getBody(), t.getCustomerId(), t.getChannel(),
                    t.getStatus(), t.getCategory(), t.getPriority(), t.getSentiment(),
                    t.getSuggestedReply(), t.getConfidence(), t.getSources(),
                    t.getFinalReply(), t.getReviewerId(), t.getCreatedAt(), t.getUpdatedAt());
        }
    }
}
