# Lambda - pipeline de processamento

## função Lambda

- **Nome:** `process-photo-upload`
- **Runtime:** Python 3.12
- **Região:** us-east-2 (Ohio)

## funcionamento

a Lambda é acionada quando uma foto é enviada para a pasta `originals/` do bucket S3

Quando isso acontece, ela verifica se o arquivo possui uma extensão permitida e se estiver tudo certo, envia uma mensagem para a fila SQS com as informações da foto

entao, o Worker que roda no ECS recebe essa mensagem e continua o processamento da imagem

## extensões aceitas

a Lambda aceita os seguintes formatos:

- JPG
- JPEG
- PNG

se o arquivo tiver outra extensao, ele é ignorado e nao é enviado para a fila

## fila SQS

utilizamos duas filas:

- **fila principal:** `photo-processing-queue`
- **fila de mensagens com erro (DLQ):** `photo-processing-dlq`

a fila principal possui um tempo de visibilidade de 60 segundos e 
permite até 3 recebimentos antes de uma mensagem ser enviada para a DLQ

## mensagem para a fila

quando uma imagem válida é encontrada a Lambda envia uma mensagem com tres informaçoes:

- `photo_id`: identificador da foto
- `bucket`: nome do bucket onde a foto está armazenada
- `key`: caminho da foto dentro do bucket

## fluxo do processamento

o fluxo acontece da seguinte forma:

**S3 -> Lambda -> SQS -> Worker ECS**

## pastas do S3

- `originals/`: onde ficam armazenadas as fotos originais, sem marca d'água
- `watermarked/`: onde ficam as fotos depois de receberem a marca d'água

## testes feitos

também foram criados testes automatizados utilizando `pytest` para verificar se a Lambda está funcionando

os testes utilizam uma fila falsa que não precisam acessar a AWS de verdade

**Resultado dos testes:**
- Total: 29 testes
- Aprovados: 29
- Falhas: 0

### O que foi testado?

- se a Lambda aceita arquivos JPG, JPEG e PNG
- se arquivos com extensões invalidas são ignorados
- se as mensagens enviadas para a fila possuem as informaçoes certas
- se vários arquivos podem ser processados
- se arquivos muito grandes são ignorados
- se eventos e registros com informações incorretas são tratados
- se a Lambda consegue identificar erros ao enviar mensagens para o SQS
- se a funçao identifica quando a variável `QUEUE_URL` não está configurada

### como executar os testes

instale as dependências:

```bash
py -m pip install boto3 pytest
```

dps execute:

```bash
py -m pytest -v
```

Os testes foram executados localmente e todos os 29 passaram sem precisar utilizar recursos com gastos da AWS
