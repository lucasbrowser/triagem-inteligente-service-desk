package com.example.triagem.ai;

import com.example.triagem.ai.AiClient.ReviewCall;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.*;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

/** Spec 002 — RF-11, RF-20, C5: credencial de serviço e corpo igual ao contrato compartilhado. */
class AiClientTest {

    static final String CONTRACT = "../contracts/review-call.json";

    @Test
    void enviaBearerDeServicoECorpoDoContrato() throws Exception {
        String sample = Files.readString(Path.of(CONTRACT));
        ReviewCall call = new ObjectMapper().readValue(sample, ReviewCall.class);

        RestClient.Builder builder = RestClient.builder();
        MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
        AiClient client = new AiClient(builder, "http://ai:8000", "token-de-teste");

        server.expect(requestTo("http://ai:8000/v1/tickets/T-1/review"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(header("Authorization", "Bearer token-de-teste"))
                .andExpect(content().json(sample, true))
                .andRespond(withSuccess("{\"ticketId\":\"T-1\",\"status\":\"RESOLVED\",\"finalReply\":\"ok\"}",
                        MediaType.APPLICATION_JSON));

        assertThat(client.review("T-1", call).status()).isEqualTo("RESOLVED");
        server.verify();
    }
}
