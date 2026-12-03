package com.example.triagem.security;

import jakarta.servlet.DispatcherType;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.web.SecurityFilterChain;

/**
 * Negar por padrão (spec 002, RF-02; plano §2.3).
 *
 * <ul>
 *   <li>{@code /api/**} exige token válido; papéis e propriedade são decididos nos métodos.</li>
 *   <li>Qualquer outra rota é negada. Não há endpoint público no backend.</li>
 *   <li>Sem sessão HTTP, sem CSRF (credencial bearer em cabeçalho, sem cookie), sem login por formulário.</li>
 * </ul>
 */
@Configuration
@EnableMethodSecurity
@EnableConfigurationProperties(SecurityProperties.class)
public class SecurityConfig {

    @Bean
    SecurityFilterChain api(HttpSecurity http, RestAuthHandlers handlers, CurrentUserResolver users)
            throws Exception {
        JwtAuthenticationConverter converter = new JwtAuthenticationConverter();
        converter.setJwtGrantedAuthoritiesConverter(users::authorities);
        http
                .csrf(AbstractHttpConfigurer::disable)
                .httpBasic(AbstractHttpConfigurer::disable)
                .formLogin(AbstractHttpConfigurer::disable)
                .logout(AbstractHttpConfigurer::disable)
                .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(a -> a
                        // despacho interno de erro (ex.: 404 de ResponseStatusException); /error chamado
                        // diretamente é um REQUEST comum e cai no denyAll abaixo
                        .dispatcherTypeMatchers(DispatcherType.ERROR).permitAll()
                        // autenticado E com papel único válido (plano §2.2); papel/propriedade nos métodos
                        .requestMatchers("/api/**").access(users.requireValidUser())
                        .anyRequest().denyAll())
                .oauth2ResourceServer(o -> o
                        .authenticationEntryPoint(handlers)
                        .accessDeniedHandler(handlers)
                        .jwt(j -> j.jwtAuthenticationConverter(converter)))
                .exceptionHandling(e -> e
                        .authenticationEntryPoint(handlers)
                        .accessDeniedHandler(handlers));
        return http.build();
    }
}
