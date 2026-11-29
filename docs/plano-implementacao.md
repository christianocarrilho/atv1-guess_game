# Plano de implementação do Guess Game com Docker Compose

A atividade da Unidade 1 pede que o jogo do professor seja executado com Flask, PostgreSQL e NGINX. O NGINX deve servir o frontend React e balancear as chamadas entre múltiplas instâncias do Flask. A entrega é a URL do repositório no GitHub. O professor deve conseguir seguir o README, subir o ambiente e jogar pela URL ali indicada. O enunciado atribui nota zero a entregas que não funcionam e prevê penalização por alterações no código-fonte do jogo. [Enunciado da atividade](Trabalho_Pratico_Unidade1_Docker.pdf)

## Decisões de implementação

### Usar o GitHub do professor como origem do código

Os dois Dockerfiles ficarão no repositório da atividade. O Compose fornecerá o código original aos builds por meio de um contexto Git em `build.additional_contexts`, com a URL do repositório `fams/guess_game` e o SHA completo de um commit. O Dockerfile do backend copiará os arquivos de que o Flask precisa. O do frontend usará o diretório `frontend/`. Os dois builds partirão da mesma revisão na entrega inicial. [Jogo original](https://github.com/fams/guess_game) · [Configuração de build do Compose](https://docs.docker.com/reference/compose-file/build/#additional_contexts)

Essa escolha mantém o repositório da atividade concentrado no empacotamento e na orquestração, preserva o código original e evita que mudanças futuras no branch do professor entrem automaticamente no build. O SHA será compartilhado pela variável `GAME_REF` do Compose, com valor fixo no repositório da entrega. O README registrará a revisão testada, a necessidade de acesso ao GitHub durante o build e a versão do Docker Compose usada na validação.

O **commit** identifica o código usado para construir a imagem. A **tag da imagem** identifica a versão que o Compose executa. A revisão do jogo só será trocada quando houver uma decisão de incorporar mudanças do original.

### Iniciar o jogo com quatro containers

| Componente | Configuração planejada | Motivo |
| --- | --- | --- |
| Backend Flask | Um serviço `backend` com duas réplicas por padrão e imagem construída com Python 3.12 | Duas é a quantidade mínima para demonstrar o balanceamento exigido. |
| Frontend React e NGINX | Um container NGINX com os arquivos compilados do React em uma etapa de build com Node 18 | O mesmo NGINX entrega a interface e encaminha as chamadas à API, conforme o enunciado. |
| PostgreSQL | Um container da imagem oficial, com tag explícita e volume nomeado para os dados | As instâncias Flask compartilham os dados do jogo. O volume preserva esses dados após a recriação do container. |

A rede do Compose permitirá que os containers se encontrem pelos nomes dos serviços. A porta publicada no host será a do NGINX. A porta escolhida e a URL resultante serão confirmadas na execução e registradas no README.

## Sequência de implementação

1. **Inspecionar e fixar a revisão do jogo.** Confirmar, no commit escolhido, os arquivos de dependências, o comando que inicia o Flask, as variáveis de conexão com PostgreSQL, a rotina existente de inicialização do banco e as rotas usadas pelo frontend. Partir do SHA candidato `2c159435e19104f7453e2e6001373ba891487de1` e provar o acesso ao contexto Git remoto com um build mínimo que use `COPY --from=game`. Conferir no código desse mesmo commit como o React usa `REACT_APP_BACKEND_URL` e quais caminhos precisam chegar ao Flask.
2. **Construir a imagem do backend.** Criar `Dockerfile.backend` com Python 3.12, instalar as dependências declaradas e definir `FLASK_APP=run.py` e executar `flask run --host=0.0.0.0 --port=5000`. O script original de inicialização fixa o host do banco em `localhost`. O comando direto permite usar o nome do serviço PostgreSQL fornecido pelo Compose. Configurar o PostgreSQL pelas variáveis `FLASK_DB_*` já usadas pelo jogo, com o nome do serviço como host e parâmetros coerentes com os do banco.
3. **Construir a imagem do frontend.** Criar `Dockerfile.frontend` em duas etapas. Compilar o React com Node 18 passando `REACT_APP_BACKEND_URL=/api` como argumento de build. O React incorpora esse valor ao JavaScript, e o navegador usa a mesma origem que serviu a interface. Copiar o resultado do build e a configuração do proxy para a imagem final do NGINX. Validar os caminhos da interface e da API com as rotas reais do jogo.
4. **Configurar o NGINX.** Servir o frontend e encaminhar as chamadas da API a um grupo com as duas instâncias Flask, usando round-robin. Encaminhar `location /api/` com `proxy_pass http://flask/;` para retirar o prefixo antes de chegar ao Flask. Servir as rotas do React com `try_files $uri /index.html;`. Usar a descoberta por DNS descrita na seção seguinte para acompanhar os endereços das réplicas recriadas durante uma atualização.
5. **Montar o `docker-compose.yml`.** Declarar o PostgreSQL com volume nomeado no caminho de dados da versão escolhida, o serviço `backend` com `scale: 2` e o NGINX com a porta publicada. Deixar que o Compose atribua os nomes dos containers e compartilhe a configuração de imagem e banco entre as réplicas. Aplicar política de reinício automático aos serviços. Aguardar que o PostgreSQL aceite conexões antes de iniciar o backend e validar a partida com um volume vazio, inclusive a criação concorrente da tabela pelas duas réplicas. Registrar o comportamento observado e verificar se a política de reinício recupera uma eventual falha de partida.
6. **Testar, documentar e preparar a entrega.** Validar os fluxos da seção abaixo. Preencher o README com os nomes, tags, comandos e URL conferidos durante os testes. Ignorar `.DS_Store` e conferir os arquivos de entrega com `git check-ignore`. Verificar se o Compose, os dois Dockerfiles, a configuração do NGINX e o README aparecem no repositório do GitHub.

## Descoberta de réplicas no NGINX

O Compose terá um único serviço `backend`, com duas réplicas por padrão. Cada réplica escutará na mesma porta interna e usará o mesmo banco. O Compose atribuirá os nomes dos containers e somente o NGINX publicará porta no host.

O NGINX consultará o DNS interno do Docker em `127.0.0.11`. Na rede compartilhada, o nome `backend` fornece os endereços das réplicas. O upstream usará `resolve` e uma zona de memória compartilhada para atualizar o grupo quando os endereços mudarem, mantendo o round-robin. Fixaremos uma tag do NGINX de versão 1.27.3 ou posterior, que oferece esse recurso na versão de código aberto. Exemplo de upstream, considerando Flask na porta interna 5000:

```nginx
upstream flask {
    zone flask 64k;
    resolver 127.0.0.11 valid=5s;
    server backend:5000 resolve;
}
```

[DNS interno do Docker](https://docs.docker.com/engine/network/#dns-services) · [Upstreams e resolução dinâmica no NGINX](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#resolve)

### Escala em execução como operação opcional

Com o ambiente em execução, aumentar de duas para três réplicas sem substituir as que já estão rodando:

```sh
docker compose up -d --no-deps --no-recreate --no-build --scale backend=3 backend
```

O valor `3` é o total desejado. O Compose inicia a réplica adicional. O NGINX a incorpora após atualizar a resolução DNS, sem recarregar a configuração. O ajuste pela linha de comando vale para essa execução do Compose. Para adotar três réplicas como padrão nas próximas subidas, atualizar `scale` no arquivo. [Comando docker compose up](https://docs.docker.com/reference/cli/docker/compose/up/)

A entrada no DNS indica que o container está na rede. A prontidão do Flask depende da inicialização da aplicação e da conexão com o banco, então pode haver uma janela de falha em requisições enviadas à réplica recém-adicionada. Ao exercitar essa operação opcional, testar a expansão com tráfego em curso, conferindo os IDs das duas réplicas existentes, a continuidade do jogo e as chamadas recebidas pela terceira. A expansão é uma operação distinta da troca de imagem, que recria as réplicas afetadas.

Para reduzir de três para duas réplicas, usar o mesmo comando com `--scale backend=2`. O Compose encerra a réplica excedente e conserva as restantes. O NGINX atualiza o grupo na próxima resolução DNS. Uma requisição em andamento na réplica removida pode ser interrompida. Validar a redução com tráfego em curso e conferir que o proxy deixa de encaminhar chamadas para o endereço removido.

## Health checks e recuperação

| Componente | Checagem planejada | O que confirma |
| --- | --- | --- |
| Flask | Executar `GET http://127.0.0.1:5000/health` dentro de cada réplica, com a biblioteca padrão do Python e um timeout curto. Esperar HTTP 200. | A rota já existe no jogo original e retorna `{"status":"ok"}`. Na inicialização com PostgreSQL, o Flask conecta ao banco e inicializa a tabela antes de disponibilizar a rota. Em execução, o handler responde sem consultar o banco. |
| PostgreSQL | Executar `pg_isready -h 127.0.0.1` no container. Configurar o backend com `depends_on` e `condition: service_healthy` na subida inicial. | O servidor está aceitando conexões TCP. O fluxo funcional do jogo valida credenciais, schema, leitura e escrita. |
| NGINX e frontend | Fazer um GET na URL pública do frontend durante a validação. | O NGINX serve a página. Criar um jogo e fazer uma tentativa pela interface valida também o proxy, o backend e o banco. |

[Código da rota de saúde](https://github.com/fams/guess_game/blob/main/guess/__init__.py) · [Repositório PostgreSQL do jogo](https://github.com/fams/guess_game/blob/main/repository/postgres.py) · [pg_isready](https://www.postgresql.org/docs/current/app-pg-isready.html) · [Dependências no Compose](https://docs.docker.com/compose/how-tos/startup-order/)

O health check do Flask torna o estado de cada réplica visível no Docker. O NGINX continua descobrindo endereços pelo DNS, que é independente do estado `healthy`. Usar a detecção passiva do NGINX para lidar com falhas de conexão e preservar o comportamento padrão de evitar reenvio de um POST já encaminhado. A política de reinício age quando o processo principal sai. Testar a recuperação do jogo após reiniciar o PostgreSQL, pois o backend original mantém uma conexão aberta por instância. Se a conexão antiga ficar inválida, validar a recuperação reiniciando o serviço Flask e documentar a operação. [Comportamento do proxy em falhas](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_next_upstream)

## Estratégia de atualização

O Compose usará uma referência de imagem configurável por componente. As duas instâncias Flask compartilharão a mesma referência. O frontend compilado e a configuração do NGINX serão versionados juntos na imagem do frontend.

**Para preparar uma versão do jogo**, selecionar o commit que entrará no build, construir as imagens afetadas com novas tags e validar a integração. A mudança de commit pertence a essa etapa. Para backend e frontend, definir a nova tag e executar `docker compose build <serviço>`. A imagem gerada fica disponível localmente para aplicar a nova tag. Para PostgreSQL, obter a imagem oficial da versão escolhida com `docker compose pull postgres`.

**Para aplicar uma versão disponível**, trocar apenas a tag do componente e pedir ao Compose que recrie os serviços correspondentes usando a imagem pronta. O README deverá mostrar a preparação e a aplicação como procedimentos distintos. Os comandos abaixo são exemplos planejados, sujeitos à validação com os nomes e tags finais.

| Componente | Exemplo de aplicação | Verificação |
| --- | --- | --- |
| Backend Flask | Trocar a tag do serviço, por exemplo de `1.0.0` para `1.1.0`, e executar `docker compose up -d --no-build --no-deps backend` | Conferir a tag nas duas instâncias, confirmar que o NGINX encaminha chamadas a ambas e criar e consultar um jogo. |
| Frontend React e NGINX | Trocar a tag da imagem do frontend e executar `docker compose up -d --no-build --no-deps nginx` | Abrir a interface pela URL documentada e repetir o fluxo de criação e tentativa. |
| PostgreSQL | Selecionar uma tag compatível com os dados persistidos, obter a imagem e executar `docker compose up -d --no-build --no-deps postgres`, mantendo o volume | Consultar pelo ID um jogo criado antes da alteração. Uma mudança de versão principal pode exigir migração dos dados, portanto o exemplo de troca direta usará versões compatíveis com o mesmo volume. |

## Validação antes da entrega

| Critério | Teste de aceitação |
| --- | --- |
| Funcionamento a partir de um clone limpo | Executar os comandos do README em um ambiente Docker sem imagens locais do projeto. Abrir a URL indicada, criar um jogo, guardar o ID e fazer uma tentativa pelo frontend. |
| Balanceamento | Confirmar pelos logs que o NGINX enviou chamadas às duas instâncias Flask. Verificar que um jogo criado por uma instância pode ser consultado pela outra. |
| Reinício automático | Provocar a saída do processo principal e confirmar que o Docker reinicia o container pela política configurada. Repetir a operação do jogo após a recuperação. |
| Expansão e redução opcionais | Com o jogo em uso, subir de duas para três réplicas e voltar a duas. Observar IDs, estado de saúde, logs e eventuais erros durante a transição. |
| Persistência | Criar um jogo, recriar o container do PostgreSQL conservando o volume e consultar o jogo pelo mesmo ID. |
| Atualização independente | Aplicar uma nova tag por vez, conferir as imagens dos containers e repetir o fluxo do jogo após cada troca. Na atualização do Flask, conferir também o encaminhamento às instâncias recriadas. Se o ambiente estiver com escala diferente do padrão, passar o total desejado com `--scale backend=N` na atualização. |
| Documentação e escopo | Seguir o README do início ao fim, conferir os arquivos publicados no GitHub e verificar que os builds usam a revisão original do jogo. |

## Conteúdo do README

1. **Pré-requisitos e origem do jogo.** Versão do Docker Compose validada, acesso ao GitHub e commit original usado no build.
2. **Instalação e execução.** Comandos testados a partir de um clone limpo, incluindo a cópia de `.env.example` para `.env`, `docker compose up -d --build` e a URL exata para abrir o jogo.
3. **Uso.** Como criar um jogo, guardar o ID e fazer uma tentativa pela interface.
4. **Decisões de design e escala.** Serviços, rede, duas réplicas Flask por padrão, descoberta por DNS, round-robin, política de reinício e volume persistente. Mostrar como consultar o estado de saúde e conferir o balanceamento. Os comandos de escala em execução podem aparecer como operação opcional, após validação.
5. **Atualização dos componentes.** Como gerar uma nova imagem, como trocar a tag de cada componente e como verificar a atualização. Usar a troca de tag do backend como exemplo completo e registrar a condição de compatibilidade do volume na atualização do PostgreSQL.

## Issues para implementação

| Issue | Escopo | Critério de aceite | Depende de |
| --- | --- | --- | --- |
| 1. Fixar e conferir a revisão do jogo | Escolher o SHA completo, conferir as rotas no código e o uso da URL da API no React. Verificar também o comando de início, a rota de saúde e a configuração de banco. | SHA registrado, build mínimo por contexto remoto bem-sucedido e contratos de build e execução conferidos no código dessa revisão. Qualquer divergência entre o README original e o código fica registrada antes de configurar o proxy. | — |
| 2. Subir o Flask com PostgreSQL | Criar o Dockerfile do backend, o contexto Git fixado, o volume do banco, a configuração de conexão e os health checks. Validar a subida inicial com duas réplicas e banco vazio. | As duas réplicas ficam saudáveis, a primeira subida inicializa a tabela e um jogo criado em uma réplica pode ser consultado pela outra. | 1 |
| 3. Servir o React e encaminhar a API pelo NGINX | Criar o Dockerfile do frontend e a configuração do NGINX com prefixo `/api`, fallback para as rotas do React, descoberta por DNS e round-robin. Publicar a porta de entrada no Compose. | A URL abre a interface, o fluxo de criar jogo e fazer uma tentativa funciona pelo navegador e os logs mostram chamadas nas duas réplicas. | 1 e 2 |
| 4. Validar reinício e persistência | Exercitar a saída do processo principal e a recriação do banco com o mesmo volume. | Confirmar o reinício automático, consultar o jogo persistido e verificar a recuperação das conexões do Flask após o retorno do banco. | 3 |
| 5. Validar a troca independente de imagens | Configurar as tags do backend, do frontend com NGINX e do PostgreSQL. Testar uma troca por componente, usando versões compatíveis com o volume no caso do banco. | Cada troca aplica a nova imagem ao componente correspondente e o fluxo do jogo volta a funcionar. A validação do banco confirma acesso a um jogo criado antes da troca. | 3 |
| 6. Documentar e reproduzir a entrega | Completar o README com os comandos verificados, a URL, as decisões de design e os procedimentos de atualização. Conferir arquivos rastreados e validar o fluxo a partir de um clone limpo. | O roteiro do README é suficiente para construir, subir e usar o jogo. Os dois Dockerfiles, o Compose, a configuração do NGINX e o README estão presentes no repositório de entrega. | 4 e 5 |

A primeira validação técnica é a revisão do jogo. A disponibilidade da rota de saúde, o contrato das rotas da API e a inicialização simultânea com banco vazio devem ser confirmados antes de tomar o primeiro teste integrado como referência. A porta pública e as tags concretas serão escolhidas nas issues correspondentes.
