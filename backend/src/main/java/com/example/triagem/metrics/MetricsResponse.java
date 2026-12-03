package com.example.triagem.metrics;

import java.time.LocalDate;

/** Métricas do supervisor (spec 002, RF-24, Q4). Taxas {@code null} quando o denominador é zero. */
public record MetricsResponse(
        LocalDate from, LocalDate to,
        long triaged, long reviewed, long approvedAsIs, long edited, long rejected,
        long escalatedAuto, long escalatedByRejection,
        Double approvalRate, Double editRate, Double rejectionRate, Double escalationRate) {}
