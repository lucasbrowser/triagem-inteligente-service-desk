import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ApiService } from './api.service';

describe('ApiService', () => {
  it('auditoria vem de /api/tickets/{id}/audit', () => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    const http = TestBed.inject(HttpTestingController);
    TestBed.inject(ApiService).audit('T-1').subscribe();
    expect(http.expectOne('/api/tickets/T-1/audit').request.method).toBe('GET');
  });
});
