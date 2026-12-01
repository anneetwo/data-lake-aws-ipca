"""Função Lambda: disparada quando um arquivo chega na camada raw do S3.

Lê o JSON bruto do IBGE (API SIDRA), mantém só os grupos do IPCA, tipa os
valores e grava CSVs particionados por ano na camada curated:

    s3://<curated>/ipca_grupos/ano=2026/dados.csv

Usa apenas a biblioteca padrão + boto3 (já disponível no runtime da Lambda).
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import urllib.parse
from collections import defaultdict

import boto3

GRUPO = re.compile(r"^(\d)\.(.+)$")  # "1.Alimentação e bebidas"
COLUNAS = ["mes", "codigo_grupo", "grupo", "variacao_mensal_pct"]


def s3_client():
    return boto3.client("s3", endpoint_url=os.getenv("AWS_ENDPOINT_URL"))


def _coluna(cabecalho: dict, comeca_com: str, sufixo: str) -> str:
    """Acha a coluna pelo nome no cabeçalho (a posição varia entre tabelas da SIDRA).

    Cada dimensão vem em duas colunas: DxC (código) e DxN (nome).
    """
    for chave, nome in cabecalho.items():
        if chave.endswith(sufixo) and str(nome).startswith(comeca_com):
            return chave
    raise KeyError(f"Coluna '{comeca_com}' não encontrada no cabeçalho da SIDRA")


def transformar_registros(sidra: list[dict]) -> list[dict]:
    """Converte a resposta da SIDRA em linhas limpas.

    A primeira linha da SIDRA é o cabeçalho, que diz em qual coluna (D1C, D2N...)
    estão o mês e o grupo; "V" é sempre o valor.
    """
    cabecalho = sidra[0]
    col_mes = _coluna(cabecalho, "Mês", "C")
    col_grupo = _coluna(cabecalho, "Geral, grupo", "N")
    linhas = []
    for r in sidra[1:]:
        nome = (r.get(col_grupo) or "").strip()
        if nome == "Índice geral":
            codigo, grupo = 0, "Índice geral"
        elif m := GRUPO.match(nome):
            codigo, grupo = int(m.group(1)), m.group(2).strip()
        else:
            continue  # subgrupos, itens e subitens ficam de fora
        valor = (r.get("V") or "").strip()
        if valor in ("", "...", "-", "X"):
            continue
        periodo = r[col_mes]
        linhas.append({
            "mes": f"{periodo[:4]}-{periodo[4:6]}-01",
            "codigo_grupo": codigo,
            "grupo": grupo,
            "variacao_mensal_pct": float(valor),
        })
    return linhas


def particionar_por_ano(linhas: list[dict]) -> dict[str, str]:
    """Devolve {chave_s3: conteúdo_csv}, um arquivo por ano."""
    por_ano = defaultdict(list)
    for linha in linhas:
        por_ano[linha["mes"][:4]].append(linha)
    arquivos = {}
    for ano, registros in sorted(por_ano.items()):
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=COLUNAS)
        writer.writeheader()
        writer.writerows(sorted(registros, key=lambda r: (r["mes"], r["codigo_grupo"])))
        arquivos[f"ipca_grupos/ano={ano}/dados.csv"] = buf.getvalue()
    return arquivos


def handler(event, context):
    s3 = s3_client()
    destino = os.environ["CURATED_BUCKET"]
    gravados = []
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        chave = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        sidra = json.loads(s3.get_object(Bucket=bucket, Key=chave)["Body"].read())
        for chave_destino, conteudo in particionar_por_ano(transformar_registros(sidra)).items():
            s3.put_object(Bucket=destino, Key=chave_destino, Body=conteudo.encode("utf-8"))
            gravados.append(chave_destino)
    print(json.dumps({"arquivos_gravados": len(gravados)}))
    return {"arquivos_gravados": gravados}
