/** Configuração do provedor de identidade (spec 002, plano §2.10). Nada secreto: cliente público com PKCE. */
export const environment = {
  auth: {
    issuer: 'http://localhost:8180/realms/triagem',
    clientId: 'triagem-web',
    scope: 'openid profile',
  },
};
