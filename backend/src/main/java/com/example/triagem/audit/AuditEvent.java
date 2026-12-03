package com.example.triagem.audit;

import com.example.triagem.security.CurrentUser;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.Immutable;

import java.time.Instant;
import java.util.Objects;

/**
 * Registro de auditoria (spec 002, RF-12, plano §2.8). Imutável na aplicação: sem setters, entidade
 * {@link Immutable} e repositório sem operações de remoção. Guarda identificadores e papel, nunca texto
 * do chamado.
 */
@Entity
@Immutable
@Table(name = "audit_events", indexes = {
        @Index(name = "idx_audit_events_ticket", columnList = "ticket_id"),
        @Index(name = "idx_audit_events_occurred", columnList = "occurred_at")})
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class AuditEvent {

    /** Ator dos eventos gerados pela triagem automática. */
    public static final String SYSTEM = "system";

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "ticket_id", nullable = false, updatable = false)
    private String ticketId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, updatable = false, length = 32)
    private AuditEventType type;

    @Column(name = "actor_id", nullable = false, updatable = false)
    private String actorId;

    @Column(name = "actor_username", updatable = false)
    private String actorUsername;

    @Column(name = "actor_role", nullable = false, updatable = false, length = 16)
    private String actorRole;

    @Column(nullable = false, updatable = false)
    private boolean edited;

    @Column(name = "occurred_at", nullable = false, updatable = false)
    private Instant occurredAt;

    private AuditEvent(String ticketId, AuditEventType type, String actorId, String actorUsername,
                       String actorRole, boolean edited) {
        this.ticketId = Objects.requireNonNull(ticketId);
        this.type = Objects.requireNonNull(type);
        this.actorId = Objects.requireNonNull(actorId);
        this.actorUsername = actorUsername;
        this.actorRole = Objects.requireNonNull(actorRole);
        this.edited = edited;
        this.occurredAt = Instant.now();
    }

    /** Evento de um usuário autenticado: o ator vem SEMPRE do token (princípio 7). */
    public static AuditEvent byUser(String ticketId, AuditEventType type, CurrentUser user, boolean edited) {
        return new AuditEvent(ticketId, type, user.id(), user.username(), user.role().name(), edited);
    }

    /** Evento da triagem automática. */
    public static AuditEvent bySystem(String ticketId, AuditEventType type) {
        return new AuditEvent(ticketId, type, SYSTEM, SYSTEM, "SYSTEM", false);
    }
}
