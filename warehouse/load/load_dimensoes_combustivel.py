"""
====================================================================
FROTA PRÓ - CARGA DIMENSIONAL | COMBUSTÍVEL
====================================================================

RESUMO
------
Carrega as dimensões do domínio Combustível no PostgreSQL utilizando
a camada Silver como fonte.

RESPONSABILIDADES
-----------------
- Ler abastecimentos.parquet.
- Localizar o cliente cadastrado no DW.
- Carregar empresas.
- Carregar equipamentos.
- Carregar produtos.
- Carregar operadores.
- Carregar locais de estoque.
- Carregar bombas.
- Utilizar UPSERT para permitir reprocessamento seguro.

NÃO FAZ
-------
- Não altera Bronze.
- Não altera Silver.
- Não carrega fato_abastecimento.
- Não calcula estoque.
- Não inventa IDs ausentes na origem.

FONTE
-----
data_lake/silver/combustivel/abastecimentos.parquet

DESTINO
-------
PostgreSQL / frota_pro
====================================================================
"""

import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

# ==================================================================
# 1. CONFIGURAÇÕES
# ==================================================================

BASE_DIR = Path(__file__).resolve().parents[2]

# Carrega as variáveis de ambiente do projeto.
# Credenciais nunca devem ficar escritas diretamente no código.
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
    """
    Converte valores Pandas ausentes (NaN/NA) para None.

    PostgreSQL deve receber NULL em vez de NaN.
    """

    if pd.isna(valor):
        return None

    return valor


def booleano(valor):
    """
    Garante conversão segura de booleanos vindos do DataFrame.
    """

    valor = limpar(valor)

    if valor is None:
        return None

    return bool(valor)


def registros_unicos(df, id_coluna):
    """
    Retorna somente registros que possuem ID de origem.

    Também remove repetições, pois uma dimensão aparece muitas vezes
    dentro dos 37 mil eventos de abastecimento.
    """

    resultado = df[
        df[id_coluna].notna()
    ].copy()

    resultado = resultado.drop_duplicates(
        subset=[id_coluna],
        keep="last",
    )

    return resultado


# ==================================================================
# 3. CLIENTE
# ==================================================================

def obter_cliente_sk(cursor):
    """
    Recupera o cliente já cadastrado no DW.

    Nesta primeira versão existe um cliente operacional.
    Posteriormente o pipeline receberá explicitamente o cliente
    durante a ingestão para suportar arquitetura multi-tenant.
    """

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
            "Nenhum cliente ativo encontrado em core.dim_cliente."
        )

    return resultado[0]


# ==================================================================
# 4. EMPRESAS
# ==================================================================

def carregar_empresas(cursor, df, cliente_sk):

    dados = registros_unicos(
        df,
        "id_empresa_origem",
    )

    for _, row in dados.iterrows():

        cursor.execute(
            """
            INSERT INTO core.dim_empresa
            (
                cliente_sk,
                id_origem,
                codigo,
                filial,
                nome,
                uf,
                cnpj
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s)

            ON CONFLICT (cliente_sk, id_origem)

            DO UPDATE SET
                codigo = EXCLUDED.codigo,
                filial = EXCLUDED.filial,
                nome = EXCLUDED.nome,
                uf = EXCLUDED.uf,
                cnpj = EXCLUDED.cnpj;
            """,
            (
                cliente_sk,
                limpar(row["id_empresa_origem"]),
                limpar(row["empresa_codigo"]),
                limpar(row["empresa_filial"]),
                limpar(row["empresa_nome"]),
                limpar(row["empresa_uf"]),
                limpar(row["empresa_cnpj"]),
            ),
        )

    return len(dados)


# ==================================================================
# 5. EQUIPAMENTOS
# ==================================================================

