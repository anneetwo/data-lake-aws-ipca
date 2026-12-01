"""Baixa o IPCA por grupos da API SIDRA (IBGE) e envia para a camada raw do S3.

Tabela 7060 do IBGE: IPCA, variação mensal (%), por grupo de despesa.
O upload no bucket raw dispara a Lambda que monta a camada curated.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import date

import boto3
import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)

SIDRA_URL = "https://apisidra.ibge.gov.br/values/t/7060/n1/all/v/63/p/{periodos}/c315/all"
RAW_BUCKET = os.getenv("RAW_BUCKET", "ipca-raw")


def baixar(periodos: str = "last 36", tentativas: int = 4) -> list[dict]:
    url = SIDRA_URL.format(periodos=periodos.replace(" ", "%20"))
    for tentativa in range(1, tentativas + 1):
        try:
            resp = requests.get(url, timeout=120)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as erro:
            log.warning("SIDRA, tentativa %s/%s: %s", tentativa, tentativas, erro)
            time.sleep(10 * tentativa)
    raise RuntimeError("Não foi possível baixar os dados do IBGE")


def main() -> None:
    dados = baixar(os.getenv("PERIODOS", "last 36"))
    log.info("%s linhas recebidas da SIDRA", len(dados) - 1)
    log.info("Cabeçalho da SIDRA: %s", dados[0])
    log.info("Exemplo de linha: %s", dados[1])
    s3 = boto3.client("s3", endpoint_url=os.getenv("AWS_ENDPOINT_URL"))
    chave = f"sidra/tabela_7060/dt={date.today().isoformat()}/ipca.json"
    s3.put_object(Bucket=RAW_BUCKET, Key=chave, Body=json.dumps(dados, ensure_ascii=False).encode("utf-8"))
    log.info("Enviado para s3://%s/%s", RAW_BUCKET, chave)


if __name__ == "__main__":
    main()
