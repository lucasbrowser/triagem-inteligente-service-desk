import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'app-forbidden',
  standalone: true,
  imports: [RouterLink],
  template: `
    <section class="card">
      <h2>Acesso negado</h2>
      <p>Você não tem permissão para acessar esta página.</p>
      <p><a routerLink="/">Voltar aos chamados</a></p>
    </section>
  `,
})
export class ForbiddenComponent {}
