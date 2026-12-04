import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService, Role } from './auth.service';

/** Toda rota, exceto /login, exige sessão; sem ela, vai ao login lembrando o destino (CA-22). */
export const authGuard: CanActivateFn = (_route, state) => {
  const auth = inject(AuthService);
  if (auth.isLoggedIn()) return true;
  return inject(Router).createUrlTree(['/login'], { queryParams: { returnUrl: state.url } });
};

/**
 * Papel exigido, conforme o SERVIDOR informou em /api/me. Só melhora a experiência: quem decide é o
 * backend (403). Sem usuário carregado, nega (negar por padrão).
 */
export function roleGuard(roles: Role[]): CanActivateFn {
  return (route, state) => {
    const auth = inject(AuthService);
    if (!auth.isLoggedIn()) return authGuard(route, state);
    const role = auth.user()?.role;
    return role && roles.includes(role) ? true : inject(Router).createUrlTree(['/sem-permissao']);
  };
}
