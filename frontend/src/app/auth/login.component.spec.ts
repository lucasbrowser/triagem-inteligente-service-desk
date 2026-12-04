import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router, convertToParamMap } from '@angular/router';
import { LoginComponent } from './login.component';
import { AuthService } from './auth.service';

describe('LoginComponent', () => {
  let auth: jasmine.SpyObj<AuthService>;
  let router: jasmine.SpyObj<Router>;

  function create(query: Record<string, string>) {
    TestBed.configureTestingModule({
      imports: [LoginComponent],
      providers: [
        { provide: AuthService, useValue: auth },
        { provide: Router, useValue: router },
        { provide: ActivatedRoute, useValue: { snapshot: { queryParamMap: convertToParamMap(query) } } },
      ],
    });
    const fixture = TestBed.createComponent(LoginComponent);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  beforeEach(() => {
    auth = jasmine.createSpyObj<AuthService>('AuthService', ['login', 'isLoggedIn', 'takeReturnUrl']);
    auth.isLoggedIn.and.returnValue(false);
    router = jasmine.createSpyObj<Router>('Router', ['navigateByUrl']);
  });

  it('mostra a mensagem de sessão expirada com ?expired=1', () => {
    const el = create({ expired: '1' });
    expect(el.textContent).toContain('Sua sessão expirou. Entre novamente.');
  });

  it('sem ?expired, não mostra a mensagem', () => {
    expect(create({}).textContent).not.toContain('Sua sessão expirou');
  });

  it('"Entrar" inicia o login guardando o returnUrl', () => {
    const el = create({ returnUrl: '/tickets/T-1' });
    (el.querySelector('button') as HTMLButtonElement).click();
    expect(auth.login).toHaveBeenCalledWith('/tickets/T-1');
  });

  it('já autenticado (volta do provedor), navega ao returnUrl guardado', () => {
    auth.isLoggedIn.and.returnValue(true);
    auth.takeReturnUrl.and.returnValue('/tickets/T-1');
    create({});
    expect(router.navigateByUrl).toHaveBeenCalledWith('/tickets/T-1');
  });
});
