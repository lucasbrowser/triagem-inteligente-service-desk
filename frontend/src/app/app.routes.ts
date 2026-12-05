import { Routes } from '@angular/router';
import { TicketListComponent } from './tickets/ticket-list.component';
import { TicketDetailComponent } from './tickets/ticket-detail.component';
import { LoginComponent } from './auth/login.component';
import { ForbiddenComponent } from './auth/forbidden.component';
import { MetricsComponent } from './metrics/metrics.component';
import { authGuard, roleGuard } from './auth/auth.guard';

/** Toda rota exige sessão, exceto /login (spec 002, RF-21). */
export const routes: Routes = [
  { path: 'login', component: LoginComponent },
  { path: '', component: TicketListComponent, canActivate: [authGuard] },
  { path: 'tickets/:id', component: TicketDetailComponent, canActivate: [authGuard] },
  { path: 'metricas', component: MetricsComponent, canActivate: [authGuard, roleGuard(['SUPERVISOR'])] },
  { path: 'sem-permissao', component: ForbiddenComponent, canActivate: [authGuard] },
  { path: '**', redirectTo: '' },
];
