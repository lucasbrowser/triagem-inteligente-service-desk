package com.example.triagem.security;

import com.example.triagem.support.JwtTestConfig;
import com.example.triagem.support.TestJwts;
import com.example.triagem.ticket.TicketController;
import com.example.triagem.ticket.TicketService;
import com.nimbusds.jwt.JWTClaimsSet;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.context.annotation.Import;
import org.springframework.core.env.Environment;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.time.Instant;
import java.util.Date;
import java.util.List;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Spec 002 — RF-02, RNF-01, CA-01, CA-02, PR3: negar por padrão e validação do JWT com os validadores
 * de produção sobre um par RSA local.
 */
@WebMvcTest(TicketController.class)
@Import({SecurityConfig.class, RestAuthHandlers.class, JwtTestConfig.class})
@ExtendWith(OutputCaptureExtension.class)
class JwtValidationTest {

    static final String GENERIC_401 = "{\"error\":\"não autenticado\"}";

    @Autowired MockMvc mvc;
    @Autowired Environment env;
    @MockBean TicketService service;

    static String valid() {
        return TestJwts.token("sub-ana", "ana", List.of("ATENDENTE"), List.of("infraestrutura"));
    }

    static Stream<Arguments> invalidTokens() throws java.text.ParseException {
        Date past = Date.from(Instant.now().minusSeconds(3600));
        return Stream.of(
                Arguments.of("expirado", TestJwts.token("s", "u", List.of("ATENDENTE"), List.of(),
                        c -> c.issueTime(past).notBeforeTime(past).expirationTime(Date.from(Instant.now().minusSeconds(120))))),
                Arguments.of("assinatura de outra chave", TestJwts.sign(
                        JWTClaimsSet.parse(claimsOf(valid())), TestJwts.OTHER_KEYS)),
                Arguments.of("emissor errado", TestJwts.token("s", "u", List.of("ATENDENTE"), List.of(),
                        c -> c.issuer("http://malicioso/realms/triagem"))),
                Arguments.of("público errado", TestJwts.token("s", "u", List.of("ATENDENTE"), List.of(),
                        c -> c.audience(List.of("outra-api")))),
                Arguments.of("malformado", "isto.nao.e-um-jwt"),
                Arguments.of("payload adulterado", tamperPayload(valid())));
    }

    @Test
    void semTokenResponde401Generico() throws Exception {
        MvcResult r = mvc.perform(get("/api/tickets")).andExpect(status().isUnauthorized()).andReturn();
        assertThat(r.getResponse().getContentAsString()).isEqualTo(GENERIC_401);
        assertThat(r.getResponse().getHeader("WWW-Authenticate")).startsWith("Bearer");
    }

    @ParameterizedTest(name = "{0}")
    @MethodSource("invalidTokens")
    void tokenInvalidoResponde401ComCorpoIdentico(String caso, String token, CapturedOutput output) throws Exception {
        MvcResult r = mvc.perform(get("/api/tickets").header("Authorization", "Bearer " + token))
                .andExpect(status().isUnauthorized()).andReturn();
        assertThat(r.getResponse().getContentAsString()).isEqualTo(GENERIC_401);
        // evento de segurança registrado, sem o token (RNF-03)
        assertThat(output.getAll()).contains("auth_failed").doesNotContain(token);
    }

    @Test
    void tokenValidoPassa() throws Exception {
        mvc.perform(get("/api/tickets").header("Authorization", "Bearer " + valid()))
                .andExpect(status().isOk());
    }

    @Test
    void rotaForaDeApiENegadaMesmoAutenticada() throws Exception {
        mvc.perform(get("/qualquer-coisa")).andExpect(status().isUnauthorized());
        mvc.perform(get("/qualquer-coisa").header("Authorization", "Bearer " + valid()))
                .andExpect(status().isForbidden());
    }

    @Test
    void logDoSpringSecurityNuncaEmDebug() {
        String level = env.getProperty("logging.level.org.springframework.security", "INFO");
        assertThat(level.toUpperCase()).isNotIn("DEBUG", "TRACE", "ALL");
    }

    // ------------------------------------------------------------------ auxiliares
    private static String claimsOf(String jwt) {
        return new String(java.util.Base64.getUrlDecoder().decode(jwt.split("\\.")[1]));
    }

    /** Troca o payload por outro (papel SUPERVISOR) mantendo a assinatura original. */
    private static String tamperPayload(String jwt) {
        String[] parts = jwt.split("\\.");
        String forged = claimsOf(jwt).replace("ATENDENTE", "SUPERVISOR");
        String payload = java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(forged.getBytes());
        return parts[0] + "." + payload + "." + parts[2];
    }
}
