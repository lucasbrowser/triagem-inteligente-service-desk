import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { switchMap, timer } from 'rxjs';
import { ApiService } from '../core/api.service';
import { ReviewRequest, Ticket } from '../core/models';

@Component({
  selector: 'app-ticket-detail',
  standalone: true,
  imports: [FormsModule, RouterLink, DecimalPipe],
  template: `
    <p><a routerLink="/">← Voltar</a></p>

    @if (ticket(); as t) {
      <section class="card">
        <h2>{{ t.id }} — {{ t.subject }}</h2>
        <p>
          <span class="badge" [class]="'badge ' + t.status">{{ t.status }}</span>
          <span class="muted">
            · {{ t.category ?? 'sem categoria' }} · prioridade {{ t.priority ?? '—' }} · sentimento {{ t.sentiment ?? '—' }}
          </span>
        </p>
        <pre>{{ t.body }}</pre>
      </section>

      @if (t.status === 'TRIAGING') {
        <section class="card muted">A IA está analisando o chamado…</section>
      }

      @if (t.status === 'AWAITING_REVIEW') {
        <section class="card">
          <h3>
            Resposta sugerida
            @if (t.confidence != null) {
              <span [class]="t.confidence >= 0.75 ? 'ok' : 'warn'">({{ t.confidence * 100 | number: '1.0-0' }}% de confiança)</span>
            }
          </h3>
          <textarea [(ngModel)]="reply"></textarea>
          @if (error()) { <p class="warn">{{ error() }}</p> }
          <div class="actions">
            <button (click)="send({ action: 'approve' })" [disabled]="busy()">Aprovar como está</button>
            <button class="secondary" (click)="send({ action: 'edit', text: reply })" [disabled]="busy() || !reply.trim()">Editar e enviar</button>
            <button class="danger" (click)="send({ action: 'reject' })" [disabled]="busy()">Rejeitar / escalar</button>
          </div>
        </section>
      }

      @if (t.status === 'ESCALATED' && t.suggestedReply) {
        <section class="card">
          <h3>Escalado para atendimento humano</h3>
          <p class="muted">Rascunho da IA (baixa confiança ou rejeitado):</p>
          <pre>{{ t.suggestedReply }}</pre>
        </section>
      }

      @if (t.status === 'RESOLVED') {
        <section class="card">
          <h3>Resposta enviada</h3>
          <pre>{{ t.finalReply }}</pre>
        </section>
      }

      @if (t.sources?.length) {
        <section class="card">
          <h3>Fontes</h3>
          @for (s of t.sources ?? []; track s.docId + s.snippet; let i = $index) {
            <p><strong>[{{ i + 1 }}] {{ s.title }}</strong> <span class="muted">(similaridade {{ s.score | number: '1.2-2' }})</span><br />
            <span class="muted">{{ s.snippet }}</span></p>
          }
        </section>
      }
    } @else {
      <p class="muted">Carregando…</p>
    }
  `,
})
export class TicketDetailComponent implements OnInit {
  private api = inject(ApiService);
  private route = inject(ActivatedRoute);
  private destroyRef = inject(DestroyRef);

  ticket = signal<Ticket | null>(null);
  busy = signal(false);
  error = signal('');
  reply = '';

  ngOnInit() {
    const id = this.route.snapshot.paramMap.get('id')!;
    timer(0, 3000)
      .pipe(switchMap(() => this.api.get(id)), takeUntilDestroyed(this.destroyRef))
      .subscribe((t) => {
        // Preenche o editor uma única vez, sem sobrescrever o que o atendente está digitando.
        if (!this.reply && t.suggestedReply) this.reply = t.suggestedReply;
        this.ticket.set(t);
      });
  }

  send(req: ReviewRequest) {
    const t = this.ticket();
    if (!t) return;
    this.busy.set(true);
    this.error.set('');
    this.api.review(t.id, { ...req, reviewerId: 'atendente' }).subscribe({
      next: (updated) => {
        this.ticket.set(updated);
        this.busy.set(false);
      },
      error: (e) => {
        this.error.set(e?.error?.message ?? 'Não foi possível concluir a revisão.');
        this.busy.set(false);
      },
    });
  }
}
