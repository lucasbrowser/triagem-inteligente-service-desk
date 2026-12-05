package com.example.triagem.support;

import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;

import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.NoSuchAlgorithmException;
import java.security.interfaces.RSAPublicKey;
import java.time.Instant;
import java.util.Date;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/**
 * Tokens JWT de TESTE, assinados com um par RSA gerado em memória (spec 002, plano §7).
 * Nenhum provedor de identidade real é usado nos testes.
 */
public final class TestJwts {

    public static final String ISSUER = "http://localhost:8180/realms/triagem";
    public static final String AUDIENCE = "triagem-api";

    public static final KeyPair KEYS = newKeyPair();
    /** Outra chave: tokens assinados com ela têm "assinatura adulterada" do ponto de vista do backend. */
    public static final KeyPair OTHER_KEYS = newKeyPair();

    private TestJwts() {}

    public static RSAPublicKey publicKey() {
        return (RSAPublicKey) KEYS.getPublic();
    }

    /** Token válido com os claims padrão; o consumidor pode alterá-los. */
    public static String token(String sub, String username, List<String> roles, List<String> groups,
                               Consumer<JWTClaimsSet.Builder> customizer) {
        Instant now = Instant.now();
        JWTClaimsSet.Builder claims = new JWTClaimsSet.Builder()
                .subject(sub)
                .issuer(ISSUER)
                .audience(List.of(AUDIENCE, "account"))
                .issueTime(Date.from(now))
                .notBeforeTime(Date.from(now.minusSeconds(1)))
                .expirationTime(Date.from(now.plusSeconds(300)))
                .claim("preferred_username", username)
                .claim("realm_access", Map.of("roles", roles))
                .claim("groups", groups);
        customizer.accept(claims);
        return sign(claims.build(), KEYS);
    }

    public static String token(String sub, String username, List<String> roles, List<String> groups) {
        return token(sub, username, roles, groups, c -> {});
    }

    public static String sign(JWTClaimsSet claims, KeyPair keys) {
        try {
            SignedJWT jwt = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.RS256).keyID("test").build(), claims);
            jwt.sign(new RSASSASigner(keys.getPrivate()));
            return jwt.serialize();
        } catch (JOSEException e) {
            throw new IllegalStateException(e);
        }
    }

    private static KeyPair newKeyPair() {
        try {
            KeyPairGenerator gen = KeyPairGenerator.getInstance("RSA");
            gen.initialize(2048);
            return gen.generateKeyPair();
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
