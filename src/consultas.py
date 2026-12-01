"""Consulta a camada curated direto no S3 com DuckDB (papel do Athena).

Lê todos os CSVs particionados (ano=AAAA) e responde perguntas de negócio.
Os resultados vão para resultados/ e o gráfico para docs/.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "resultados"
DOCS = ROOT / "docs"
CURATED = os.getenv("CURATED_BUCKET", "ipca-curated")

CONSULTAS = {
    "acumulado_12m_por_grupo": """
        -- Inflação acumulada nos últimos 12 meses, por grupo (juros compostos)
        WITH ultimos AS (
            SELECT * FROM ipca
            WHERE mes > (SELECT max(mes) FROM ipca) - INTERVAL 12 MONTH
        )
        SELECT grupo,
               round((exp(sum(ln(1 + variacao_mensal_pct / 100))) - 1) * 100, 2) AS acumulado_12m_pct
        FROM ultimos
        GROUP BY grupo
        ORDER BY acumulado_12m_pct DESC
    """,
    "acumulado_por_ano": """
        SELECT year(mes) AS ano, grupo,
               round((exp(sum(ln(1 + variacao_mensal_pct / 100))) - 1) * 100, 2) AS acumulado_pct,
               count(*) AS meses
        FROM ipca
        GROUP BY ALL
        ORDER BY ano, acumulado_pct DESC
    """,
    "maiores_altas_mensais": """
        SELECT mes, grupo, variacao_mensal_pct
        FROM ipca
        WHERE grupo <> 'Índice geral'
        ORDER BY variacao_mensal_pct DESC
        LIMIT 10
    """,
}


def conectar() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    endpoint = os.getenv("AWS_ENDPOINT_URL")
    if endpoint:  # LocalStack
        host = urlparse(endpoint).netloc
        con.execute(f"""
            CREATE SECRET s3_local (
                TYPE s3, KEY_ID 'test', SECRET 'test', REGION 'us-east-1',
                ENDPOINT '{host}', URL_STYLE 'path', USE_SSL false
            )
        """)
    con.execute(f"""
        CREATE VIEW ipca AS
        SELECT * FROM read_csv('s3://{CURATED}/ipca_grupos/*/*.csv', hive_partitioning = true,
                               columns = {{'mes': 'DATE', 'codigo_grupo': 'INTEGER', 'grupo': 'VARCHAR',
                                          'variacao_mensal_pct': 'DOUBLE'}}, header = true)
    """)
    return con


def grafico(con) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    df = con.execute(CONSULTAS["acumulado_12m_por_grupo"]).df().sort_values("acumulado_12m_pct")
    cores = ["#BE185D" if g == "Índice geral" else "#F9A8D4" for g in df["grupo"]]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.barh(df["grupo"], df["acumulado_12m_pct"], color=cores)
    ax.axvline(0, color="#9CA3AF", linewidth=0.8)
    ax.set_xlabel("IPCA acumulado em 12 meses (%)")
    ax.set_title("Inflação dos últimos 12 meses por grupo de despesa", loc="left", fontsize=12)
    ax.spines[["top", "right"]].set_visible(False)
    for i, v in enumerate(df["acumulado_12m_pct"]):
        ax.text(v + (0.1 if v >= 0 else -0.1), i, f"{v:.1f}%", va="center", ha="left" if v >= 0 else "right", fontsize=9)
    fig.tight_layout()
    DOCS.mkdir(exist_ok=True)
    fig.savefig(DOCS / "ipca_12m_por_grupo.png", dpi=130)


def main() -> None:
    con = conectar()
    RES.mkdir(exist_ok=True)
    for nome, sql in CONSULTAS.items():
        df = con.execute(sql).df()
        df.to_csv(RES / f"{nome}.csv", index=False)
        print(f"\n== {nome} ==\n{df.head(12).to_string(index=False)}")
    periodo = con.execute("SELECT min(mes), max(mes), count(*) FROM ipca").fetchone()
    (RES / "periodo.txt").write_text(f"{periodo[0]} a {periodo[1]} ({periodo[2]} linhas)\n")
    grafico(con)


if __name__ == "__main__":
    main()
