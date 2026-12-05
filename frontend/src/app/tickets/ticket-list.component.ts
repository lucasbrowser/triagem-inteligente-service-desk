import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { DecimalPipe, DatePipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { switchMap, timer } from 'rxjs';
import { ApiService } from '../core/api.service';
import { STATUS_LABEL } from '../core/labels';
import { Ticket } from '../core/models';
import { AuthService } from '../auth/auth.service';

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
      <h2>{{ isStaff() ? 'Chamados' : 'Meus chamados' }}</h2>
      <table>
        <thead>
          <tr>
            <th>ID</th><th>Assunto</th><th>Status</th>
            @if (isStaff()) { <th>Solicitante</th><th>Categoria</th><th>Prioridade</th><th>Confiança</th> }
            <th>Criado</th>
          </tr>
        </thead>
        <tbody>
          @for (t of tickets(); track t.id) {
            <tr>
              <td><a [routerLink]="['/tickets', t.id]">{{ t.id }}</a></td>
              <td>{{ t.subject }}</td>
              <td><span [class]="'badge ' + t.status">{{ statusLabel[t.status] }}</span></td>
              @if (isStaff()) {
                <td>{{ t.customerId ?? '—' }}</td>
                <td>{{ t.category ?? '—' }}</td>
                <td>{{ t.priority ?? '—' }}</td>
                <td>
                  @if (t.confidence != null) {
                    <span [class]="t.confidence >= 0.75 ? 'ok' : 'warn'">{{ t.confidence * 100 | number: '1.0-0' }}%</span>
                  } @else { — }
                </td>
              }
              <td class="muted">{{ t.createdAt | date: 'dd/MM HH:mm' }}</td>
            </tr>
          } @empty {
            <tr><td [attr.colspan]="isStaff() ? 8 : 4" class="muted">Nenhum chamado ainda.</td></tr>
          }
        </tbody>
      </table>
    </section>
  `,
})
export class TicketListComponent implements OnInit {
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private destroyRef = inject(DestroyRef);

  /** Só muda a apresentação: o servidor já devolve a projeção do papel (spec 002, D4). */
  isStaff = computed(() => ['ATENDENTE', 'SUPERVISOR'].includes(this.auth.user()?.role ?? ''));
  statusLabel = STATUS_LABEL;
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
    // Sem identidade: o solicitante vem do token, no servidor (CA-24).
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
