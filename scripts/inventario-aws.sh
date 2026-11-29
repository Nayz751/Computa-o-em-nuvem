#!/usr/bin/env bash
# Inventário dos recursos do TraceMark na AWS — SOMENTE LEITURA (describe/list/get; não cria nem altera nada).
#
# Rodar no AWS CloudShell (ícone >_ no topo do console), que já vem autenticado e na região da conta:
#   bash inventario-aws.sh
# Para outra região:  AWS_REGION=us-east-2 bash inventario-aws.sh

set -uo pipefail
export AWS_PAGER=""
REGIAO="${AWS_REGION:-$(aws configure get region 2>/dev/null)}"
REGIAO="${REGIAO:-us-east-2}"
export AWS_DEFAULT_REGION="$REGIAO"

titulo() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }
ok()     { printf '  \033[32m✔\033[0m %s\n' "$1"; }
falta()  { printf '  \033[33m✘\033[0m %s\n' "$1"; }
alerta() { printf '  \033[31m⚠ %s\033[0m\n' "$1"; }

CONTA=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) || {
  echo "Sem credenciais da AWS. Rode no CloudShell ou configure a AWS CLI."; exit 1; }
echo "Conta: $CONTA · Região: $REGIAO"

titulo "1. AWS Budgets"
aws budgets describe-budgets --account-id "$CONTA" \
  --query 'Budgets[].[BudgetName,BudgetLimit.Amount,BudgetLimit.Unit]' --output text 2>/dev/null \
  | sed 's/^/  /' || falta "não consegui ler os budgets"
echo "  (confira no console se o e-mail de alerta está verificado)"

titulo "2. VPC, sub-redes e Security Groups"
VPC=$(aws ec2 describe-vpcs --filters "Name=tag:Name,Values=tracemark*" --query 'Vpcs[0].VpcId' --output text)
if [ "$VPC" != "None" ] && [ -n "$VPC" ]; then
  ok "VPC tracemark: $VPC"
  aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC" \
    --query 'Subnets[].[Tags[?Key==`Name`]|[0].Value,AvailabilityZone,CidrBlock,MapPublicIpOnLaunch]' --output text \
    | sed 's/^/    sub-rede: /'
  for SG in tracemark-api-sg tracemark-worker-sg tracemark-rds-sg; do
    ID=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=$SG" \
      --query 'SecurityGroups[0].GroupId' --output text)
    [ "$ID" != "None" ] && ok "$SG: $ID" || falta "$SG não existe"
  done
  aws ec2 describe-vpc-endpoints --filters "Name=vpc-id,Values=$VPC" --query 'VpcEndpoints[].ServiceName' --output text \
    | grep -q s3 && ok "endpoint S3 (gateway)" || falta "endpoint S3 (gateway) não existe"
else
  falta "nenhuma VPC com nome tracemark*"
fi
NAT=$(aws ec2 describe-nat-gateways --filter "Name=state,Values=available,pending" --query 'length(NatGateways)' --output text)
[ "$NAT" != "0" ] && alerta "$NAT NAT Gateway(s) ativo(s) — cobrado por hora! Apague." || ok "nenhum NAT Gateway"

titulo "3. Bucket S3"
BUCKETS=$(aws s3api list-buckets --query 'Buckets[?starts_with(Name,`tracemark`)].Name' --output text)
if [ -n "$BUCKETS" ]; then
  for B in $BUCKETS; do
    ok "bucket $B"
    aws s3api get-public-access-block --bucket "$B" --query 'PublicAccessBlockConfiguration.BlockPublicPolicy' \
      --output text 2>/dev/null | grep -q True && ok "  acesso público bloqueado" || alerta "  acesso público NÃO bloqueado"
    aws s3api get-bucket-cors --bucket "$B" >/dev/null 2>&1 && ok "  CORS configurado" || falta "  sem CORS (o upload do navegador vai falhar)"
    aws s3api get-bucket-notification-configuration --bucket "$B" \
      --query 'LambdaFunctionConfigurations[].Filter.Key.FilterRules[].Value' --output text 2>/dev/null \
      | grep -q originals && ok "  gatilho da Lambda em originals/" || falta "  sem gatilho da Lambda em originals/"
  done
else
  falta "nenhum bucket tracemark*"
fi

