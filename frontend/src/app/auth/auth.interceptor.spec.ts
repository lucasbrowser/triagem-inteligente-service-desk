import { TestBed } from '@angular/core/testing';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router } from '@angular/router';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';

describe('authInterceptor', () => {
  let http: HttpClient;
  let ctrl: HttpTestingController;
  let auth: jasmine.SpyObj<AuthService>;
  let router: jasmine.SpyObj<Router>;

  beforeEach(() => {
    auth = jasmine.createSpyObj<AuthService>('AuthService', ['accessToken', 'expireSession']);
    auth.accessToken.and.returnValue('tok-123');
    router = jasmine.createSpyObj<Router>('Router', ['navigate', 'navigateByUrl'], { url: '/tickets/T-1' });
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        { provide: AuthService, useValue: auth },
        { provide: Router, useValue: router },
      ],
    });
    http = TestBed.inject(HttpClient);
    ctrl = TestBed.inject(HttpTestingController);
  });

  afterEach(() => ctrl.verify());

  it('anexa o bearer em /api/', () => {
    http.get('/api/tickets').subscribe();
    expect(ctrl.expectOne('/api/tickets').request.headers.get('Authorization')).toBe('Bearer tok-123');
  });

  it('não anexa o bearer fora de /api/ (provedor, outros domínios, caminhos parecidos)', () => {
    for (const url of ['http://localhost:8180/realms/triagem/.well-known/openid-configuration',
      'https://mal.example/api/tickets', '/apix/tickets', '/assets/x.json']) {
      http.get(url).subscribe();
      expect(ctrl.expectOne(url).request.headers.has('Authorization')).withContext(url).toBeFalse();
    }
  });

  it('sem token, não envia cabeçalho vazio', () => {
    auth.accessToken.and.returnValue('');
    http.get('/api/me').subscribe();
    expect(ctrl.expectOne('/api/me').request.headers.has('Authorization')).toBeFalse();
  });

  it('401 → limpa a sessão e vai para /login?expired=1 com o returnUrl (CA-23)', () => {
    const next = jasmine.createSpy('next');
    const error = jasmine.createSpy('error');
    http.get('/api/tickets').subscribe({ next, error });
    ctrl.expectOne('/api/tickets').flush({ error: 'não autenticado' }, { status: 401, statusText: 'Unauthorized' });
    expect(auth.expireSession).toHaveBeenCalled();
    expect(router.navigate).toHaveBeenCalledWith(['/login'], {
      queryParams: { expired: 1, returnUrl: '/tickets/T-1' },
    });
    expect(next).not.toHaveBeenCalled();
    expect(error).not.toHaveBeenCalled();
  });

  it('403 → /sem-permissao, sem repassar dados ao componente (CA-23)', () => {
    const next = jasmine.createSpy('next');
    const error = jasmine.createSpy('error');
    http.get('/api/metrics').subscribe({ next, error });
    ctrl.expectOne('/api/metrics').flush({ error: 'sem permissão' }, { status: 403, statusText: 'Forbidden' });
    expect(router.navigateByUrl).toHaveBeenCalledWith('/sem-permissao');
    expect(auth.expireSession).not.toHaveBeenCalled();
    expect(next).not.toHaveBeenCalled();
    expect(error).not.toHaveBeenCalled();
  });

  it('outros erros seguem para o componente (ex.: 404, 409)', () => {
    const error = jasmine.createSpy('error');
    http.get('/api/tickets/T-x').subscribe({ error });
    ctrl.expectOne('/api/tickets/T-x').flush({ error: 'chamado não encontrado' }, { status: 404, statusText: 'Not Found' });
    expect(error).toHaveBeenCalled();
    expect(router.navigate).not.toHaveBeenCalled();
    expect(router.navigateByUrl).not.toHaveBeenCalled();
  });
});
