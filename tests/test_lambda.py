"""Testes da Lambda com S3 simulado (moto): não precisa de AWS nem de LocalStack."""
import json
import os

import boto3
import pytest
from moto import mock_aws

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")

from lambda_fn import transformar  # noqa: E402

@pytest.fixture(autouse=True)
def sem_endpoint(monkeypatch):
    """Nos testes o S3 é o do moto, não o do LocalStack."""
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)


SIDRA = [
    {"D2N": "Variável", "D3C": "Mês (Código)", "D3N": "Mês", "D4C": "Geral, grupo, subgrupo, item e subitem (Código)", "D4N": "Geral, grupo, subgrupo, item e subitem", "V": "Valor"},
    {"D2N": "IPCA - Variação mensal", "D3C": "202512", "D4C": "0", "D4N": "Índice geral", "V": "0.33"},
    {"D2N": "IPCA - Variação mensal", "D3C": "202512", "D4C": "0", "D4N": "1.Alimentação e bebidas", "V": "0.27"},
    {"D2N": "IPCA - Variação mensal", "D3C": "202512", "D4C": "0", "D4N": "11.Alimentação no domicílio", "V": "0.20"},
    {"D2N": "IPCA - Variação mensal", "D3C": "202512", "D4C": "0", "D4N": "1101.Cereais, leguminosas e oleaginosas", "V": "-1.0"},
    {"D2N": "IPCA - Variação mensal", "D3C": "202601", "D4C": "0", "D4N": "5.Transportes", "V": "1.10"},
    {"D2N": "IPCA - Variação mensal", "D3C": "202601", "D4C": "0", "D4N": "6.Saúde e cuidados pessoais", "V": "..."},
]


def test_mantem_so_indice_geral_e_grupos():
    linhas = transformar.transformar_registros(SIDRA)
    assert [(l["mes"], l["grupo"]) for l in linhas] == [
        ("2025-12-01", "Índice geral"),
        ("2025-12-01", "Alimentação e bebidas"),
        ("2026-01-01", "Transportes"),
    ]
    assert linhas[2]["variacao_mensal_pct"] == 1.10


def test_particiona_por_ano():
    arquivos = transformar.particionar_por_ano(transformar.transformar_registros(SIDRA))
    assert sorted(arquivos) == ["ipca_grupos/ano=2025/dados.csv", "ipca_grupos/ano=2026/dados.csv"]
    assert arquivos["ipca_grupos/ano=2026/dados.csv"].splitlines()[0] == "mes,codigo_grupo,grupo,variacao_mensal_pct"


@mock_aws
def test_handler_le_raw_e_grava_curated(monkeypatch):
    s3 = boto3.client("s3")
    s3.create_bucket(Bucket="raw")
    s3.create_bucket(Bucket="curated")
    s3.put_object(Bucket="raw", Key="sidra/dt=2026-12-01/ipca.json", Body=json.dumps(SIDRA).encode())
    monkeypatch.setenv("CURATED_BUCKET", "curated")

    evento = {"Records": [{"s3": {"bucket": {"name": "raw"}, "object": {"key": "sidra/dt%3D2026-12-01/ipca.json"}}}]}
    saida = transformar.handler(evento, None)

    assert len(saida["arquivos_gravados"]) == 2
    corpo = s3.get_object(Bucket="curated", Key="ipca_grupos/ano=2025/dados.csv")["Body"].read().decode()
    assert "Alimentação e bebidas" in corpo
