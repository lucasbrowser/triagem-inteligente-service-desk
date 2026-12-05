import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { switchMap, timer } from 'rxjs';
import { ApiService } from '../core/api.service';
import { AUDIT_LABEL, STATUS_LABEL } from '../core/labels';
import { AuditEntry, ReviewRequest, Ticket } from '../core/models';
import { AuthService } from '../auth/auth.service';

@Component({
  selector: 'app-ticket-detail',
  standalone: true,
  imports: [FormsModule, RouterLink, DecimalPipe, DatePipe],
  template: `
    <p><a routerLink="/">← Voltar</a></p>

    @if (ticket(); as t) {
      <section class="card">
        <h2>{{ t.id }} — {{ t.subject }}</h2>
        <p>
          <span [class]="'badge ' + t.status">{{ statusLabel[t.status] }}</span>
          @if (isStaff()) {
            <span class="muted">
              · solicitante {{ t.customerId ?? '—' }} · {{ t.category ?? 'sem categoria' }}
              · prioridade {{ t.priority ?? '—' }} · sentimento {{ t.sentiment ?? '—' }}
            </span>
          }
        </p>
        <pre>{{ t.body }}</pre>
      </section>

      @if (t.status === 'TRIAGING') {
        <section class="card muted">A IA está analisando o chamado…</section>
      }

      @if (isStaff() && t.status === 'AWAITING_REVIEW') {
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

      @if (!isStaff() && (t.status === 'AWAITING_REVIEW' || t.status === 'ESCALATED')) {
        <section class="card muted">Seu chamado está com a nossa equipe. Você verá a resposta aqui.</section>
      }

      @if (isStaff() && t.status === 'ESCALATED' && t.suggestedReply) {
        <section class="card">
          <h3>Escalado para atendimento humano</h3>
          <p class="muted">Rascunho da IA (baixa confiança ou rejeitado):</p>
          <pre>{{ t.suggestedReply }}</pre>
        </section>
      }

      @if (t.status === 'RESOLVED') {
        <section class="card">
          <h3>Resposta</h3>
          <pre>{{ t.finalReply }}</pre>
          @if (isStaff() && t.reviewerId) { <p class="muted">Revisado por {{ t.reviewerId }}</p> }
        </section>
      }

      @if (isStaff() && t.sources?.length) {
        <section class="card">
          <h3>Fontes</h3>
          @for (s of t.sources ?? []; track s.docId + s.snippet; let i = $index) {
            <p><strong>[{{ i + 1 }}] {{ s.title }}</strong> <span class="muted">(similaridade {{ s.score | number: '1.2-2' }})</span><br />
            <span class="muted">{{ s.snippet }}</span></p>
          }
        </section>
      }

      @if (isSupervisor()) {
        <section class="card">
          <h3>Histórico</h3>
          <table>
            <thead><tr><th>Quando</th><th>Evento</th><th>Quem</th><th>Papel</th></tr></thead>
            <tbody>
              @for (e of audit(); track $index) {
                <tr>
                  <td class="muted">{{ e.occurredAt | date: 'dd/MM HH:mm:ss' }}</td>
                  <td>{{ auditLabel[e.type] }}@if (e.type === 'REVIEW_EDITED' && !e.edited) { (sem mudança) }</td>
                  <td>{{ e.actorUsername }}</td>
                  <td>{{ e.actorRole }}</td>
                </tr>
              } @empty {
                <tr><td colspan="4" class="muted">Sem registros.</td></tr>
              }
            </tbody>
          </table>
        </section>
      }
    } @else {
      <p class="muted">Carregando…</p>
    }
  `,
})
export class TicketDetailComponent implements OnInit {
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private route = inject(ActivatedRoute);
  private destroyRef = inject(DestroyRef);

  /** Só muda a apresentação: o servidor já devolve a projeção do papel e nega o resto (spec 002, D4). */
  isStaff = computed(() => ['ATENDENTE', 'SUPERVISOR'].includes(this.auth.user()?.role ?? ''));
  isSupervisor = computed(() => this.auth.user()?.role === 'SUPERVISOR');
  statusLabel = STATUS_LABEL;
  auditLabel = AUDIT_LABEL;

  ticket = signal<Ticket | null>(null);
  audit = signal<AuditEntry[]>([]);
  busy = signal(false);
  error = signal('');
  reply = '';
  private id = '';

  ngOnInit() {
    this.id = this.route.snapshot.paramMap.get('id')!;
    timer(0, 3000)
      .pipe(switchMap(() => this.api.get(this.id)), takeUntilDestroyed(this.destroyRef))
      .subscribe((t) => {
        // Preenche o editor uma única vez, sem sobrescrever o que o atendente está digitando.
        if (!this.reply && t.suggestedReply) this.reply = t.suggestedReply;
        this.ticket.set(t);
      });
    this.loadAudit();
  }

  private loadAudit() {
    if (!this.isSupervisor()) return;
    this.api.audit(this.id).subscribe((a) => this.audit.set(a));
  }

  send(req: ReviewRequest) {
    const t = this.ticket();
    if (!t) return;
    this.busy.set(true);
    this.error.set('');
    // Sem revisor no corpo: ele vem do token, no servidor (CA-24).
    this.api.review(t.id, req).subscribe({
      next: (updated) => {
        this.ticket.set(updated);
        this.busy.set(false);
        this.loadAudit();
      },
      error: (e) => {
        this.error.set(e?.error?.error ?? 'Não foi possível concluir a revisão.');
        this.busy.set(false);
      },
    });
  }
}
