# Deploy do TraceMark na AWS (us-east-2)

Passo a passo para criar a infraestrutura do zero, a partir do estado levantado pelo `scripts/inventario-aws.sh`.
Os comandos rodam no **AWS CloudShell** (ícone `>_` no console), que já vem autenticado. Só a VPC é criada pelo
console, porque o assistente *VPC and more* cria tudo de uma vez.

Tempo estimado: ~1h30, incluindo ~15 min esperando o RDS ficar pronto.

| # | Etapa | Onde |
| --- | --- | --- |
| 0 | Preparar o CloudShell e conferir sobras | CloudShell |
| 1 | Budget: confirmar e-mail | Console |
| 2 | VPC + Security Groups | Console + CloudShell |
| 3 | RDS (começa cedo: demora) | CloudShell |
| 4 | Bucket S3 | CloudShell |
| 5 | Filas SQS | CloudShell |
| 6 | Roles IAM | CloudShell |
| 7 | Lambda + gatilho do S3 | CloudShell |
| 8 | EC2 da API + front | CloudShell + SSH |
| 9 | CORS do bucket | CloudShell |
| 10 | Worker no ECS | CloudShell |
| 11 | Teste de ponta a ponta | CloudShell |
| 12 | Desligar no fim do dia | CloudShell |

> **Senhas:** os comandos geram a senha do usuário master do banco e a do `tracemark_app`. Guardem as duas num
> gerenciador de senhas da equipe. Nunca em arquivo do repositório.

---

## 0. Preparar o CloudShell

```bash
git clone -b feat/api-ec2 https://github.com/Nayz751/Computa-o-em-nuvem.git tracemark
cd tracemark
source scripts/aws-vars.sh     # rode de novo sempre que abrir uma sessão nova
```

Se o repositório for privado, use um token do GitHub (`https://<token>@github.com/...`) ou envie um zip pelo
*Actions → Upload file*.

**Sobras de tentativas anteriores.** O inventário mostrou recursos com nomes diferentes dos do manual. Confiram antes
de seguir, para não pagar nem confundir recursos:

```bash
aws lambda get-function-configuration --function-name process-photo-upload --query '[Role,Environment.Variables]'
aws s3api list-buckets --query 'Buckets[].Name'
aws sqs list-queues
aws ec2 describe-vpcs --query 'Vpcs[].[VpcId,IsDefault,Tags[?Key==`Name`]|[0].Value]' --output text
aws iam get-role-policy --role-name tracemark-worker-task-role --policy-name tracemark-worker-sqs-s3
aws iam get-role --role-name tracemark-worker-task-role --query 'Role.AssumeRolePolicyDocument'
aws ecr list-images --repository-name tracemark-worker
aws autoscaling describe-auto-scaling-groups --query 'AutoScalingGroups[].[AutoScalingGroupName,DesiredCapacity,MaxSize]' --output text
aws ecs describe-clusters --clusters tracemark-cluster --query 'clusters[0].capacityProviders'
```

- A Lambda `process-photo-upload` é da versão antiga. Vamos criar a `tracemark-on-upload` com a role certa
  (passo 7) e apagar a antiga no fim.
- A policy inline da `tracemark-worker-task-role` será **substituída** pela do repositório no passo 6.
  A trust policy deve ter `ecs-tasks.amazonaws.com`.
- Se houver um Auto Scaling group do cluster com `DesiredCapacity` maior que 0 ou na VPC padrão, avise a equipe
  antes de seguir: ele pode criar instâncias na VPC errada.

## 1. Budget

O *My Zero-Spend Budget* ($0.01) já existe. No console: **Billing → Budgets → o budget → Alerts**. Confirmem que o
e-mail está **verificado**; se aparecer *Inactive*, cliquem em *Send verification*.

## 2. VPC e Security Groups

**No console:** VPC → *Create VPC* → **VPC and more**:

- *Name tag auto-generation*: `tracemark` · IPv4 CIDR `10.0.0.0/16`
- Availability Zones: **2** · Public subnets: **2** · Private subnets: **2**
- NAT gateways: **None** · VPC endpoints: **S3 Gateway**
- DNS hostnames e DNS resolution: marcados

