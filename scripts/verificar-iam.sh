#!/usr/bin/env bash
# Verifica as roles IAM do TraceMark — SOMENTE LEITURA.
#   1) cada role existe, com a trust policy e as policies gerenciadas certas
#   2) as policies inline são idênticas às de backend/iam/ (com REGIAO/CONTA/BUCKET preenchidos)
#   3) menor privilégio na prática: o simulador da AWS diz o que cada role pode e NÃO pode fazer
# Rodar no CloudShell, na raiz do repositório:  bash scripts/verificar-iam.sh

cd "$(dirname "$0")/.." || exit 1
source scripts/aws-vars.sh >/dev/null

ok()    { printf '  \033[32m✔\033[0m %s\n' "$1"; }
falha() { printf '  \033[31m✘\033[0m %s\n' "$1"; ERROS=$((ERROS + 1)); }
ERROS=0
canon() { python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin), sort_keys=True, indent=2))'; }

printf '\n\033[1m1. Roles, trust policies e policies gerenciadas\033[0m\n'
check_role() {  # role  serviço-esperado  gerenciada-esperada(opcional)
  local servico gerenciadas
  if ! servico=$(aws iam get-role --role-name "$1" --query 'Role.AssumeRolePolicyDocument.Statement[].Principal.Service' --output text 2>/dev/null); then
    falha "$1 não existe"; return
  fi
  [ "$servico" = "$2" ] && ok "$1 — assumida por $servico" || falha "$1 — trust policy: '$servico' (esperado '$2')"
  gerenciadas=$(aws iam list-attached-role-policies --role-name "$1" --query 'AttachedPolicies[].PolicyName' --output text)
  if [ -n "${3:-}" ]; then
    [ "$gerenciadas" = "$3" ] && ok "  gerenciada: $3" || falha "  gerenciadas: '${gerenciadas:-nenhuma}' (esperado '$3')"
  elif [ -n "$gerenciadas" ]; then
    falha "  não deveria ter policy gerenciada: $gerenciadas"
  fi
}
check_role tracemark-lambda-role      lambda.amazonaws.com    AWSLambdaBasicExecutionRole
check_role tracemark-api-role         ec2.amazonaws.com
check_role tracemark-worker-task-role ecs-tasks.amazonaws.com
check_role ecsTaskExecutionRole       ecs-tasks.amazonaws.com AmazonECSTaskExecutionRolePolicy
check_role ecsInstanceRole            ec2.amazonaws.com       AmazonEC2ContainerServiceforEC2Role

for perfil in tracemark-api-role ecsInstanceRole; do
  role=$(aws iam get-instance-profile --instance-profile-name "$perfil" --query 'InstanceProfile.Roles[0].RoleName' --output text 2>/dev/null)
  [ "$role" = "$perfil" ] && ok "instance profile $perfil → role $role" || falha "instance profile $perfil ausente ou sem a role"
done

printf '\n\033[1m2. Policies inline iguais às do repositório (backend/iam/)\033[0m\n'
check_inline() {  # role  nome-da-policy  arquivo-em-backend/iam
  local esperado atual extras
  esperado=$(pol "$3" | canon)
  if ! atual=$(aws iam get-role-policy --role-name "$1" --policy-name "$2" --query PolicyDocument --output json 2>/dev/null | canon); then
    falha "$1: policy inline '$2' não existe"; return
  fi
  if [ "$esperado" = "$atual" ]; then ok "$1/$2 = backend/iam/$3.json"
  else falha "$1/$2 difere de backend/iam/$3.json:"; diff <(echo "$esperado") <(echo "$atual") | sed 's/^/      /'; fi
  extras=$(aws iam list-role-policies --role-name "$1" --query "PolicyNames[?@!='$2']" --output text)
  [ -z "$extras" ] || falha "  $1 tem policies inline a mais: $extras"
}
check_inline tracemark-lambda-role      tracemark-lambda-sqs    tracemark-lambda-role
check_inline tracemark-api-role         tracemark-api-s3        tracemark-api-role
check_inline tracemark-worker-task-role tracemark-worker-sqs-s3 tracemark-worker-task-role

