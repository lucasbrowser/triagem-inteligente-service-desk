package com.example.triagem.audit;

import org.springframework.data.repository.Repository;

import java.time.Instant;
import java.util.List;

/**
 * Só inclusão e consulta (spec 002, RNF-05, plano §2.8): estende {@link Repository} e não
 * {@code CrudRepository}, então não há {@code delete} nem atualização em lote.
 */
public interface AuditEventRepository extends Repository<AuditEvent, Long> {

    AuditEvent save(AuditEvent event);

    List<AuditEvent> findByTicketIdOrderByOccurredAtAscIdAsc(String ticketId);

    /** Intervalo semiaberto {@code [from, to)}, usado pelas métricas. */
    List<AuditEvent> findByOccurredAtGreaterThanEqualAndOccurredAtLessThanOrderByOccurredAtAsc(Instant from, Instant to);
}
