package com.example.triagem.security;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.server.resource.InvalidBearerTokenException;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.access.AccessDeniedHandler;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/**
 * Respostas 401/403 genéricas (o motivo nunca vai ao chamador) e eventos de segurança no log
 * {@code triagem.security} — sem token, cabeçalho ou texto (spec 002, RF-02, RNF-03).
 */
@Component
public class RestAuthHandlers implements AuthenticationEntryPoint, AccessDeniedHandler {

    static final Logger SECURITY = LoggerFactory.getLogger("triagem.security");
    static final String BODY_401 = "{\"error\":\"não autenticado\"}";
    static final String BODY_403 = "{\"error\":\"sem permissão\"}";

    @Override
    public void commence(HttpServletRequest request, HttpServletResponse response, AuthenticationException ex)
            throws IOException {
        SECURITY.warn("auth_failed reason={} path={}", reason(request, ex), request.getRequestURI());
        response.setHeader("WWW-Authenticate", "Bearer");
        write(response, HttpServletResponse.SC_UNAUTHORIZED, BODY_401);
    }

    @Override
    public void handle(HttpServletRequest request, HttpServletResponse response, AccessDeniedException ex)
            throws IOException {
        Object reason = request.getAttribute(CurrentUserResolver.DENY_REASON);
        SECURITY.warn("access_denied user={} role={} path={} reason={}", currentSubject(), currentRole(),
                request.getRequestURI(), reason != null ? reason : "route");
        write(response, HttpServletResponse.SC_FORBIDDEN, BODY_403);
    }

    public static void write(HttpServletResponse response, int status, String body) throws IOException {
        response.setStatus(status);
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write(body);
    }

    static String currentSubject() {
        var auth = SecurityContextHolder.getContext().getAuthentication();
        return auth instanceof JwtAuthenticationToken jwt ? jwt.getToken().getSubject() : "-";
    }

    /** Papel reconhecido no token, ou "-" quando não há papel único válido. */
    static String currentRole() {
        var auth = SecurityContextHolder.getContext().getAuthentication();
        if (auth == null) return "-";
        return auth.getAuthorities().stream()
                .map(a -> a.getAuthority())
                .filter(a -> a.startsWith("ROLE_"))
                .map(a -> a.substring("ROLE_".length()))
                .findFirst().orElse("-");
    }

    /** Categoria do motivo, sem copiar a mensagem da exceção (que pode conter dados do token). */
    static String reason(HttpServletRequest request, AuthenticationException ex) {
        if (request.getHeader("Authorization") == null) {
            return "missing";
        }
        if (!(ex instanceof InvalidBearerTokenException)) {
            return "invalid";
        }
        String msg = String.valueOf(ex.getMessage()).toLowerCase(Locale.ROOT);
        if (msg.contains("expired")) return "expired";
        if (msg.contains("iss")) return "bad_issuer";
        if (msg.contains("aud")) return "bad_audience";
        if (msg.contains("signature") || msg.contains("jws")) return "invalid_signature";
        if (msg.contains("malformed")) return "malformed";
        return "invalid";
    }
}
