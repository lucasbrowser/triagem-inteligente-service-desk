package com.example.triagem.security;

import java.util.Set;

/**
 * Usuário autenticado, derivado SÓ do token validado (spec 002, princípio 7).
 *
 * @param id       claim {@code sub}: identificador estável
 * @param username claim {@code preferred_username} (exibição)
 * @param role     papel único
 * @param teams    equipes reconhecidas (vazio para cliente)
 */
public record CurrentUser(String id, String username, Role role, Set<String> teams) {
    public CurrentUser {
        teams = Set.copyOf(teams);
    }
}
