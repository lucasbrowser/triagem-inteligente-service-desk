package com.example.triagem.security;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.Set;

/**
 * Configuração da autenticação (spec 002, plano §5).
 *
 * @param issuer    emissor esperado no claim {@code iss}
 * @param jwkSetUri URI das chaves públicas do emissor (JWKS)
 * @param audience  valor exigido no claim {@code aud}
 * @param teams     equipes reconhecidas; grupos fora desta lista são ignorados
 */
@ConfigurationProperties("triagem.security")
public record SecurityProperties(String issuer, String jwkSetUri, String audience, Set<String> teams) {}
