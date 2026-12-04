import { ComponentFixture, TestBed, discardPeriodicTasks, fakeAsync, tick } from '@angular/core/testing';
import { signal } from '@angular/core';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { TicketDetailComponent } from './ticket-detail.component';
import { AuthService, Me, Role } from '../auth/auth.service';
import { Ticket } from '../core/models';

const TICKET: Ticket = {
  id: 'T-1', subject: 'VPN', body: 'não conecta', status: 'AWAITING_REVIEW', category: 'REDE_VPN',
  suggestedReply: 'SUGESTAO-INTERNA', confidence: 0.9, customerId: 'cliente.ana',
  sources: [{ docId: 'vpn', title: 'FONTE-INTERNA', snippet: 'trecho', score: 0.8 }],
  createdAt: '2026-12-01T00:00:00Z', updatedAt: '2026-12-01T00:00:00Z',
};

describe('TicketDetailComponent', () => {
  const user = signal<Me | null>(null);
  let http: HttpTestingController;
  let fixture: ComponentFixture<TicketDetailComponent>;

  function open(role: Role, ticket: Ticket = TICKET) {
    user.set({ id: 's', username: 'u', role, teams: [] });
    TestBed.configureTestingModule({
      imports: [TicketDetailComponent],
      providers: [
        provideHttpClient(), provideHttpClientTesting(), provideRouter([]),
        { provide: AuthService, useValue: { user } },
        { provide: ActivatedRoute, useValue: { snapshot: { paramMap: convertToParamMap({ id: 'T-1' }) } } },
      ],
    });
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(TicketDetailComponent);
    fixture.detectChanges();
    tick(0);
    http.expectOne('/api/tickets/T-1').flush(ticket);
    fixture.detectChanges();
  }
  const text = () => (fixture.nativeElement as HTMLElement).textContent ?? '';

  it('cliente não vê revisão, sugestão, fontes nem histórico (mesmo se viessem na resposta)', fakeAsync(() => {
    open('CLIENTE');
    expect(text()).not.toContain('Resposta sugerida');
    expect(text()).not.toContain('SUGESTAO-INTERNA');
    expect(text()).not.toContain('FONTE-INTERNA');
    expect(text()).not.toContain('Histórico');
    expect(text()).toContain('Aguardando');
    http.expectNone('/api/tickets/T-1/audit');
    http.verify();
    discardPeriodicTasks();
  }));

  it('cliente vê a resposta final quando resolvido', fakeAsync(() => {
    open('CLIENTE', { ...TICKET, status: 'RESOLVED', finalReply: 'RESPOSTA-FINAL', sources: undefined });
    expect(text()).toContain('RESPOSTA-FINAL');
    discardPeriodicTasks();
  }));

  it('atendente vê revisão e fontes, e a revisão não envia identidade (CA-24)', fakeAsync(() => {
    open('ATENDENTE');
    expect(text()).toContain('Resposta sugerida');
    expect(text()).toContain('FONTE-INTERNA');
    expect(text()).not.toContain('Histórico');
    http.expectNone('/api/tickets/T-1/audit');

    const approve = Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'))
      .find((b) => b.textContent?.includes('Aprovar')) as HTMLButtonElement;
    approve.click();
    const req = http.expectOne('/api/tickets/T-1/review');
    expect(req.request.body).toEqual({ action: 'approve' });
    expect(JSON.stringify(req.request.body)).not.toMatch(/reviewer|customer/i);
    req.flush({ ...TICKET, status: 'RESOLVED', finalReply: 'ok' });
    discardPeriodicTasks();
  }));

  it('supervisor vê o "Histórico" com a auditoria', fakeAsync(() => {
    open('SUPERVISOR');
    http.expectOne('/api/tickets/T-1/audit').flush([
      { type: 'TICKET_CREATED', actorUsername: 'cliente.ana', actorRole: 'CLIENTE', edited: false, occurredAt: '2026-12-01T00:00:00Z' },
      { type: 'TRIAGED', actorUsername: 'system', actorRole: 'SYSTEM', edited: false, occurredAt: '2026-12-01T00:00:05Z' },
    ]);
    fixture.detectChanges();
    expect(text()).toContain('Histórico');
    expect(text()).toContain('Chamado aberto');
    expect(text()).toContain('cliente.ana');
    expect(text()).toContain('Triado');
    discardPeriodicTasks();
  }));
});
