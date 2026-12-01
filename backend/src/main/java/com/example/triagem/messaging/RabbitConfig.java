package com.example.triagem.messaging;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.amqp.core.Binding;
import org.springframework.amqp.core.BindingBuilder;
import org.springframework.amqp.core.DirectExchange;
import org.springframework.amqp.core.Queue;
import org.springframework.amqp.core.QueueBuilder;
import org.springframework.amqp.support.converter.Jackson2JsonMessageConverter;
import org.springframework.amqp.support.converter.MessageConverter;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class RabbitConfig {

    public static final String EXCHANGE = "triagem";
    public static final String DLX = "triagem.dlx";
    public static final String Q_CREATED = "ticket.created.q";
    public static final String Q_TRIAGED = "ticket.triaged.q";
    public static final String Q_DEAD = "ticket.created.dead.q";
    public static final String KEY_CREATED = "ticket.created";
    public static final String KEY_TRIAGED = "ticket.triaged";

    @Bean
    MessageConverter messageConverter(ObjectMapper mapper) {
        return new Jackson2JsonMessageConverter(mapper);
    }

    @Bean
    DirectExchange triagemExchange() {
        return new DirectExchange(EXCHANGE, true, false);
    }

    @Bean
    DirectExchange deadLetterExchange() {
        return new DirectExchange(DLX, true, false);
    }

    /** Argumentos IDÊNTICOS aos declarados pelo serviço Python (worker.py). */
    @Bean
    Queue createdQueue() {
        return QueueBuilder.durable(Q_CREATED)
                .withArgument("x-dead-letter-exchange", DLX)
                .withArgument("x-dead-letter-routing-key", "ticket.created.dead")
                .build();
    }

    @Bean
    Queue deadQueue() {
        return QueueBuilder.durable(Q_DEAD).build();
    }

    @Bean
    Queue triagedQueue() {
        return QueueBuilder.durable(Q_TRIAGED).build();
    }

    @Bean
    Binding createdBinding(Queue createdQueue, DirectExchange triagemExchange) {
        return BindingBuilder.bind(createdQueue).to(triagemExchange).with(KEY_CREATED);
    }

    @Bean
    Binding triagedBinding(Queue triagedQueue, DirectExchange triagemExchange) {
        return BindingBuilder.bind(triagedQueue).to(triagemExchange).with(KEY_TRIAGED);
    }

    @Bean
    Binding deadBinding(Queue deadQueue, DirectExchange deadLetterExchange) {
        return BindingBuilder.bind(deadQueue).to(deadLetterExchange).with("ticket.created.dead");
    }
}