def carregar_equipamentos(cursor, df, cliente_sk):

    dados = registros_unicos(
        df,
        "id_equipamento_origem",
    )

    for _, row in dados.iterrows():

        cursor.execute(
            """
            INSERT INTO core.dim_equipamento
            (
                cliente_sk,
                id_origem,
                codigo,
                frota,
                nome,
                categoria,
                modelo,
                placa,
                usa_horimetro,
                usa_odometro
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)

            ON CONFLICT (cliente_sk, id_origem)

            DO UPDATE SET
                codigo = EXCLUDED.codigo,
                frota = EXCLUDED.frota,
                nome = EXCLUDED.nome,
                categoria = EXCLUDED.categoria,
                modelo = EXCLUDED.modelo,
                placa = EXCLUDED.placa,
                usa_horimetro = EXCLUDED.usa_horimetro,
                usa_odometro = EXCLUDED.usa_odometro;
            """,
            (
                cliente_sk,
                limpar(row["id_equipamento_origem"]),
                limpar(row["equipamento_codigo"]),
                limpar(row["equipamento_frota"]),
                limpar(row["equipamento_nome"]),
                limpar(row["equipamento_categoria"]),
                limpar(row["equipamento_modelo"]),
                limpar(row["equipamento_placa"]),
                booleano(row["usa_horimetro"]),
                booleano(row["usa_odometro"]),
            ),
        )

    return len(dados)


# ==================================================================
# 6. PRODUTOS
# ==================================================================

def carregar_produtos(cursor, df, cliente_sk):

    # Os 33 abastecimentos sem ID de produto não geram uma dimensão
    # artificial. Eles serão tratados posteriormente na carga da fato.
    dados = registros_unicos(
        df,
        "id_produto_origem",
    )

    for _, row in dados.iterrows():

        cursor.execute(
            """
            INSERT INTO core.dim_produto
            (
                cliente_sk,
                id_origem,
                codigo,
                descricao
            )
            VALUES (%s,%s,%s,%s)

            ON CONFLICT (cliente_sk, id_origem)

            DO UPDATE SET
                codigo = EXCLUDED.codigo,
                descricao = EXCLUDED.descricao;
            """,
            (
                cliente_sk,
                limpar(row["id_produto_origem"]),
                limpar(row["produto_codigo"]),
                limpar(row["produto_descricao"]),
            ),
        )

    return len(dados)


# ==================================================================
# 7. OPERADORES
# ==================================================================

def carregar_operadores(cursor, df, cliente_sk):

    dados = registros_unicos(
        df,
        "id_operador_origem",
    )

    for _, row in dados.iterrows():

        cursor.execute(
            """
            INSERT INTO core.dim_operador
            (
                cliente_sk,
                id_origem,
                codigo,
                nome
            )
            VALUES (%s,%s,%s,%s)

            ON CONFLICT (cliente_sk, id_origem)

            DO UPDATE SET
                codigo = EXCLUDED.codigo,
                nome = EXCLUDED.nome;
            """,
            (
                cliente_sk,
                limpar(row["id_operador_origem"]),
                limpar(row["operador_codigo"]),
                limpar(row["operador_nome"]),
            ),
        )

    return len(dados)


# ==================================================================
# 8. LOCAIS DE ESTOQUE
# ==================================================================

def carregar_locais_estoque(cursor, df, cliente_sk):

    dados = registros_unicos(
        df,
        "id_tanque_origem",
    )

    for _, row in dados.iterrows():

        unidade_codigo = limpar(
            row["unidade_codigo"]
        )

        unidade_sk = None

        if unidade_codigo:

            cursor.execute(
                """
                SELECT unidade_sk
                FROM core.dim_unidade
                WHERE cliente_sk = %s
                  AND codigo = %s;
                """,
                (
                    cliente_sk,
                    unidade_codigo,
                ),
            )

            resultado = cursor.fetchone()

            if resultado:
                unidade_sk = resultado[0]

        cursor.execute(
            """
            INSERT INTO combustivel.dim_local_estoque
            (
                cliente_sk,
                unidade_sk,
                id_origem,
                codigo,
                nome,
                tipo_local
            )
            VALUES (%s,%s,%s,%s,%s,%s)

            ON CONFLICT (cliente_sk, id_origem)

            DO UPDATE SET
                unidade_sk = EXCLUDED.unidade_sk,
                codigo = EXCLUDED.codigo,
                nome = EXCLUDED.nome;
            """,
            (
                cliente_sk,
                unidade_sk,
                limpar(row["id_tanque_origem"]),
                limpar(row["tanque_codigo"]),
                limpar(row["tanque_nome"]),
                None,
            ),
        )

    return len(dados)


