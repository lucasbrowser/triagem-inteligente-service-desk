import { Component } from '@angular/core';
import { RouterLink, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink],
  template: `
    <header><a routerLink="/">Triagem de chamados</a></header>
    <main><router-outlet /></main>
  `,
})
export class AppComponent {}
