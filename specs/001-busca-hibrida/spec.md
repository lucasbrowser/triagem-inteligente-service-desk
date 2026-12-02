# Spec 001 — Busca híbrida com reordenação e avaliação da recuperação

| Campo | Valor |
|---|---|
| Status | **Aprovada (v3)**. A v3 revisou o CA-17 e a D5 durante a implementação, com aprovação. |
| Branch | `feat/001-busca-hibrida` |
| Módulo afetado | ai-service (recuperação de trechos da base de conhecimento) |
| Plano / tarefas | `plan.md` e `tasks.md` (criados após aprovação desta spec) |

> Esta spec descreve **o quê** e **por quê**. Escolhas de tecnologia, algoritmos, parâmetros, índices
> e onde armazenar dados ficam para o `plan.md`.

## 1. Problema

A sugestão de resposta que o atendente revisa só é tão boa quanto os trechos da base de conhecimento
recuperados para o chamado. Hoje a recuperação é **apenas por semelhança de significado**, com filtro
opcional por categoria. Isso causa três problemas:

1. **Termos exatos se perdem.** Chamados costumam citar códigos de erro, nomes de sistemas, produtos e
   siglas ("erro 809", "Outlook", "VPN", "GlobalProtect"). A busca por significado nem sempre prioriza
   o documento que contém literalmente esse termo, e o documento certo pode ficar fora da lista.
2. **Não há como medir a qualidade da recuperação.** A avaliação existente mede só a classificação.
   Qualquer mudança na busca é feita "no escuro", sem saber se melhorou ou piorou.
3. **O modo sem chave de API não tem busca útil.** No modo simulado, a busca por significado é
   praticamente aleatória (verificado na Fase 0: scores negativos e próximos de zero). O fluxo roda,
   mas a recuperação não pode ser avaliada nem demonstrada nesse modo.

Além disso, o filtro atual cobre só a categoria. Em breve será preciso restringir a busca por **cliente**
e **equipe** (permissões), e a nova busca não pode abrir brechas para isso.

## 2. Objetivo

Recuperar trechos mais relevantes para cada chamado combinando busca por **termos** e por **significado**,
com uma **reordenação refinada opcional**, preservando os filtros de metadados. A melhoria tem que ser
**demonstrada por uma avaliação reproduzível** que compara a busca atual (baseline) com a nova.

## 3. Usuários afetados

| Usuário | Como é afetado |
|---|---|
| **Atendente** | Recebe sugestões apoiadas em fontes mais pertinentes. Precisa editar ou rejeitar menos e confia mais nas fontes citadas. |
| **Supervisor** | Tem números objetivos de qualidade da recuperação, com comparação antes e depois, para decidir se a mudança vai para produção. Espera menos escalonamentos indevidos e menos sugestões com fonte errada. |
| *Mantenedor (indireto)* | Consegue reindexar a base, alternar o modo de busca e reexecutar a avaliação a cada mudança. |

## 4. Histórias de usuário

### P1 — Termos específicos encontram o documento certo
**Como** atendente, **quero** que chamados com códigos de erro, nomes de sistema ou siglas tragam o
documento que trata exatamente daquele termo, **para** não receber uma sugestão genérica ou errada.

### P1 — Medir antes e depois
**Como** supervisor, **quero** um relatório reproduzível que compare a busca atual com a nova em um
conjunto fixo de chamados de exemplo, **para** decidir com dados se a nova busca entra em produção.

### P2 — Reordenação refinada sob controle
**Como** supervisor, **quero** poder ligar ou desligar uma etapa de reordenação mais precisa (que pode
ter custo e latência maiores), **para** equilibrar qualidade, custo e tempo de resposta.

### P2 — Filtros continuam valendo
**Como** supervisor, **quero** a garantia de que trechos fora dos filtros (hoje categoria; amanhã
cliente e equipe) nunca apareçam como fonte, **para** que a busca mais ampla não exponha conteúdo
indevido.

### P3 — Reindexar sem dor
**Como** mantenedor, **quero** atualizar a base já indexada para o novo formato de busca com um único
comando e poder voltar à busca anterior por configuração, **para** implantar e reverter com segurança.

## 5. Requisitos funcionais

