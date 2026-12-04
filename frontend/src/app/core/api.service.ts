import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { AuditEntry, CreateTicket, Metrics, ReviewRequest, Ticket, TicketStatus } from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private base = '/api/tickets';

  list(status?: TicketStatus): Observable<Ticket[]> {
    const params = status ? new HttpParams().set('status', status) : undefined;
    return this.http.get<Ticket[]>(this.base, { params });
  }

  get(id: string): Observable<Ticket> {
    return this.http.get<Ticket>(`${this.base}/${id}`);
  }

  create(body: CreateTicket): Observable<Ticket> {
    return this.http.post<Ticket>(this.base, body);
  }

  review(id: string, body: ReviewRequest): Observable<Ticket> {
    return this.http.post<Ticket>(`${this.base}/${id}/review`, body);
  }

  /** Só o supervisor (o servidor responde 403 aos demais). */
  audit(id: string): Observable<AuditEntry[]> {
    return this.http.get<AuditEntry[]>(`${this.base}/${id}/audit`);
  }

  /** Só o supervisor. Sem datas, o servidor usa os últimos 7 dias. */
  metrics(from?: string, to?: string): Observable<Metrics> {
    let params = new HttpParams();
    if (from) params = params.set('from', from);
    if (to) params = params.set('to', to);
    return this.http.get<Metrics>('/api/metrics', { params });
  }
}
