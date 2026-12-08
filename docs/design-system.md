# Mundo da Informática — Design system

## Diretrizes
- Não introduzir Bootstrap ou outro reset global. Preservar as paletas configuráveis, tipografia, tema escuro e CSS existentes.
- `static/css/design-system.css` contém tokens de espaçamento, raio, foco, tamanho de toque, superfície e primitivas compartilhadas. A base pública e a administrativa carregam esse arquivo como recurso persistente.
- Utilizar `.mdi-dialog` para novos diálogos nativos; parametrizar largura, borda e raio com as propriedades `--mdi-dialog-*`. Manter `aria-labelledby`, foco de retorno, cancelamento por Escape e ações explícitas.
- Utilizar `components/public_post_card.html` para cards públicos renderizados no servidor e `MdiPostCard.build(post, authenticated, mode)` para cards das APIs. Modos: home (descrição curta 160), all (220), category (descrição completa). As listagens públicas (início, categorias, subcategorias, /posts, busca e "carregar mais") usam o modo home para que os cards sejam idênticos em todas as páginas; all e category ficam disponíveis para usos específicos. O texto da descrição sai de `html_to_card_text` (filtro `card_text`) no servidor e da função equivalente no JS, que trocam tags de bloco e `<br>` por espaço para não juntar palavras. Conservar classes de downloads, favoritos, miniatura e indicadores de tipos. Manter os dois renderizadores em paridade.
- Priorizar componentes locais e classes específicas em vez de estilos inline ou seletores globais abrangentes. Usar design-system.css para responsividade dos componentes compartilhados; mobile-responsive.css fica responsável pela composição das páginas e navegação; preservar breakpoints de navegação (1100px), admin (991px) e celular (767px). Outros breakpoints existentes devem ser migrados somente após comparação visual.

## JavaScript
- A navegação dinâmica preserva o documento e substitui o conteúdo da rota. Scripts globais persistem; inicializações por página devem ser idempotentes por elemento, não por variável global.
- Usar os eventos existentes pageLoaded/contentLoaded para montar novos elementos. Não remover indiscriminadamente marcadores de inicialização de componentes persistentes. Limpar listeners e timers de elementos desconectados.
- Favorecer delegação de eventos; não recriar singletons (ex.: FavoriteManager) em toda navegação.
- Não modificar operações de pagamento, autenticação, autorização ou downloads para fins de estilização.
- Cobrir alterações com Playwright: carregamento direto e dinâmico, paginação, telas estreitas e desktop, cancelamento de modais e estados visuais. Não efetuar operações reais de escrita nos testes de interface.

## Componentes e integração
- Os estilos comuns de formulários, botões, tabelas, paginação, dropdowns e modais usam tokens do design system e regras responsivas compartilhadas. Os seletores existentes permanecem compatíveis com os templates e scripts.
- `MdiConfirm.bind(dialog).show(options)` controla confirmações administrativas; `showAdminConfirm(options)` usa o diálogo global. Usar `data-mdi-confirm-message` e `data-mdi-confirm-title` em formulários destrutivos que usam envio tradicional. A ação só continua após confirmação explícita.
- `showSiteConfirm` permanece como API pública para os diálogos existentes; não usar confirm() para ações da interface.
- CSS especializado de páginas (como gráficos, checkout, editores e navegação) permanece em módulos próprios. Não substituir regras de negócio nem layouts específicos por regras genéricas.