**No CloudShell:**

```bash
source scripts/aws-vars.sh     # agora VPC, PUB e PRIV aparecem preenchidos

# sub-redes públicas dão IP público automaticamente (sem NAT, as EC2 precisam dele para falar com SQS/ECR)
for s in $PUB; do aws ec2 modify-subnet-attribute --subnet-id $s --map-public-ip-on-launch; done

# os nomes não podem começar com "sg-" (prefixo reservado aos IDs)
SG_API=$(aws ec2 create-security-group --vpc-id $VPC --group-name tracemark-api-sg \
  --description "API TraceMark (EC2)" --query GroupId --output text)
SG_WORKER=$(aws ec2 create-security-group --vpc-id $VPC --group-name tracemark-worker-sg \
  --description "Worker TraceMark (ECS)" --query GroupId --output text)
SG_RDS=$(aws ec2 create-security-group --vpc-id $VPC --group-name tracemark-rds-sg \
  --description "RDS TraceMark" --query GroupId --output text)

# 80: site (front + /api pelo nginx) · 8000: API direta (documentação em /docs)
aws ec2 authorize-security-group-ingress --group-id $SG_API --protocol tcp --port 80 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id $SG_API --protocol tcp --port 8000 --cidr 0.0.0.0/0
# SSH só do computador de quem vai acessar (descubra o IP em https://checkip.amazonaws.com no SEU navegador;
# o IP do CloudShell é outro). Repita para cada integrante que precisar.
aws ec2 authorize-security-group-ingress --group-id $SG_API --protocol tcp --port 22 --cidr SEU_IP/32
# banco: só aceita quem está nos SGs da API e do worker (referência a SG, não a IP)
aws ec2 authorize-security-group-ingress --group-id $SG_RDS --protocol tcp --port 5432 --source-group $SG_API
aws ec2 authorize-security-group-ingress --group-id $SG_RDS --protocol tcp --port 5432 --source-group $SG_WORKER
```

## 3. RDS PostgreSQL

```bash
DB_SENHA=$(openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 24); echo "SENHA MASTER: $DB_SENHA"  # guarde!

aws rds create-db-subnet-group --db-subnet-group-name tracemark-db-subnets \
  --db-subnet-group-description "Subredes privadas TraceMark" --subnet-ids $PRIV

aws rds create-db-instance --db-instance-identifier tracemark-db \
  --engine postgres --db-instance-class db.t4g.micro \
  --allocated-storage 20 --storage-type gp3 \
  --db-name tracemark --master-username postgres --master-user-password "$DB_SENHA" \
  --db-subnet-group-name tracemark-db-subnets --vpc-security-group-ids $SG_RDS \
  --no-publicly-accessible --no-multi-az --backup-retention-period 1 \
  --query 'DBInstance.DBInstanceStatus'
```

Leva de 10 a 15 minutos. Sigam para os próximos passos. O schema é aplicado no passo 8, pela EC2 da API.

## 4. Bucket S3

```bash
aws s3api create-bucket --bucket $BUCKET --create-bucket-configuration LocationConstraint=us-east-2
aws s3api put-public-access-block --bucket $BUCKET --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```

## 5. Filas SQS

```bash
aws sqs create-queue --queue-name tracemark-watermark-dlq --attributes MessageRetentionPeriod=1209600

cat > /tmp/fila.json <<EOF
{
  "VisibilityTimeout": "120",
  "ReceiveMessageWaitTimeSeconds": "20",
  "MessageRetentionPeriod": "345600",
  "RedrivePolicy": "{\"deadLetterTargetArn\":\"$DLQ_ARN\",\"maxReceiveCount\":\"3\"}"
}
EOF
aws sqs create-queue --queue-name tracemark-watermark --attributes file:///tmp/fila.json
source scripts/aws-vars.sh     # preenche QUEUE_URL
```

## 6. Roles IAM

As policies vêm de `backend/iam/`; a função `pol` (do `aws-vars.sh`) troca `REGIAO`, `CONTA` e `BUCKET` pelos valores reais.

