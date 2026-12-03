package com.example.triagem.ai;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/** Cliente REST do serviço Python (retomada do grafo após a decisão do atendente). */
@Component
public class AiClient {

    private final RestClient http;

    /**
     * @param serviceToken credencial de serviço (spec 002, RF-20), só por variável de ambiente. Vazia:
     *                     nenhum cabeçalho é enviado e o ai-service responde 401 (negar por padrão).
     */
    public AiClient(RestClient.Builder builder, @Value("${ai.base-url}") String baseUrl,
                    @Value("${ai.service-token:}") String serviceToken) {
        RestClient.Builder b = builder.baseUrl(baseUrl);
        if (serviceToken != null && !serviceToken.isBlank()) {
            b = b.defaultHeader(HttpHeaders.AUTHORIZATION, "Bearer " + serviceToken);
        }
        this.http = b.build();
    }

    public ReviewResult review(String ticketId, ReviewCall call) {
        return http.post()
                .uri("/v1/tickets/{id}/review", ticketId)
                .contentType(MediaType.APPLICATION_JSON)
                .body(call)
                .retrieve()
                .body(ReviewResult.class);
    }

    /**
     * Corpo enviado ao Python (contrato C5, {@code contracts/review-call.json}). O {@code reviewerId} é o
     * {@code sub} do token do revisor, preenchido no servidor; nunca vem do cliente.
     */
    public record ReviewCall(String action, String text, String reviewerId) {}

    public record ReviewResult(String ticketId, String status, String finalReply) {}
}
