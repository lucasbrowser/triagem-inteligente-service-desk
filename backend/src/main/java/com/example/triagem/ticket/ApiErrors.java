package com.example.triagem.ticket;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.util.Map;

/** Corpos de erro determinísticos, sem detalhes internos (spec 002, D1, RNF-03). */
@RestControllerAdvice
public class ApiErrors {

    private static final Logger log = LoggerFactory.getLogger(ApiErrors.class);

    /** Idêntico para inexistente e não visível (D1). */
    @ExceptionHandler(TicketNotFoundException.class)
    @ResponseStatus(HttpStatus.NOT_FOUND)
    public Map<String, String> notFound() {
        return Map.of("error", "chamado não encontrado");
    }

    /** Falha de persistência: só a classe vai ao log, pois a mensagem pode conter valores gravados. */
    @ExceptionHandler(DataAccessException.class)
    @ResponseStatus(HttpStatus.INTERNAL_SERVER_ERROR)
    public Map<String, String> persistenceFailure(DataAccessException ex) {
        log.error("persist_failed exception={}", ex.getClass().getSimpleName());
        return Map.of("error", "erro interno");
    }
}
