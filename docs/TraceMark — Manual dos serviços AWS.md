# TraceMark — Manual dos serviços AWS

Nov 23, 2026 · @Julyemerson

## Visão geral

O TraceMark usa seis serviços obrigatórios (EC2, S3, RDS, Lambda, SQS e ECS), mais três itens que o professor também avalia: IAM com menor privilégio, rede isolada na VPC e AWS Budgets com alerta de $0.01. A foto vai do navegador direto ao S3; a partir daí, tudo é assíncrono até o status virar Publicável ou Erro no RDS.

&#91;embedded content: arquitetura TraceMark · 9 componentes\]

O worker também lê o arquivo de originals/ (mesmo bucket); a API assina as URLs de leitura e escolhe original ou watermarked conforme quem pede.

**Stack:** Python 3.12 em todo o backend — API em FastAPI na EC2, Lambda em Python (o `boto3` já vem no runtime, sem empacotar dependências) e worker em Python com Pillow no ECS. Um pacote `shared/` com o modelo da mensagem é usado pelos três. O front continua em aberto.

**Ordem de criação recomendada** (cada passo depende do anterior):

1. Budgets e convite da equipe
2. VPC, sub-redes e Security Groups
3. Bucket S3
4. RDS PostgreSQL
5. Filas SQS (DLQ primeiro, depois a principal)
6. Roles IAM dos serviços
7. Lambda com o gatilho do S3
8. EC2 com a API FastAPI
9. ECR + ECS com o worker

**Particularidades da conta Builder ID (novo cadastro da AWS):**

- A região é fixa e definida pela AWS. Confiram no canto superior do console qual é e usem sempre a mesma em todos os serviços.
- Os colegas entram por convite em settings.aws.com → Team e recebem acesso de administrador ao projeto. Não dá para restringir por serviço, então combinem as regras de custo entre vocês.
- Usuários IAM não têm acesso ao console, só programático. Roles para os serviços funcionam normalmente.
- O IAM Role Manager vem ligado e cria roles sozinho. Para a nota, criem as roles manualmente com as policies da seção IAM.
- Não ativem os "advanced features": isso exige sair do Free plan e não tem volta.

## O que cada serviço faz

Cada serviço tem um papel só: dois rodam código o tempo todo (EC2 e ECS), um roda código sob demanda (Lambda), dois guardam dados (S3 e RDS) e um transporta mensagens entre eles (SQS).

| Serviço | O que é | Papel no TraceMark |
| --- | --- | --- |
| **Amazon EC2** | Servidor virtual: você escolhe o tamanho, o sistema operacional e instala o que quiser. Cobra por hora ligada. | Roda a API FastAPI: login, criação de posts, feed, comentários e o WebSocket do mural. |
| **Amazon S3** | Armazenamento de arquivos (objetos) em "buckets", praticamente ilimitado. Cada arquivo tem uma chave, como um caminho. | Guarda as fotos originais em `originals/` e as com marca d'água em `watermarked/`. |
| **Amazon RDS** | Banco de dados relacional gerenciado: a AWS cuida de instalação, backup e atualizações; você só usa o banco. | PostgreSQL com usuários, fotos (preço, dono, status) e comentários. |
| **AWS Lambda** | Função serverless: um trecho de código que roda só quando um evento acontece, sem servidor para gerenciar. Cobra por execução. | Disparada quando uma foto chega no S3; valida a extensão e envia o pedido de processamento para a fila. |
| **Amazon SQS** | Fila de mensagens gerenciada: quem produz deixa a mensagem, quem consome busca quando puder. Nada se perde se o consumidor estiver fora. | Liga a Lambda ao worker; a DLQ guarda o que falhou três vezes. |
| **Amazon ECS** | Orquestrador de containers Docker: mantém o número desejado de containers rodando e reinicia os que caem. No EC2 launch type, os containers rodam em instâncias EC2 suas. | Mantém o worker rodando: consome a fila, aplica a marca d'água e atualiza o status no RDS. |

Em uma frase para a apresentação: **o S3 avisa a Lambda, a Lambda avisa a fila, o ECS trabalha, o RDS registra e a EC2 mostra.**

## Custos e AWS Budgets

O alerta de $0.01 é obrigatório e já está criado ("My Zero-Spend Budget", mensal, custo real > $0.01). O alerta avisa, mas não bloqueia cobrança: quem evita custo são as escolhas abaixo.

**Pendências do Budget:**

