package com.example.triagem.security;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.env.EnvironmentPostProcessor;
import org.springframework.core.Ordered;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.Profiles;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Predicate;

/**
 * Recusa a subida fora do perfil {@code local} com segredos ausentes ou de demonstração (spec 002,
 * RNF-02, CA-30; plano §2.11). Roda como {@link EnvironmentPostProcessor}, depois de carregada a
 * configuração e antes de qualquer bean, então falha antes de abrir conexão com banco ou fila.
 * A mensagem cita só o NOME da variável, nunca o valor.
 */
public class StartupSecretsValidator implements EnvironmentPostProcessor, Ordered {

    static final String LOCAL_PROFILE = "local";

    private record Secret(String property, String variable, Predicate<String> isDemo) {}

    private static final List<Secret> SECRETS = List.of(
            new Secret("ai.service-token", "AI_SERVICE_TOKEN", v -> v.startsWith("dev-")),
            new Secret("spring.datasource.password", "SPRING_DATASOURCE_PASSWORD", "triagem"::equals),
            new Secret("spring.rabbitmq.password", "SPRING_RABBITMQ_PASSWORD", "guest"::equals));

    @Override
    public void postProcessEnvironment(ConfigurableEnvironment env, SpringApplication application) {
        if (env.acceptsProfiles(Profiles.of(LOCAL_PROFILE))) {
            return; // ambiente local: valores de demonstração permitidos
        }
        List<String> offending = new ArrayList<>();
        for (Secret s : SECRETS) {
            String value = env.getProperty(s.property());
            if (value == null || value.isBlank() || s.isDemo().test(value.trim())) {
                offending.add(s.variable());
            }
        }
        if (!offending.isEmpty()) {
            throw new IllegalStateException("Segredos ausentes ou de demonstração fora do perfil local: "
                    + String.join(", ", offending) + ". Defina-os por variável de ambiente "
                    + "ou use o perfil local só em desenvolvimento.");
        }
    }

    /** Depois do carregamento dos arquivos de configuração (perfis e placeholders já resolvíveis). */
    @Override
    public int getOrder() {
        return Ordered.LOWEST_PRECEDENCE;
    }
}