printf '\n\033[1m3. Menor privilégio na prática (simulador da AWS)\033[0m\n'
# simulate-custom-policy avalia SÓ as policies da role (lidas da conta agora).
# Não usamos simulate-principal-policy porque ele também aplica as SCPs do plano gratuito, que sem o contexto
# completo do pedido aparecem como explicitDeny até para ações que funcionam de verdade.
FILA="arn:aws:sqs:$AWS_REGION:$CONTA:tracemark-watermark"
ORIG="arn:aws:s3:::$BUCKET/originals/teste.jpg"
MARCA="arn:aws:s3:::$BUCKET/watermarked/teste.jpg"
compact() { python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin), separators=(",",":")))'; }
policies_da_role() {  # imprime cada policy (inline e gerenciada) da role, uma por linha
  local nome arn versao
  for nome in $(aws iam list-role-policies --role-name "$1" --query 'PolicyNames' --output text); do
    aws iam get-role-policy --role-name "$1" --policy-name "$nome" --query PolicyDocument --output json | compact
  done
  for arn in $(aws iam list-attached-role-policies --role-name "$1" --query 'AttachedPolicies[].PolicyArn' --output text); do
    versao=$(aws iam get-policy --policy-arn "$arn" --query Policy.DefaultVersionId --output text)
    aws iam get-policy-version --policy-arn "$arn" --version-id "$versao" --query PolicyVersion.Document --output json | compact
  done
}
declare -A DOCS
for role in tracemark-lambda-role tracemark-worker-task-role tracemark-api-role; do DOCS[$role]=$(policies_da_role "$role"); done
espera() {  # esperado  role  ação  recurso  descrição
  local r docs=()
  mapfile -t docs <<< "${DOCS[$2]}"
  r=$(aws iam simulate-custom-policy --policy-input-list "${docs[@]}" \
        --action-names "$3" --resource-arns "$4" --query 'EvaluationResults[0].EvalDecision' --output text 2>&1)
  if [ "$1" = allowed ]; then [ "$r" = allowed ] && ok "pode    $5" || falha "deveria poder $5 (veio: $r)"
  else case "$r" in implicitDeny|explicitDeny) ok "NÃO pode $5" ;; allowed) falha "NÃO deveria poder $5" ;;
         *) falha "não consegui simular $5: $r" ;; esac; fi
}
espera allowed tracemark-lambda-role      sqs:SendMessage    "$FILA"  "Lambda: enviar mensagem para a fila"
espera denied tracemark-lambda-role      sqs:ReceiveMessage "$FILA"  "Lambda: ler mensagens da fila"
espera denied tracemark-lambda-role      s3:GetObject       "$ORIG"  "Lambda: ler fotos do S3"
espera allowed tracemark-worker-task-role s3:GetObject       "$ORIG"  "worker: ler o original"
espera allowed tracemark-worker-task-role s3:PutObject       "$MARCA" "worker: gravar a versão com marca d'água"
espera denied tracemark-worker-task-role s3:PutObject       "$ORIG"  "worker: gravar em originals/"
espera denied tracemark-worker-task-role s3:DeleteObject    "$ORIG"  "worker: apagar o original"
espera allowed tracemark-worker-task-role sqs:DeleteMessage  "$FILA"  "worker: apagar mensagem processada"
espera denied tracemark-worker-task-role sqs:SendMessage    "$FILA"  "worker: enviar mensagens para a fila"
espera allowed tracemark-api-role         s3:PutObject       "$ORIG"  "API: assinar upload em originals/"
espera allowed tracemark-api-role         s3:DeleteObject    "$MARCA" "API: apagar foto do dono"
espera denied tracemark-api-role         sqs:ReceiveMessage "$FILA"  "API: acessar a fila"
espera denied tracemark-api-role         s3:GetObject       "arn:aws:s3:::outro-bucket/x.jpg" "API: ler outro bucket"

echo
if [ "$ERROS" -eq 0 ]; then printf '\033[32mTudo certo: IAM conforme o repositório e com menor privilégio.\033[0m\n'
else printf '\033[31m%d problema(s) acima.\033[0m\n' "$ERROS"; fi
