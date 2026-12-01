package com.example.triagem.messaging;

import com.example.triagem.messaging.Events.TicketTriagedEvent;
import com.example.triagem.ticket.TicketService;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.stereotype.Component;

@Component
public class TriagedListener {

    private final TicketService service;

    public TriagedListener(TicketService service) {
        this.service = service;
    }

    @RabbitListener(queues = RabbitConfig.Q_TRIAGED)
    public void onTriaged(TicketTriagedEvent event) {
        service.applyTriage(event);
    }
}
