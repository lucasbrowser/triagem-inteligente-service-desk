package com.example.triagem.metrics;

import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.temporal.ChronoUnit;

/**
 * Período das métricas em datas UTC, com fim inclusivo: o intervalo consultado é
 * {@code [from 00:00, to+1 00:00)} (spec 002, plano §2.9).
 */
public record MetricsPeriod(LocalDate from, LocalDate to) {

    static final int DEFAULT_DAYS = 7;
    static final int MAX_DAYS = 366;

    /** Sem datas: os últimos 7 dias até hoje, inclusive. Só uma data: a outra pelo padrão. */
    public static MetricsPeriod resolve(LocalDate from, LocalDate to, LocalDate today) {
        LocalDate end = to != null ? to : today;
        LocalDate start = from != null ? from : end.minusDays(DEFAULT_DAYS - 1);
        if (end.isBefore(start) || ChronoUnit.DAYS.between(start, end) + 1 > MAX_DAYS) {
            throw new InvalidPeriodException();
        }
        return new MetricsPeriod(start, end);
    }

    public Instant start() {
        return from.atStartOfDay(ZoneOffset.UTC).toInstant();
    }

    public Instant endExclusive() {
        return to.plusDays(1).atStartOfDay(ZoneOffset.UTC).toInstant();
    }
}
