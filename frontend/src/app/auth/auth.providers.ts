import { EnvironmentProviders, Provider } from '@angular/core';
import { AuthConfig, OAuthStorage, provideOAuthClient } from 'angular-oauth2-oidc';
import { environment } from '../../environments/environment';

/** Fluxo de código com PKCE no cliente público "triagem-web" (spec 002, RF-01, RF-04, RF-21). */
export function authConfig(origin = window.location.origin): AuthConfig {
  return {
    issuer: environment.auth.issuer,
    clientId: environment.auth.clientId,
    scope: environment.auth.scope,
    responseType: 'code',
    redirectUri: `${origin}/login`,
    postLogoutRedirectUri: `${origin}/login`,
    // renovação pelo refresh token (setupAutomaticSilentRefresh), sem iframe
    useSilentRefresh: false,
    sessionChecksEnabled: false,
    showDebugInformation: false,
    strictDiscoveryDocumentValidation: true,
  };
}

export const authProviders: (Provider | EnvironmentProviders)[] = [
  provideOAuthClient(),
  // sessionStorage: a sessão some ao fechar a aba (plano §2.10, R4). Nunca localStorage.
  { provide: OAuthStorage, useFactory: () => sessionStorage },
];
