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

**Ciclo de vida:** a Lambda envia → o worker recebe (fica invisível por 120 s) → sucesso: grava no S3, atualiza o RDS e
apaga a mensagem → falha transitória: não apaga, a mensagem volta após 120 s → na 3ª falha vai para a DLQ.