| ID | Requisito | História |
|---|---|---|
| **RF-01** | O sistema deve buscar trechos por **correspondência de termos em português**, tolerando variações de flexão (ex.: "conectar"/"conecta"), maiúsculas e acentuação, e ignorando palavras sem valor de busca. | P1 termos |
| **RF-02** | A busca **por significado** continua disponível e com o mesmo comportamento atual. | P1 termos |
| **RF-03** | No modo híbrido, os resultados das duas buscas devem ser **combinados numa única lista ordenada**, sem trechos repetidos, limitada à quantidade configurada de resultados. | P1 termos |
| **RF-04** | Se uma das buscas não trouxer resultados, a lista combinada deve ser formada com os resultados da outra. | P1 termos |
| **RF-05** | Deve existir uma etapa opcional de **reordenação refinada** da lista combinada, ligada ou desligada por configuração e **desligada por padrão**. Desligada, a ordem final é a da combinação. A reordenação roda **dentro do próprio serviço**, sem enviar texto a terceiros (D2). | P2 reordenação |
| **RF-06** | Se a reordenação refinada falhar ou exceder o tempo limite, a triagem deve seguir com a ordem da combinação e registrar um aviso. A triagem não pode falhar por causa dessa etapa. | P2 reordenação |
| **RF-07** | O filtro por categoria deve manter o comportamento atual: aplicado na primeira tentativa, ausente para a categoria `OUTROS` e ausente nas buscas após reescrita da consulta. | P2 filtros |
| **RF-08** | A recuperação deve aceitar **filtros de metadados genéricos** (igualdade sobre campos do trecho) aplicados **antes** de qualquer combinação ou reordenação, em todas as buscas. Um trecho que não satisfaz o filtro nunca pode ser retornado. Deve ser possível acrescentar novos campos de filtro (ex.: cliente, equipe) sem mudar a lógica de busca. | P2 filtros |
| **RF-09** | O **modo de busca** (somente significado = comportamento atual, ou híbrido) deve ser escolhido por configuração, sem mudança de código, para permitir comparação e reversão. O padrão passa a ser o **híbrido** (D5). | P1 medir, P3 |
| **RF-10** | A ingestão e a reingestão de documentos devem atualizar juntas as estruturas das duas buscas, de forma que um trecho nunca exista em uma e falte na outra. Deve haver um comando para **reindexar** a base já existente. | P3 |
| **RF-11** | Deve existir um **conjunto de avaliação de recuperação** versionado no repositório, com **40 a 60 consultas sintéticas** (D4). Cada item tem um texto de chamado, a categoria (opcional) e os documentos considerados corretos. O conjunto mistura consultas com o termo literal do documento e **paráfrases sem esse termo**, em proporções parecidas. A **base de conhecimento de exemplo** deve ser ampliada para **15 a 20 documentos fictícios** cobrindo as 5 categorias, com códigos de erro, siglas e nomes de sistemas, incluindo pares de documentos parecidos entre si. | P1 medir |
| **RF-12** | Um comando de avaliação deve calcular, para cada modo de busca, **acerto nos k primeiros (hit@k, para k = 1, 3 e 5)**, **posição recíproca média do primeiro acerto (MRR)** e **latência** (média e p95). Deve emitir a comparação lado a lado baseline × nova busca em formato legível e em formato estruturado. | P1 medir |
| **RF-13** | Cada fonte devolvida à triagem continua com identificador do documento, título, trecho resumido e pontuação, **sem mudança no formato dos contratos** entre os serviços. | todas |
| **RF-14** | A **pontuação** de cada fonte continua significando a **similaridade por significado entre a consulta e o trecho**, na mesma escala de hoje, em qualquer modo de busca, inclusive para trechos que chegaram à lista só pela busca por termos. A pontuação **não** precisa acompanhar a ordem da lista, que segue a combinação ou a reordenação (D1). | P1 termos |

## 6. Requisitos não funcionais

