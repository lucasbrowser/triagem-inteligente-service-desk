package com.example.triagem.messaging;

import com.example.triagem.messaging.Events.TicketCreatedEvent;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Component;

@Component
public class TicketPublisher {

    private final RabbitTemplate rabbit;

    public TicketPublisher(RabbitTemplate rabbit) {
        this.rabbit = rabbit;
    }

    public void publishCreated(TicketCreatedEvent event) {
        rabbit.convertAndSend(RabbitConfig.EXCHANGE, RabbitConfig.KEY_CREATED, event);
    }
}
