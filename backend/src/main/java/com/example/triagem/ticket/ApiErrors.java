package com.example.triagem.ticket;

import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.util.Map;

/** Corpo determinístico do 404 de chamado: idêntico para inexistente e não visível (spec 002, D1). */
@RestControllerAdvice
public class ApiErrors {

    @ExceptionHandler(TicketNotFoundException.class)
    @ResponseStatus(HttpStatus.NOT_FOUND)
    public Map<String, String> notFound() {
        return Map.of("error", "chamado não encontrado");
    }
}