```bash
# Lambda: só envia para a fila + logs
aws iam create-role --role-name tracemark-lambda-role --assume-role-policy-document file://backend/iam/trust-lambda.json
aws iam put-role-policy --role-name tracemark-lambda-role --policy-name tracemark-lambda-sqs \
  --policy-document "$(pol tracemark-lambda-role)"
aws iam attach-role-policy --role-name tracemark-lambda-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole

# API (EC2): URLs pré-assinadas de originals/ e watermarked/ + apagar foto do dono
aws iam create-role --role-name tracemark-api-role --assume-role-policy-document file://backend/iam/trust-ec2.json
aws iam put-role-policy --role-name tracemark-api-role --policy-name tracemark-api-s3 \
  --policy-document "$(pol tracemark-api-role)"
aws iam create-instance-profile --instance-profile-name tracemark-api-role
aws iam add-role-to-instance-profile --instance-profile-name tracemark-api-role --role-name tracemark-api-role

# Worker (ECS task role): já existe; substitui a policy inline pela do repositório
aws iam put-role-policy --role-name tracemark-worker-task-role --policy-name tracemark-worker-sqs-s3 \
  --policy-document "$(pol tracemark-worker-task-role)"

# Instância do cluster ECS: garante o instance profile da ecsInstanceRole
aws iam get-instance-profile --instance-profile-name ecsInstanceRole >/dev/null 2>&1 || {
  aws iam create-instance-profile --instance-profile-name ecsInstanceRole &&
  aws iam add-role-to-instance-profile --instance-profile-name ecsInstanceRole --role-name ecsInstanceRole; }
```

**Verificar:** `bash scripts/verificar-iam.sh` confere trust policies, policies gerenciadas, se as inline são idênticas
às de `backend/iam/` e simula o menor privilégio (o que cada role pode e não pode fazer). Serve também para a
apresentação.

## 7. Lambda + gatilho do S3

```bash
sleep 10   # roles novas levam alguns segundos para valer
(cd backend/lambda && zip -q /tmp/lambda.zip lambda_function.py)

aws lambda create-function --function-name tracemark-on-upload \
  --runtime python3.12 --architectures arm64 --handler lambda_function.lambda_handler \
  --role arn:aws:iam::$CONTA:role/tracemark-lambda-role --zip-file fileb:///tmp/lambda.zip \
  --memory-size 128 --timeout 10 --environment "Variables={QUEUE_URL=$QUEUE_URL}" \
  --query State

# o S3 pode invocar a Lambda (resource-based policy), só a partir deste bucket
aws lambda add-permission --function-name tracemark-on-upload --statement-id s3-invoke \
  --action lambda:InvokeFunction --principal s3.amazonaws.com \
  --source-arn arn:aws:s3:::$BUCKET --source-account $CONTA

LAMBDA_ARN=$(aws lambda get-function --function-name tracemark-on-upload --query Configuration.FunctionArn --output text)
cat > /tmp/gatilho.json <<EOF
{"LambdaFunctionConfigurations": [{
  "LambdaFunctionArn": "$LAMBDA_ARN",
  "Events": ["s3:ObjectCreated:*"],
  "Filter": {"Key": {"FilterRules": [{"Name": "prefix", "Value": "originals/"}]}}
}]}
EOF
aws s3api put-bucket-notification-configuration --bucket $BUCKET --notification-configuration file:///tmp/gatilho.json
```

Se o `create-function` responder *"The role defined for the function cannot be assumed"*, espere mais 10 s e repita.

**Testar:** um arquivo inválido deve virar mensagem com `reject_reason`:

```bash
echo teste > /tmp/teste.txt && aws s3 cp /tmp/teste.txt s3://$BUCKET/originals/teste.txt
sleep 5 && aws logs tail /aws/lambda/tracemark-on-upload --since 5m   # "rejeitada, enviada para marcar ERRO"
aws sqs get-queue-attributes --queue-url $QUEUE_URL --attribute-names ApproximateNumberOfMessages
aws s3 rm s3://$BUCKET/originals/teste.txt
```

A mensagem fica na fila até o worker subir (passo 10). Como `teste` não é UUID, ele a descarta.

## 8. EC2 da API + front

