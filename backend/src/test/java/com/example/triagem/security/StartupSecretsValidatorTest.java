package com.example.triagem.security;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.boot.SpringApplication;
import org.springframework.core.io.support.SpringFactoriesLoader;
import org.springframework.boot.env.EnvironmentPostProcessor;
import org.springframework.mock.env.MockEnvironment;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Spec 002 — RNF-02, CA-30 (plano §2.11, revisão da T21). */
class StartupSecretsValidatorTest {

    static final String TOKEN = "token-real-de-servico-9f2c";
    static final String DB = "senha-real-do-banco-71ab";
    static final String MQ = "senha-real-da-fila-55de";

    static MockEnvironment env(String token, String db, String mq, String... profiles) {
        MockEnvironment e = new MockEnvironment();
        if (token != null) e.setProperty("ai.service-token", token);
        if (db != null) e.setProperty("spring.datasource.password", db);
        if (mq != null) e.setProperty("spring.rabbitmq.password", mq);
        e.setActiveProfiles(profiles);
        return e;
    }

    static void run(MockEnvironment e) {
        new StartupSecretsValidator().postProcessEnvironment(e, new SpringApplication());
    }

    @Test
    void segredosReaisSobemForaDoLocal() {
        assertThatCode(() -> run(env(TOKEN, DB, MQ))).doesNotThrowAnyException();
    }

    @ParameterizedTest(name = "{3}")
    @CsvSource(nullValues = "NULL", value = {
            "NULL,                               " + DB + ", " + MQ + ", AI_SERVICE_TOKEN",
            "'',                                 " + DB + ", " + MQ + ", AI_SERVICE_TOKEN",
            "dev-service-token-somente-local,    " + DB + ", " + MQ + ", AI_SERVICE_TOKEN",
            TOKEN + ", NULL,                           " + MQ + ", SPRING_DATASOURCE_PASSWORD",
            TOKEN + ", '   ',                          " + MQ + ", SPRING_DATASOURCE_PASSWORD",
            TOKEN + ", triagem,                        " + MQ + ", SPRING_DATASOURCE_PASSWORD",
            TOKEN + ", " + DB + ", NULL,                      SPRING_RABBITMQ_PASSWORD",
            TOKEN + ", " + DB + ", guest,                     SPRING_RABBITMQ_PASSWORD"})
    void ausenteOuDeDemonstracaoForaDoLocalRecusaSemMostrarOValor(String token, String db, String mq, String var) {
        assertThatThrownBy(() -> run(env(token, db, mq, "prod")))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining(var)
                .hasMessageContaining("perfil local")
                .satisfies(ex -> assertThat(ex.getMessage())
                        .doesNotContain("dev-service-token", "triagem\"", TOKEN, DB, MQ)
                        .doesNotContainPattern("\bguest\b|=\s*triagem"));
    }

    @Test
    void listaTodasAsVariaveisComProblemaDeUmaVez() {
        assertThatThrownBy(() -> run(env(null, "triagem", "guest")))
                .hasMessageContaining("AI_SERVICE_TOKEN")
                .hasMessageContaining("SPRING_DATASOURCE_PASSWORD")
                .hasMessageContaining("SPRING_RABBITMQ_PASSWORD");
    }

    @Test
    void perfilLocalAceitaOsValoresDeDemonstracao() {
        assertThatCode(() -> run(env("dev-service-token-somente-local", "triagem", "guest", "local")))
                .doesNotThrowAnyException();
    }

    @Test
    void registradoParaRodarAntesDosBeans() {
        assertThat(SpringFactoriesLoader.loadFactoryNames(EnvironmentPostProcessor.class, getClass().getClassLoader()))
                .contains(StartupSecretsValidator.class.getName());
    }
}
