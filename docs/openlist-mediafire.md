# Piloto privado: OpenList e MediaFire

Este piloto só testa a conexão e o download direto. Ele não altera o Render,
o banco, os posts existentes nem a conta MediaFire. Nenhum job é iniciado
automaticamente, e o piloto ainda não envia arquivos nem publica posts.

## Onde rodar

- No PC, basta rodar o OpenList e o diagnóstico no mesmo computador. Não é
  preciso contratar VPS. O serviço para quando o computador estiver desligado.
- Para uma checagem contínua, use um host sempre ligado, por exemplo uma VPS
  existente se houver recursos disponíveis. Para o piloto, mantenha a porta
  local; não exponha o painel, a conta administrativa ou arquivos publicamente.
  Rode o diagnóstico ao lado do OpenList; o Render não consegue acessar o
  localhost de outro host. Uma conexão entre hosts exige configuração separada.

[Instalação oficial](https://doc.oplist.org/guide/install/docker) ·
[Driver MediaFire](https://doc.oplist.org/guide/drivers/mediafire)

No OpenList, monte o MediaFire e use uma pasta de teste isolada. Suba pela
interface um arquivo pequeno com conteúdo, por exemplo um ZIP que você possa
redistribuir. Para verificar o link direto puro, use uma montagem de teste sem
proxy web do OpenList. Não mude uma montagem existente só para o teste.
Use uma credencial do OpenList com permissão somente de leitura e escopo
limitado à montagem de teste, se disponível. Não use o token de administrador.
Nunca cole credenciais no chat, commit ou relatório. O token configurado aqui
é do OpenList, não o cookie ou a senha do MediaFire.

## Diagnóstico

Configurar no ambiente de execução (não no repositório):

| Variável | Exemplo ou finalidade |
| --- | --- |
| `OPENLIST_MEDIAFIRE_URL` | `http://127.0.0.1:5244` no mesmo host; somente HTTPS fora do loopback |
| `OPENLIST_MEDIAFIRE_TOKEN` | Credencial privada do OpenList |
| `OPENLIST_MEDIAFIRE_TEST_FILE` | `/mediafire/teste/arquivo.zip` |

Execute `python -m jobs.check_openlist_mediafire`. O diagnóstico atualiza a
listagem sem cache, confirma o provedor e testa o link do MediaFire com um
pedido de um byte, sem encaminhar o token do OpenList. Links de proxy,
páginas HTML e destinos externos ao MediaFire não contam como sucesso.
O processo reporta apenas um JSON com o resultado e não exibe URLs ou chaves.

- Código 0: o teste recebeu bytes do arquivo direto via HTTPS.
- Código 1: acesso rejeitado, mídia indisponível, sessão identificada como
  expirada ou outra falha. `openlist_storage_error` é genérico e não comprova
  que a sessão caiu.
- Código 2: falta configuração.

A próxima etapa é validar com a conta real, testar upload e duplicatas em
uma pasta de teste e decidir como o catálogo resolve uma referência do
arquivo sem persistir uma URL temporária. Só depois faz sentido ligar
publicação e alertas. Um alerta deve exigir falhas consecutivas e informar
recuperação, evitando mensagens repetidas durante a mesma indisponibilidade.


## Entrega privada (desativada por padrão)

O suporte de entrega para registros futuros com provedor privado
`openlist_mediafire` resolve o caminho salvo em `provider_file_id` apenas
quando o cliente autorizado pede o arquivo. O servidor faz streaming HTTPS
e nunca redireciona para o MediaFire nem envia seu link assinado ao visitante.
A alteração não migra registros antigos e não cadastra posts nem arquivos.
Não ligue em produção antes de validar o link a partir do servidor do site.

A configuração adicional é `OPENLIST_MEDIAFIRE_DELIVERY_ENABLED=true` e
`OPENLIST_MEDIAFIRE_ROOT=/mediafire/catalogo` (exemplo), mais a URL e o token
privado do OpenList. Todo caminho persistido precisa estar abaixo dessa
raiz. Mantenha a flag ausente até o teste autenticado e não altere a política
de rede do OpenList para expor seu painel administrativo.
