# Lambda da parte 3: o S3 avisa que chegou uma foto, a gente confere
# se o arquivo e valido e manda uma mensagem pra fila SQS.
# Arquivo invalido (extensao ou tamanho) tambem vai pra fila, com reject_reason,
# pro worker marcar a foto como ERRO no RDS.
import json
import os
from urllib.parse import unquote_plus

import boto3

sqs = boto3.client("sqs")

EXTENSOES_VALIDAS = ("jpg", "jpeg", "png")
TAMANHO_MAXIMO = 10 * 1024 * 1024  # 10 MB; acima disso a foto e rejeitada


def lambda_handler(event, context):
    # se nao tem Records, nao e um evento do S3
    if not isinstance(event, dict) or not isinstance(event.get("Records"), list):
        raise ValueError("evento invalido: sem Records")

    # a url da fila fica numa variavel de ambiente da lambda
    fila_url = os.environ["QUEUE_URL"]

    enviadas = 0
    rejeitadas = 0
    ignoradas = 0
    malformadas = 0

    for registro in event["Records"]:
        # pega o bucket e o nome do arquivo do registro
        try:
            bucket = registro["s3"]["bucket"]["name"]
            # o S3 manda o nome codificado e decodifica
            key = unquote_plus(registro["s3"]["object"]["key"])
        except (KeyError, TypeError, AttributeError):
            print("registro malformado, pulando:", registro)
            malformadas += 1
            continue

        if not bucket or not key:
            print("bucket ou key vazio, pulando")
            malformadas += 1
            continue

        # so aceita arquivos que estao em originals/ pq assim a foto com marca
        # d'agua nao dispara a lambda de novo
        if not key.startswith("originals/"):
            print("fora da pasta originals/, ignorando:", key)
            ignoradas += 1
            continue

        nome_arquivo = key[len("originals/"):]
        # originals/abc123.jpg ---> photo_id = abc123 e extensao = jpg
        photo_id, ponto, extensao = nome_arquivo.rpartition(".")
        if not ponto:
            photo_id, extensao = nome_arquivo, ""
        extensao = extensao.lower()

        # sem photo_id nao da pra saber qual foto e no banco: so resta ignorar
        if "/" in nome_arquivo or photo_id == "":
            print("nome de arquivo fora do padrao, ignorando:", key)
            ignoradas += 1
            continue

        mensagem = {"photo_id": photo_id, "bucket": bucket, "key": key}

        # arquivo invalido tambem vai pra fila, com o motivo: a Lambda fica fora da VPC e nao fala
        # com o RDS, entao e o worker que marca a foto como ERRO. Sem isso ela ficaria PENDENTE pra sempre.
        tamanho = registro["s3"]["object"].get("size")
        if extensao not in EXTENSOES_VALIDAS:
            mensagem["reject_reason"] = "Formato não permitido. Use JPG, JPEG ou PNG."
        elif isinstance(tamanho, int) and tamanho > TAMANHO_MAXIMO:
            mensagem["reject_reason"] = f"Arquivo acima de {TAMANHO_MAXIMO // (1024 * 1024)} MB."

        # se der erro aqui a excecao sobe e o S3 tenta de novo sozinho
        sqs.send_message(QueueUrl=fila_url, MessageBody=json.dumps(mensagem, ensure_ascii=False))
        if "reject_reason" in mensagem:
            print("rejeitada, enviada para marcar ERRO:", mensagem)
            rejeitadas += 1
        else:
            print("mensagem enviada:", mensagem)
            enviadas += 1

    return {"enviadas": enviadas, "rejeitadas": rejeitadas, "ignoradas": ignoradas, "malformadas": malformadas}
