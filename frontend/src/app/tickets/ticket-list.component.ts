import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { DecimalPipe, DatePipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { switchMap, timer } from 'rxjs';
import { ApiService } from '../core/api.service';
import { Ticket } from '../core/models';

@Component({
  selector: 'app-ticket-list',
  standalone: true,
  imports: [FormsModule, RouterLink, DecimalPipe, DatePipe],
  template: `
    <section class="card">
      <h2>Novo chamado</h2>
      <input [(ngModel)]="subject" placeholder="Assunto" />
      <textarea [(ngModel)]="body" placeholder="Descreva o problema"></textarea>
      <button (click)="create()" [disabled]="!subject.trim() || !body.trim() || sending()">Abrir chamado</button>
    </section>

    <section class="card">
      <h2>Chamados</h2>
      <table>
        <thead>
          <tr><th>ID</th><th>Assunto</th><th>Status</th><th>Categoria</th><th>Prioridade</th><th>Confiança</th><th>Criado</th></tr>
        </thead>
        <tbody>
          @for (t of tickets(); track t.id) {
            <tr>
              <td><a [routerLink]="['/tickets', t.id]">{{ t.id }}</a></td>
              <td>{{ t.subject }}</td>
              <td><span class="badge" [class]="'badge ' + t.status">{{ t.status }}</span></td>
              <td>{{ t.category ?? '—' }}</td>
              <td>{{ t.priority ?? '—' }}</td>
              <td>
                @if (t.confidence != null) {
                  <span [class]="t.confidence >= 0.75 ? 'ok' : 'warn'">{{ t.confidence * 100 | number: '1.0-0' }}%</span>
                } @else { — }
              </td>
              <td class="muted">{{ t.createdAt | date: 'dd/MM HH:mm' }}</td>
            </tr>
          } @empty {
            <tr><td colspan="7" class="muted">Nenhum chamado ainda.</td></tr>
          }
        </tbody>
      </table>
    </section>
  `,
})
export class TicketListComponent implements OnInit {
  private api = inject(ApiService);
  private destroyRef = inject(DestroyRef);

  tickets = signal<Ticket[]>([]);
  sending = signal(false);
  subject = '';
  body = '';

  ngOnInit() {
    // Atualiza a cada 3 s para refletir o retorno da triagem.
    timer(0, 3000)
      .pipe(switchMap(() => this.api.list()), takeUntilDestroyed(this.destroyRef))
      .subscribe((t) => this.tickets.set(t));
  }

  create() {
    this.sending.set(true);
    this.api.create({ subject: this.subject, body: this.body }).subscribe({
      next: (t) => {
        this.tickets.update((list) => [t, ...list]);
        this.subject = '';
        this.body = '';
        this.sending.set(false);
      },
      error: () => this.sending.set(false),
    });
  }
}
