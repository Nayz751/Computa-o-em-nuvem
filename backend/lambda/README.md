# AWS Lambda — `tracemark-on-upload`

Disparada pelo S3 a cada arquivo novo em `originals/`. Valida o arquivo e envia uma mensagem para a fila SQS
`tracemark-watermark`. Não processa imagem nem acessa o banco: só faz a ponte entre o evento e a fila.

- Runtime: Python 3.12 · memória 128 MB · timeout 10 s · **fora da VPC**
- Role: `tracemark-lambda-role` (ver [`../iam`](../iam))
- Variável de ambiente: `QUEUE_URL`
- Gatilho: S3 → *All object create events* → prefixo **`originals/`** (impede loop: o worker grava em `watermarked/`)

## Regras

| Arquivo | O que a Lambda faz |
| --- | --- |
| `originals/<id>.jpg`, `.jpeg` ou `.png`, até 10 MB | envia `{photo_id, bucket, key}` |
| extensão não permitida ou acima de 10 MB | envia a mesma mensagem com `reject_reason`; o worker marca a foto como `ERRO` com esse motivo |
| fora de `originals/`, em subpasta ou sem nome (`originals/.jpg`) | ignora: não dá para saber de qual foto se trata |

Se o envio para a fila falhar, a exceção sobe e o S3 tenta invocar a Lambda de novo.

## Testes

```bash
pip install boto3 pytest
pytest -v
```

Para testar no console, use [`sample_s3_event.json`](sample_s3_event.json) como evento de teste.
