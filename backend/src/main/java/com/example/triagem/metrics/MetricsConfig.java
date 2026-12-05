package com.example.triagem.metrics;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.time.Clock;

@Configuration
class MetricsConfig {

    /** Relógio do servidor em UTC: "hoje" das métricas (plano §2.9). Substituível nos testes. */
    @Bean
    Clock clock() {
        return Clock.systemUTC();
    }
}
