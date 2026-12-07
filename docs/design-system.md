# Mundo da Informática — Design system

## Diretrizes
- Não introduzir Bootstrap ou outro reset global. Preservar as paletas configuráveis, tipografia, tema escuro e CSS existentes.
- `static/css/design-system.css` contém tokens de espaçamento, raio, foco, tamanho de toque, superfície e primitivas compartilhadas. A base pública e a administrativa carregam esse arquivo como recurso persistente.
- Utilizar `.mdi-dialog` para novos diálogos nativos; parametrizar largura, borda e raio com as propriedades `--mdi-dialog-*`. Manter `aria-labelledby`, foco de retorno, cancelamento por Escape e ações explícitas.
- Utilizar `components/public_post_card.html` para cards públicos renderizados no servidor e `MdiPostCard.build(post, authenticated, mode)` para cards das APIs. Modos: home (descrição curta 160), all (220), category (descrição completa). Conservar classes de downloads, favoritos, miniatura e indicadores de tipos. Manter os dois renderizadores em paridade.
- Priorizar componentes locais e classes específicas em vez de estilos inline ou seletores globais abrangentes. Usar o mobile-responsive.css existente para as adaptações de layout; preservar breakpoints de navegação (1100px), admin (991px) e celular (767px). Outros breakpoints existentes devem ser migrados somente após comparação visual.

## JavaScript
- A navegação dinâmica preserva o documento e substitui o conteúdo da rota. Scripts globais persistem; inicializações por página devem ser idempotentes por elemento, não por variável global.
- Usar os eventos existentes pageLoaded/contentLoaded para montar novos elementos. Não remover indiscriminadamente marcadores de inicialização de componentes persistentes. Limpar listeners e timers de elementos desconectados.
- Favorecer delegação de eventos; não recriar singletons (ex.: FavoriteManager) em toda navegação.
- Não modificar operações de pagamento, autenticação, autorização ou downloads para fins de estilização.
- Cobrir alterações com Playwright: carregamento direto e dinâmico, paginação, telas estreitas e desktop, cancelamento de modais e estados visuais. Não efetuar operações reais de escrita nos testes de interface.

## Escopo desta etapa
Cards do catálogo, diálogos de pesquisa e comentários, tokens comuns e inicialização de planos/favoritos/pesquisa. Os componentes legados restantes (formulários, tabelas, outras modais e CSS de páginas específicas) ainda devem ser migrados incrementalmente, evitando mudanças cosméticas em massa.
