import { Routes } from '@angular/router';
import { TicketListComponent } from './tickets/ticket-list.component';
import { TicketDetailComponent } from './tickets/ticket-detail.component';
import { LoginComponent } from './auth/login.component';
import { ForbiddenComponent } from './auth/forbidden.component';
import { authGuard } from './auth/auth.guard';

/** Toda rota exige sessão, exceto /login (spec 002, RF-21). */
export const routes: Routes = [
  { path: 'login', component: LoginComponent },
  { path: '', component: TicketListComponent, canActivate: [authGuard] },
  { path: 'tickets/:id', component: TicketDetailComponent, canActivate: [authGuard] },
  { path: 'sem-permissao', component: ForbiddenComponent, canActivate: [authGuard] },
  { path: '**', redirectTo: '' },
];
