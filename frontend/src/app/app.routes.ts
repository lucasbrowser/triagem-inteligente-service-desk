import { Routes } from '@angular/router';
import { TicketListComponent } from './tickets/ticket-list.component';
import { TicketDetailComponent } from './tickets/ticket-detail.component';
import { LoginComponent } from './auth/login.component';

export const routes: Routes = [
  { path: 'login', component: LoginComponent },
  { path: '', component: TicketListComponent },
  { path: 'tickets/:id', component: TicketDetailComponent },
  { path: '**', redirectTo: '' },
];
