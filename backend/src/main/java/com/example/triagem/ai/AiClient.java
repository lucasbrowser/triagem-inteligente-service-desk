package com.example.triagem.ai;

import com.example.triagem.ticket.TicketDtos.ReviewRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/** Cliente REST do serviço Python (retomada do grafo após a decisão do atendente). */
@Component
public class AiClient {

    private final RestClient http;

    public AiClient(RestClient.Builder builder, @Value("${ai.base-url}") String baseUrl) {
        this.http = builder.baseUrl(baseUrl).build();
    }

    public ReviewResult review(String ticketId, ReviewRequest request) {
        return http.post()
                .uri("/v1/tickets/{id}/review", ticketId)
                .contentType(MediaType.APPLICATION_JSON)
                .body(request)
                .retrieve()
                .body(ReviewResult.class);
    }

    public record ReviewResult(String ticketId, String status, String finalReply) {}
}
