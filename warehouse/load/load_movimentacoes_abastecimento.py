"""
====================================================================
FROTA PRÓ - MOVIMENTAÇÕES GERADAS POR ABASTECIMENTOS
====================================================================

RESUMO
------
Transforma fatos de abastecimento já validados em movimentações
de combustível para controle de estoque.

REGRAS
------
1. Abastecimento interno destinado a equipamento operacional:
   -> CONSUMO

2. Tanque fixo abastecendo equipamento categoria COMBOIO:
   -> TRANSFERENCIA

3. Reservatório móvel abastecendo equipamento categoria COMBOIO:
   -> NÃO CARREGAR automaticamente.
      Caso histórico ambíguo enviado para controle de qualidade.

4. Abastecimento externo:
   -> Não movimenta estoque interno.
   -> Permanece registrado em fato_abastecimento.

IMPORTANTE
----------
A classificação da origem é obtida através de:

fato_abastecimento.local_estoque_sk
    -> dim_local_estoque.local_estoque_sk
    -> dim_local_estoque.tipo_local

Não utilizamos o campo tipo_local_estoque da Silver como regra
de negócio.

GRÃO
----
1 evento físico de movimentação de combustível.
====================================================================
"""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


# ==================================================================
# CONFIGURAÇÃO
# ==================================================================

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env")

DB_CONFIG = {
    "host": "127.0.0.1",
    "port": int(os.getenv("POSTGRES_PORT", "5433")),
    "dbname": os.getenv("POSTGRES_DB"),
    "user": os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
}


# ==================================================================
# EXECUÇÃO
# ==================================================================

