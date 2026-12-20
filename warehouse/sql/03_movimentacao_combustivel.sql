/*
====================================================================
FROTA PRÓ - MOVIMENTAÇÃO DE COMBUSTÍVEL
====================================================================

RESUMO
------
Registra movimentos físicos de combustível.

TIPOS PREVISTOS
---------------
ENTRADA        -> fornecedor para estoque
TRANSFERENCIA  -> estoque para estoque
CONSUMO        -> estoque para equipamento
EXTERNO        -> fornecedor diretamente para equipamento
AJUSTE_ENTRADA -> correção positiva de estoque
AJUSTE_SAIDA   -> correção negativa de estoque

REGRA FUNDAMENTAL
-----------------
Transferência entre estoques NÃO representa consumo.

Exemplo:
Pedreira Britagem1 -> Comboio Britagem1 = TRANSFERENCIA

Comboio Britagem1 -> Escavadeira = CONSUMO

O próprio caminhão comboio abastecendo seu motor = CONSUMO.
====================================================================
*/


CREATE TABLE IF NOT EXISTS combustivel.fato_movimentacao
(
    movimentacao_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,
    unidade_sk BIGINT,

    data_sk INTEGER NOT NULL,

    produto_sk BIGINT,

    -- Local de onde o combustível saiu.
    local_origem_sk BIGINT,

    -- Local onde o combustível entrou.
    -- Usado principalmente em transferências.
    local_destino_sk BIGINT,

    -- Equipamento que efetivamente consumiu combustível.
    equipamento_sk BIGINT,

    tipo_movimentacao VARCHAR(30) NOT NULL,

    volume NUMERIC(18,3) NOT NULL,

    custo_unitario NUMERIC(18,6),
    custo_total NUMERIC(18,2),

    id_movimentacao_origem VARCHAR(100),

    documento VARCHAR(100),

    observacao VARCHAR(500),

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,


    -- ============================================================
    -- RELACIONAMENTOS
    -- ============================================================

    CONSTRAINT fk_mov_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT fk_mov_unidade
        FOREIGN KEY (unidade_sk)
        REFERENCES core.dim_unidade(unidade_sk),

    CONSTRAINT fk_mov_data
        FOREIGN KEY (data_sk)
        REFERENCES core.dim_data(data_sk),

    CONSTRAINT fk_mov_produto
        FOREIGN KEY (produto_sk)
        REFERENCES core.dim_produto(produto_sk),

    CONSTRAINT fk_mov_local_origem
        FOREIGN KEY (local_origem_sk)
        REFERENCES combustivel.dim_local_estoque(local_estoque_sk),

    CONSTRAINT fk_mov_local_destino
        FOREIGN KEY (local_destino_sk)
        REFERENCES combustivel.dim_local_estoque(local_estoque_sk),

    CONSTRAINT fk_mov_equipamento
        FOREIGN KEY (equipamento_sk)
        REFERENCES core.dim_equipamento(equipamento_sk),


    -- ============================================================
    -- REGRAS
    -- ============================================================

    CONSTRAINT ck_mov_volume
        CHECK (volume > 0),

    CONSTRAINT ck_tipo_movimentacao
        CHECK (
            tipo_movimentacao IN
            (
                'ENTRADA',
                'TRANSFERENCIA',
                'CONSUMO',
                'EXTERNO',
                'AJUSTE_ENTRADA',
                'AJUSTE_SAIDA'
            )
        )
);


-- ================================================================
-- EVITA DUPLICAÇÃO DA MESMA MOVIMENTAÇÃO DA ORIGEM
-- ================================================================

CREATE UNIQUE INDEX IF NOT EXISTS uq_movimentacao_origem
ON combustivel.fato_movimentacao
(
    cliente_sk,
    tipo_movimentacao,
    id_movimentacao_origem
)
WHERE id_movimentacao_origem IS NOT NULL;


-- ================================================================
-- ÍNDICES PARA CONSULTA
-- ================================================================

CREATE INDEX IF NOT EXISTS idx_movimentacao_data
ON combustivel.fato_movimentacao(data_sk);

CREATE INDEX IF NOT EXISTS idx_movimentacao_origem
ON combustivel.fato_movimentacao(local_origem_sk);

CREATE INDEX IF NOT EXISTS idx_movimentacao_destino
ON combustivel.fato_movimentacao(local_destino_sk);

CREATE INDEX IF NOT EXISTS idx_movimentacao_equipamento
ON combustivel.fato_movimentacao(equipamento_sk);

CREATE INDEX IF NOT EXISTS idx_movimentacao_tipo
ON combustivel.fato_movimentacao(tipo_movimentacao);