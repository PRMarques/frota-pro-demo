"""
====================================================================
FROTA PRÓ - CARGA FATO ABASTECIMENTO
====================================================================

RESUMO
------
Carrega os abastecimentos da camada Silver para a tabela
combustivel.fato_abastecimento no PostgreSQL.

GRÃO
----
1 linha = 1 evento de abastecimento da Sistema de origem.

RESPONSABILIDADES
-----------------
- Ler a Silver em Parquet.
- Resolver as surrogate keys das dimensões.
- Montar data/hora do evento.
- Carregar medidas de consumo e custo.
- Preservar abastecimentos externos.
- Permitir reprocessamento sem duplicar abastecimentos.

IMPORTANTE
----------
Registros sem produto na origem permanecem com produto_sk = NULL.
Nenhum produto é inventado artificialmente.
====================================================================
"""

import os
from datetime import datetime
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv


# ==================================================================
# 1. CONFIGURAÇÕES
# ==================================================================

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env")

SILVER_FILE = (
    BASE_DIR
    / "data_lake"
    / "silver"
    / "combustivel"
    / "abastecimentos.parquet"
)

DB_CONFIG = {
    "host": "127.0.0.1",
    "port": int(os.getenv("POSTGRES_PORT", "5433")),
    "dbname": os.getenv("POSTGRES_DB"),
    "user": os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
}


# ==================================================================
# 2. FUNÇÕES AUXILIARES
# ==================================================================

def limpar(valor):
    """Transforma NaN/NA do Pandas em NULL para o PostgreSQL."""

    if pd.isna(valor):
        return None

    return valor


def montar_timestamp(data, hora):
    """
    Combina data + hora da Silver.

    Exemplo:
    2020-11-02 + 07:28:24
    ->
    2020-11-02 07:28:24
    """

    data = limpar(data)
    hora = limpar(hora)

    if data is None:
        return None

    if hora is None:
        hora = "00:00:00"

    try:
        return datetime.fromisoformat(
            f"{data} {hora}"
        )

    except (ValueError, TypeError):
        return None


def obter_sk(mapa, id_origem):
    """
    Procura uma surrogate key usando o ID original da Sistema de origem.
    """

    id_origem = limpar(id_origem)

    if id_origem is None:
        return None

    return mapa.get(str(id_origem))


# ==================================================================
# 3. CARREGAMENTO DOS MAPAS DIMENSIONAIS
# ==================================================================

def carregar_mapa(cursor, tabela, sk):

    cursor.execute(
        f"""
        SELECT id_origem, {sk}
        FROM {tabela}
        WHERE id_origem IS NOT NULL;
        """
    )

    return {
        str(id_origem): surrogate_key
        for id_origem, surrogate_key
        in cursor.fetchall()
    }


def carregar_mapa_unidades(cursor):

    cursor.execute(
        """
        SELECT codigo, unidade_sk
        FROM core.dim_unidade
        WHERE codigo IS NOT NULL;
        """
    )

    return {
        str(codigo): unidade_sk
        for codigo, unidade_sk
        in cursor.fetchall()
    }


def obter_cliente_sk(cursor):

    cursor.execute(
        """
        SELECT cliente_sk
        FROM core.dim_cliente
        WHERE ativo = TRUE
        ORDER BY cliente_sk
        LIMIT 1;
        """
    )

    resultado = cursor.fetchone()

    if resultado is None:
        raise RuntimeError(
            "Nenhum cliente ativo encontrado."
        )

    return resultado[0]


# ==================================================================
# 4. DATA SK
# ==================================================================

def gerar_data_sk(data):
    """
    Gera chave YYYYMMDD.

    2020-11-02 -> 20201102
    """

    data = limpar(data)

    if data is None:
        return None

    try:
        return int(
            str(data).replace("-", "")
        )

    except ValueError:
        return None


# ==================================================================
# 5. EXECUÇÃO
# ==================================================================

