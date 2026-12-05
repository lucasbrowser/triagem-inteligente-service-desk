package com.example.triagem.ticket;

import com.fasterxml.jackson.annotation.JsonInclude;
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
            String text) {}  // C4: reviewerId removido; se enviado, é ignorado (o revisor vem do token)

    /**
     * Visão do CLIENTE (spec 002, RF-08, D4): sem sugestão, fontes, confiança, classificação nem revisor;
     * a resposta final só depois da revisão (status RESOLVED).
     */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record CustomerTicketResponse(
            String id, String subject, String body, String channel, TicketStatus status,
            String finalReply, Instant createdAt, Instant updatedAt) {

        public static CustomerTicketResponse from(Ticket t) {
            String finalReply = t.getStatus() == TicketStatus.RESOLVED ? t.getFinalReply() : null;
            return new CustomerTicketResponse(t.getId(), t.getSubject(), t.getBody(), t.getChannel(),
                    t.getStatus(), finalReply, t.getCreatedAt(), t.getUpdatedAt());
        }
    }

    public record SourceDto(String docId, String title, String snippet, double score) {}

    public record TicketResponse(
            String id, String subject, String body, String customerId, String channel,
            TicketStatus status, String category, String priority, String sentiment,
            String suggestedReply, Double confidence, List<SourceDto> sources,
            String finalReply, String reviewerId, Instant createdAt, Instant updatedAt) {

        /** Visão da EQUIPE: solicitante pelo nome (legado: o campo antigo). */
        public static TicketResponse from(Ticket t) {
            String requester = t.getRequesterUsername() != null ? t.getRequesterUsername() : t.getCustomerId();
            String reviewer = t.getReviewerUsername() != null ? t.getReviewerUsername() : t.getReviewerId();
            return new TicketResponse(
                    t.getId(), t.getSubject(), t.getBody(), requester, t.getChannel(),
                    t.getStatus(), t.getCategory(), t.getPriority(), t.getSentiment(),
                    t.getSuggestedReply(), t.getConfidence(), t.getSources(),
                    t.getFinalReply(), reviewer, t.getCreatedAt(), t.getUpdatedAt());
        }
    }
}
