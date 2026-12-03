package com.example.triagem.metrics;

import com.example.triagem.audit.AuditEventRepository;
import com.example.triagem.support.SecurityTestSupport;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.test.web.servlet.MockMvc;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;

import static com.example.triagem.support.Users.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Spec 002 — RF-24, CA-25 (plano §2.9). */
@WebMvcTest(MetricsController.class)
@Import({SecurityTestSupport.class, MetricsControllerTest.FixedClock.class})
class MetricsControllerTest {

    @TestConfiguration
    static class FixedClock {
        @Bean
        Clock clock() {
            return Clock.fixed(Instant.parse("2026-12-03T23:30:00Z"), ZoneOffset.UTC);
        }
    }

    @Autowired MockMvc mvc;
    @MockBean AuditEventRepository audit;

    @Test
    void padraoSaoOsUltimos7DiasComLimitesUtc() throws Exception {
        when(audit.findByOccurredAtGreaterThanEqualAndOccurredAtLessThanOrderByOccurredAtAsc(any(), any()))
                .thenReturn(List.of());
        mvc.perform(get("/api/metrics").header("Authorization", bearer(supervisorEva())))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.from").value("2026-11-27"))
                .andExpect(jsonPath("$.to").value("2026-12-03"))
                .andExpect(jsonPath("$.triaged").value(0))
                .andExpect(jsonPath("$.approvalRate").isEmpty());
        verify(audit).findByOccurredAtGreaterThanEqualAndOccurredAtLessThanOrderByOccurredAtAsc(
                Instant.parse("2026-11-27T00:00:00Z"), Instant.parse("2026-12-04T00:00:00Z"));
    }

    @Test
    void periodoInvalidoE400() throws Exception {
        for (String q : List.of("from=2026-11-10&to=2026-11-01", "from=2025-01-01&to=2026-01-02", "from=ontem")) {
            mvc.perform(get("/api/metrics?" + q).header("Authorization", bearer(supervisorEva())))
                    .andExpect(status().isBadRequest());
        }
        verifyNoInteractions(audit);
    }

    @Test
    void atendenteEClienteRecebem403() throws Exception {
        for (String token : List.of(atendenteCarla(), clienteAna())) {
            mvc.perform(get("/api/metrics").header("Authorization", bearer(token))).andExpect(status().isForbidden());
        }
        verifyNoInteractions(audit);
    }
}
