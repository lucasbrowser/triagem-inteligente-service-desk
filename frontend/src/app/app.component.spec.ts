import { TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { provideRouter } from '@angular/router';
import { AppComponent } from './app.component';
import { AuthService, Me } from './auth/auth.service';

describe('AppComponent', () => {
  const user = signal<Me | null>(null);
  const auth = { user, logout: jasmine.createSpy('logout') };

  beforeEach(async () => {
    user.set(null);
    await TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [provideRouter([]), { provide: AuthService, useValue: auth }],
    }).compileComponents();
  });

  function render(): HTMLElement {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    return fixture.nativeElement.querySelector('header');
  }

  it('renderiza o cabeçalho com o nome do sistema', () => {
    expect(render().textContent).toContain('Triagem de chamados');
  });

  it('mostra usuário, papel e "Sair" quando autenticado', () => {
    user.set({ id: 's', username: 'atendente.carla', role: 'ATENDENTE', teams: ['infraestrutura'] });
    const header = render();
    expect(header.textContent).toContain('atendente.carla');
    expect(header.textContent).toContain('Atendente');
    (header.querySelector('button.logout') as HTMLButtonElement).click();
    expect(auth.logout).toHaveBeenCalled();
  });

  it('sem usuário, não mostra "Sair"', () => {
    expect(render().querySelector('button.logout')).toBeNull();
  });
});
