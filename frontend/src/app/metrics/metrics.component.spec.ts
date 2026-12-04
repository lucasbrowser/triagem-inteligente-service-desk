import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { MetricsComponent } from './metrics.component';
import { Metrics } from '../core/models';

const M: Metrics = {
  from: '2026-11-27', to: '2026-12-03', triaged: 13, reviewed: 10, approvedAsIs: 6, edited: 2, rejected: 2,
  escalatedAuto: 3, escalatedByRejection: 2, approvalRate: 0.6, editRate: 0.2, rejectionRate: 0.2,
  escalationRate: 5 / 13,
};

describe('MetricsComponent', () => {
  let http: HttpTestingController;
  let fixture: ComponentFixture<MetricsComponent>;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [MetricsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(MetricsComponent);
    fixture.detectChanges();
  });

  afterEach(() => http.verify());
  const text = () => (fixture.nativeElement as HTMLElement).textContent ?? '';

  it('sem período escolhido, usa o padrão do servidor e mostra as taxas em %', () => {
    const req = http.expectOne((r) => r.url === '/api/metrics');
    expect(req.request.params.keys()).toEqual([]);
    req.flush(M);
    fixture.detectChanges();
    expect(text()).toContain('60%');
    expect(text()).toContain('20%');
    expect(text()).toContain('38%'); // 5/13
    expect(text()).toContain('13');
    expect(text()).toContain('27/11/2026');
  });

  it('consulta /api/metrics com o período escolhido', () => {
    http.expectOne((r) => r.url === '/api/metrics').flush(M);
    fixture.componentInstance.from = '2026-11-01';
    fixture.componentInstance.to = '2026-11-07';
    fixture.componentInstance.load();
    const req = http.expectOne((r) => r.url === '/api/metrics');
    expect(req.request.params.get('from')).toBe('2026-11-01');
    expect(req.request.params.get('to')).toBe('2026-11-07');
    req.flush(M);
  });

  it('taxa null vira "—"', () => {
    http.expectOne((r) => r.url === '/api/metrics').flush({
      ...M, triaged: 0, reviewed: 0, approvedAsIs: 0, edited: 0, rejected: 0, escalatedAuto: 0,
      escalatedByRejection: 0, approvalRate: null, editRate: null, rejectionRate: null, escalationRate: null,
    });
    fixture.detectChanges();
    const rates = Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('td.rate')).map((td) => td.textContent?.trim());
    expect(rates.length).toBe(4);
    expect(rates.every((r) => r === '—')).toBeTrue();
  });

  it('período inválido (400) mostra a mensagem', () => {
    http.expectOne((r) => r.url === '/api/metrics').flush({ error: 'período inválido' }, { status: 400, statusText: 'Bad Request' });
    fixture.detectChanges();
    expect(text()).toContain('Período inválido');
  });
});
