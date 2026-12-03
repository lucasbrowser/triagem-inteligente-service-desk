package com.example.triagem.metrics;

/** Período de métricas inválido: {@code to < from} ou mais de 366 dias (plano §2.9). */
public class InvalidPeriodException extends RuntimeException {
    public InvalidPeriodException() {
        super("período inválido");
    }
}
