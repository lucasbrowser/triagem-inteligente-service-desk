package com.example.triagem.support;

import com.example.triagem.security.CurrentUserResolver;
import com.example.triagem.security.RestAuthHandlers;
import com.example.triagem.security.SecurityConfig;
import com.example.triagem.security.WebConfig;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Import;

/** Tudo o que um {@code @WebMvcTest} precisa para rodar com a segurança REAL e tokens de teste. */
@TestConfiguration
@Import({SecurityConfig.class, RestAuthHandlers.class, CurrentUserResolver.class, WebConfig.class, JwtTestConfig.class})
public class SecurityTestSupport {}
