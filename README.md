# TraceMark

Plataforma em que fotógrafos de corrida de rua publicam fotos e os corredores as visualizam num mural.
O fotógrafo dono vê as fotos originais; os demais usuários veem a versão com marca d'água.

Projeto final da disciplina de Computação em Nuvem (UFC, 2026.2), construído sobre seis serviços AWS:
EC2, S3, RDS, Lambda, SQS e ECS.

## Fluxo

```text
navegador ──PUT (URL pré-assinada)──▶ S3 originals/
                                         │ S3 Event Notification
                                         ▼
                                      Lambda ──▶ SQS ──▶ ECS worker ──▶ S3 watermarked/
                                                   │ (DLQ após 3 falhas)   │
                                                                           ▼
navegador ◀──WebSocket── EC2 API ◀──pg_notify── RDS (status PUBLICAVEL / ERRO)
```

Em uma frase: **o S3 avisa a Lambda, a Lambda avisa a fila, o ECS trabalha, o RDS registra e a EC2 mostra.**

## Organização do repositório

O frontend fica separado do backend, e o backend é dividido em uma pasta por serviço AWS.
Cada pasta tem um `README.md` explicando como o serviço é criado e configurado.

```text
frontend/              React + TypeScript + Vite — consome a API (tipos gerados do openapi.json)
backend/
  ec2-api/             Amazon EC2  — API principal (FastAPI): auth, fotos, comentários, WebSocket
  lambda/              AWS Lambda  — valida o upload em originals/ e envia a mensagem para a fila
  ecs-worker/          Amazon ECS  — container que aplica a marca d'água e atualiza o status no RDS
  rds/                 Amazon RDS  — schema do PostgreSQL e trigger de tempo real
  s3/                  Amazon S3   — convenção de chaves e CORS do bucket
  sqs/                 Amazon SQS  — configuração da fila principal e da DLQ
  iam/                 AWS IAM     — uma policy por role (menor privilégio)
  vpc/                 Amazon VPC  — sub-redes e Security Groups
docs/                  manual dos serviços AWS e enunciado do projeto
```

## Executar localmente

**Frontend** (Node.js 18+ e pnpm) — detalhes em [`frontend/README.md`](frontend/README.md):

```bash
cd frontend
cp .env.example .env.local      # VITE_API_URL: endereço da API
pnpm install
pnpm dev        # http://localhost:5173
pnpm build      # typecheck + build de produção
```

**API** (Docker) — detalhes e testes em [`backend/ec2-api`](backend/ec2-api); contrato com o front em
[`backend/ec2-api/CONTRACT.md`](backend/ec2-api/CONTRACT.md):

```bash
cd backend/ec2-api
cp .env.example .env            # gere o JWT_SECRET
docker compose --profile local up --build   # API + Postgres local → http://localhost:8000/docs
```

**Testes da Lambda** (Python 3.12):

```bash
cd backend/lambda
pip install boto3 pytest
pytest -v
```

## Implantação

A ordem de criação dos recursos e o passo a passo de cada serviço estão em
[`docs/TraceMark — Manual dos serviços AWS.md`](docs/TraceMark%20—%20Manual%20dos%20serviços%20AWS.md):

1. AWS Budgets (alerta de $0.01)
2. VPC, sub-redes e Security Groups — [`backend/vpc`](backend/vpc)
3. Bucket S3 — [`backend/s3`](backend/s3)
4. RDS PostgreSQL — [`backend/rds`](backend/rds)
5. Filas SQS — [`backend/sqs`](backend/sqs)
6. Roles IAM — [`backend/iam`](backend/iam)
7. Lambda com gatilho do S3 — [`backend/lambda`](backend/lambda)
8. EC2 com a API — [`backend/ec2-api`](backend/ec2-api)
9. ECR + ECS com o worker — [`backend/ecs-worker`](backend/ecs-worker)

### Worker (Amazon ECS)

Python + Pillow, rodando continuamente no ECS (EC2 launch type, network mode `bridge`). Para cada mensagem da fila:

1. baixa a foto original do S3;
2. aplica a marca d'água (texto repetido na diagonal) e reduz para até 1600 px;
3. salva em `watermarked/<photo_id>.jpg`;
4. atualiza a foto no RDS para `PUBLICAVEL` e apaga a mensagem.

Em caso de falha, a foto é marcada como `ERRO`. Se o arquivo não for imagem, a mensagem é apagada (tentar de novo não
resolveria); nos demais casos ela volta para a fila e, após 3 tentativas, vai para a DLQ.

Variáveis de ambiente (na Task Definition): `AWS_REGION`, `QUEUE_URL`, `DATABASE_URL`. As credenciais vêm da Task Role.

```bash
cd backend/ecs-worker
CONTA=$(aws sts get-caller-identity --query Account --output text)
REGIAO=us-east-2
aws ecr get-login-password --region $REGIAO | docker login --username AWS --password-stdin $CONTA.dkr.ecr.$REGIAO.amazonaws.com
docker build --platform linux/amd64 -t $CONTA.dkr.ecr.$REGIAO.amazonaws.com/tracemark-worker:latest .
docker push $CONTA.dkr.ecr.$REGIAO.amazonaws.com/tracemark-worker:latest
```

Logs no CloudWatch, grupo `/ecs/tracemark-worker`.
