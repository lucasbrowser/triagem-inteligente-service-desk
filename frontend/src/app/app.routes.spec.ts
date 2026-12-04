import { routes } from './app.routes';
import { authGuard } from './auth/auth.guard';

describe('rotas', () => {
  it('toda rota com componente, exceto /login, exige sessão', () => {
    for (const r of routes.filter((x) => x.component && x.path !== 'login')) {
      expect(r.canActivate ?? []).withContext(String(r.path)).toContain(authGuard);
    }
  });
});