titulo "4. RDS PostgreSQL"
aws rds describe-db-instances \
  --query 'DBInstances[].[DBInstanceIdentifier,DBInstanceStatus,DBInstanceClass,MultiAZ,PubliclyAccessible,Endpoint.Address]' \
  --output text | while read -r ID STATUS CLASSE MULTI PUBLICO ENDPOINT; do
    ok "$ID ($STATUS, $CLASSE) endpoint: $ENDPOINT"
    [ "$MULTI" = "True" ] && alerta "  Multi-AZ ligado — dobra o custo"
    [ "$PUBLICO" = "True" ] && alerta "  acesso público ligado — deveria ser No"
  done
[ "$(aws rds describe-db-instances --query 'length(DBInstances)' --output text)" = "0" ] && falta "nenhuma instância RDS"

titulo "5. Filas SQS"
for Q in tracemark-watermark-dlq tracemark-watermark; do
  URL=$(aws sqs get-queue-url --queue-name "$Q" --query QueueUrl --output text 2>/dev/null)
  if [ -n "$URL" ]; then
    ok "$Q: $URL"
    aws sqs get-queue-attributes --queue-url "$URL" \
      --attribute-names VisibilityTimeout ReceiveMessageWaitTimeSeconds RedrivePolicy ApproximateNumberOfMessages \
      --query 'Attributes' --output json | sed 's/^/    /'
  else
    falta "$Q não existe"
  fi
done

titulo "6. Roles IAM"
for R in tracemark-lambda-role tracemark-worker-task-role tracemark-api-role ecsTaskExecutionRole ecsInstanceRole; do
  if aws iam get-role --role-name "$R" >/dev/null 2>&1; then
    INLINE=$(aws iam list-role-policies --role-name "$R" --query 'PolicyNames' --output text)
    GERENCIADAS=$(aws iam list-attached-role-policies --role-name "$R" --query 'AttachedPolicies[].PolicyName' --output text)
    ok "$R — inline: ${INLINE:-nenhuma} · gerenciadas: ${GERENCIADAS:-nenhuma}"
    echo "$GERENCIADAS" | grep -qE 'FullAccess' && alerta "  policy *FullAccess anexada — tira ponto de menor privilégio"
  else
    falta "$R não existe"
  fi
done

titulo "7. Lambda"
aws lambda get-function-configuration --function-name tracemark-on-upload \
  --query '[FunctionName,Runtime,Role,Environment.Variables.QUEUE_URL]' --output text 2>/dev/null \
  | sed 's/^/  ✔ /' || falta "tracemark-on-upload não existe"
OUTRAS=$(aws lambda list-functions --query 'Functions[].FunctionName' --output text)
[ -n "$OUTRAS" ] && echo "  funções na conta: $OUTRAS"

titulo "8. EC2 (API e cluster)"
aws ec2 describe-instances --filters "Name=instance-state-name,Values=pending,running,stopped" \
  --query 'Reservations[].Instances[].[Tags[?Key==`Name`]|[0].Value,InstanceType,State.Name,PublicIpAddress,IamInstanceProfile.Arn]' \
  --output text | sed 's/^/  /'
[ "$(aws ec2 describe-addresses --query 'length(Addresses)' --output text)" != "0" ] && alerta "Elastic IP alocado — cobrado"
LB=$(aws elbv2 describe-load-balancers --query 'length(LoadBalancers)' --output text 2>/dev/null)
[ -n "$LB" ] && [ "$LB" != "0" ] && alerta "$LB Load Balancer(s) — cobrado por hora e não é exigido"

titulo "9. ECR e ECS"
aws ecr describe-repositories --repository-names tracemark-worker --query 'repositories[0].repositoryUri' \
  --output text 2>/dev/null | sed 's/^/  ✔ ECR: /' || falta "repositório ECR tracemark-worker não existe"
CLUSTER=$(aws ecs describe-clusters --clusters tracemark-cluster \
  --query 'clusters[?status==`ACTIVE`].[clusterName,registeredContainerInstancesCount,runningTasksCount]' --output text)
if [ -n "$CLUSTER" ]; then
  ok "cluster (nome, instâncias, tasks rodando): $CLUSTER"
  aws ecs list-services --cluster tracemark-cluster --query 'serviceArns' --output text | sed 's/^/    serviços: /'
else
  falta "cluster tracemark-cluster não existe"
fi

echo
echo "Fim. Nada foi alterado. ✘ = falta criar · ⚠ = risco de custo ou de segurança."
