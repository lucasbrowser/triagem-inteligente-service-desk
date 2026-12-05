package com.example.triagem.ticket;

/** Chamado inexistente OU não visível para o usuário: mesma resposta nos dois casos (spec 002, D1). */
public class TicketNotFoundException extends RuntimeException {
    public TicketNotFoundException() {
        super("chamado não encontrado", null, false, false);
    }
}
