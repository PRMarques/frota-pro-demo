import os
import runpy
import subprocess
import sys

from pathlib import Path
from time import perf_counter

import pandas as pd
import psycopg2
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parents[1]
os.chdir(BASE)

load_dotenv(BASE / ".env", override=True)

CONFIG = {
    "host": "127.0.0.1",
    "port": 5437,
    "dbname": "frota_pro_demo",
    "user": os.environ["POSTGRES_USER"],
    "password": os.environ["POSTGRES_PASSWORD"],
}

BRONZE = BASE / "demo/data_lake/bronze/combustivel"
SILVER = BASE / "demo/data_lake/silver/combustivel"
PARQUET = SILVER / "abastecimentos.parquet"


def executar_sql(sql):
    with psycopg2.connect(**CONFIG) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            assert cur.fetchone()[0] == "frota_pro_demo"
            cur.execute(sql)


def preparar_banco():
    for nome in [
        "01_modelo_combustivel.sql",
        "03_movimentacao_combustivel.sql",
        "06_dim_calendario.sql",
    ]:
        arquivo = BASE / "warehouse/sql" / nome
        executar_sql(arquivo.read_text(encoding="utf-8-sig"))

    executar_sql("""
        INSERT INTO core.dim_cliente (nome, ativo)
        SELECT 'Mineradora Demo', TRUE
        WHERE NOT EXISTS (
            SELECT 1 FROM core.dim_cliente
            WHERE nome = 'Mineradora Demo'
        );

        INSERT INTO core.dim_unidade (
            cliente_sk, id_origem, codigo, nome
        )
        SELECT
            c.cliente_sk,
            n::text,
            'BR' || LPAD(n::text, 2, '0'),
            'Britagem' || n::text
        FROM core.dim_cliente c
        CROSS JOIN generate_series(1, 5) AS n
        WHERE c.nome = 'Mineradora Demo'
        ON CONFLICT (cliente_sk, codigo) DO NOTHING;
    """)


def gerar_bronze():
    subprocess.run(
        [sys.executable, str(BASE / "demo/gerar_dados_sinteticos.py")],
        check=True,
    )


def transformar_silver():
    SILVER.mkdir(parents=True, exist_ok=True)

    script = BASE / (
        "transform/bronze to silver/combustivel/"
        "abastecimentos_bronze_to_silver.py"
    )

    main = runpy.run_path(str(script))["main"]

    main.__globals__.update({
        "BRONZE_DIR": BRONZE,
        "SILVER_DIR": SILVER,
        "CONFIG_FILE": BASE / "demo/config/unidade_mapping.json",
        "OUTPUT_CSV": SILVER / "abastecimentos.csv",
        "OUTPUT_PARQUET": PARQUET,
    })

    main()

    df = pd.read_parquet(PARQUET)

    assert len(df) == 50000
    assert df["id_abastecimento_origem"].is_unique
    assert df["id_abastecimento_origem"].notna().all()
    assert df["id_abastecimento_origem"].str.startswith("DEMO").all()
    assert df["fonte"].eq("SYNTHETIC_DEMO").all()
    assert df["volume"].notna().all()
    assert df["custo_total"].notna().all()

    print("SILVER VALIDATION PASSED")


def carregar(nome):
    script = BASE / "warehouse/load" / nome
    main = runpy.run_path(str(script))["main"]

    main.__globals__["DB_CONFIG"] = CONFIG.copy()

    if "SILVER_FILE" in main.__globals__:
        main.__globals__["SILVER_FILE"] = PARQUET

    main()


def carregar_gold():
    carregar("load_dimensoes_combustivel.py")

    executar_sql("""
        UPDATE combustivel.dim_local_estoque
        SET tipo_local = CASE
            WHEN id_origem IN ('1','2','3','4','5')
                THEN 'TANQUE_FIXO'
            WHEN id_origem IN ('6','7','8','9','10')
                THEN 'RESERVATORIO_MOVEL'
        END
        WHERE id_origem IN (
            '1','2','3','4','5','6','7','8','9','10'
        );
    """)

    carregar("load_fato_abastecimento.py")
    carregar("load_movimentacoes_abastecimento.py")


def validar_gold():
    with psycopg2.connect(**CONFIG) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT id_abastecimento_origem),
                    COUNT(*) FILTER (
                        WHERE id_abastecimento_origem NOT LIKE 'DEMO%'
                    ),
                    COUNT(*) FILTER (
                        WHERE produto_sk IS NULL
                    ),
                    COUNT(*) FILTER (
                        WHERE unidade_sk IS NULL
                        AND abastecimento_externo = FALSE
                    )
                FROM combustivel.fato_abastecimento
            """)

            assert cur.fetchone() == (50000, 50000, 0, 0, 0)

            cur.execute("""
                SELECT tipo_movimentacao, COUNT(*)
                FROM combustivel.fato_movimentacao
                GROUP BY tipo_movimentacao
            """)

            movimentos = dict(cur.fetchall())

            assert movimentos == {
                "CONSUMO": 46990,
                "TRANSFERENCIA": 2105,
            }

            cur.execute("""
                SELECT COUNT(*)
                FROM (
                    SELECT cliente_sk, id_movimentacao_origem
                    FROM combustivel.fato_movimentacao
                    GROUP BY cliente_sk, id_movimentacao_origem
                    HAVING COUNT(*) > 1
                ) AS duplicados
            """)

            assert cur.fetchone()[0] == 0

    print("GOLD VALIDATION PASSED")


def etapa(nome, funcao):
    inicio = perf_counter()
    print(f"\n=== {nome} ===", flush=True)
    funcao()
    print(f"{nome}: {perf_counter() - inicio:.2f}s")


def main():
    inicio = perf_counter()

    etapa("DATABASE SETUP", preparar_banco)
    etapa("BRONZE GENERATION", gerar_bronze)
    etapa("SILVER TRANSFORMATION", transformar_silver)
    etapa("GOLD LOADING", carregar_gold)
    etapa("DATA QUALITY", validar_gold)

    print("\nPIPELINE COMPLETED SUCCESSFULLY")
    print(f"TOTAL TIME: {perf_counter() - inicio:.2f}s")


if __name__ == "__main__":
    main()
