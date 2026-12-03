package com.example.triagem.support;

import java.util.List;

/** Tokens de teste para os usuários de demonstração (mesmos papéis e grupos do realm local). */
public final class Users {
    private Users() {}

    public static final String ANA = "sub-cliente-ana";
    public static final String BRUNO = "sub-cliente-bruno";
    public static final String CARLA = "sub-atendente-carla";
    public static final String DIEGO = "sub-atendente-diego";
    public static final String EVA = "sub-supervisor-eva";

    public static String clienteAna() {
        return TestJwts.token(ANA, "cliente.ana", List.of("CLIENTE", "offline_access"), List.of());
    }

    public static String clienteBruno() {
        return TestJwts.token(BRUNO, "cliente.bruno", List.of("CLIENTE"), List.of());
    }

    /** Atendente da equipe "infraestrutura". */
    public static String atendenteCarla() {
        return TestJwts.token(CARLA, "atendente.carla", List.of("ATENDENTE"), List.of("infraestrutura"));
    }

    /** Atendente da equipe "aplicacoes". */
    public static String atendenteDiego() {
        return TestJwts.token(DIEGO, "atendente.diego", List.of("ATENDENTE"), List.of("aplicacoes"));
    }

    public static String supervisorEva() {
        return TestJwts.token(EVA, "supervisor.eva", List.of("SUPERVISOR"),
                List.of("infraestrutura", "aplicacoes", "acessos"));
    }

    public static String semPapel() {
        return TestJwts.token("sub-sem-papel", "sem.papel", List.of("offline_access", "default-roles-triagem"), List.of());
    }

    public static String doisPapeis() {
        return TestJwts.token("sub-dois", "dois.papeis", List.of("CLIENTE", "SUPERVISOR"), List.of("acessos"));
    }

    public static String bearer(String token) {
        return "Bearer " + token;
    }
}
