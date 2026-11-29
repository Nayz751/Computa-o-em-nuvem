# VPC e Security Groups

EC2 em sub-rede pública, RDS em sub-rede privada, **sem NAT Gateway** (cobrado por hora).

**Criar:** VPC → Create VPC → *VPC and more* → nome `tracemark`, CIDR `10.0.0.0/16`, **2 AZs**, 2 sub-redes públicas,
2 privadas, NAT **None**, VPC endpoint **S3 Gateway**, DNS hostnames/resolution habilitados.
Nas sub-redes públicas, ativar *Auto-assign public IPv4*.

| Security Group | Inbound | Usado em |
| --- | --- | --- |
| `sg-api` | porta da API (8000 ou 80) de `0.0.0.0/0`; 22 só do seu IP | EC2 da API |
| `sg-worker` | nenhuma | EC2 do cluster ECS |
| `sg-rds` | 5432 com origem **`sg-api`** e **`sg-worker`** (referência a SG, não IP) | RDS |

A **Lambda fica fora da VPC**: só fala com o SQS (serviço público); dentro da VPC exigiria NAT ou endpoint pago.

**Acessar o banco do seu computador** (túnel pela EC2 da API, sem expor o RDS):

```bash
ssh -i chave.pem -N -L 5432:ENDPOINT_DO_RDS:5432 ec2-user@IP_DA_API
```
