import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { OAuthService } from 'angular-oauth2-oidc';
import { Observable, firstValueFrom, tap } from 'rxjs';
import { authConfig } from './auth.providers';

export type Role = 'CLIENTE' | 'ATENDENTE' | 'SUPERVISOR';

/** Usuário atual, como o SERVIDOR o vê (GET /api/me). A interface não decodifica permissões do token. */
export interface Me {
  id: string;
  username: string;
  role: Role;
  teams: string[];
}

/** Só caminhos internos: evita redirecionamento aberto pelo returnUrl/state. */
export function safeReturnUrl(url: string | null | undefined): string {
  if (!url || !url.startsWith('/') || url.startsWith('//') || url.startsWith('/\\')) return '/';
  return url;
}

function decodeState(state: string | null | undefined): string | null {
  if (!state) return null;
  try {
    return decodeURIComponent(state);
  } catch {
    return null; // codificação inválida: volta para "/"
  }
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private oauth = inject(OAuthService);
  private http = inject(HttpClient);

  readonly user = signal<Me | null>(null);
  private returnUrl = '/';

  /** Na subida do app: processa a volta do provedor (código → tokens) e carrega o usuário. */
  async init(): Promise<void> {
    this.oauth.configure(authConfig());
    await this.oauth.loadDiscoveryDocumentAndTryLogin();
    if (!this.oauth.hasValidAccessToken()) return;
    this.oauth.setupAutomaticSilentRefresh();
    // No fluxo de código, a biblioteca devolve o state do usuário ainda codificado (ex.: %2Fmetricas):
    // decodifica ANTES de validar, para que %2F%2Fhost também seja recusado.
    this.returnUrl = safeReturnUrl(decodeState(this.oauth.state));
    try {
      await firstValueFrom(this.me());
    } catch {
      this.user.set(null); // o servidor recusou (ex.: sem papel válido): a interface não inventa um
    }
  }

  isLoggedIn(): boolean {
    return this.oauth.hasValidAccessToken();
  }

  accessToken(): string {
    return this.oauth.getAccessToken();
  }

  /** Vai para a tela do provedor; o returnUrl volta no state (CA-22). */
  login(returnUrl = '/'): void {
    this.oauth.initCodeFlow(safeReturnUrl(returnUrl));
  }

  /** Devolve o returnUrl da volta do login uma única vez. */
  takeReturnUrl(): string {
    const url = this.returnUrl;
    this.returnUrl = '/';
    return url;
  }

  /** "Sair": limpa a sessão local e encerra a sessão no provedor (end session). */
  logout(): void {
    this.user.set(null);
    this.oauth.logOut();
  }

  /** Sessão inválida (401): limpa a sessão local, sem redirecionar ao provedor. */
  expireSession(): void {
    this.user.set(null);
    this.oauth.logOut(true);
  }

  me(): Observable<Me> {
    return this.http.get<Me>('/api/me').pipe(tap((u) => this.user.set(u)));
  }
}