- [ ] Clicar em **Send verification** e confirmar o e-mail (hoje está Inactive e não recebe alertas)
- [ ] Adicionar os e-mails dos colegas como destinatários; cada um confirma o próprio
- [ ] Em Additional budget parameters, decidir sobre **Credits**: incluído = alerta só com cobrança real; desmarcado = alerta assim que algo consumir créditos

**Armadilhas de custo:**

| Recurso | Risco | O que fazer |
| --- | --- | --- |
| NAT Gateway | Cobrado por hora + por GB, mesmo parado | Nunca criar; usar sub-rede pública para EC2 e gateway endpoint para o S3 |
| IPv4 público | Cobrado por hora por endereço | Só as duas EC2 têm IP público; RDS sem acesso público |
| EC2 e RDS ligados | Consomem créditos 24h por dia | Parar fora dos períodos de desenvolvimento e teste |
| Instância grande | Custo por hora maior | Só t3.micro ou t4g.micro; RDS db.t3.micro ou db.t4g.micro |
| RDS Multi-AZ ou backups longos | Dobra o custo | Single-AZ, 20 GB gp2/gp3, backup de 1 dia ou desligado |
| Secrets Manager | Cobrado por segredo | Usar variáveis de ambiente ou SSM Parameter Store (standard) |
| Load Balancer | Cobrado por hora | Não é exigido; acessar a API pelo IP ou DNS público da EC2 |
| Loop Lambda ↔ S3 | Invocações infinitas | Gatilho filtrado só no prefixo originals/ |

Rotina: ao fim de cada dia de trabalho, abrir Billing → Bills e Cost Explorer e conferir se algo apareceu.

## IAM — roles e policies

Cada componente tem a sua role, com acesso só à fila e aos prefixos do bucket que ele usa. É isso que o professor chama de menor privilégio. Nos exemplos, troque `REGIAO`, `CONTA` (12 dígitos) e `tracemark-fotos-xyz` pelos valores reais.

| Role | Usada por | Permissões |
| --- | --- | --- |
| tracemark-lambda-role | Lambda | Enviar mensagem na fila principal + logs |
| tracemark-worker-task-role | Container do worker (ECS) | Ler e apagar mensagens da fila, ler originals/, gravar watermarked/ |
| ecsTaskExecutionRole | Agente do ECS | Baixar a imagem do ECR + logs (policy gerenciada AmazonECSTaskExecutionRolePolicy) |
| ecsInstanceRole | EC2 do cluster ECS | Registrar a instância no cluster (policy gerenciada AmazonEC2ContainerServiceforEC2Role) |
| tracemark-api-role | EC2 da API (instance profile) | Gerar URLs pré-assinadas: gravar originals/, ler originals/ e watermarked/ |

**Como criar uma role no console:** IAM → Roles → Create role → AWS service → escolha o serviço (Lambda, EC2 ou "Elastic Container Service Task") → pule as policies gerenciadas → dê o nome → depois, na role, Add permissions → Create inline policy → JSON.

**tracemark-lambda-role** (anexe também a gerenciada AWSLambdaBasicExecutionRole, para os logs):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "EnviarParaFila",
      "Effect": "Allow",
      "Action": "sqs:SendMessage",
      "Resource": "arn:aws:sqs:REGIAO:CONTA:tracemark-watermark"
    }
  ]
}
```

**tracemark-worker-task-role:**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ConsumirFila",
      "Effect": "Allow",
      "Action": ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility", "sqs:GetQueueAttributes"],
      "Resource": "arn:aws:sqs:REGIAO:CONTA:tracemark-watermark"
    },
    {
      "Sid": "LerOriginais",
      "Effect": "Allow",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::tracemark-fotos-xyz/originals/*"
    },
    {
      "Sid": "GravarComMarca",
      "Effect": "Allow",
      "Action": "s3:PutObject",
      "Resource": "arn:aws:s3:::tracemark-fotos-xyz/watermarked/*"
    }
  ]
}
```

