import { Component, OnInit, inject } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { AuthService } from './auth.service';

@Component({
  selector: 'app-login',
  standalone: true,
  template: `
    <section class="card">
      <h2>Entrar</h2>
      @if (expired) {
        <p class="warn">Sua sessão expirou. Entre novamente.</p>
      }
      <p class="muted">Você será levado à página de login da empresa.</p>
      <button (click)="login()">Entrar</button>
    </section>
  `,
})
export class LoginComponent implements OnInit {
  private auth = inject(AuthService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  expired = false;
  private returnUrl = '/';

  ngOnInit(): void {
    if (this.auth.isLoggedIn()) {
      // volta do provedor: segue para onde o usuário queria ir
      this.router.navigateByUrl(this.auth.takeReturnUrl());
      return;
    }
    const q = this.route.snapshot.queryParamMap;
    this.expired = q.get('expired') === '1';
    this.returnUrl = q.get('returnUrl') ?? '/';
  }

  login(): void {
    this.auth.login(this.returnUrl);
  }
}