| ID | Requisito |
|---|---|
| **RNF-01 — Latência** | No modo híbrido **sem** reordenação refinada, o p95 da recuperação deve ser **≤ 300 ms**. **Com** reordenação, **≤ 1,5 s**. A medição é feita pela avaliação do RF-12, na stack local via Docker, com a base de exemplo, excluindo o tempo de gerar o vetor da consulta em modo real (D3). |
| **RNF-02 — Custo** | A nova busca, **com ou sem reordenação**, não acrescenta nenhuma chamada paga nem envio de dados a terceiros por chamado (D2). O aumento de memória e de tamanho da imagem do serviço causado pela reordenação deve ser medido e documentado. |
| **RNF-03 — Determinismo** | Testes automatizados e a avaliação em modo simulado devem produzir **exatamente o mesmo resultado** em execuções repetidas, inclusive na ordem de itens empatados. |
| **RNF-04 — Modo sem chave (FAKE_LLM)** | Tudo funciona sem chave de API: busca híbrida, ingestão, reindexação e avaliação. A reordenação refinada fica **desligada** nesse modo. |
| **RNF-05 — Contratos** | Nenhuma mudança em eventos de fila, endpoints REST ou formato JSON trocado com o backend. |
| **RNF-06 — Segurança** | O texto do chamado usado na busca é tratado **só como dado**. Ele não pode alterar a sintaxe nem a lógica da consulta, e caracteres especiais não podem causar erro nem ampliar o resultado além dos filtros. Toda etapa da busca recebe o texto **já com PII mascarada**. |
| **RNF-07 — Observabilidade** | Cada recuperação registra o modo usado, a quantidade de resultados de cada etapa e a latência de cada etapa. O texto do chamado não vai para o log. |
| **RNF-08 — Testabilidade** | A lógica de combinação, filtros, degradação e métricas é testável **sem banco e sem rede**. Testes que exigem banco ficam identificados e separados da suíte padrão. |
| **RNF-09 — Reversibilidade** | Voltar ao comportamento atual exige **apenas** mudar a configuração do RF-09, sem reindexar nem perder dados. |

## 7. Critérios de aceitação

