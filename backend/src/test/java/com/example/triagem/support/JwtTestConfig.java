package com.example.triagem.support;

import com.example.triagem.security.JwtConfig;
import com.example.triagem.security.SecurityProperties;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;

/**
 * Decoder de teste: chave pública local em vez do JWKS do Keycloak, com OS MESMOS validadores de
 * produção ({@link JwtConfig#validator}).
 */
@TestConfiguration
public class JwtTestConfig {

    @Bean
    JwtDecoder jwtDecoder(SecurityProperties props) {
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withPublicKey(TestJwts.publicKey()).build();
        decoder.setJwtValidator(JwtConfig.validator(props));
        return decoder;
    }
}
