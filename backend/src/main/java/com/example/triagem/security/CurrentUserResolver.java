package com.example.triagem.security;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authorization.AuthorizationDecision;
import org.springframework.security.authorization.AuthorizationManager;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.security.web.access.intercept.RequestAuthorizationContext;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.function.Supplier;

/**
 * Converte o token validado em {@link CurrentUser} (spec 002, RF-01/RF-03; plano §2.2).
 *
 * <ul>
 *   <li>papel: exatamente UM de CLIENTE/ATENDENTE/SUPERVISOR em {@code realm_access.roles}
 *       (outros papéis do Keycloak são ignorados; nenhum ou mais de um = sem usuário = 403);</li>
 *   <li>equipes: claim {@code groups}, só valores de {@code triagem.security.teams}; cliente não tem.</li>
 * </ul>
 */
@Component
public class CurrentUserResolver {

    public static final String DENY_REASON = "triagem.denyReason";

    private final Set<String> knownTeams;

    public CurrentUserResolver(SecurityProperties props) {
        this.knownTeams = props.teams() == null ? Set.of() : Set.copyOf(props.teams());
    }

    public Optional<CurrentUser> resolve(Jwt jwt) {
        Optional<Role> role = singleRole(jwt);
        if (role.isEmpty()) {
            return Optional.empty();
        }
        String username = jwt.getClaimAsString("preferred_username");
        Set<String> teams = role.get().isStaff() ? teams(jwt) : Set.of();
        return Optional.of(new CurrentUser(jwt.getSubject(), username != null ? username : jwt.getSubject(),
                role.get(), teams));
    }

    /** Usuário da requisição atual. Só é chamado depois da regra de autorização de {@code /api/**}. */
    public CurrentUser current() {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (auth instanceof JwtAuthenticationToken token) {
            return resolve(token.getToken()).orElseThrow(() -> new AccessDeniedException("papel inválido"));
        }
        throw new AccessDeniedException("não autenticado");
    }

    /** Autoridades para {@code @PreAuthorize}: só {@code ROLE_<papel>} do papel único. */
    public Collection<GrantedAuthority> authorities(Jwt jwt) {
        return resolve(jwt)
                .<Collection<GrantedAuthority>>map(u -> List.of(new SimpleGrantedAuthority("ROLE_" + u.role().name())))
                .orElse(List.of());
    }

    /** Regra de {@code /api/**}: autenticado E com papel único válido. */
    public AuthorizationManager<RequestAuthorizationContext> requireValidUser() {
        return (Supplier<Authentication> authentication, RequestAuthorizationContext ctx) -> {
            Authentication auth = authentication.get();
            if (!(auth instanceof JwtAuthenticationToken token) || !auth.isAuthenticated()) {
                return new AuthorizationDecision(false); // anônimo -> 401 pelo entry point
            }
            boolean ok = resolve(token.getToken()).isPresent();
            if (!ok) {
                HttpServletRequest request = ctx.getRequest();
                request.setAttribute(DENY_REASON, "role");
            }
            return new AuthorizationDecision(ok);
        };
    }

    private static Optional<Role> singleRole(Jwt jwt) {
        Object realmAccess = jwt.getClaims().get("realm_access");
        if (!(realmAccess instanceof Map<?, ?> map) || !(map.get("roles") instanceof Collection<?> roles)) {
            return Optional.empty();
        }
        List<Role> found = new ArrayList<>();
        for (Role r : Role.values()) {
            if (roles.contains(r.name())) {
                found.add(r);
            }
        }
        return found.size() == 1 ? Optional.of(found.get(0)) : Optional.empty();
    }

    private Set<String> teams(Jwt jwt) {
        Object groups = jwt.getClaims().get("groups");
        Set<String> out = new HashSet<>();
        if (groups instanceof Collection<?> values) {
            for (Object v : values) {
                if (v instanceof String s && knownTeams.contains(s)) {
                    out.add(s);
                }
            }
        }
        return out;
    }
}
