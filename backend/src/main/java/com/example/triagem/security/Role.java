package com.example.triagem.security;

/** Papéis da aplicação (spec 002, RF-01). Exatamente um por usuário. */
public enum Role {
    CLIENTE, ATENDENTE, SUPERVISOR;

    /** Atendentes e supervisores: a "equipe" do service desk. */
    public boolean isStaff() {
        return this != CLIENTE;
    }
}
