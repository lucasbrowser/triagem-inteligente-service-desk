import { TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { provideRouter } from '@angular/router';
import { AppComponent } from './app.component';
import { AuthService, Me, Role } from './auth/auth.service';

describe('menu de métricas', () => {
  const user = signal<Me | null>(null);

  function header(role: Role): HTMLElement {
    user.set({ id: 's', username: 'u', role, teams: [] });
    TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [provideRouter([]), { provide: AuthService, useValue: { user, logout: () => {} } }],
    });
    const f = TestBed.createComponent(AppComponent);
    f.detectChanges();
    return f.nativeElement.querySelector('header');
  }

  it('aparece só para o supervisor', () => {
    expect(header('SUPERVISOR').querySelector('a[href="/metricas"]')).not.toBeNull();
  });

  for (const role of ['CLIENTE', 'ATENDENTE'] as const) {
    it(`não aparece para ${role}`, () => {
      expect(header(role).querySelector('a[href="/metricas"]')).toBeNull();
    });
  }
});
