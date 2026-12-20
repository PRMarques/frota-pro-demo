/*
====================================================================
FROTA PRÓ - MODELO FÍSICO | DOMÍNIO COMBUSTÍVEL
====================================================================

RESUMO
------
Cria a estrutura inicial do Data Warehouse do Frota Pró no
PostgreSQL.

RESPONSABILIDADES
-----------------
- Criar os schemas CORE e COMBUSTIVEL.
- Criar dimensões compartilhadas.
- Criar dimensões específicas de combustível.
- Criar a fato de abastecimentos.
- Criar PKs, FKs e restrições básicas.

NÃO FAZ
-------
- Não carrega os JSONs da Bronze.
- Não transforma Bronze em Silver.
- Não cria fatos de transferência, carregamento ou estoque.
  Essas estruturas serão criadas após validarmos os respectivos
  dados de origem.

GRÃO DA FATO_ABASTECIMENTO
--------------------------
1 linha = 1 evento de abastecimento registrado na origem.
====================================================================
*/


-- ================================================================
-- 1. SCHEMAS
-- ================================================================

CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS combustivel;


-- ================================================================
-- 2. CLIENTE
-- ================================================================
-- Permite que o Frota Pró trabalhe futuramente com vários clientes.

CREATE TABLE IF NOT EXISTS core.dim_cliente (

    cliente_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    nome VARCHAR(150) NOT NULL,

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ================================================================
-- 3. UNIDADE OPERACIONAL
-- ================================================================
-- Representa Britagem1, Britagem2, Britagem3, Britagem4, Britagem5 etc.
--
-- Não confundimos unidade com "empresa" da Sistema de origem.
-- O profiling mostrou que o cadastro empresa também contém
-- terceiros e transportadores.

CREATE TABLE IF NOT EXISTS core.dim_unidade (

    unidade_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    id_origem VARCHAR(100),

    codigo VARCHAR(50) NOT NULL,

    nome VARCHAR(150) NOT NULL,

    uf CHAR(2),

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_unidade_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT uq_unidade_cliente_codigo
        UNIQUE (cliente_sk, codigo)
);


-- ================================================================
-- 4. EMPRESA / TERCEIRO DA ORIGEM
-- ================================================================
-- Preserva o cadastro "empresa" recebido da Sistema de origem.
--
-- Não significa necessariamente uma unidade operacional.

CREATE TABLE IF NOT EXISTS core.dim_empresa (

    empresa_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    id_origem VARCHAR(100) NOT NULL,

    codigo VARCHAR(100),

    filial VARCHAR(100),

    nome VARCHAR(200),

    uf CHAR(2),

    cnpj VARCHAR(20),

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_empresa_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT uq_empresa_origem
        UNIQUE (cliente_sk, id_origem)
);


-- ================================================================
-- 5. EQUIPAMENTO
-- ================================================================
-- Representa o ativo que efetivamente recebe/consome combustível.
--
-- Um comboio também pode existir aqui quando estamos tratando
-- do consumo do motor do próprio veículo.

CREATE TABLE IF NOT EXISTS core.dim_equipamento (

    equipamento_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    id_origem VARCHAR(100) NOT NULL,

    codigo VARCHAR(100),

    frota VARCHAR(100),

    nome VARCHAR(250),

    categoria VARCHAR(150),

    modelo VARCHAR(200),

    placa VARCHAR(30),

    usa_horimetro BOOLEAN,

    usa_odometro BOOLEAN,

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_equipamento_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT uq_equipamento_origem
        UNIQUE (cliente_sk, id_origem)
);


-- ================================================================
-- 6. PRODUTO
-- ================================================================

CREATE TABLE IF NOT EXISTS core.dim_produto (

    produto_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    id_origem VARCHAR(100) NOT NULL,

    codigo VARCHAR(100),

    descricao VARCHAR(150),

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_produto_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT uq_produto_origem
        UNIQUE (cliente_sk, id_origem)
);


-- ================================================================
-- 7. OPERADOR / FRENTISTA
-- ================================================================

CREATE TABLE IF NOT EXISTS core.dim_operador (

    operador_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    id_origem VARCHAR(100) NOT NULL,

    codigo VARCHAR(100),

    nome VARCHAR(200),

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_operador_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT uq_operador_origem
        UNIQUE (cliente_sk, id_origem)
);


-- ================================================================
-- 8. DIMENSÃO DATA
-- ================================================================

CREATE TABLE IF NOT EXISTS core.dim_data (

    data_sk INTEGER PRIMARY KEY,

    data DATE NOT NULL UNIQUE,

    ano SMALLINT NOT NULL,

    mes SMALLINT NOT NULL,

    dia SMALLINT NOT NULL,

    trimestre SMALLINT NOT NULL,

    dia_semana SMALLINT NOT NULL
);


-- ================================================================
-- 9. LOCAL DE ESTOQUE
-- ================================================================
-- Representa ONDE o combustível está armazenado.
--
-- Exemplos:
-- TANQUE_FIXO        -> Pedreira Britagem2 - S10
-- RESERVATORIO_MOVEL -> Comboio Britagem4
--
-- IMPORTANTE:
-- reservatório do comboio não é o mesmo conceito que o veículo
-- comboio existente em dim_equipamento.

CREATE TABLE IF NOT EXISTS combustivel.dim_local_estoque (

    local_estoque_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    unidade_sk BIGINT,

    id_origem VARCHAR(100) NOT NULL,

    codigo VARCHAR(100),

    nome VARCHAR(250),

    tipo_local VARCHAR(50),

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_local_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT fk_local_unidade
        FOREIGN KEY (unidade_sk)
        REFERENCES core.dim_unidade(unidade_sk),

    CONSTRAINT uq_local_origem
        UNIQUE (cliente_sk, id_origem),

    CONSTRAINT ck_tipo_local
        CHECK (
            tipo_local IS NULL
            OR tipo_local IN (
                'TANQUE_FIXO',
                'RESERVATORIO_MOVEL',
                'OUTRO'
            )
        )
);


-- ================================================================
-- 10. BOMBA
-- ================================================================

CREATE TABLE IF NOT EXISTS combustivel.dim_bomba (

    bomba_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    local_estoque_sk BIGINT,

    id_origem VARCHAR(100) NOT NULL,

    codigo VARCHAR(100),

    serial VARCHAR(100),

    nome VARCHAR(250),

    ativo BOOLEAN NOT NULL DEFAULT TRUE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_bomba_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT fk_bomba_local
        FOREIGN KEY (local_estoque_sk)
        REFERENCES combustivel.dim_local_estoque(local_estoque_sk),

    CONSTRAINT uq_bomba_origem
        UNIQUE (cliente_sk, id_origem)
);


-- ================================================================
-- 11. FATO ABASTECIMENTO
-- ================================================================
-- GRÃO:
-- 1 registro = 1 abastecimento.
--
-- O id_abastecimento_origem é preservado para garantir
-- rastreabilidade e ajudar na prevenção de duplicidade.

CREATE TABLE IF NOT EXISTS combustivel.fato_abastecimento (

    abastecimento_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    cliente_sk BIGINT NOT NULL,

    unidade_sk BIGINT,

    empresa_sk BIGINT,

    equipamento_sk BIGINT,

    produto_sk BIGINT,

    local_estoque_sk BIGINT,

    bomba_sk BIGINT,

    operador_sk BIGINT,

    data_sk INTEGER,

    id_abastecimento_origem VARCHAR(100) NOT NULL,

    data_hora_inicio TIMESTAMP,

    data_hora_fim TIMESTAMP,

    volume NUMERIC(18,3),

    custo_unitario NUMERIC(18,6),

    custo_total NUMERIC(18,2),

    horimetro NUMERIC(18,2),

    odometro NUMERIC(18,2),

    horas_trabalhadas NUMERIC(18,2),

    media_litro_hora NUMERIC(18,4),

    media_kilometro_litro NUMERIC(18,4),

    encerrante NUMERIC(18,3),

    origem VARCHAR(100),

    chave_nfe VARCHAR(100),

    abastecimento_externo BOOLEAN NOT NULL DEFAULT FALSE,

    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_fato_cliente
        FOREIGN KEY (cliente_sk)
        REFERENCES core.dim_cliente(cliente_sk),

    CONSTRAINT fk_fato_unidade
        FOREIGN KEY (unidade_sk)
        REFERENCES core.dim_unidade(unidade_sk),

    CONSTRAINT fk_fato_empresa
        FOREIGN KEY (empresa_sk)
        REFERENCES core.dim_empresa(empresa_sk),

    CONSTRAINT fk_fato_equipamento
        FOREIGN KEY (equipamento_sk)
        REFERENCES core.dim_equipamento(equipamento_sk),

    CONSTRAINT fk_fato_produto
        FOREIGN KEY (produto_sk)
        REFERENCES core.dim_produto(produto_sk),

    CONSTRAINT fk_fato_local
        FOREIGN KEY (local_estoque_sk)
        REFERENCES combustivel.dim_local_estoque(local_estoque_sk),

    CONSTRAINT fk_fato_bomba
        FOREIGN KEY (bomba_sk)
        REFERENCES combustivel.dim_bomba(bomba_sk),

    CONSTRAINT fk_fato_operador
        FOREIGN KEY (operador_sk)
        REFERENCES core.dim_operador(operador_sk),

    CONSTRAINT fk_fato_data
        FOREIGN KEY (data_sk)
        REFERENCES core.dim_data(data_sk),

    CONSTRAINT uq_abastecimento_origem
        UNIQUE (cliente_sk, id_abastecimento_origem),

    CONSTRAINT ck_volume_abastecimento
        CHECK (volume IS NULL OR volume >= 0)
);


-- ================================================================
-- 12. ÍNDICES INICIAIS
-- ================================================================
-- PKs e UNIQUE já criam índices automaticamente.
-- Estes índices atendem filtros/joins frequentes da fato.

CREATE INDEX IF NOT EXISTS idx_abastecimento_data
    ON combustivel.fato_abastecimento(data_sk);

CREATE INDEX IF NOT EXISTS idx_abastecimento_equipamento
    ON combustivel.fato_abastecimento(equipamento_sk);

CREATE INDEX IF NOT EXISTS idx_abastecimento_unidade
    ON combustivel.fato_abastecimento(unidade_sk);

CREATE INDEX IF NOT EXISTS idx_abastecimento_produto
    ON combustivel.fato_abastecimento(produto_sk);