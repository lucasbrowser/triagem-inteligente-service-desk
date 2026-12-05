package com.example.triagem.ticket;

import com.example.triagem.ticket.TicketDtos.SourceDto;
import jakarta.persistence.Column;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.Getter;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.Instant;
import java.util.List;

@Entity
@Table(name = "tickets")
@Getter
@Setter
public class Ticket {

    @Id
    private String id;

    private String subject;

    @Column(columnDefinition = "text")
    private String body;

    /** Mantido por compatibilidade; nos chamados novos é igual a {@link #requesterId}. */
    private String customerId;
    private String channel;

    // ---- Contexto de acesso, fixado na abertura a partir do token (spec 002, RF-06, D5) ----
    // Chamados anteriores à 002 têm estes campos nulos (legado: só a equipe os vê).
    private String requesterId;
    private String requesterUsername;
    private String requesterRole;

    /** Equipes do solicitante (vazio para cliente). */
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(columnDefinition = "jsonb")
    private List<String> accessTeams;

    @Enumerated(EnumType.STRING)
    private TicketStatus status;

    private String category;
    private String priority;
    private String sentiment;

    @Column(columnDefinition = "text")
    private String suggestedReply;

    private Double confidence;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(columnDefinition = "jsonb")
    private List<SourceDto> sources;

    @Column(columnDefinition = "text")
    private String finalReply;

    /** {@code sub} do revisor, do token (spec 002, RF-11). Nos legados, o texto livre antigo. */
    private String reviewerId;
    private String reviewerUsername;
    private Instant createdAt;
    private Instant updatedAt;
}
