package com.example.triagem.security;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/** Identidade da sessão para a interface (spec 002, C8). A interface obedece a este endpoint. */
@RestController
@RequestMapping("/api/me")
public class MeController {

    public record MeResponse(String id, String username, Role role, List<String> teams) {}

    @GetMapping
    public MeResponse me(CurrentUser user) {
        return new MeResponse(user.id(), user.username(), user.role(), user.teams().stream().sorted().toList());
    }
}
