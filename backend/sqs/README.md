# Amazon SQS — filas

Duas filas **Standard**. Crie a DLQ primeiro.

| Fila | Configuração |
| --- | --- |
| `tracemark-watermark-dlq` | retenção 14 dias |
| `tracemark-watermark` | visibility timeout **120 s** · receive wait time **20 s** (long polling) · retenção 4 dias · DLQ `tracemark-watermark-dlq` com **maximum receives 3** · access policy Basic |

**Mensagem** (enviada pela Lambda, consumida pelo worker):

```json
{ "photo_id": "<uuid>", "bucket": "tracemark-fotos-xyz", "key": "originals/<uuid>.jpg" }
```

Se a Lambda recusar o arquivo (formato não permitido ou acima de 10 MB), a mensagem vai do mesmo jeito, com o
motivo em `reject_reason`. A Lambda fica fora da VPC e não fala com o RDS, então quem marca a foto como `ERRO` é o
worker. Sem isso, a foto ficaria `PENDENTE` para sempre:

```json
{ "photo_id": "<uuid>", "bucket": "…", "key": "originals/<uuid>.jpg", "reject_reason": "Arquivo acima de 10 MB." }
```

**Ciclo de vida:** a Lambda envia → o worker recebe (fica invisível por 120 s) → sucesso: grava no S3, atualiza o RDS e
apaga a mensagem → falha transitória: não apaga, a mensagem volta após 120 s → na 3ª falha vai para a DLQ.