Na mesma instância rodam dois containers: a **API** (porta 8000) e o **front** num nginx (porta 80), que também
repassa `/api` para a API. O navegador acessa tudo em `http://API_IP/`, na mesma origem, sem CORS entre front e API.

**No CloudShell:**

```bash
cd ~ && aws ec2 create-key-pair --key-name tracemark-api --key-type ed25519 \
  --query KeyMaterial --output text > tracemark-api.pem && chmod 400 tracemark-api.pem && cd ~/tracemark
# baixe ~/tracemark-api.pem em Actions → Download file. Compartilhe com a equipe por canal privado; nunca no git.

AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
  --query Parameter.Value --output text)
aws ec2 run-instances --image-id $AMI --instance-type t3.micro --key-name tracemark-api \
  --subnet-id $PUB1 --security-group-ids $SG_API --associate-public-ip-address \
  --iam-instance-profile Name=tracemark-api-role \
  --user-data file://backend/ec2-api/user-data.sh \
  --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 \
  --block-device-mappings '[{"DeviceName":"/dev/xvda","Ebs":{"VolumeSize":8,"VolumeType":"gp3"}}]' \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=tracemark-api}]' \
  --query 'Instances[0].InstanceId' --output text

sleep 30 && source scripts/aws-vars.sh   # preenche API_IP e DB_ENDPOINT
aws rds wait db-instance-available --db-instance-identifier tracemark-db && echo "RDS pronto: $DB_ENDPOINT"
```

`HttpPutResponseHopLimit=2` permite que o container da API pegue as credenciais da instance role.

**No seu computador** (aguarde ~3 min para o user data instalar o Docker):

```bash
chmod 400 tracemark-api.pem
ssh -i tracemark-api.pem ec2-user@API_IP
```

**Na EC2:**

```bash
cloud-init status --wait                       # espera o user data terminar
git clone -b feat/api-ec2 https://github.com/Nayz751/Computa-o-em-nuvem.git tracemark && cd tracemark
DB_ENDPOINT=COLE_O_ENDPOINT_DO_RDS

# schema + usuário da aplicação (o psql pede a SENHA MASTER do passo 3)
psql "host=$DB_ENDPOINT user=postgres dbname=tracemark sslmode=require" -f backend/rds/schema.sql
# senha só com letras e números: caracteres como # @ / : precisariam ser codificados nas URLs de conexão
APP_SENHA=$(openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 24); echo "SENHA tracemark_app: $APP_SENHA"  # guarde!
psql "host=$DB_ENDPOINT user=postgres dbname=tracemark sslmode=require" -c \
  "CREATE USER tracemark_app WITH PASSWORD '$APP_SENHA';
   GRANT SELECT, INSERT, UPDATE, DELETE ON users, events, photos, comments TO tracemark_app;"

# configuração da API
cd backend/ec2-api
cat > .env <<EOF
AWS_REGION=us-east-2
S3_BUCKET=COLE_O_NOME_DO_BUCKET
DATABASE_URL=postgresql+psycopg://tracemark_app:$APP_SENHA@$DB_ENDPOINT:5432/tracemark?sslmode=require
JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
CORS_ORIGINS=http://localhost:5173
EOF
docker compose --profile web up -d --build     # API + front; se der "permission denied", saia e entre de novo no SSH
curl localhost:8000/health                     # {"status":"ok"}  (API direto)
curl localhost/api/health                      # {"status":"ok"}  (pelo nginx do front)
```

O primeiro build leva alguns minutos (instala as dependências do front). No navegador:

- `http://API_IP/` → o site
- `http://API_IP:8000/docs` → documentação da API

Se não abrir, confira as portas 80 e 8000 no `tracemark-api-sg`.

## 9. CORS do bucket

O navegador faz o PUT direto no S3, então o bucket precisa aceitar a origem do front, que é `http://API_IP`
(o site servido pela EC2). `localhost:5173` fica para quem roda o front no próprio computador. No CloudShell:

```bash
cat > /tmp/cors.json <<EOF
{"CORSRules": [{
  "AllowedOrigins": ["http://localhost:5173", "http://$API_IP"],
  "AllowedMethods": ["PUT", "GET"], "AllowedHeaders": ["*"], "MaxAgeSeconds": 3000
}]}
EOF
aws s3api put-bucket-cors --bucket $BUCKET --cors-configuration file:///tmp/cors.json
```

