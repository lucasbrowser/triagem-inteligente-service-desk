package com.example.triagem.messaging;

import com.example.triagem.messaging.Events.AccessContext;
import com.example.triagem.messaging.Events.TicketCreatedEvent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.json.JsonTest;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Spec 002 — C1: o JSON de {@code ticket.created} tem exatamente as chaves do arquivo compartilhado
 * {@code contracts/ticket-created.json}, lido também pelo teste de contrato do ai-service.
 */
@JsonTest
class EventsContractTest {

    static final Path CONTRACTS = Path.of("..", "contracts");

    @Autowired ObjectMapper mapper;

    static Set<String> keys(JsonNode node) {
        Set<String> out = new HashSet<>();
        node.fieldNames().forEachRemaining(out::add);
        return out;
    }

    @Test
    void ticketCreatedCasaComOContratoCompartilhado() throws Exception {
        JsonNode expected = mapper.readTree(Files.readString(CONTRACTS.resolve("ticket-created.json")));
        TicketCreatedEvent event = new TicketCreatedEvent("T-1", "s", "b", "portal", "sub",
                Instant.parse("2026-12-03T12:00:00Z"), new AccessContext("ATENDENTE", List.of("infraestrutura")));
        JsonNode actual = mapper.readTree(mapper.writeValueAsString(event));
        assertThat(keys(actual)).isEqualTo(keys(expected));
        assertThat(keys(actual.get("accessContext"))).isEqualTo(keys(expected.get("accessContext")));
        assertThat(actual.get("createdAt").isTextual()).isTrue();  // ISO-8601, como no exemplo
        assertThat(actual.get("accessContext").get("teams").isArray()).isTrue();
    }
}
