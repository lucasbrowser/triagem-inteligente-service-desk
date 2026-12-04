import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { EMPTY, catchError, throwError } from 'rxjs';
import { AuthService } from './auth.service';

/** Só a nossa API recebe o token; nunca o provedor nem outros domínios (plano §2.10). */
function isApi(url: string): boolean {
  return url.startsWith('/api/');
}

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!isApi(req.url)) return next(req);

  const token = auth.accessToken();
  const authed = token ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;
  return next(authed).pipe(
    catchError((err: unknown) => {
      if (err instanceof HttpErrorResponse && err.status === 401) {
        auth.expireSession();
        router.navigate(['/login'], { queryParams: { expired: 1, returnUrl: router.url } });
        return EMPTY; // nada chega ao componente (CA-23)
      }
      if (err instanceof HttpErrorResponse && err.status === 403) {
        router.navigateByUrl('/sem-permissao');
        return EMPTY;
      }
      return throwError(() => err);
    }),
  );
};
