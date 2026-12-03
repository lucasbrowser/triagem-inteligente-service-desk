package com.example.triagem.security;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;

/** Spec 002 — RF-01, RF-03 (plano §2.2): identidade SÓ a partir do token. */
class CurrentUserResolverTest {

    final CurrentUserResolver resolver = new CurrentUserResolver(
            new SecurityProperties("iss", "jwks", "aud", Set.of("infraestrutura", "aplicacoes", "acessos")));

    static Jwt jwt(Map<String, Object> claims) {
        Jwt.Builder b = Jwt.withTokenValue("t").header("alg", "RS256").issuedAt(Instant.now())
                .expiresAt(Instant.now().plusSeconds(60)).subject("sub-1");
        claims.forEach(b::claim);
        return b.build();
    }

    @Test
    void montaUsuarioComPapelUnicoEEquipesReconhecidas() {
        Optional<CurrentUser> u = resolver.resolve(jwt(Map.of(
                "preferred_username", "atendente.carla",
                "realm_access", Map.of("roles", List.of("ATENDENTE", "offline_access", "default-roles-triagem")),
                "groups", List.of("infraestrutura", "desconhecida", "/aplicacoes", "INFRAESTRUTURA"))));
        assertThat(u).contains(new CurrentUser("sub-1", "atendente.carla", Role.ATENDENTE, Set.of("infraestrutura")));
    }

    @Test
    void semPapelConhecidoNaoTemUsuario() {
        assertThat(resolver.resolve(jwt(Map.of("realm_access", Map.of("roles", List.of("offline_access")))))).isEmpty();
        assertThat(resolver.resolve(jwt(Map.of()))).isEmpty();
        assertThat(resolver.resolve(jwt(Map.of("realm_access", "ATENDENTE")))).isEmpty();
        assertThat(resolver.resolve(jwt(Map.of("realm_access", Map.of("roles", "ATENDENTE"))))).isEmpty();
    }

    @Test
    void doisPapeisConhecidosNaoTemUsuario() {
        assertThat(resolver.resolve(jwt(Map.of("realm_access", Map.of("roles", List.of("CLIENTE", "SUPERVISOR"))))))
                .isEmpty();
    }

    @Test
    void papelEmCaixaDiferenteNaoConta() {
        assertThat(resolver.resolve(jwt(Map.of("realm_access", Map.of("roles", List.of("supervisor")))))).isEmpty();
    }

    @Test
    void semUsernameUsaOSubjectESemGruposFicaVazio() {
        CurrentUser u = resolver.resolve(jwt(Map.of("realm_access", Map.of("roles", List.of("CLIENTE"))))).orElseThrow();
        assertThat(u.username()).isEqualTo("sub-1");
        assertThat(u.teams()).isEmpty();
    }

    @Test
    void clienteNuncaTemEquipes() {
        CurrentUser u = resolver.resolve(jwt(Map.of(
                "realm_access", Map.of("roles", List.of("CLIENTE")),
                "groups", List.of("acessos")))).orElseThrow();
        assertThat(u.teams()).isEmpty();
    }
}
