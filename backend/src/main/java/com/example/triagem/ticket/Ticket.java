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

    private String customerId;
    private String channel;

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

    private String reviewerId;
    private Instant createdAt;
    private Instant updatedAt;
}