**tracemark-api-role:**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "UploadOriginal",
      "Effect": "Allow",
      "Action": "s3:PutObject",
      "Resource": "arn:aws:s3:::tracemark-fotos-xyz/originals/*"
    },
    {
      "Sid": "LerFotos",
      "Effect": "Allow",
      "Action": "s3:GetObject",
      "Resource": [
        "arn:aws:s3:::tracemark-fotos-xyz/originals/*",
        "arn:aws:s3:::tracemark-fotos-xyz/watermarked/*"
      ]
    }
  ]
}
```

**E o RDS?** Nenhuma role IAM acessa o RDS: o controle é pela rede (Security Group) e por usuário e senha do Postgres. Para ir além, criem um usuário de aplicação `tracemark_app` só com SELECT, INSERT, UPDATE e DELETE nas tabelas, em vez de usar o usuário master.

**O que não fazer:** `"Action": "s3:*"`, `"Resource": "*"` ou anexar AmazonS3FullAccess / AmazonSQSFullAccess. Funciona, mas é exatamente o que tira ponto.

**Na apresentação:** mostrem que o worker não consegue apagar originais nem gravar em originals/, e que a API não acessa a fila. Expliquem também que a permissão do S3 para invocar a Lambda é uma resource-based policy, criada automaticamente quando o gatilho é adicionado.

## VPC e Security Groups

As EC2 ficam em sub-rede pública, o RDS fica em sub-rede privada, e cada Security Group só aceita quem precisa falar com ele. Sem NAT Gateway, porque ele é cobrado por hora.

**Criar a VPC:** VPC → Create VPC → **VPC and more**:

- Name: `tracemark`, IPv4 CIDR `10.0.0.0/16`
- Availability Zones: **2** (o RDS exige um subnet group em 2 AZs)
- Public subnets: 2 · Private subnets: 2
- NAT gateways: **None**
- VPC endpoints: **S3 Gateway** (gratuito; o tráfego para o S3 não sai pela internet)
- DNS hostnames e DNS resolution: habilitados

Nas sub-redes públicas, ative **Auto-assign public IPv4** (Edit subnet settings). Sem NAT, as EC2 precisam de IP público para falar com SQS e ECR.

**Security Groups** (VPC → Security Groups → Create):

| Security Group | Entrada (inbound) | Usado em |
| --- | --- | --- |
| sg-api | 80/443 (ou a porta da API, ex. 8000) de 0.0.0.0/0; 22 só do seu IP | EC2 da API |
| sg-worker | Nenhuma | EC2 do cluster ECS |
| sg-rds | 5432 com origem **sg-api** e **sg-worker** (referência ao SG, não IP) | RDS |

Saída (outbound) pode ficar liberada em todos. A regra do sg-rds apontando para outros SGs é o ponto forte para explicar: o banco não aceita conexão de nenhum IP, só de máquinas que estejam nesses grupos.

**E a Lambda?** Ela fica **fora** da VPC. Só conversa com o SQS, que é um serviço público da AWS; dentro da VPC precisaria de um endpoint de interface (pago) ou NAT.

**Acessar o banco do seu computador** (para rodar migrations ou ver os dados): faça um túnel SSH pela EC2 da API, sem abrir o RDS para a internet:

```bash
ssh -i chave.pem -N -L 5432:ENDPOINT_DO_RDS:5432 ec2-user@IP_DA_API
# depois conecte em localhost:5432 pelo DBeaver/psql
```

## Amazon S3

Um bucket privado com dois prefixos: `originals/` recebe o upload do fotógrafo e `watermarked/` recebe a versão processada pelo worker. Ninguém acessa por URL pública; a API entrega URLs pré-assinadas de curta duração.

**Criar:** S3 → Create bucket

- Nome único global, ex.: `tracemark-fotos-xyz`
- Block all public access: **ligado**
- Versioning: desligado · Encryption: SSE-S3 (padrão)

**Convenção de chaves:** `originals/{photoId}.{ext}` e `watermarked/{photoId}.jpg`. O `photoId` é o id da foto no RDS, então Lambda e worker conseguem achar o registro só pela chave.

**CORS** (Permissions → CORS), necessário porque o navegador faz o PUT direto no S3:

```json
[
  {
    "AllowedOrigins": ["http://localhost:4200", "http://IP_OU_DNS_DA_API"],
    "AllowedMethods": ["PUT", "GET"],
    "AllowedHeaders": ["*"],
    "MaxAgeSeconds": 3000
  }
]
```

**Na API (FastAPI):** o `boto3` gera as URLs. Na EC2 ele pega as credenciais da instance role sozinho; não coloquem access keys no código nem no `.env`.

```python
# app/storage.py
import os
import boto3
from botocore.config import Config

s3 = boto3.client("s3", region_name=os.environ["AWS_REGION"], config=Config(signature_version="s3v4"))
BUCKET = os.environ["S3_BUCKET"]