# ==================================================================
# 9. BOMBAS
# ==================================================================

def carregar_bombas(cursor, df, cliente_sk):

    dados = registros_unicos(
        df,
        "id_bomba_origem",
    )

    for _, row in dados.iterrows():

        id_tanque = limpar(
            row["id_tanque_origem"]
        )

        local_estoque_sk = None

        if id_tanque:

            cursor.execute(
                """
                SELECT local_estoque_sk
                FROM combustivel.dim_local_estoque
                WHERE cliente_sk = %s
                  AND id_origem = %s;
                """,
                (
                    cliente_sk,
                    id_tanque,
                ),
            )

            resultado = cursor.fetchone()

            if resultado:
                local_estoque_sk = resultado[0]

        cursor.execute(
            """
            INSERT INTO combustivel.dim_bomba
            (
                cliente_sk,
                local_estoque_sk,
                id_origem,
                codigo,
                serial,
                nome
            )
            VALUES (%s,%s,%s,%s,%s,%s)

            ON CONFLICT (cliente_sk, id_origem)

            DO UPDATE SET
                local_estoque_sk = EXCLUDED.local_estoque_sk,
                codigo = EXCLUDED.codigo,
                serial = EXCLUDED.serial,
                nome = EXCLUDED.nome;
            """,
            (
                cliente_sk,
                local_estoque_sk,
                limpar(row["id_bomba_origem"]),
                limpar(row["bomba_codigo"]),
                limpar(row["bomba_serial"]),
                limpar(row["bomba_nome"]),
            ),
        )

    return len(dados)


# ==================================================================
# 10. EXECUÇÃO
# ==================================================================

def main():

    print("=" * 65)
    print("FROTA PRÓ - CARGA DIMENSIONAL | COMBUSTÍVEL")
    print("=" * 65)

    if not SILVER_FILE.exists():
        raise FileNotFoundError(
            f"Silver não encontrada: {SILVER_FILE}"
        )

    df = pd.read_parquet(
        SILVER_FILE
    )

    print(
        f"Registros Silver: {len(df)}"
    )

    # A senha não fica escrita no código.
    # O psycopg utilizará a configuração disponível no ambiente.
    with psycopg.connect(
        **DB_CONFIG
    ) as conn:

        with conn.cursor() as cursor:

            cliente_sk = obter_cliente_sk(
                cursor
            )

            print(
                f"Cliente SK: {cliente_sk}"
            )

            empresas = carregar_empresas(
                cursor,
                df,
                cliente_sk,
            )

            equipamentos = carregar_equipamentos(
                cursor,
                df,
                cliente_sk,
            )

            produtos = carregar_produtos(
                cursor,
                df,
                cliente_sk,
            )

            operadores = carregar_operadores(
                cursor,
                df,
                cliente_sk,
            )

            locais = carregar_locais_estoque(
                cursor,
                df,
                cliente_sk,
            )

            bombas = carregar_bombas(
                cursor,
                df,
                cliente_sk,
            )

        # Só confirma a transação se TODAS as dimensões terminarem.
        conn.commit()

    print()
    print("=" * 65)
    print("CARGA CONCLUÍDA")
    print("=" * 65)

    print(f"Empresas          : {empresas}")
    print(f"Equipamentos      : {equipamentos}")
    print(f"Produtos          : {produtos}")
    print(f"Operadores        : {operadores}")
    print(f"Locais de estoque : {locais}")
    print(f"Bombas            : {bombas}")

    print("=" * 65)


if __name__ == "__main__":
    main()