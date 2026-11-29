# Carrega as variáveis usadas em docs/DEPLOY.md, descobrindo os IDs pelos nomes dos recursos.
# SOMENTE LEITURA. Use "source" (não "bash"), no início de cada sessão do CloudShell:
#   source scripts/aws-vars.sh
# Recursos que ainda não existem aparecem como "None" ou vazios — normal antes de criá-los.

export AWS_REGION=us-east-2 AWS_DEFAULT_REGION=us-east-2 AWS_PAGER=""

export CONTA=$(aws sts get-caller-identity --query Account --output text)
export BUCKET="tracemark-fotos-$CONTA"  # nome de bucket é global; a conta no nome garante que é único

export VPC=$(aws ec2 describe-vpcs --filters "Name=tag:Name,Values=tracemark-vpc" --query 'Vpcs[0].VpcId' --output text)
export PUB=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC" "Name=tag:Name,Values=*public*" \
  --query "Subnets[].SubnetId" --output text 2>/dev/null)
export PRIV=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC" "Name=tag:Name,Values=*private*" \
  --query "Subnets[].SubnetId" --output text 2>/dev/null)
export PUB1=$(echo "$PUB" | awk '{print $1}') PUB2=$(echo "$PUB" | awk '{print $NF}')

_sg() {
  aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=$1" \
    --query 'SecurityGroups[0].GroupId' --output text 2>/dev/null
}
export SG_API=$(_sg tracemark-api-sg) SG_WORKER=$(_sg tracemark-worker-sg) SG_RDS=$(_sg tracemark-rds-sg)

export QUEUE_URL=$(aws sqs get-queue-url --queue-name tracemark-watermark --query QueueUrl --output text 2>/dev/null)
export DLQ_ARN="arn:aws:sqs:$AWS_REGION:$CONTA:tracemark-watermark-dlq"
export DB_ENDPOINT=$(aws rds describe-db-instances --db-instance-identifier tracemark-db \
  --query 'DBInstances[0].Endpoint.Address' --output text 2>/dev/null)
export API_IP=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=tracemark-api" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)

# substitui REGIAO/CONTA/BUCKET nas policies de backend/iam
pol() { sed -e "s/REGIAO/$AWS_REGION/g" -e "s/CONTA/$CONTA/g" -e "s/BUCKET/$BUCKET/g" "backend/iam/$1.json"; }

cat <<EOF
CONTA=$CONTA  BUCKET=$BUCKET
VPC=$VPC
PUB=$PUB
PRIV=$PRIV
SG_API=$SG_API  SG_WORKER=$SG_WORKER  SG_RDS=$SG_RDS
QUEUE_URL=$QUEUE_URL
DB_ENDPOINT=$DB_ENDPOINT
API_IP=$API_IP
EOF
