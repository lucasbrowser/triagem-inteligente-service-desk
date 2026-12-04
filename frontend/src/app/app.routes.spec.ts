import { routes } from './app.routes';
import { authGuard } from './auth/auth.guard';

describe('rotas', () => {
  it('toda rota com componente, exceto /login, exige sessão', () => {
    for (const r of routes.filter((x) => x.component && x.path !== 'login')) {
      expect(r.canActivate ?? []).withContext(String(r.path)).toContain(authGuard);
    }
  });
});

describe('rota de métricas', () => {
  it('/metricas exige sessão e papel de supervisor', () => {
    const r = routes.find((x) => x.path === 'metricas');
    expect(r).toBeDefined();
    expect(r!.canActivate?.length).toBe(2);
    expect(r!.canActivate![0]).toBe(authGuard);
    expect(r!.canActivate![1]).not.toBe(authGuard); // roleGuard(['SUPERVISOR'])
  });
});
