package com.example.triagem.metrics;

import com.example.triagem.audit.AuditEventRepository;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

import java.time.Clock;
import java.time.LocalDate;
import java.util.Map;

/** Métricas globais para o supervisor (spec 002, RF-24; plano §2.9). */
@RestController
public class MetricsController {

    private final AuditEventRepository audit;
    private final Clock clock;

    public MetricsController(AuditEventRepository audit, Clock clock) {
        this.audit = audit;
        this.clock = clock;
    }

    @GetMapping("/api/metrics")
    @PreAuthorize("hasRole('SUPERVISOR')")
    public MetricsResponse metrics(
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate to) {
        MetricsPeriod p = MetricsPeriod.resolve(from, to, LocalDate.now(clock.withZone(java.time.ZoneOffset.UTC)));
        return MetricsCalculator.compute(p.from(), p.to(),
                audit.findByOccurredAtGreaterThanEqualAndOccurredAtLessThanOrderByOccurredAtAsc(p.start(), p.endExclusive()));
    }

    @ExceptionHandler({InvalidPeriodException.class, MethodArgumentTypeMismatchException.class})
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public Map<String, String> invalidPeriod() {
        return Map.of("error", "período inválido");
    }
}