def main():

    print("=" * 70)
    print("FROTA PRÓ - CARGA MOVIMENTAÇÕES | COMBUSTÍVEL")
    print("=" * 70)

    with psycopg.connect(**DB_CONFIG) as conn:

        with conn.cursor() as cursor:

            # Reconcilia classificacoes anteriores com a regra atual.
            cursor.execute(
                """
                DELETE FROM combustivel.fato_movimentacao m
                USING combustivel.fato_abastecimento f
                LEFT JOIN core.dim_equipamento e
                    ON e.equipamento_sk = f.equipamento_sk
                LEFT JOIN combustivel.dim_local_estoque l
                    ON l.local_estoque_sk = f.local_estoque_sk
                WHERE m.cliente_sk = f.cliente_sk
                  AND m.id_movimentacao_origem =
                      f.id_abastecimento_origem
                  AND m.tipo_movimentacao IN (
                      'CONSUMO', 'TRANSFERENCIA'
                  )
                  AND m.observacao IN (
                      'Consumo de combustível por equipamento',
                      'Transferência de tanque fixo para comboio'
                  )
                  AND m.tipo_movimentacao::text IS DISTINCT FROM
                      CASE
                          WHEN f.abastecimento_externo IS NOT FALSE
                              THEN NULL
                          WHEN COALESCE(
                              UPPER(TRIM(e.categoria)), ''
                          ) <> 'COMBOIO'
                              THEN 'CONSUMO'
                          WHEN l.tipo_local = 'TANQUE_FIXO'
                              THEN 'TRANSFERENCIA'
                          ELSE NULL
                      END;
                """
            )

            removidos = cursor.rowcount

            # ======================================================
            # 1. CONSUMOS
            # ======================================================
            #
            # Combustível sai de um local de estoque e é consumido
            # por um equipamento operacional.
            #
            # Equipamentos categoria COMBOIO são excluídos porque
            # representam movimentação para reservatório móvel.
            # ======================================================

            cursor.execute(
                """
                INSERT INTO combustivel.fato_movimentacao
                (
                    cliente_sk,
                    unidade_sk,
                    data_sk,
                    produto_sk,
                    local_origem_sk,
                    equipamento_sk,
                    tipo_movimentacao,
                    volume,
                    custo_unitario,
                    custo_total,
                    id_movimentacao_origem,
                    documento,
                    observacao
                )

                SELECT
                    f.cliente_sk,
                    f.unidade_sk,
                    f.data_sk,
                    f.produto_sk,
                    f.local_estoque_sk,
                    f.equipamento_sk,
                    'CONSUMO',
                    f.volume,
                    f.custo_unitario,
                    f.custo_total,
                    f.id_abastecimento_origem,
                    f.chave_nfe,
                    'Consumo de combustível por equipamento'

                FROM combustivel.fato_abastecimento f

                LEFT JOIN core.dim_equipamento e
                    ON e.equipamento_sk = f.equipamento_sk

                WHERE f.abastecimento_externo = FALSE

                  AND COALESCE(
                        UPPER(TRIM(e.categoria)),
                        ''
                      ) <> 'COMBOIO'


                ON CONFLICT (
                    cliente_sk,
                    id_movimentacao_origem,
                    tipo_movimentacao
                )
                WHERE id_movimentacao_origem IS NOT NULL
                DO UPDATE SET
                    unidade_sk = EXCLUDED.unidade_sk,
                    data_sk = EXCLUDED.data_sk,
                    produto_sk = EXCLUDED.produto_sk,
                    local_origem_sk = EXCLUDED.local_origem_sk,
                    equipamento_sk = EXCLUDED.equipamento_sk,
                    volume = EXCLUDED.volume,
                    custo_unitario = EXCLUDED.custo_unitario,
                    custo_total = EXCLUDED.custo_total,
                    documento = EXCLUDED.documento
                WHERE (
                    fato_movimentacao.unidade_sk,
                    fato_movimentacao.data_sk,
                    fato_movimentacao.produto_sk,
                    fato_movimentacao.local_origem_sk,
                    fato_movimentacao.equipamento_sk,
                    fato_movimentacao.volume,
                    fato_movimentacao.custo_unitario,
                    fato_movimentacao.custo_total,
                    fato_movimentacao.documento
                ) IS DISTINCT FROM (
                    EXCLUDED.unidade_sk,
                    EXCLUDED.data_sk,
                    EXCLUDED.produto_sk,
                    EXCLUDED.local_origem_sk,
                    EXCLUDED.equipamento_sk,
                    EXCLUDED.volume,
                    EXCLUDED.custo_unitario,
                    EXCLUDED.custo_total,
                    EXCLUDED.documento
                );

                """
            )

            consumos = cursor.rowcount

            # ======================================================
            # 2. TRANSFERÊNCIAS
            # ======================================================
            #
            # Tanque fixo abastecendo equipamento categoria COMBOIO.
            #
            # Representa saída do tanque fixo e transferência para
            # um reservatório móvel.
            #
            # O local de destino ainda não é inferido automaticamente
            # nos casos históricos em que o vínculo é ambíguo.
            # ======================================================

            cursor.execute(
                """
                INSERT INTO combustivel.fato_movimentacao
                (
                    cliente_sk,
                    unidade_sk,
                    data_sk,
                    produto_sk,
                    local_origem_sk,
                    equipamento_sk,
                    tipo_movimentacao,
                    volume,
                    custo_unitario,
                    custo_total,
                    id_movimentacao_origem,
                    documento,
                    observacao
                )

                SELECT
                    f.cliente_sk,
                    f.unidade_sk,
                    f.data_sk,
                    f.produto_sk,
                    f.local_estoque_sk,
                    f.equipamento_sk,
                    'TRANSFERENCIA',
                    f.volume,
                    f.custo_unitario,
                    f.custo_total,
                    f.id_abastecimento_origem,
                    f.chave_nfe,
                    'Transferência de tanque fixo para comboio'

                FROM combustivel.fato_abastecimento f

                JOIN core.dim_equipamento e
                    ON e.equipamento_sk = f.equipamento_sk

                JOIN combustivel.dim_local_estoque l
                    ON l.local_estoque_sk = f.local_estoque_sk

                WHERE f.abastecimento_externo = FALSE

                  AND UPPER(TRIM(e.categoria)) = 'COMBOIO'

                  AND l.tipo_local = 'TANQUE_FIXO'


                ON CONFLICT (
                    cliente_sk,
                    id_movimentacao_origem,
                    tipo_movimentacao
                )
                WHERE id_movimentacao_origem IS NOT NULL
                DO UPDATE SET
                    unidade_sk = EXCLUDED.unidade_sk,
                    data_sk = EXCLUDED.data_sk,
                    produto_sk = EXCLUDED.produto_sk,
                    local_origem_sk = EXCLUDED.local_origem_sk,
                    equipamento_sk = EXCLUDED.equipamento_sk,
                    volume = EXCLUDED.volume,
                    custo_unitario = EXCLUDED.custo_unitario,
                    custo_total = EXCLUDED.custo_total,
                    documento = EXCLUDED.documento
                WHERE (
                    fato_movimentacao.unidade_sk,
                    fato_movimentacao.data_sk,
                    fato_movimentacao.produto_sk,
                    fato_movimentacao.local_origem_sk,
                    fato_movimentacao.equipamento_sk,
                    fato_movimentacao.volume,
                    fato_movimentacao.custo_unitario,
                    fato_movimentacao.custo_total,
                    fato_movimentacao.documento
                ) IS DISTINCT FROM (
                    EXCLUDED.unidade_sk,
                    EXCLUDED.data_sk,
                    EXCLUDED.produto_sk,
                    EXCLUDED.local_origem_sk,
                    EXCLUDED.equipamento_sk,
                    EXCLUDED.volume,
                    EXCLUDED.custo_unitario,
                    EXCLUDED.custo_total,
                    EXCLUDED.documento
                );

                """
            )

            transferencias = cursor.rowcount

            # ======================================================
            # 3. CASOS AMBÍGUOS
            # ======================================================
            #
            # Reservatório móvel abastecendo outro cadastro COMBOIO.
            # Não carregamos automaticamente na fato_movimentacao.
            # Apenas contabilizamos para controle de qualidade.
            # ======================================================

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM combustivel.fato_abastecimento f

                JOIN core.dim_equipamento e
                    ON e.equipamento_sk = f.equipamento_sk

                JOIN combustivel.dim_local_estoque l
                    ON l.local_estoque_sk = f.local_estoque_sk

                WHERE f.abastecimento_externo = FALSE

                  AND UPPER(TRIM(e.categoria)) = 'COMBOIO'

                  AND l.tipo_local = 'RESERVATORIO_MOVEL';
                """
            )

            ambiguos = cursor.fetchone()[0]

            # ======================================================
            # 4. EXTERNOS
            # ======================================================
            #
            # Abastecimentos externos permanecem exclusivamente na
            # fato_abastecimento porque não movimentam estoque físico
            # interno do Frota Pró.
            # ======================================================

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM combustivel.fato_abastecimento
                WHERE abastecimento_externo = TRUE;
                """
            )

            externos = cursor.fetchone()[0]

        conn.commit()

    # ==================================================================
    # RESULTADO
    # ==================================================================

    print()
    print(f"Classificacoes removidas....: {removidos}")
    print(f"Consumos carregados........: {consumos}")
    print(f"Transferências carregadas..: {transferencias}")
    print(f"Ambíguos não carregados....: {ambiguos}")
    print(f"Externos não movimentados..: {externos}")
    print("-" * 70)
    print(f"Movimentacoes inseridas/atualizadas: {consumos + transferencias}")
    print("=" * 70)


if __name__ == "__main__":
    main()