O IP público muda quando a EC2 é parada e ligada de novo: repita este passo quando isso acontecer. O front não
precisa ser recompilado, porque usa `/api` relativo.

## 10. Worker no ECS

O ECR (`tracemark-worker`) e o cluster (`tracemark-cluster`) já existem. Falta publicar a imagem nova, registrar a
task definition, colocar uma instância EC2 no cluster e criar o service.

```bash
# imagem (o worker mudou: reject_reason)
REG=$CONTA.dkr.ecr.us-east-2.amazonaws.com
aws ecr get-login-password | docker login --username AWS --password-stdin $REG
docker build --platform linux/amd64 -t $REG/tracemark-worker:latest backend/ecs-worker
docker push $REG/tracemark-worker:latest

# logs com retenção curta (custo)
aws logs create-log-group --log-group-name /ecs/tracemark-worker
aws logs put-retention-policy --log-group-name /ecs/tracemark-worker --retention-in-days 7

# task definition: preenche conta e banco num arquivo temporário (contém senha: não vai para o git).
# Em Python e não com sed: aceita qualquer caractere na senha e a codifica para a URL (# @ / : quebrariam a conexão).
read -s -p "Senha do tracemark_app: " APP_SENHA; echo
export APP_SENHA CONTA DB_ENDPOINT
python3 - <<'EOF'
import json, os, urllib.parse
texto = open('backend/ecs-worker/task-definition.json').read().replace('SUA_CONTA', os.environ['CONTA'])
task = json.loads(texto)
senha = urllib.parse.quote(os.environ['APP_SENHA'], safe='')
for var in task['containerDefinitions'][0]['environment']:
    if var['name'] == 'DATABASE_URL':
        var['value'] = f"postgres://tracemark_app:{senha}@{os.environ['DB_ENDPOINT']}:5432/tracemark"
json.dump(task, open('/tmp/task.json', 'w'), indent=2)
EOF
grep -o 'https://sqs[^"]*' /tmp/task.json                           # conferência: .../tracemark-watermark
grep -c 'SUA_CONTA\|USUARIO:SENHA\|ENDPOINT_DO_RDS' /tmp/task.json   # conferência: 0
aws ecs register-task-definition --cli-input-json file:///tmp/task.json --query 'taskDefinition.revision'
rm /tmp/task.json

# instância do cluster: AMI ECS-optimized, sub-rede pública, SG do worker, registra no tracemark-cluster
ECS_AMI=$(aws ssm get-parameter --name /aws/service/ecs/optimized-ami/amazon-linux-2023/recommended/image_id \
  --query Parameter.Value --output text)
aws ec2 run-instances --image-id $ECS_AMI --instance-type t3.micro \
  --subnet-id $PUB2 --security-group-ids $SG_WORKER --associate-public-ip-address \
  --iam-instance-profile Name=ecsInstanceRole \
  --user-data file://backend/ecs-worker/ecs-instance-user-data.sh \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=tracemark-ecs-worker}]' \
  --query 'Instances[0].InstanceId' --output text

# aguarde 1–2 min até aparecer 1 instância registrada
aws ecs describe-clusters --clusters tracemark-cluster --query 'clusters[0].registeredContainerInstancesCount'

# service: o ECS mantém 1 container rodando sempre (sobe outro se cair)
aws ecs create-service --cluster tracemark-cluster --service-name tracemark-worker \
  --task-definition tracemark-worker --desired-count 1 --launch-type EC2 --query 'service.status'
# se o service já existir (tentativa anterior), aponte-o para a revisão nova:
# aws ecs update-service --cluster tracemark-cluster --service tracemark-worker --task-definition tracemark-worker --force-new-deployment

aws logs tail /ecs/tracemark-worker --follow   # "ouvindo a fila ..." e o descarte da mensagem "teste"
```

A AMI ECS-optimized usa um disco de 30 GB. Somado aos 8 GB da API, passa um pouco dos 30 GB do free tier: custa
centavos por mês, coberto pelos créditos. Uma instância avulsa não é recriada se morrer; o manual descreve a
alternativa com Auto Scaling group (1/1/1) pelo console, se quiserem.

