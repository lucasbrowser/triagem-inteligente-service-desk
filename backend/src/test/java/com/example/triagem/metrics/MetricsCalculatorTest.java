package com.example.triagem.metrics;

import com.example.triagem.audit.AuditEvent;
import com.example.triagem.audit.AuditEventType;
import com.example.triagem.security.CurrentUser;
import com.example.triagem.security.Role;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.within;

/** Spec 002 — RF-24, Q4, CA-25 (plano §2.9). */
class MetricsCalculatorTest {

    static final CurrentUser CARLA = new CurrentUser("sub-c", "atendente.carla", Role.ATENDENTE, Set.of("infraestrutura"));
    static final LocalDate FROM = LocalDate.parse("2026-11-01");
    static final LocalDate TO = LocalDate.parse("2026-11-07");

    static void add(List<AuditEvent> l, int n, AuditEventType type, boolean edited) {
        for (int i = 0; i < n; i++) {
            l.add(type.name().startsWith("REVIEW_") ? AuditEvent.byUser("T-" + l.size(), type, CARLA, edited)
                    : AuditEvent.bySystem("T-" + l.size(), type));
        }
    }

    @Test
    void cenarioDoCa25ComNumerosExatos() {
        List<AuditEvent> events = new ArrayList<>();
        add(events, 13, AuditEventType.TRIAGED, false);          // 10 para revisão + 3 escalonados
        add(events, 3, AuditEventType.ESCALATED_AUTO, false);
        add(events, 6, AuditEventType.REVIEW_APPROVED, false);
        add(events, 2, AuditEventType.REVIEW_EDITED, true);
        add(events, 2, AuditEventType.REVIEW_REJECTED, false);
        add(events, 4, AuditEventType.TICKET_CREATED, false);    // não entra em nenhuma métrica

        MetricsResponse m = MetricsCalculator.compute(FROM, TO, events);
        assertThat(m.from()).isEqualTo(FROM);
        assertThat(m.to()).isEqualTo(TO);
        assertThat(m.triaged()).isEqualTo(13);
        assertThat(m.reviewed()).isEqualTo(10);
        assertThat(m.approvedAsIs()).isEqualTo(6);
        assertThat(m.edited()).isEqualTo(2);
        assertThat(m.rejected()).isEqualTo(2);
        assertThat(m.escalatedAuto()).isEqualTo(3);
        assertThat(m.escalatedByRejection()).isEqualTo(2);
        assertThat(m.approvalRate()).isCloseTo(0.6, within(1e-9));
        assertThat(m.editRate()).isCloseTo(0.2, within(1e-9));
        assertThat(m.rejectionRate()).isCloseTo(0.2, within(1e-9));
        assertThat(m.escalationRate()).isCloseTo(5.0 / 13, within(1e-9));
    }

    @Test
    void edicaoSemMudancaContaComoAprovacao() {  // Q4
        List<AuditEvent> events = new ArrayList<>();
        add(events, 1, AuditEventType.REVIEW_EDITED, false);
        add(events, 1, AuditEventType.REVIEW_EDITED, true);
        MetricsResponse m = MetricsCalculator.compute(FROM, TO, events);
        assertThat(m.reviewed()).isEqualTo(2);
        assertThat(m.approvedAsIs()).isEqualTo(1);
        assertThat(m.edited()).isEqualTo(1);
        assertThat(m.approvalRate()).isEqualTo(0.5);
    }

    @Test
    void divisaoPorZeroENull() {
        MetricsResponse m = MetricsCalculator.compute(FROM, TO, List.of());
        assertThat(m.triaged()).isZero();
        assertThat(m.approvalRate()).isNull();
        assertThat(m.editRate()).isNull();
        assertThat(m.rejectionRate()).isNull();
        assertThat(m.escalationRate()).isNull();
    }

    @Test
    void limitesDoPeriodoEmUtcComFimInclusivo() {
        MetricsPeriod p = MetricsPeriod.resolve(FROM, TO, LocalDate.parse("2026-12-03"));
        assertThat(p.start()).isEqualTo(Instant.parse("2026-11-01T00:00:00Z"));
        assertThat(p.endExclusive()).isEqualTo(Instant.parse("2026-11-08T00:00:00Z"));
    }

    @Test
    void padraoSaoOsUltimos7DiasAteHoje() {
        LocalDate today = LocalDate.parse("2026-12-03");
        MetricsPeriod p = MetricsPeriod.resolve(null, null, today);
        assertThat(p.from()).isEqualTo(LocalDate.parse("2026-11-27"));
        assertThat(p.to()).isEqualTo(today);
        assertThat(MetricsPeriod.resolve(null, LocalDate.parse("2026-11-10"), today).from())
                .isEqualTo(LocalDate.parse("2026-11-04"));
        assertThat(MetricsPeriod.resolve(LocalDate.parse("2026-11-10"), null, today).to()).isEqualTo(today);
    }

    @Test
    void periodoInvalido() {
        LocalDate today = LocalDate.parse("2026-12-03");
        assertThatThrownBy(() -> MetricsPeriod.resolve(TO, FROM, today)).isInstanceOf(InvalidPeriodException.class);
        LocalDate start = LocalDate.parse("2025-01-01");
        MetricsPeriod.resolve(start, start.plusDays(365), today);  // 366 dias: aceito
        assertThatThrownBy(() -> MetricsPeriod.resolve(start, start.plusDays(366), today))
                .isInstanceOf(InvalidPeriodException.class);
    }
}