| ID | RF/RNF | Dado / Quando / Então |
|---|---|---|
| CA-01 | RF-01 | **Dado** um documento indexado que contém "erro 809" e outros documentos que não contêm o termo, **quando** um chamado menciona "erro 809" em modo híbrido, **então** esse documento aparece em 1º lugar. |
| CA-02 | RF-01 | **Dado** um documento que contém "conectar", **quando** o chamado diz "não conecta", **então** a busca por termos encontra o documento. |
| CA-03 | RF-01, RNF-06 | **Dado** um chamado só com caracteres especiais, aspas, operadores ou palavras sem valor de busca, **quando** a busca por termos é executada, **então** ela não gera erro e devolve uma lista (possivelmente vazia). |
| CA-04 | RF-03 | **Dado** um trecho retornado pelas duas buscas, **quando** os resultados são combinados, **então** ele aparece uma única vez, e a lista final nunca passa da quantidade configurada. |
| CA-05 | RF-03 | **Dado** um trecho bem posicionado nas duas buscas e outro bem posicionado em só uma, **quando** os resultados são combinados, **então** o primeiro fica à frente do segundo. |
| CA-06 | RF-04 | **Dado** que a busca por significado não retorna nada e a busca por termos retorna trechos, **quando** a recuperação híbrida é executada, **então** a lista final contém os trechos da busca por termos (e vice-versa). |
| CA-07 | RF-05 | **Dado** a reordenação desligada, **quando** a recuperação é executada, **então** a ordem final é idêntica à ordem da combinação. |
| CA-08 | RF-05 | **Dado** a reordenação ligada, **quando** a recuperação é executada, **então** a ordem final é a da reordenação, restrita aos trechos que vieram da combinação. |
| CA-09 | RF-06 | **Dado** a reordenação ligada e falhando ou excedendo o tempo limite, **quando** um chamado é triado, **então** a triagem termina normalmente com a ordem da combinação e um aviso fica registrado. |
| CA-10 | RF-07 | **Dado** um chamado classificado como `REDE_VPN`, **quando** ocorre a primeira recuperação, **então** só voltam trechos de `REDE_VPN`. **E dado** `OUTROS` ou uma consulta reescrita, **então** não há filtro de categoria. |
| CA-11 | RF-08 | **Dado** trechos com metadados diferentes e um filtro sobre um campo qualquer (ex.: `customer_id = "A"`), **quando** a recuperação é executada em qualquer modo, com ou sem reordenação, **então** nenhum trecho com valor diferente ou sem o campo é retornado. |
| CA-12 | RF-09, RNF-09 | **Dado** o modo configurado como "somente significado", **quando** a recuperação é executada, **então** o resultado é idêntico ao da implementação atual para a mesma base e consulta. |
| CA-13 | RF-10 | **Dado** um documento reingerido com conteúdo alterado, **quando** se busca por um termo que só existia na versão antiga, **então** o trecho antigo não é encontrado por nenhuma das buscas. |
| CA-14 | RF-10 | **Dado** uma base indexada antes desta mudança, **quando** o comando de reindexação é executado, **então** todos os trechos ficam encontráveis pelas duas buscas, e executá-lo de novo não duplica nada. |
| CA-15 | RF-11, RF-12 | **Dado** o conjunto de avaliação, **quando** o comando de avaliação é executado, **então** é exibida uma tabela com hit@k, MRR e latência (média/p95) para baseline e nova busca, e é gerado um arquivo estruturado com os mesmos números. |
| CA-16 | RF-12, RNF-03 | **Dado** o modo simulado, **quando** a avaliação é executada duas vezes, **então** as métricas de qualidade são idênticas. |
| CA-17 | RF-12 | **Dado** o conjunto de avaliação em modo simulado, **quando** baseline e busca híbrida são comparadas, **então** a híbrida tem hit@k (k = 1, 3, 5) e MRR **maiores ou iguais** aos do baseline e atinge **hit@5 ≥ 0,80**. **E dado** o modo real (embeddings de verdade), **quando** a avaliação opcional for executada, **então** a meta é **MRR ≥ 0,60** (D5, revisada na v3). |
| CA-18 | RF-13, RNF-05 | **Dado** um chamado triado em modo híbrido, **quando** o evento de resultado é publicado, **então** ele tem exatamente os mesmos campos e tipos de hoje, e o backend o aceita sem alteração. |
| CA-19 | RNF-04 | **Dado** `FAKE_LLM=true` e nenhuma chave de API, **quando** a stack sobe, a base é indexada e um chamado é criado, **então** a triagem completa em modo híbrido funciona, e a reordenação fica desligada mesmo se configurada como ligada. |
| CA-20 | RNF-07 | **Dado** uma recuperação executada, **quando** os logs são inspecionados, **então** constam o modo, as contagens e as latências por etapa, e o texto do chamado não aparece. |
| CA-21 | RF-14 | **Dado** um trecho que entrou na lista só pela busca por termos, **quando** a fonte é devolvida, **então** sua pontuação é a similaridade por significado entre consulta e trecho, calculada como no modo atual, e não um valor de ranking. |
| CA-22 | RF-14, RF-09 | **Dado** a mesma consulta, a mesma base e um trecho devolvido nos dois modos, **quando** se compara a pontuação desse trecho no modo "somente significado" e no híbrido, **então** os valores são iguais. |
| CA-23 | RNF-01 | **Dado** a avaliação executada na stack local, **quando** se lê a latência do modo híbrido, **então** o p95 é ≤ 300 ms sem reordenação e ≤ 1,5 s com ela. |
| CA-24 | RF-11 | **Dado** o conjunto de avaliação, **quando** ele é inspecionado, **então** tem de 40 a 60 consultas, cobre as 5 categorias e cada consulta aponta para ao menos um documento existente na base. |

## 8. Fora de escopo

- **Aplicar** permissão por cliente ou equipe. Esta spec só garante que a busca aceita e respeita filtros genéricos (RF-08). Popular esses metadados e passá-los a partir do chamado é outra spec, porque mexe no contrato com o backend.
- Mudanças nas etapas de avaliação de trechos (`grade`), rascunho, verificação e reescrita.
- Mudanças no frontend ou no backend Java. Com a D1, o rótulo "similaridade" da tela continua correto.
- Reordenação por serviço externo pago (D2). Se for desejada, será outra spec, com análise de custo e de privacidade.
- Métricas de qualidade da **resposta gerada** (fidelidade, relevância, RAGAS e afins). Aqui medimos só a recuperação.
- Troca do modelo de embeddings ou da estratégia de divisão de documentos em trechos.
- Autenticação, Outbox, Flyway e as demais limitações listadas no README.

## 9. Riscos