def main():

    print("=" * 65)
    print("FROTA PRÓ - CARGA FATO ABASTECIMENTO")
    print("=" * 65)

    df = pd.read_parquet(SILVER_FILE)

    print(f"Registros Silver : {len(df)}")

    inseridos = 0
    atualizados = 0
    sem_produto = 0
    sem_unidade = 0

    with psycopg.connect(**DB_CONFIG) as conn:

        with conn.cursor() as cursor:

            cliente_sk = obter_cliente_sk(cursor)

            # ------------------------------------------------------
            # Carregamos as dimensões UMA VEZ na memória.
            #
            # Isso evita executar vários SELECTs para cada um dos
            # 37 mil abastecimentos.
            # ------------------------------------------------------

            empresas = carregar_mapa(
                cursor,
                "core.dim_empresa",
                "empresa_sk",
            )

            equipamentos = carregar_mapa(
                cursor,
                "core.dim_equipamento",
                "equipamento_sk",
            )

            produtos = carregar_mapa(
                cursor,
                "core.dim_produto",
                "produto_sk",
            )

            locais = carregar_mapa(
                cursor,
                "combustivel.dim_local_estoque",
                "local_estoque_sk",
            )

            bombas = carregar_mapa(
                cursor,
                "combustivel.dim_bomba",
                "bomba_sk",
            )

            operadores = carregar_mapa(
                cursor,
                "core.dim_operador",
                "operador_sk",
            )

            unidades = carregar_mapa_unidades(
                cursor
            )

            # ------------------------------------------------------
            # Processamento dos eventos
            # ------------------------------------------------------

            for numero, (_, row) in enumerate(
                df.iterrows(),
                start=1,
            ):

                id_abastecimento = limpar(
                    row["id_abastecimento_origem"]
                )

                empresa_sk = obter_sk(
                    empresas,
                    row["id_empresa_origem"],
                )

                equipamento_sk = obter_sk(
                    equipamentos,
                    row["id_equipamento_origem"],
                )

                produto_sk = obter_sk(
                    produtos,
                    row["id_produto_origem"],
                )

                local_estoque_sk = obter_sk(
                    locais,
                    row["id_tanque_origem"],
                )

                bomba_sk = obter_sk(
                    bombas,
                    row["id_bomba_origem"],
                )

                operador_sk = obter_sk(
                    operadores,
                    row["id_operador_origem"],
                )

                unidade_codigo = limpar(
                    row["unidade_codigo"]
                )

                unidade_sk = (
                    unidades.get(str(unidade_codigo))
                    if unidade_codigo is not None
                    else None
                )

                if produto_sk is None:
                    sem_produto += 1

                if unidade_sk is None:
                    sem_unidade += 1

                data_hora_inicio = montar_timestamp(
                    row["data_inicio"],
                    row["hora_inicio"],
                )

                data_hora_fim = montar_timestamp(
                    row["data_fim"],
                    row["hora_fim"],
                )

                data_sk = gerar_data_sk(
                    row["data_inicio"]
                )

                # --------------------------------------------------
                # UPSERT
                # --------------------------------------------------

                cursor.execute(
                    """
                    INSERT INTO combustivel.fato_abastecimento
                    (
                        cliente_sk,
                        unidade_sk,
                        empresa_sk,
                        equipamento_sk,
                        produto_sk,
                        local_estoque_sk,
                        bomba_sk,
                        operador_sk,
                        data_sk,
                        id_abastecimento_origem,
                        data_hora_inicio,
                        data_hora_fim,
                        volume,
                        custo_unitario,
                        custo_total,
                        horimetro,
                        odometro,
                        horas_trabalhadas,
                        media_litro_hora,
                        media_kilometro_litro,
                        encerrante,
                        origem,
                        chave_nfe,
                        abastecimento_externo
                    )
                    VALUES
                    (
                        %s,%s,%s,%s,%s,%s,%s,%s,
                        %s,%s,%s,%s,%s,%s,%s,%s,
                        %s,%s,%s,%s,%s,%s,%s,%s
                    )

                    ON CONFLICT (cliente_sk, id_abastecimento_origem)

                    DO UPDATE SET
                        unidade_sk = EXCLUDED.unidade_sk,
                        empresa_sk = EXCLUDED.empresa_sk,
                        equipamento_sk = EXCLUDED.equipamento_sk,
                        produto_sk = EXCLUDED.produto_sk,
                        local_estoque_sk = EXCLUDED.local_estoque_sk,
                        bomba_sk = EXCLUDED.bomba_sk,
                        operador_sk = EXCLUDED.operador_sk,
                        data_sk = EXCLUDED.data_sk,
                        data_hora_inicio = EXCLUDED.data_hora_inicio,
                        data_hora_fim = EXCLUDED.data_hora_fim,
                        volume = EXCLUDED.volume,
                        custo_unitario = EXCLUDED.custo_unitario,
                        custo_total = EXCLUDED.custo_total,
                        horimetro = EXCLUDED.horimetro,
                        odometro = EXCLUDED.odometro,
                        horas_trabalhadas = EXCLUDED.horas_trabalhadas,
                        media_litro_hora = EXCLUDED.media_litro_hora,
                        media_kilometro_litro =
                            EXCLUDED.media_kilometro_litro,
                        encerrante = EXCLUDED.encerrante,
                        origem = EXCLUDED.origem,
                        chave_nfe = EXCLUDED.chave_nfe,
                        abastecimento_externo =
                            EXCLUDED.abastecimento_externo;
                    """,
                    (
                        cliente_sk,
                        unidade_sk,
                        empresa_sk,
                        equipamento_sk,
                        produto_sk,
                        local_estoque_sk,
                        bomba_sk,
                        operador_sk,
                        data_sk,
                        id_abastecimento,
                        data_hora_inicio,
                        data_hora_fim,
                        limpar(row["volume"]),
                        limpar(row["custo_unitario"]),
                        limpar(row["custo_total"]),
                        limpar(row["horimetro"]),
                        limpar(row["odometro"]),
                        limpar(row["horas_trabalhadas"]),
                        limpar(row["media_litro_hora"]),
                        limpar(row["media_kilometro_litro"]),
                        limpar(row["encerrante"]),
                        limpar(row["origem"]),
                        limpar(row["chave_nfe"]),
                        bool(row["abastecimento_externo"]),
                    ),
                )

                # rowcount=1 tanto para INSERT quanto UPDATE.
                # Contador aqui representa registros processados.
                inseridos += 1

                if numero % 5000 == 0:
                    print(
                        f"Processados: {numero}/{len(df)}"
                    )

        # Tudo ou nada:
        # só confirma se os 37 mil eventos terminarem.
        conn.commit()

    print()
    print("=" * 65)
    print("CARGA FINALIZADA")
    print("=" * 65)
    print(f"Processados          : {inseridos}")
    print(f"Sem produto          : {sem_produto}")
    print(f"Sem unidade          : {sem_unidade}")
    print("=" * 65)


if __name__ == "__main__":
    main()