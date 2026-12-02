# Guess Game com Docker Compose

Na raiz do repositório, execute:

```sh
docker compose up -d --build --wait
```

O `docker-compose.yml` já traz as versões padrão. A `.env` é opcional e só é necessária para trocar versões, como descrito em [Atualizar os componentes](#atualizar-os-componentes). Para criá-la, copie o modelo com `cp .env.example .env`.

Abra [http://localhost:8080](http://localhost:8080). O NGINX registra essa URL na inicialização. Como o comando acima usa `-d`, consulte o registro com `docker compose logs nginx` ou use `./scripts/game.sh start` para ver a URL ao final da subida.

## Pré-requisitos

Use o Docker Engine com BuildKit e o plugin Docker Compose, com suporte a `additional_contexts`. A implementação foi testada com Docker Engine 29.9.3 e Docker Compose 5.7.1. Confira a instalação com `docker compose version`. A construção inicial requer acesso ao GitHub, ao registro de imagens base e aos repositórios de dependências Python e Node. A porta local 8080 deve estar livre.

O `docker-compose.yml` fixa por padrão a revisão original em `GAME_REF` e as tags das imagens. A `.env` local, criada a partir do modelo `.env.example`, fica fora do Git e sobrescreve esses valores. O Docker busca o código diretamente no repositório do professor durante o build. O commit da entrega é `2c159435e19104f7453e2e6001373ba891487de1`. [Jogo original](https://github.com/fams/guess_game)

## Como jogar

Abra a opção de criar jogo, informe uma palavra ou frase secreta e guarde o ID gerado. Na opção de adivinhar, informe esse ID e envie uma tentativa.

Use `docker compose ps` para consultar o estado dos containers, `docker compose logs backend` para acompanhar as duas réplicas e `docker compose down` para encerrar o ambiente preservando o volume do banco.

## Teste de integração

Com o ambiente em execução, rode a partir da raiz do repositório:

```sh
docker compose exec -T backend python - http://nginx < tests/smoke.py
```

O teste usa o Python do container e acessa o NGINX pela rede do Compose. Ele verifica a página e as rotas do React, o `/api/health` e o fluxo de criar um jogo, errar e acertar uma tentativa. Cada execução grava um jogo de teste no PostgreSQL. Para testar pela porta publicada no host, execute `python3 tests/smoke.py`.

## Arquitetura

- O Compose inicia duas réplicas Flask com a mesma imagem Python 3.12. Ambas se conectam ao serviço `postgres` pela rede interna.
- O frontend é compilado com Node 18. A imagem final contém o React compilado e o NGINX. O navegador usa o prefixo `/api`, que o NGINX remove antes de encaminhar a chamada ao Flask. O NGINX resolve o nome `backend` pelo DNS interno do Docker e distribui as chamadas em round-robin. A resolução dinâmica acompanha os endereços novos quando as réplicas são recriadas.
- Os serviços compartilham a rede padrão criada pelo Compose para o projeto. Nela, cada container encontra os outros pelo nome do serviço, como `postgres` e `backend`, por meio do DNS interno do Docker. Uma rede única basta para três serviços que precisam se comunicar entre si.
- A única porta publicada é a do NGINX, acessível localmente. O PostgreSQL usa o volume nomeado `postgres_data`. As credenciais definidas no Compose são para o ambiente local da atividade.
- O Compose espera o PostgreSQL aceitar conexões e o backend ficar saudável na subida inicial. A política `unless-stopped` reinicia os containers quando o processo principal sai. O estado de saúde é visível em `docker compose ps`.
- O health check do backend é o script `healthcheck/backend.py`, copiado para a imagem. Ele verifica a rota `/health` do jogo e também se o PostgreSQL reiniciou depois do Flask. A seção [Resiliência e recuperação de falhas](#resiliência-e-recuperação-de-falhas) explica o motivo.

## Atualizar os componentes

As imagens têm tags independentes. Para preparar uma nova versão do backend, crie a `.env` a partir do `.env.example`, se ainda não existir, defina uma nova tag, por exemplo `BACKEND_TAG=1.1.0`, e construa a imagem localmente:

```sh
docker compose build backend
```

Para incorporar uma revisão do jogo, selecione o SHA completo em `GAME_REF` antes de construir as imagens afetadas. O SHA seleciona o código do build. A tag seleciona a imagem que será executada.

Com a nova imagem disponível, aplique a tag configurada:

```sh
docker compose up -d --no-build --no-deps --wait backend
docker compose images backend
```

As duas réplicas passam a usar a tag escolhida. Crie um jogo e faça uma tentativa para verificar a atualização pelo NGINX.

- **Frontend e NGINX.** Altere `FRONTEND_TAG`, execute `docker compose build nginx` para preparar a imagem e aplique com `docker compose up -d --no-build --no-deps --wait nginx`. Abra o jogo pela mesma URL e repita o fluxo.
- **PostgreSQL.** Altere `POSTGRES_TAG` para uma versão compatível da mesma série principal, execute `docker compose pull postgres` e aplique com `docker compose up -d --no-build --no-deps --wait postgres`. O volume é reaproveitado. As réplicas Flask se reiniciam sozinhas para abrir novas conexões, conforme a seção [Resiliência e recuperação de falhas](#resiliência-e-recuperação-de-falhas). Depois consulte um jogo criado antes da troca. Mudanças de versão principal exigem um procedimento de migração dos dados.

## Resiliência e recuperação de falhas

### Falha e parada manual são situações diferentes

Uma **falha** é quando o processo principal de um container termina sem que ninguém tenha pedido: um erro na aplicação, um processo encerrado ou o PostgreSQL reiniciando. Toda falha é tratada automaticamente por dois mecanismos:

- A política `restart: unless-stopped`, presente nos três serviços do `docker-compose.yml`, faz o Docker iniciar o container de novo sempre que o processo principal termina.
- O health check do backend, descrito abaixo, faz o Flask se reiniciar quando o PostgreSQL reinicia, para que ele volte a ter uma conexão válida com o banco.

Uma **parada manual** é quando alguém pede ao Docker para parar o container, com `docker stop`, `docker kill` ou `docker compose stop`. O Docker trata isso como uma decisão do operador e, por projeto, não reinicia o container. É o significado de `unless-stopped`: reiniciar sempre, exceto quando o container foi parado de propósito. Para religar os serviços parados, execute:

```sh
docker compose up -d
```

Há duas formas de religar automaticamente um container parado à mão. Não as recomendamos, e por isso não foram usadas:

- **Um container vigia (autoheal) com acesso ao `docker.sock`.** Ele precisaria montar o socket do Docker, o que dá a esse container controle total sobre o Docker do host. É um risco de segurança, e seria um quarto serviço que o enunciado não pede.
- **Docker Swarm.** O Swarm recria serviços parados e reinicia containers que não estão saudáveis, mas muda a forma de executar o projeto. Seria preciso usar `docker swarm init` e `docker stack deploy` no lugar do `docker compose up` que o enunciado pede. Além disso, o Swarm não aceita `build` no arquivo e exigiria um registro de imagens.

### Como o backend se recupera quando o PostgreSQL reinicia

O jogo abre uma única conexão com o PostgreSQL quando o processo Flask inicia e não reconecta. Se o PostgreSQL reiniciar, essa conexão fica inválida e as rotas do jogo respondem 500, embora o Flask continue vivo e `/health` continue respondendo 200. Como o processo não termina, a política de reinício sozinha não age. Corrigir isso no Flask exigiria alterar o código do jogo, o que a atividade não permite.

Por isso a recuperação fica na infraestrutura, no script `healthcheck/backend.py`, que o `Dockerfile.backend` copia para a imagem. O Docker executa esse script a cada 5 segundos em cada réplica, e ele funciona assim:

1. Verifica a rota `/health`, que já existe no jogo.
2. Consulta no PostgreSQL o horário em que o servidor iniciou, com `pg_postmaster_start_time()`, e compara com o horário em que o processo Flask iniciou.
3. Se o banco iniciou depois do Flask, a conexão do Flask está inválida. O script encerra o Flask, o container termina, e a política `unless-stopped` o inicia de novo com uma conexão nova.
4. Se o banco estiver fora do ar, o script apenas marca a réplica como não saudável e não encerra nada. A réplica só é reiniciada quando o banco já voltou.

Nos testes, depois de o PostgreSQL ser encerrado, o jogo voltou a responder em cerca de 3 segundos, sem nenhum comando manual. As duas réplicas se reiniciaram sozinhas, e um jogo criado antes da falha continuou funcionando.

### Como demonstrar

Com o ambiente em execução, cada comando abaixo encerra o processo principal de um serviço de dentro do container, simulando uma falha:

```sh
# Backend: encerra o Flask de uma das réplicas
docker compose exec backend python -c "import os, signal; os.kill(1, signal.SIGINT)"

# NGINX
docker compose exec nginx kill 1

# PostgreSQL: as réplicas do backend também se reiniciam em seguida
docker compose exec postgres kill -INT 1
```

Em seguida, confira:

```sh
docker compose ps
docker inspect -f '{{.Name}} reinícios={{.RestartCount}}' $(docker compose ps -q)
```

Depois de alguns segundos, todos os serviços aparecem como `Up`, com o PostgreSQL e as réplicas `healthy`, e a contagem de reinícios aumenta. Uma tentativa com um jogo criado antes da falha continua funcionando.

Para ver a diferença da parada manual, execute `docker compose stop nginx`. O serviço fica parado até `docker compose up -d`.

Os sinais usados acima são os que encerram cada processo. O Flask roda como processo 1 do container e ignora o `SIGTERM` do `kill` sem opções, então o comando do backend usa `SIGINT`. O PostgreSQL, com o `SIGTERM` padrão, esperaria as conexões do backend fecharem antes de sair. Com `-INT`, ele encerra de imediato.

### Primeira subida

Na primeira subida com o banco vazio, as duas réplicas executam ao mesmo tempo o `CREATE TABLE IF NOT EXISTS` do jogo. Uma delas pode falhar com `duplicate key value violates unique constraint`, e a política de reinício a inicia de novo em seguida. Esse reinício é esperado.

## Alterar a quantidade de réplicas

Com o ambiente em execução, defina o total desejado. Estes exemplos sobem de duas para três réplicas e depois voltam a duas:

```sh
docker compose up -d --no-build --no-deps --no-recreate --scale backend=3 backend
docker compose up -d --no-build --no-deps --no-recreate --scale backend=2 backend
```

Ao aumentar de duas para três réplicas, as duas originais continuam atendendo. Quando o DNS interno do Docker passa a listar o endereço da terceira, o NGINX pode incluí-la no balanceamento na próxima atualização da consulta DNS. Isso pode acontecer antes de ela responder ao `/health`, pois o NGINX descobre os endereços pelo DNS e o estado de saúde fica no Docker.

Se o NGINX escolher a nova réplica e a conexão falhar antes de a chamada ser enviada, ele pode tentar outra réplica. Se nenhuma tentativa funcionar, o navegador recebe um erro. Se a nova réplica já recebeu um `POST` e a comunicação falhar, o NGINX evita reenviá-lo a outra réplica, pois a operação pode já ter sido gravada no banco. Use `docker compose ps backend` para acompanhar quando a nova réplica fica `healthy`.

Ao voltar para duas réplicas, o Compose encerra a excedente. Uma chamada em andamento nela pode ser interrompida, e o NGINX retira seu endereço do grupo na próxima atualização do DNS. O valor `scale` do Compose define o padrão das próximas subidas.

## Atalhos locais

Com o ambiente em execução, `scale` define o total de réplicas do Flask e aguarda que o Compose as reporte como saudáveis. O atalho aceita um mínimo de duas réplicas para manter o balanceamento entre instâncias.

```sh
./scripts/game.sh start     # Cria a .env se necessário e sobe o ambiente
./scripts/game.sh scale 3   # Aumenta o total para três réplicas
./scripts/game.sh scale 2   # Volta a duas réplicas
./scripts/game.sh stop      # Para os containers e preserva os dados
```

## Ensaio de atualização do frontend

Este ensaio verificou a troca de versão do frontend com duas revisões reais do jogo. Entre os commits escolhidos, as mudanças que afetam os builds da atividade estão no frontend, incluindo o manifesto e o lockfile das dependências. Isso permitiu atualizar o serviço `nginx` e conferir se as duas réplicas Flask e o PostgreSQL mantinham os mesmos containers. [Comparação das revisões no GitHub](https://github.com/fams/guess_game/compare/3c5245a78705d519e7ae9e4fc90e30b18d9e477e...2c159435e19104f7453e2e6001373ba891487de1)

| Etapa | `GAME_REF` | `FRONTEND_TAG` |
| --- | --- | --- |
| Revisão inicial | `3c5245a78705d519e7ae9e4fc90e30b18d9e477e` | `0.9.0-ensaio-t7701y` |
| Revisão de destino | `2c159435e19104f7453e2e6001373ba891487de1` | `1.0.0-ensaio-t7701y` |

### 1. Preparar e subir o ambiente de ensaio

A partir da raiz do repositório, abra um shell separado para o ensaio e use uma cópia temporária dos arquivos da entrega. O nome de projeto separa os containers e o volume. O arquivo de override pede uma porta local livre ao Docker para evitar conflito com a execução da entrega.

```sh
ensaio=$(mktemp -d)
cp .env.example docker-compose.yml Dockerfile.backend Dockerfile.frontend "$ensaio/"
cp -R nginx tests "$ensaio/"
cd "$ensaio"

export COMPOSE_PROJECT_NAME=guess-game-ensaio
cat > docker-compose.override.yml <<'YAML'
services:
  nginx:
    ports: !override
      - "127.0.0.1::80"
YAML

cat > .env <<'ENV'
GAME_REF=3c5245a78705d519e7ae9e4fc90e30b18d9e477e
BACKEND_TAG=1.0.0-ensaio-t7701y
FRONTEND_TAG=0.9.0-ensaio-t7701y
POSTGRES_TAG=17.6
ENV

docker compose up -d --build --wait
docker compose exec -T backend python - http://nginx < tests/smoke.py
printf 'Abra http://%s\n' "$(docker compose port nginx 80)"
docker compose ps -q nginx backend postgres
docker compose images nginx
```

Na URL exibida, crie um jogo e guarde seu ID e a palavra secreta. Guarde também os IDs dos quatro containers para a comparação após a troca.

### 2. Construir e aplicar a nova versão

Na `.env` da cópia temporária, altere `GAME_REF` e `FRONTEND_TAG` para os valores da revisão de destino na tabela. Preserve `BACKEND_TAG` e `POSTGRES_TAG`. Construa a nova imagem do frontend e aplique a tag já disponível localmente:

```sh
docker compose build nginx
docker compose up -d --no-build --no-deps --wait nginx
docker compose images nginx
docker compose ps -q nginx backend postgres
printf 'Abra http://%s\n' "$(docker compose port nginx 80)"
docker compose exec -T backend python - http://nginx < tests/smoke.py
```

Consulte a porta novamente porque o Docker pode atribuir outra ao recriar o NGINX. Abra a URL exibida e faça uma tentativa com o ID do jogo criado antes da troca.

### 3. Resultado observado

O serviço `nginx` passou de `guess-game-frontend:0.9.0-ensaio-t7701y` para `guess-game-frontend:1.0.0-ensaio-t7701y` e ganhou um novo ID de container. As duas réplicas Flask e o PostgreSQL mantiveram os mesmos IDs. A tentativa com o jogo anterior retornou `Correct`, e o teste de integração passou antes e depois da atualização.

Ao finalizar, execute `docker compose down -v` no diretório temporário para remover os containers e o volume exclusivo deste ensaio.
