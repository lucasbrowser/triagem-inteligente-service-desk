import { ComponentFixture, TestBed, discardPeriodicTasks, fakeAsync, tick } from '@angular/core/testing';
import { signal } from '@angular/core';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { TicketListComponent } from './ticket-list.component';
import { AuthService, Me, Role } from '../auth/auth.service';
import { Ticket } from '../core/models';

const TICKET: Ticket = {
  id: 'T-1', subject: 'VPN', body: 'b', status: 'AWAITING_REVIEW', confidence: 0.9, customerId: 'cliente.ana',
  createdAt: '2026-12-01T00:00:00Z', updatedAt: '2026-12-01T00:00:00Z',
};

describe('TicketListComponent', () => {
  const user = signal<Me | null>(null);
  let http: HttpTestingController;
  let fixture: ComponentFixture<TicketListComponent>;

  function open(role: Role) {
    user.set({ id: 's', username: 'u', role, teams: [] });
    TestBed.configureTestingModule({
      imports: [TicketListComponent],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([]), { provide: AuthService, useValue: { user } }],
    });
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(TicketListComponent);
    fixture.detectChanges();
    tick(0);
    http.expectOne('/api/tickets').flush([TICKET]);
    fixture.detectChanges();
  }
  const el = () => fixture.nativeElement as HTMLElement;

  it('abertura não tem campo de cliente e não envia identidade (CA-24)', fakeAsync(() => {
    open('CLIENTE');
    expect(el().querySelectorAll('input').length).toBe(1); // só o assunto
    fixture.componentInstance.subject = 'VPN';
    fixture.componentInstance.body = 'não conecta';
    fixture.componentInstance.create();
    const req = http.expectOne((r) => r.method === 'POST' && r.url === '/api/tickets');
    expect(req.request.body).toEqual({ subject: 'VPN', body: 'não conecta' });
    req.flush(TICKET);
    discardPeriodicTasks();
  }));

  it('cliente não vê colunas internas (confiança, categoria, solicitante)', fakeAsync(() => {
    open('CLIENTE');
    const head = el().querySelector('thead')!.textContent!;
    expect(head).not.toContain('Confiança');
    expect(head).not.toContain('Categoria');
    expect(head).not.toContain('Solicitante');
    discardPeriodicTasks();
  }));

  it('atendente vê confiança e solicitante', fakeAsync(() => {
    open('ATENDENTE');
    const head = el().querySelector('thead')!.textContent!;
    expect(head).toContain('Confiança');
    expect(head).toContain('Solicitante');
    expect(el().querySelector('tbody')!.textContent).toContain('cliente.ana');
    discardPeriodicTasks();
  }));
});
