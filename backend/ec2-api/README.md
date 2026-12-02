# Amazon EC2 — API principal (FastAPI)

API da rede social: autenticação, publicação de fotos (URL de upload para o S3), mural, comentários e o
WebSocket do mural em tempo real. Roda em Docker numa EC2 `t3.micro` e conversa com o RDS e o S3.

O contrato com o front (rotas, formatos, erros, WebSocket) está em **[CONTRACT.md](CONTRACT.md)**.

## Organização

```text
app/
  main.py            app FastAPI, CORS, lifespan (inicia o listener do tempo real), /health
  config.py          variáveis de ambiente
  db.py              conexão com o RDS (SQLAlchemy 2 + psycopg 3)
  models.py          tabelas — espelho de backend/rds/schema.sql
  schemas.py         contrato: entrada e saída em JSON
  errors.py          erros padronizados {code, message}
  security.py        bcrypt, JWT e dependências (visitante, logado, fotógrafo)
  storage.py         S3: URLs pré-assinadas e a regra original × marca d'água
  presenters.py      monta a resposta de foto conforme quem pede
  export_openapi.py  gera openapi.json
  routers/
    auth.py          /auth/register, /auth/login, /auth/me
    users.py         /users/me (editar perfil)
    photos.py        /photos (publicar, mural, detalhe, editar, apagar)
    comments.py      /photos/{id}/comments
    events.py        /events/mine (pastas do fotógrafo)
    realtime.py      /ws + LISTEN photo_status
tests/               pytest contra um PostgreSQL real
openapi.json         contrato gerado (não editar à mão)
```

## Rodar localmente

Requer Docker. O Postgres local é criado com `backend/rds/schema.sql`.

```bash
cd backend/ec2-api
cp .env.example .env          # e gere o JWT_SECRET com o comando indicado no arquivo
docker compose --profile local up --build
# API em http://localhost:8000/docs · banco em localhost:5433 (postgres/postgres)
```

As URLs pré-assinadas só funcionam no S3 de verdade com credenciais válidas: para testar upload localmente,
preencha `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` de um usuário IAM programático no `.env`.

## Testes

```bash
docker run -d --name tracemark-test-db -e POSTGRES_PASSWORD=postgres -p 55432:5432 postgres:16-alpine
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
```

Os testes cobrem auth, a regra da marca d'água, limites de upload, busca, eventos, comentários, exclusão (inclusive
falha do S3 sem apagar nada pela metade), o fluxo de tempo real de ponta a ponta (UPDATE/DELETE → trigger → LISTEN →
WebSocket) e verificam se o `openapi.json` está atualizado. O S3 nunca é chamado de verdade.

## Deploy na EC2

Pré-requisitos: VPC, `tracemark-api-sg`, RDS com o schema aplicado, bucket S3 e a role `tracemark-api-role`
(ver [`../vpc`](../vpc), [`../rds`](../rds), [`../s3`](../s3), [`../iam`](../iam)).

1. **Instância:** EC2 → Launch instance → `tracemark-api` · Amazon Linux 2023 · `t3.micro` · key pair ·
   VPC `tracemark`, sub-rede **pública**, auto-assign public IP · SG `tracemark-api-sg` (porta 8000 aberta, 22 só do seu IP) ·
   8 GB gp3 · *Advanced → IAM instance profile*: `tracemark-api-role`.
2. **User data** (instala Docker no primeiro boot):

   ```bash
   #!/bin/bash
   dnf install -y docker git
   systemctl enable --now docker
   usermod -aG docker ec2-user
   mkdir -p /usr/local/lib/docker/cli-plugins
   curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m) \
     -o /usr/local/lib/docker/cli-plugins/docker-compose
   chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
   ```

3. **Banco:** pelo túnel SSH (ver [`../vpc`](../vpc)), aplique `backend/rds/schema.sql` e crie o usuário `tracemark_app`.
4. **Subir a API:**

   ```bash
   ssh -i chave.pem ec2-user@IP_DA_API
   git clone <repositório> && cd <repositório>/backend/ec2-api
   cp .env.example .env && nano .env   # DATABASE_URL do RDS com ?sslmode=require, S3_BUCKET, JWT_SECRET, CORS_ORIGINS
   docker compose --profile web up -d --build   # API + front (nginx na porta 80); o banco é o RDS
   curl localhost:8000/health
   ```

5. **Atualizar:** `git pull && docker compose --profile web up -d --build`. Logs: `docker compose logs -f api web`.

Não coloque chaves da AWS no `.env` da EC2: o boto3 usa a instance role automaticamente.

**Erros comuns**

| Sintoma | Causa |
| --- | --- |
| `/health` não responde de fora | porta 8000 fora do `tracemark-api-sg` |
| `AccessDenied` / `Could not load credentials` ao assinar URL | instance profile não anexado |
| `/health` dá erro de conexão | `tracemark-rds-sg` sem origem `tracemark-api-sg`, ou faltou `?sslmode=require` |
| 403 `SignatureDoesNotMatch` no PUT do navegador | `Content-Type` do PUT diferente do devolvido pela API |
| Erro de CORS no PUT | origem do front ausente no CORS do bucket ([`../s3/cors.json`](../s3/cors.json)) |
| `compose build requires buildx 0.17.0 or later` | instância criada com o user data antigo: instale o buildx atual (comandos no `user-data.sh`) |
| IP mudou | parar/ligar a EC2 troca o IP público: atualize `CORS_ORIGINS`, o CORS do bucket e o front |
