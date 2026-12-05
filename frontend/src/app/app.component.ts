import { Component, inject } from '@angular/core';
import { RouterLink, RouterOutlet } from '@angular/router';
import { AuthService, Role } from './auth/auth.service';

const ROLE_LABEL: Record<Role, string> = { CLIENTE: 'Cliente', ATENDENTE: 'Atendente', SUPERVISOR: 'Supervisor' };

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink],
  template: `
    <header>
      <a routerLink="/">Triagem de chamados</a>
      @if (auth.user()?.role === 'SUPERVISOR') { <a class="nav" routerLink="/metricas">Métricas</a> }
      @if (auth.user(); as u) {
        <span class="user">
          {{ u.username }} <span class="muted">({{ roleLabel[u.role] }})</span>
          <button class="secondary logout" (click)="auth.logout()">Sair</button>
        </span>
      }
    </header>
    <main><router-outlet /></main>
  `,
})
export class AppComponent {
  auth = inject(AuthService);
  roleLabel = ROLE_LABEL;
}
