import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { ForbiddenComponent } from './forbidden.component';

describe('ForbiddenComponent', () => {
  it('explica a falta de permissão e oferece voltar', () => {
    TestBed.configureTestingModule({ imports: [ForbiddenComponent], providers: [provideRouter([])] });
    const fixture = TestBed.createComponent(ForbiddenComponent);
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;
    expect(el.textContent).toContain('Você não tem permissão');
    expect(el.querySelector('a')?.getAttribute('href')).toBe('/');
  });
});