| Risco | Impacto | Mitigação esperada |
|---|---|---|
| A base de exemplo tem **3 documentos**. Com isso, hit@k é trivialmente 100% e as métricas não diferenciam os modos. | Avaliação sem valor | Ampliar a base e o conjunto de avaliação (RF-11, D4). |
| No modo simulado a busca por significado é aleatória, então o baseline simulado fica artificialmente fraco. | Ganho superestimado | Metas absolutas além da comparação (CA-17). Documentar no relatório. Execução opcional em modo real, se houver chave (D5). |
| Dados sintéticos escritos por quem implementa a busca superestimam a qualidade real. | Falsa confiança | Metade das consultas em paráfrase. Substituir ou complementar com chamados reais anonimizados quando existirem. |
| Conjunto de avaliação escrito pela própria equipe tende a favorecer termos exatos. | Viés a favor da busca por termos | Incluir consultas parafraseadas, sem o termo literal do documento. |
| A pontuação exibida deixa de refletir a ordem das fontes: uma fonte em 1º lugar pode ter "similaridade" menor que a 2ª. | Atendente estranha a ordem | Aceito conscientemente (D1). Documentar no README. Revisar o rótulo numa spec de UI, se incomodar. |
| A reordenação local aumenta latência, memória e tamanho da imagem. | Desempenho | Desligada por padrão, com tempo limite e degradação (RF-06). Medição no relatório (RNF-02). |
| A reindexação de uma base grande fica lenta ou deixa a base inconsistente durante a execução. | Indisponibilidade parcial | Comando idempotente (CA-14). Estratégia detalhada no plano. |
| A busca por termos em português lida mal com siglas, códigos alfanuméricos e erros de digitação. | Recall menor que o esperado | Casos específicos no conjunto de avaliação (CA-01, CA-02). |

## 10. Decisões

As perguntas Q1–Q5 do rascunho v1 foram resolvidas com os padrões abaixo, propostos pelo engenheiro e
**sujeitos à confirmação na aprovação desta spec**. Trocar qualquer um deles exige atualizar os
RF/RNF/CA referenciados.

| ID | Pergunta | Decisão | Por quê | Afeta |
|---|---|---|---|---|
| **D1** | O que a pontuação exibida ao atendente representa? | Continua sendo a **similaridade por significado** entre consulta e trecho, na mesma escala de hoje. A ordem da lista vem da combinação ou da reordenação. | Mantém o rótulo "similaridade" verdadeiro e evita mudar contrato, backend e frontend. | RF-14, CA-21, CA-22 |
| **D2** | A reordenação pode usar um serviço externo pago? | **Não.** A reordenação roda localmente no serviço de IA, sem custo por chamado e sem enviar dados a terceiros. | Opção mais conservadora para custo e privacidade (princípios 3 e 4 da constituição). | RF-05, RNF-02, RNF-06 |
| **D3** | Quais são as metas de latência? | p95 ≤ **300 ms** sem reordenação e ≤ **1,5 s** com reordenação, medidos localmente. | A busca por termos e a combinação são baratas. A reordenação local em CPU é o custo dominante. | RNF-01, CA-23 |
| **D4** | De onde vêm a base e o conjunto de avaliação? | Base de exemplo ampliada para **15–20 documentos fictícios** e **40–60 consultas sintéticas**, cerca de metade em paráfrase. | Não há chamados reais anonimizados disponíveis, e com 3 documentos a avaliação não diferencia os modos. | RF-11, CA-24 |
| **D5** | Qual é o critério de aceite e qual o modo padrão? | A avaliação de aceite roda em **modo simulado** (determinística, sem chave), exigindo híbrida ≥ baseline em todas as métricas **e** hit@5 ≥ 0,80. A meta **MRR ≥ 0,60** vale só para o **modo real**, cuja execução é **opcional e manual**, com resultado registrado se houver chave. *(v3: no modo simulado a similaridade por significado é ruído, por hash, e rebaixa o MRR da combinação. Medido: híbrida 0,424, só termos 0,787, baseline 0,141. Ajustar pesos só para esse modo foi descartado.)* O modo **híbrido vira o padrão** e o modo "somente significado" fica disponível para reversão. Reordenação desligada por padrão. | Comparação relativa contra um baseline aleatório é fraca, então metas absolutas tornam o aceite significativo. | RF-09, RF-05, CA-17 |

Não restam itens [PRECISA ESCLARECER].