## 11. Teste de ponta a ponta

No CloudShell, com qualquer foto `.jpg` em `foto.jpg` (envie por *Actions → Upload file*):

```bash
API=http://$API_IP:8000
json() { python3 -c "import sys,json; print(json.load(sys.stdin)$1)"; }

TOKEN=$(curl -s -X POST $API/auth/register -H 'content-type: application/json' \
  -d '{"name":"Fotografo Teste","email":"foto@teste.com","password":"senha123","role":"FOTOGRAFO"}' | json '["token"]')
SIZE=$(stat -c %s foto.jpg)
UPLOAD=$(curl -s -X POST $API/photos -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d "{\"eventName\":\"Teste\",\"city\":\"Fortaleza\",\"date\":\"2026-11-29\",\"price\":10,
       \"files\":[{\"filename\":\"foto.jpg\",\"contentType\":\"image/jpeg\",\"size\":$SIZE}]}" \
  | json '["uploads"][0]["uploadUrl"]')
curl -s -o /dev/null -w 'PUT no S3: %{http_code}\n' -X PUT -H 'Content-Type: image/jpeg' --upload-file foto.jpg "$UPLOAD"

sleep 20
curl -s "$API/photos?mine=true" -H "Authorization: Bearer $TOKEN" | json '[0]["status"]'   # PUBLICAVEL
aws s3 ls s3://$BUCKET/watermarked/
```

Se ficar `PENDENTE`, siga o caminho: logs da Lambda → mensagens na fila → logs do worker
(`aws logs tail /ecs/tracemark-worker --since 10m`).

**Pelo navegador** (o teste que vale para a apresentação): abra `http://API_IP/` em duas janelas, uma com um
fotógrafo e outra anônima com um corredor. Envie uma foto pelo fotógrafo: em alguns segundos ela aparece com marca
d'água no mural do corredor, sem recarregar, e o sino do fotógrafo avisa a publicação. Na página da foto, o fotógrafo vê
o original e o corredor vê a versão com marca.

### Limpar a tentativa anterior

Só depois do teste de ponta a ponta passar. O inventário de 29/11 encontrou estes recursos antigos, que não fazem
parte da arquitetura final:

```bash
# 1) confira se o bucket antigo tem algo que a equipe queira guardar
aws s3 ls s3://541778-26 --recursive --summarize | tail -3

# 2) apague (irreversível)
aws lambda delete-function --function-name process-photo-upload
aws sqs delete-queue --queue-url https://sqs.us-east-2.amazonaws.com/$CONTA/photo-processing-queue
aws sqs delete-queue --queue-url https://sqs.us-east-2.amazonaws.com/$CONTA/photo-processing-dlq
aws s3 rb s3://541778-26 --force          # --force apaga também os arquivos dentro
for p in $(aws iam list-attached-role-policies --role-name lambda-photo-upload-role --query 'AttachedPolicies[].PolicyArn' --output text); do
  aws iam detach-role-policy --role-name lambda-photo-upload-role --policy-arn $p; done
for p in $(aws iam list-role-policies --role-name lambda-photo-upload-role --query 'PolicyNames' --output text); do
  aws iam delete-role-policy --role-name lambda-photo-upload-role --policy-name $p; done
aws iam delete-role --role-name lambda-photo-upload-role
```

## 12. Desligar no fim do dia

EC2 e RDS ligados consomem créditos 24 h por dia.

```bash
IDS=$(aws ec2 describe-instances --filters "Name=tag:Name,Values=tracemark-api,tracemark-ecs-worker" \
  "Name=instance-state-name,Values=running" --query 'Reservations[].Instances[].InstanceId' --output text)
aws ec2 stop-instances --instance-ids $IDS
aws rds stop-db-instance --db-instance-identifier tracemark-db
```

Para religar: `aws ec2 start-instances --instance-ids ...` e `aws rds start-db-instance --db-instance-identifier tracemark-db`.
O IP da API muda (refaça o passo 9). Os containers sobem sozinhos com a instância (`restart: unless-stopped`). O RDS parado volta a ligar sozinho depois de 7 dias.
