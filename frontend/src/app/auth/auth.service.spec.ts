import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { OAuthService, OAuthStorage } from 'angular-oauth2-oidc';
import { AuthService, safeReturnUrl } from './auth.service';
import { authProviders } from './auth.providers';

describe('AuthService', () => {
  let oauth: jasmine.SpyObj<OAuthService>;
  let http: HttpTestingController;
  let auth: AuthService;

  beforeEach(() => {
    oauth = jasmine.createSpyObj<OAuthService>('OAuthService', [
      'configure', 'loadDiscoveryDocumentAndTryLogin', 'hasValidAccessToken', 'setupAutomaticSilentRefresh',
      'initCodeFlow', 'logOut', 'getAccessToken',
    ]);
    oauth.loadDiscoveryDocumentAndTryLogin.and.resolveTo(true);
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), { provide: OAuthService, useValue: oauth }],
    });
    http = TestBed.inject(HttpTestingController);
    auth = TestBed.inject(AuthService);
  });

  afterEach(() => http.verify());

  it('login(returnUrl) inicia o fluxo de código com o returnUrl no state', () => {
    auth.login('/tickets/T-1');
    expect(oauth.initCodeFlow).toHaveBeenCalledWith('/tickets/T-1');
  });

  it('depois do login, renova automaticamente, carrega /api/me e devolve o returnUrl', async () => {
    oauth.hasValidAccessToken.and.returnValue(true);
    (oauth as { state?: string }).state = '/tickets/T-1';
    const done = auth.init();
    await Promise.resolve();
    await Promise.resolve();
    http.expectOne('/api/me').flush({ id: 's', username: 'atendente.carla', role: 'ATENDENTE', teams: ['infraestrutura'] });
    await done;
    expect(oauth.configure).toHaveBeenCalled();
    expect(oauth.setupAutomaticSilentRefresh).toHaveBeenCalled();
    expect(auth.user()?.username).toBe('atendente.carla');
    expect(auth.takeReturnUrl()).toBe('/tickets/T-1');
    expect(auth.takeReturnUrl()).toBe('/'); // consumido uma vez só
  });

  it('state volta codificado do provedor: decodifica e só então valida', async () => {
    oauth.hasValidAccessToken.and.returnValue(true);
    const cases: [string, string][] = [
      ['%2Fmetricas', '/metricas'],
      ['%2Ftickets%2FT-1', '/tickets/T-1'],
      ['%2F%2Fmal.example', '/'],
      ['https%3A%2F%2Fmal.example', '/'],
      ['%E0%A4%A', '/'], // codificação inválida
    ];
    for (const [state, expected] of cases) {
      (oauth as { state?: string }).state = state;
      const done = auth.init();
      await Promise.resolve();
      await Promise.resolve();
      http.expectOne('/api/me').flush({ id: 's', username: 'u', role: 'SUPERVISOR', teams: [] });
      await done;
      expect(auth.takeReturnUrl()).withContext(state).toBe(expected);
    }
  });

  it('sem sessão, não chama /api/me nem renova', async () => {
    oauth.hasValidAccessToken.and.returnValue(false);
    await auth.init();
    http.expectNone('/api/me');
    expect(oauth.setupAutomaticSilentRefresh).not.toHaveBeenCalled();
    expect(auth.user()).toBeNull();
  });

  it('logout() limpa o usuário e encerra a sessão no provedor (end session)', () => {
    auth.user.set({ id: 's', username: 'u', role: 'CLIENTE', teams: [] });
    auth.logout();
    expect(auth.user()).toBeNull();
    expect(oauth.logOut.calls.mostRecent().args as unknown[]).toEqual([]);
  });

  it('expireSession() limpa a sessão local sem redirecionar ao provedor', () => {
    auth.user.set({ id: 's', username: 'u', role: 'CLIENTE', teams: [] });
    auth.expireSession();
    expect(auth.user()).toBeNull();
    expect(oauth.logOut.calls.mostRecent().args as unknown[]).toEqual([true]);
  });

  it('me() vem de /api/me', () => {
    let role = '';
    auth.me().subscribe((u) => (role = u.role));
    http.expectOne('/api/me').flush({ id: 's', username: 'supervisor.eva', role: 'SUPERVISOR', teams: [] });
    expect(role).toBe('SUPERVISOR');
    expect(auth.user()?.role).toBe('SUPERVISOR');
  });

  it('returnUrl só aceita caminho interno (sem redirecionamento aberto)', () => {
    expect(safeReturnUrl('/tickets/T-1')).toBe('/tickets/T-1');
    for (const bad of [undefined, '', 'https://mal.example', '//mal.example', '/\\mal.example', 'javascript:alert(1)']) {
      expect(safeReturnUrl(bad)).toBe('/');
    }
  });
});

describe('authProviders', () => {
  it('guardam a sessão em sessionStorage (limpa ao fechar a aba)', () => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), ...authProviders] });
    expect(TestBed.inject(OAuthStorage)).toBe(sessionStorage);
  });
});
