import { TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { ActivatedRouteSnapshot, Router, RouterStateSnapshot, UrlTree, provideRouter } from '@angular/router';
import { authGuard, roleGuard } from './auth.guard';
import { AuthService, Me } from './auth.service';

describe('guardas de rota', () => {
  const user = signal<Me | null>(null);
  let loggedIn = false;
  const auth = { user, isLoggedIn: () => loggedIn };
  const state = (url: string) => ({ url }) as RouterStateSnapshot;
  const route = {} as ActivatedRouteSnapshot;

  beforeEach(() => {
    loggedIn = false;
    user.set(null);
    TestBed.configureTestingModule({ providers: [provideRouter([]), { provide: AuthService, useValue: auth }] });
  });

  const run = (fn: () => unknown) => TestBed.runInInjectionContext(fn);
  const serialize = (t: unknown) => TestBed.inject(Router).serializeUrl(t as UrlTree);

  it('sem sessão → /login?returnUrl=… (CA-22)', () => {
    const out = run(() => authGuard(route, state('/tickets/T-1')));
    expect(out instanceof UrlTree).toBeTrue();
    expect(serialize(out)).toBe('/login?returnUrl=%2Ftickets%2FT-1');
  });

  it('com sessão → passa', () => {
    loggedIn = true;
    expect(run(() => authGuard(route, state('/')))).toBeTrue();
  });

  it('roleGuard nega quem não é supervisor', () => {
    loggedIn = true;
    for (const role of ['CLIENTE', 'ATENDENTE'] as const) {
      user.set({ id: 's', username: 'u', role, teams: [] });
      expect(serialize(run(() => roleGuard(['SUPERVISOR'])(route, state('/metricas'))))).toBe('/sem-permissao');
    }
  });

  it('roleGuard permite o supervisor', () => {
    loggedIn = true;
    user.set({ id: 's', username: 'supervisor.eva', role: 'SUPERVISOR', teams: [] });
    expect(run(() => roleGuard(['SUPERVISOR'])(route, state('/metricas')))).toBeTrue();
  });

  it('roleGuard sem usuário carregado nega (negar por padrão)', () => {
    loggedIn = true;
    expect(serialize(run(() => roleGuard(['SUPERVISOR'])(route, state('/metricas'))))).toBe('/sem-permissao');
  });

  it('roleGuard sem sessão manda ao login', () => {
    expect(serialize(run(() => roleGuard(['SUPERVISOR'])(route, state('/metricas'))))).toBe(
      '/login?returnUrl=%2Fmetricas',
    );
  });
});
