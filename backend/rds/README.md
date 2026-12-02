# Amazon RDS — PostgreSQL

Guarda usuários, eventos (corridas), fotos (preço, dono, evento, status) e comentários. O status da foto é o placar do pipeline:
`PENDENTE` → `PUBLICAVEL` ou `ERRO`.

**Criar:** RDS → Create database → Standard create → PostgreSQL · template Free tier · **Single-AZ** ·
`db.t4g.micro`/`db.t3.micro` · 20 GB gp3 sem autoscaling · VPC `tracemark` · subnet group com as **2 sub-redes privadas** ·
Public access **No** · SG `tracemark-rds-sg` · *Initial database name* `tracemark` · backup 1 dia.

**Schema:** [`schema.sql`](schema.sql) — tabelas, trigger de `pg_notify` para o mural em tempo real e o usuário `tracemark_app`.
