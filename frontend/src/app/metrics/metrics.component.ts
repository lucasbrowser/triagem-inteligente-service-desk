import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe, PercentPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../core/api.service';
import { Metrics } from '../core/models';

/** Métricas globais do período (spec 002, RF-24, Q4). Só o supervisor chega aqui (roleGuard + 403). */
@Component({
  selector: 'app-metrics',
  standalone: true,
  imports: [FormsModule, DatePipe, PercentPipe],
  template: `
    <section class="card">
      <h2>Métricas</h2>
      <p>
        De <input type="date" [(ngModel)]="from" /> até <input type="date" [(ngModel)]="to" />
        <button (click)="load()">Atualizar</button>
        <span class="muted">(vazio: últimos 7 dias, datas em UTC)</span>
      </p>
      @if (error()) { <p class="warn">{{ error() }}</p> }

      @if (m(); as m) {
        <p class="muted">Período: {{ m.from | date: 'dd/MM/yyyy' }} a {{ m.to | date: 'dd/MM/yyyy' }}</p>
        <table>
          <tbody>
            <tr><th>Triados</th><td>{{ m.triaged }}</td></tr>
            <tr><th>Revisados</th><td>{{ m.reviewed }}</td></tr>
            <tr><th>Aprovação sem edição</th><td class="rate">{{ pct(m.approvalRate) }}</td><td class="muted">{{ m.approvedAsIs }}</td></tr>
            <tr><th>Edição</th><td class="rate">{{ pct(m.editRate) }}</td><td class="muted">{{ m.edited }}</td></tr>
            <tr><th>Rejeição</th><td class="rate">{{ pct(m.rejectionRate) }}</td><td class="muted">{{ m.rejected }}</td></tr>
            <tr><th>Escalonamento</th><td class="rate">{{ pct(m.escalationRate) }}</td>
              <td class="muted">{{ m.escalatedAuto }} automático(s) na triagem · {{ m.escalatedByRejection }} por rejeição</td></tr>
          </tbody>
        </table>
      }
    </section>
  `,
})
export class MetricsComponent implements OnInit {
  private api = inject(ApiService);
  private percent = new PercentPipe('en-US');

  m = signal<Metrics | null>(null);
  error = signal('');
  from = '';
  to = '';

  ngOnInit() {
    this.load();
  }

  load() {
    this.error.set('');
    this.api.metrics(this.from || undefined, this.to || undefined).subscribe({
      next: (m) => this.m.set(m),
      error: () => this.error.set('Período inválido. O fim não pode ser antes do início, e o máximo é 366 dias.'),
    });
  }

  /** Divisão por zero chega como null e é exibida como "—". */
  pct(v: number | null): string {
    return v == null ? '—' : (this.percent.transform(v, '1.0-0') ?? '—');
  }
}