def upload_url(photo_id: str, ext: str, content_type: str) -> str:
    """Fotógrafo pede para enviar: a API cria a foto (PENDENTE) e devolve esta URL."""
    return s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": BUCKET, "Key": f"originals/{photo_id}.{ext}", "ContentType": content_type},
        ExpiresIn=300,
    )


def view_url(key: str) -> str:
    """Dono vê o original; os demais, a versão com marca d'água."""
    return s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=900)
```

Regra de visualização no endpoint de fotos: `key = photo.original_key if user.id == photo.owner_id else photo.watermarked_key`.

**Erros comuns:** CORS sem a origem do front (erro no navegador, não na API); `ContentType` diferente entre a assinatura e o PUT (403 SignatureDoesNotMatch); bucket em região diferente da API.

## Amazon RDS

Um PostgreSQL pequeno, sem acesso público, guarda usuários, fotos (com status e preço) e comentários. O status da foto é o "placar" do pipeline: PENDENTE → PUBLICAVEL ou ERRO.

**Criar:** RDS → Create database → **Standard create**

- Engine: PostgreSQL · Template: **Free tier** (se aparecer) ou Dev/Test
- Deployment: **Single-AZ** · Classe: `db.t4g.micro` ou `db.t3.micro`
- Storage: 20 GB gp3, autoscaling **desligado**
- VPC: `tracemark` · DB subnet group: crie um com as **2 sub-redes privadas**
- Public access: **No** · Security group: `sg-rds`
- Initial database name: `tracemark` (em Additional configuration; senão o banco não é criado)
- Backup retention: 1 dia · Performance Insights e Enhanced monitoring: desligados

**Schema mínimo:**

```sql
CREATE TYPE photo_status AS ENUM ('PENDENTE', 'PUBLICAVEL', 'ERRO');
CREATE TYPE user_role AS ENUM ('FOTOGRAFO', 'USUARIO');

CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role user_role NOT NULL DEFAULT 'USUARIO',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE photos (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id UUID NOT NULL REFERENCES users(id),
  title TEXT,
  price NUMERIC(10,2) NOT NULL,
  original_key TEXT NOT NULL,
  watermarked_key TEXT,
  status photo_status NOT NULL DEFAULT 'PENDENTE',
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE comments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  photo_id UUID NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

No FastAPI, usem **SQLAlchemy 2** (modelos) + **Alembic** (migrations) com o driver **psycopg 3**. Formato da URL: `postgresql+psycopg://tracemark_app:SENHA@ENDPOINT:5432/tracemark?sslmode=require`. As migrations rodam pelo túnel SSH (seção VPC) com `alembic upgrade head`.

**Tempo real com pg\_notify:** quando o worker muda o status, o próprio banco avisa a API, sem o worker conhecer a API.

```sql
CREATE OR REPLACE FUNCTION notify_photo_status() RETURNS trigger AS $$
BEGIN
  PERFORM pg_notify('photo_status', json_build_object(
    'id', NEW.id, 'ownerId', NEW.owner_id, 'status', NEW.status)::text);
  RETURN NEW;
END; $$ LANGUAGE plpgsql;

CREATE TRIGGER photo_status_changed
AFTER UPDATE OF status ON photos
FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
EXECUTE FUNCTION notify_photo_status();
```

A API abre uma conexão dedicada (assíncrona, psycopg 3) com `LISTEN photo_status` e repassa cada aviso pelo WebSocket (seção EC2).

**Erros comuns:** esquecer o nome do banco inicial; Security Group sem a origem do worker (o worker trava no connect); SSL — nas versões recentes o RDS exige SSL, então mantenham `sslmode=require` na URL de conexão.

## Amazon SQS

Duas filas Standard: `tracemark-watermark` recebe os pedidos da Lambda e `tracemark-watermark-dlq` guarda as mensagens que falharam três vezes. A fila desacopla o upload do processamento: se o worker cair, as mensagens esperam até ele voltar.

**Criar a DLQ primeiro:** SQS → Create queue → Standard → `tracemark-watermark-dlq` → Message retention: 14 dias.

**Depois a fila principal:** `tracemark-watermark`, Standard:

| Configuração | Valor | Por quê |
| --- | --- | --- |
| Visibility timeout | 120 s | Maior que o tempo de processar uma foto; senão outra leitura pega a mesma mensagem |
| Receive message wait time | 20 s | Long polling: menos requisições vazias (e menos custo) |
| Message retention | 4 dias | Tempo que a mensagem espera se o worker estiver parado |
| Dead-letter queue | tracemark-watermark-dlq | Destino das mensagens que falham sempre |
| Maximum receives | 3 | Após 3 tentativas sem DeleteMessage, vai para a DLQ |
| Access policy | Basic (só o dono da conta) | As roles IAM já dão o acesso necessário |

**Formato da mensagem** (em `shared/models.py`, copiado para a Lambda, a API e o worker):

```python
from pydantic import BaseModel


class WatermarkJob(BaseModel):
    photo_id: str                     # id em photos
    bucket: str
    original_key: str                 # originals/{photo_id}.jpg
    target_key: str                   # watermarked/{photo_id}.jpg
    uploaded_at: str                  # ISO
    reject_reason: str | None = None  # preenchido pela Lambda quando a extensão é inválida
```

A Lambda não tem pydantic no runtime, então lá a mensagem é um `dict` com as mesmas chaves; o worker valida com `WatermarkJob.model_validate_json(body)`.

**Ciclo de vida de uma mensagem:**

1. A Lambda envia (`SendMessage`).
2. O worker recebe (`ReceiveMessage`); a mensagem fica invisível por 120 s.
3. Deu certo: o worker grava no S3, atualiza o RDS e chama `DeleteMessage`.
4. Deu erro: o worker não apaga; depois de 120 s a mensagem volta para a fila e é tentada de novo.
5. Na 3ª falha, o SQS move a mensagem para a DLQ. O worker já terá gravado ERRO no RDS (seção ECS).

Isso cobre o requisito "a mensagem deve ser tratada adequadamente no SQS": nada se perde, nada fica em loop, e a DLQ mostra o que falhou para investigar ou reprocessar (botão **Start DLQ redrive** no console).

**Para testar:** SQS → a fila → Send and receive messages permite enviar uma mensagem na mão e ver o worker consumir.

## AWS Lambda

A função `tracemark-on-upload` é disparada pelo S3 a cada arquivo novo em `originals/`, valida a extensão e publica um `WatermarkJob` no SQS. Ela não processa imagem nem acessa o banco; só faz a ponte entre o evento e a fila.

**Criar:** Lambda → Create function → Author from scratch

- Nome: `tracemark-on-upload` · Runtime: **Python 3.12** · Arquitetura: arm64
- Execution role: **Use an existing role** → `tracemark-lambda-role`
- Configuration → General: memória 128 MB, timeout 10 s
- Configuration → Environment variables: `QUEUE_URL` = URL da fila `tracemark-watermark`
- Sem VPC (ver seção VPC)

**Gatilho:** na função, **Add trigger** → S3 → bucket `tracemark-fotos-xyz` → Event types: **All object create events** → Prefix: **`originals/`** → marque o aviso de invocação recursiva. O prefixo é o que impede o loop: o worker grava em `watermarked/`, que não dispara nada.

**Código** (`lambda/lambda_function.py`; só usa a biblioteca padrão e o `boto3`, que já vem no runtime):

```python
import json
import os
from urllib.parse import unquote_plus

import boto3

sqs = boto3.client("sqs")
ALLOWED = {"jpg", "jpeg", "png", "webp"}


def lambda_handler(event, context):
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        # chaves chegam URL-encoded (espaço vira +)
        key = unquote_plus(record["s3"]["object"]["key"])
        file_name = key.rsplit("/", 1)[-1]
        photo_id, _, ext = file_name.partition(".")
        valid = ext.lower() in ALLOWED

        job = {
            "photo_id": photo_id,
            "bucket": bucket,
            "original_key": key,
            "target_key": f"watermarked/{photo_id}.jpg",
            "uploaded_at": record["eventTime"],
        }
        if not valid:
            job["reject_reason"] = f"Extensão não permitida: .{ext}"

        print("Enfileirando" if valid else "Rejeitado", json.dumps(job))
        sqs.send_message(QueueUrl=os.environ["QUEUE_URL"], MessageBody=json.dumps(job))
```

Por que enviar até o arquivo inválido? A Lambda está fora da VPC e não fala com o RDS. Com o `reject_reason`, o worker marca a foto como ERRO e o fotógrafo vê o motivo, em vez de a foto ficar PENDENTE para sempre. A API também deve recusar extensões inválidas antes de gerar a URL; a Lambda é a segunda barreira, a que o professor pede.

**Deploy:** o jeito mais simples é colar o código no editor da aba **Code** e clicar em **Deploy**. Pela AWS CLI:

```bash
cd lambda && zip function.zip lambda_function.py
aws lambda update-function-code --function-name tracemark-on-upload --zip-file fileb://function.zip
```

O handler deve ficar `lambda_function.lambda_handler` (é o padrão do console).

**Testar:** suba uma foto em `originals/` pelo console do S3 e veja Monitor → View CloudWatch logs e a contagem de mensagens na fila.

## Amazon EC2 — API principal

Uma instância pequena roda a API FastAPI em Docker (uvicorn): autenticação, criação de posts (URL de upload), feed, comentários e o WebSocket do mural. Ela pode servir também o build do front, para economizar um recurso.

**Criar:** EC2 → Launch instance

- Nome: `tracemark-api` · AMI: **Amazon Linux 2023** · Tipo: `t3.micro` (ou `t4g.micro`, ARM)
- Key pair: crie uma (.pem) e guarde bem
- Rede: VPC `tracemark`, sub-rede **pública**, auto-assign public IP **Enable**, SG `sg-api`
- Armazenamento: 8 GB gp3
- Advanced details → IAM instance profile: `tracemark-api-role`
- Advanced details → User data (instala Docker no primeiro boot):

```bash
#!/bin/bash
dnf install -y docker git
systemctl enable --now docker
usermod -aG docker ec2-user
mkdir -p /usr/local/lib/docker/cli-plugins
curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m) -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
```

**Deploy** (na instância, após `ssh -i chave.pem ec2-user@IP`): clonar o repositório, criar o `.env` e subir.

```bash
# .env
AWS_REGION=REGIAO
S3_BUCKET=tracemark-fotos-xyz
DATABASE_URL=postgresql+psycopg://tracemark_app:SENHA@ENDPOINT_DO_RDS:5432/tracemark?sslmode=require
JWT_SECRET=troque-isto

docker compose up -d --build api
```

Dependências da API (`requirements.txt`): `fastapi`, `uvicorn[standard]`, `sqlalchemy`, `alembic`, `psycopg[binary]`, `boto3`, `pyjwt`, `passlib[bcrypt]`, `pydantic`. O container sobe com `uvicorn app.main:app --host 0.0.0.0 --port 8000` — **um único worker**, porque as conexões WebSocket ficam em memória. Liberem a porta 8000 (ou mapeiem para 80) no sg-api.

O SDK dentro do container pega as credenciais da instance role pelo metadata service. No Amazon Linux 2023 o hop limit já é 2, o que permite isso; se aparecer "Could not load credentials", confira em Actions → Instance settings → Modify instance metadata options.

**Módulos da API:**

| Módulo | Rotas principais |
| --- | --- |
| auth | POST /auth/register, POST /auth/login (JWT) |
| photos | POST /photos (cria PENDENTE + devolve URL de upload), GET /photos (mural), GET /photos/:id |
| comments | GET e POST /photos/:id/comments |
| realtime | Endpoint WebSocket /ws: eventos photo.published e photo.error |

O mural para usuários comuns lista só fotos `PUBLICAVEL`; o dono vê as próprias em qualquer status, com o original.

**Tempo real (LISTEN + WebSocket):**

```python
# app/realtime.py
import json
import os

import psycopg
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.auth import decode_jwt  # devolve o user_id do token

router = APIRouter()
connections: dict[WebSocket, str] = {}  # conexão -> user_id


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str):
    user_id = decode_jwt(token)
    await ws.accept()
    connections[ws] = user_id
    try:
        while True:
            await ws.receive_text()  # mantém a conexão aberta
    except WebSocketDisconnect:
        connections.pop(ws, None)


async def listen_photo_status():
    dsn = os.environ["DATABASE_URL"].replace("+psycopg", "")
    async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as conn:
        await conn.execute("LISTEN photo_status")
        async for note in conn.notifies():
            p = json.loads(note.payload)
            for ws, uid in list(connections.items()):
                if p["status"] == "PUBLICAVEL":  # mural de todos
                    await ws.send_json({"event": "photo.published", "data": p})
                elif p["status"] == "ERRO" and uid == p["ownerId"]:  # só o dono
                    await ws.send_json({"event": "photo.error", "data": p})
```

No `main.py`, inicie o listener no lifespan: `asyncio.create_task(listen_photo_status())`. O front conecta em `ws://HOST/ws?token=<JWT>`. O evento `photo.published` atualiza o mural de todos e serve como a "notificação de publicação" para o fotógrafo.

**Erros comuns:** porta da API fora do sg-api; esquecer o instance profile (AccessDenied ao assinar URLs); IP público muda ao parar e ligar a instância (atualizem CORS e o front, ou usem o DNS público).

## Amazon ECS — worker de marca d'água

Um container Docker roda sem parar num cluster ECS com EC2 launch type: lê a fila, aplica a marca d'água com **Pillow**, grava em `watermarked/` e atualiza o status no RDS. São quatro peças: imagem no ECR, cluster, task definition e service.

**1. Imagem no ECR.** ECR → Create repository → `tracemark-worker` (private). Depois, na sua máquina:

```bash
aws ecr get-login-password --region REGIAO | docker login --username AWS --password-stdin CONTA.dkr.ecr.REGIAO.amazonaws.com
# t3.micro = amd64; t4g.micro = arm64 — a imagem precisa bater com a instância
docker build --platform linux/amd64 -f apps/worker/Dockerfile -t tracemark-worker .   # a partir da raiz do repositório
docker tag tracemark-worker:latest CONTA.dkr.ecr.REGIAO.amazonaws.com/tracemark-worker:latest
docker push CONTA.dkr.ecr.REGIAO.amazonaws.com/tracemark-worker:latest
```

No ECR, crie uma lifecycle policy mantendo só as 3 últimas imagens, para não acumular armazenamento.

**2. Cluster.** ECS → Clusters → Create cluster

- Nome: `tracemark-cluster` · Infrastructure: **Amazon EC2 instances** (desmarque Fargate)
- Auto Scaling group: novo · OS: Amazon Linux 2023 (ECS-optimized) · Tipo: `t3.micro`
- Desired / min / max: **1 / 1 / 1** · EC2 instance role: `ecsInstanceRole` (o console cria se não existir)
- Rede: VPC `tracemark`, sub-redes **públicas**, SG `sg-worker`, auto-assign public IP **ligado**

**3. Task definition.** ECS → Task definitions → Create

| Campo | Valor |
| --- | --- |
| Launch type | Amazon EC2 instances |
| Network mode | **bridge** (awsvpc não dá IP público à task e, sem NAT, ela não alcançaria o SQS) |
| Task role | tracemark-worker-task-role |
| Task execution role | ecsTaskExecutionRole |
| Container | tracemark-worker, imagem do ECR, essential |
| Memória | hard limit 512 MiB, CPU 512 (a t3.micro tem 1 GiB e 2 vCPU) |
| Variáveis | AWS\_REGION, QUEUE\_URL, DATABASE\_URL |
| Logs | awslogs, grupo /ecs/tracemark-worker |

**4. Service.** No cluster → Services → Create → Launch type EC2 → task definition acima → Replica, desired **1**. Se o container cair, o ECS sobe outro: é isso que "rodar de forma contínua" significa.

**Código do worker** (`apps/worker/worker.py`; `requirements.txt`: `boto3`, `psycopg[binary]`, `pillow`, `pydantic`):

```python
import io
import os

import boto3
import psycopg
from PIL import Image, ImageDraw, ImageFont

from shared.models import WatermarkJob

sqs = boto3.client("sqs")
s3 = boto3.client("s3")
QUEUE_URL = os.environ["QUEUE_URL"]
db = psycopg.connect(os.environ["DATABASE_URL"].replace("+psycopg", ""), autocommit=True)


def set_status(photo_id: str, status: str, watermarked_key: str | None = None, error: str | None = None):
    db.execute(
        "UPDATE photos SET status = %s::photo_status, watermarked_key = COALESCE(%s, watermarked_key), "
        "error_message = %s WHERE id = %s::uuid",
        (status, watermarked_key, error, photo_id),
    )


def apply_watermark(data: bytes) -> bytes:
    img = Image.open(io.BytesIO(data)).convert("RGBA")
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    font = ImageFont.load_default(size=max(img.width // 10, 20))  # Pillow >= 10.1
    text = "TraceMark"
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    pos = ((img.width - (right - left)) / 2, (img.height - (bottom - top)) / 2)
    draw.text(pos, text, font=font, fill=(255, 255, 255, 115))
    layer = layer.rotate(30)
    out = io.BytesIO()
    Image.alpha_composite(img, layer).convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue()


def handle(msg: dict):
    job = WatermarkJob.model_validate_json(msg["Body"])
    try:
        if job.reject_reason:
            raise ValueError(job.reject_reason)
        obj = s3.get_object(Bucket=job.bucket, Key=job.original_key)
        output = apply_watermark(obj["Body"].read())
        s3.put_object(Bucket=job.bucket, Key=job.target_key, Body=output, ContentType="image/jpeg")
        set_status(job.photo_id, "PUBLICAVEL", watermarked_key=job.target_key)
        sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=msg["ReceiptHandle"])
    except Exception as err:
        print("Falha", job.photo_id, repr(err), flush=True)
        set_status(job.photo_id, "ERRO", error=str(err))
        if job.reject_reason:
            # arquivo inválido nunca vai dar certo: remove da fila
            sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=msg["ReceiptHandle"])
        # erro transitório: não apaga; volta após o visibility timeout e, na 3ª falha, vai para a DLQ


def main():
    while True:
        res = sqs.receive_message(QueueUrl=QUEUE_URL, MaxNumberOfMessages=5, WaitTimeSeconds=20)
        for msg in res.get("Messages", []):
            handle(msg)


if __name__ == "__main__":
    main()
```

Se uma nova tentativa der certo, o status passa de ERRO para PUBLICAVEL. Os casts `::photo_status` e `::uuid` evitam erro de tipo do Postgres com o enum.

**Dockerfile** (`apps/worker/Dockerfile`, build a partir da raiz para enxergar `shared/`):

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY apps/worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY shared ./shared
COPY apps/worker/worker.py .
CMD ["python", "-u", "worker.py"]
```

**Atualizar o worker:** novo push da imagem → no service, **Update** → marque **Force new deployment**.

**Erros comuns:** imagem amd64 numa t4g (ou o contrário) — o container fecha com "exec format error"; task presa em PROVISIONING por falta de memória na instância; network mode awsvpc sem NAT (timeouts no SQS); instância sem IP público (o agente não registra no cluster).

## Checklist final e apresentação

Antes de gravar o vídeo, um teste de ponta a ponta precisa passar do upload até a foto aparecer com marca d'água no mural de outro usuário, sem recarregar a página.

**Teste de ponta a ponta:**

- [ ] Fotógrafo e usuário comum cadastrados (dois navegadores ou uma aba anônima)
- [ ] Fotógrafo envia uma foto .jpg → aparece em `originals/` no S3
- [ ] Log da Lambda mostra "Enfileirando"; a fila recebe a mensagem
- [ ] Log do worker (CloudWatch /ecs/tracemark-worker) mostra o processamento; arquivo aparece em `watermarked/`
- [ ] Status no RDS vira PUBLICAVEL
- [ ] Mural do usuário comum atualiza sozinho com a foto marcada; o fotógrafo vê o original
- [ ] Página da foto mostra imagem, fotógrafo, preço e comentários
- [ ] Envio de um .txt renomeado ou de extensão inválida → status ERRO com motivo
- [ ] Erro transitório simulado (ex.: `targetKey` sem permissão) → 3 tentativas e mensagem na DLQ
- [ ] Budget com e-mail verificado e Billing sem cobrança

**Entrega (até 02/12):**

- [ ] Zip do código, sem `node_modules`, `.env` nem chaves .pem
- [ ] Vídeo no YouTube de até 20 min: arquitetura, demo e organização do código
- [ ] E-mail para filipe.fernandes@ufc.br com o título "\[2026.2\] 2ª Atividade Avaliativa de Computação em Nuvem", nomes e matrículas, zip e link

**Perguntas prováveis do professor** (todos precisam responder sem ler):

1. Por que a Lambda não aplica a marca d'água ela mesma? (Tempo e memória limitados; a fila desacopla e absorve picos.)
2. O que acontece se o worker cair no meio de uma foto? (A mensagem não foi apagada; volta após o visibility timeout.)
3. Como vocês evitam processar a mesma foto em loop? (Prefixo `originals/` no gatilho, DLQ com 3 tentativas.)
4. Onde está o menor privilégio? (Uma role por componente, recursos específicos, nenhum `*`; RDS fechado por SG.)
5. Por que bridge e não awsvpc no ECS? (Sem NAT, a task precisa do IP público da instância.)
6. Como o mural fica em tempo real se o worker não fala com a API? (Trigger no Postgres com pg\_notify; a API escuta e emite no WebSocket.)
7. Como o usuário comum é impedido de ver o original? (Bucket privado; a API só assina a chave `watermarked/` para quem não é o dono.)

**Desligar tudo depois da apresentação** (nesta ordem): service do ECS (desired 0) e cluster → EC2 da API → RDS (sem snapshot final, se não precisar) → Lambda → filas SQS → esvaziar e apagar o bucket → repositório ECR → VPC. Lembrem que o Free plan expira em 6 meses e a conta é fechada; o que importa fica no zip e no vídeo.
