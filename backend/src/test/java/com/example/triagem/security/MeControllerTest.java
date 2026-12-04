package com.example.triagem.security;

import com.example.triagem.support.SecurityTestSupport;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.context.annotation.Import;
import org.springframework.test.web.servlet.MockMvc;

import static com.example.triagem.support.Users.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Spec 002 — RF-01, RF-03, C8: {@code GET /api/me} e o papel único obrigatório. */
@WebMvcTest(MeController.class)
@Import(SecurityTestSupport.class)
@ExtendWith(OutputCaptureExtension.class)
class MeControllerTest {

    @Autowired MockMvc mvc;

    @Test
    void devolveIdentidadeDoToken() throws Exception {
        mvc.perform(get("/api/me").header("Authorization", bearer(supervisorEva())))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(EVA))
                .andExpect(jsonPath("$.username").value("supervisor.eva"))
                .andExpect(jsonPath("$.role").value("SUPERVISOR"))
                .andExpect(jsonPath("$.teams[0]").value("acessos"))
                .andExpect(jsonPath("$.teams[1]").value("aplicacoes"))
                .andExpect(jsonPath("$.teams[2]").value("infraestrutura"));
    }

    @Test
    void clienteSemEquipes() throws Exception {
        mvc.perform(get("/api/me").header("Authorization", bearer(clienteAna())))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.role").value("CLIENTE"))
                .andExpect(jsonPath("$.teams").isEmpty());
    }

    @Test
    void semPapelOuComDoisPapeisE403(CapturedOutput output) throws Exception {
        for (String token : new String[] {semPapel(), doisPapeis()}) {
            mvc.perform(get("/api/me").header("Authorization", bearer(token)))
                    .andExpect(status().isForbidden())
                    .andExpect(content().string("{\"error\":\"sem permissão\"}"));
        }
        assertThat(output.getAll()).contains("access_denied user=sub-sem-papel role=- path=/api/me reason=role")
                .contains("access_denied user=sub-dois role=- path=/api/me reason=role");
    }

    @Test
    void semToken401() throws Exception {
        mvc.perform(get("/api/me")).andExpect(status().isUnauthorized());
    }
}
