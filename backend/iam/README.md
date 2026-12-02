# IAM — roles e policies

Uma role por componente, cada uma com acesso apenas à fila e aos prefixos do bucket que usa (menor privilégio).
Antes de colar no console, troque `REGIAO`, `CONTA` (12 dígitos) e `BUCKET` pelos valores reais.

| Role | Usada por | Policy |
| --- | --- | --- |
| `tracemark-lambda-role` | Lambda `tracemark-on-upload` | [`tracemark-lambda-role.json`](tracemark-lambda-role.json) + gerenciada `AWSLambdaBasicExecutionRole` (logs) |
| `tracemark-worker-task-role` | Container do worker (ECS task role) | [`tracemark-worker-task-role.json`](tracemark-worker-task-role.json) |
| `tracemark-api-role` | EC2 da API (instance profile) | [`tracemark-api-role.json`](tracemark-api-role.json) |
| `ecsTaskExecutionRole` | Agente do ECS (baixa imagem do ECR, envia logs) | gerenciada `AmazonECSTaskExecutionRolePolicy` |
| `ecsInstanceRole` | EC2 do cluster ECS | gerenciada `AmazonEC2ContainerServiceforEC2Role` |

**Por que a API pode apagar no S3?** A rota `DELETE /photos/{id}` remove o original e a versão com marca
d'água quando o fotógrafo apaga a foto. A permissão `s3:DeleteObject` vale só para `originals/*` e
`watermarked/*`, e a API só chama essa ação depois de conferir que quem pede é o dono da foto.
O worker continua sem poder apagar nada.

**Trust policies** (quem pode assumir a role): [`trust-lambda.json`](trust-lambda.json) para a Lambda,
[`trust-ec2.json`](trust-ec2.json) para a EC2 da API e [`trust-ecs-tasks.json`](trust-ecs-tasks.json) para o worker.
O passo a passo por linha de comando está em [`docs/DEPLOY.md`](../../docs/DEPLOY.md).

**Como criar:** IAM → Roles → Create role → AWS service → (Lambda / EC2 / Elastic Container Service Task) →
pular policies gerenciadas → nomear → na role, *Add permissions → Create inline policy → JSON*.

**RDS:** nenhuma role acessa o banco. O acesso é controlado pela rede (Security Group `tracemark-rds-sg`, ver [`../vpc`](../vpc))
e por usuário/senha do Postgres (usuário `tracemark_app`, ver [`../rds/schema.sql`](../rds/schema.sql)).

**Verificar na conta:** `bash scripts/verificar-iam.sh` (somente leitura) compara as roles criadas com este
diretório e simula o que cada uma pode e não pode fazer.

**Proibido:** `"Action": "s3:*"`, `"Resource": "*"`, `AmazonS3FullAccess`, `AmazonSQSFullAccess`.
