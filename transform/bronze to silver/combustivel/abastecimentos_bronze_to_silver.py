"""
====================================================================
FROTA PRÓ - BRONZE -> SILVER | ABASTECIMENTOS
====================================================================

RESUMO
------
Transforma os arquivos JSON de abastecimentos da camada Bronze
em dados tabulares e normalizados na camada Silver.

RESPONSABILIDADES
-----------------
- Ler recursivamente os JSONs históricos da Bronze.
- Preservar os IDs originais da Sistema de origem.
- Achatar objetos aninhados do JSON.
- Converter números no padrão brasileiro.
- Normalizar datas.
- Identificar abastecimentos externos.
- Mapear postos Sistema de origem para unidades do Frota Pró.
- Preservar tanque e bomba para análise de estoque/abastecimento.
- Gerar CSV e Parquet na Silver.

NÃO FAZ
-------
- Não altera a Bronze.
- Não grava diretamente no PostgreSQL.
- Não calcula estoque.
- Não considera transferência para comboio como consumo.
- Não classifica o tanque de consumo do veículo comboio.
- Não cria indicadores Gold.

GRÃO
----
1 linha Silver = 1 abastecimento da Sistema de origem.
====================================================================
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

# ==================================================================
# 1. CAMINHOS
# ==================================================================

# Localiza automaticamente a raiz do projeto.
BASE_DIR = Path(__file__).resolve().parents[3]

BRONZE_DIR = (
    BASE_DIR
    / "data_lake"
    / "bronze"
    / "combustivel"
)

SILVER_DIR = (
    BASE_DIR
    / "data_lake"
    / "silver"
    / "combustivel"
)

CONFIG_FILE = (
    BASE_DIR
    / "config"
    / "unidade_mapping.json"
)

SILVER_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_CSV = (
    SILVER_DIR
    / "abastecimentos.csv"
)

OUTPUT_PARQUET = (
    SILVER_DIR
    / "abastecimentos.parquet"
)


# ==================================================================
# 2. FUNÇÕES DE NORMALIZAÇÃO
# ==================================================================

def texto(valor):
    """
    Converte valores para texto de forma segura.

    Valores ausentes permanecem como None para não confundir
    ausência de informação com string vazia.
    """

    if valor is None:
        return None

    valor = str(valor).strip()

    return valor if valor else None


def br_to_float(valor):
    """
    Converte números no padrão brasileiro para float.

    Exemplos:
    143,904   -> 143.904
    3,019     -> 3.019
    11.774,7  -> 11774.7

    Valores vazios permanecem None.
    """

    valor = texto(valor)

    if valor is None:
        return None

    try:
        return float(
            valor
            .replace(".", "")
            .replace(",", ".")
        )

    except ValueError:
        return None


def normalizar_data(valor):
    """
    Converte diferentes formatos de data para YYYY-MM-DD.
    """

    valor = texto(valor)

    if valor is None:
        return None

    formatos = (
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d-%m-%Y",
    )

    for formato in formatos:

        try:
            return datetime.strptime(  # noqa: DTZ007
                valor,
                formato,
            ).date().isoformat()

        except ValueError:
            continue

    return None


def booleano(valor):
    """
    Normaliza booleanos recebidos como texto pela Sistema de origem.
    """

    if isinstance(valor, bool):
        return valor

    valor = texto(valor)

    if valor is None:
        return None

    valor = valor.lower()

    if valor in ("true", "1", "sim"):
        return True

    if valor in ("false", "0", "nao", "não"):
        return False

    return None


# ==================================================================
# 3. CARREGAMENTO DO MAPA DE UNIDADES
# ==================================================================

def carregar_mapa_unidades():
    """
    Carrega o mapeamento oficial:

    id_posto Sistema de origem -> unidade operacional Frota Pró.

    Não utilizamos o nome do posto para definir a unidade,
    porque nomes podem ser alterados ou cadastrados incorretamente.
    """

    if not CONFIG_FILE.exists():

        raise FileNotFoundError(
            f"Arquivo de configuração não encontrado: {CONFIG_FILE}"
        )

    with open(
        CONFIG_FILE,
        "r",
        encoding="utf-8",
    ) as arquivo:

        return json.load(arquivo)


# ==================================================================
# 4. CLASSIFICAÇÃO DO ABASTECIMENTO
# ==================================================================

def identificar_externo(
    posto,
    origem,
    unidade_config,
):
    """
    Identifica abastecimento externo.

    O abastecimento externo representa combustível comprado fora
    da estrutura interna e consumido diretamente pelo equipamento.

    Ele NÃO cria estoque físico permanente dentro da empresa.
    """

    posto_comercial = booleano(
        posto.get("posto_comercial")
    )

    nome_posto = (
        texto(posto.get("nome"))
        or ""
    ).upper()

    origem = (
        texto(origem)
        or ""
    ).upper()

    tipo_config = ""

    if unidade_config:
        tipo_config = unidade_config.get(
            "tipo",
            "",
        )

    return (
        posto_comercial is True
        or nome_posto == "EXTERNO"
        or origem == "LANCAMENTO_MANUAL"
        or tipo_config == "ABASTECIMENTO_EXTERNO"
    )


# ==================================================================
# 5. TRANSFORMAÇÃO DE UM ABASTECIMENTO
# ==================================================================

def transformar_abastecimento(
    abastecimento,
    metadata,
    arquivo_origem,
    mapa_unidades,
):
    """
    Achata um abastecimento JSON em uma única linha Silver.

    Mantemos IDs e atributos importantes da origem porque serão
    necessários para construir dimensões e relacionamentos no DW.
    """

    empresa = abastecimento.get("empresa") or {}
    posto = abastecimento.get("posto") or {}
    tanque = abastecimento.get("tanque") or {}
    bomba = abastecimento.get("bomba") or {}
    veiculo = abastecimento.get("veiculo") or {}
    combustivel = abastecimento.get("combustivel") or {}
    frentista = abastecimento.get("frentista") or {}
    motorista = abastecimento.get("motorista") or {}

    id_posto = texto(
        posto.get("id")
    )

    unidade_config = mapa_unidades.get(
        id_posto,
        {},
    )

    origem = texto(
        abastecimento.get("ORIGEM")
    )

    abastecimento_externo = identificar_externo(
        posto,
        origem,
        unidade_config,
    )

    # Se for EXTERNO, não atribuímos uma unidade operacional.
    # O equipamento continua pertencendo à operação, mas o combustível
    # foi adquirido fora da estrutura interna de armazenamento.
    if (
        unidade_config.get("tipo")
        == "UNIDADE_OPERACIONAL"
    ):

        unidade_codigo = unidade_config.get(
            "codigo"
        )

        unidade_nome = unidade_config.get(
            "nome"
        )

    else:

        unidade_codigo = None
        unidade_nome = None

    return {

        # ----------------------------------------------------------
        # RASTREABILIDADE
        # ----------------------------------------------------------

        "arquivo_origem": arquivo_origem,

        "fonte": texto(
            metadata.get("fonte")
        ),

        "data_referencia": normalizar_data(
            metadata.get("data_referencia")
        ),

        "tipo_carga": texto(
            metadata.get("tipo_carga")
        ),

        # ----------------------------------------------------------
        # EVENTO
        # ----------------------------------------------------------

        "id_abastecimento_origem": texto(
            abastecimento.get("id")
        ),

        "data_inicio": normalizar_data(
            abastecimento.get("data_inicio")
        ),

        "hora_inicio": texto(
            abastecimento.get("hora_inicio")
        ),

        "data_fim": normalizar_data(
            abastecimento.get("data_fim")
        ),

        "hora_fim": texto(
            abastecimento.get("hora_fim")
        ),

        "origem": origem,

        "completo": booleano(
            abastecimento.get("completo")
        ),

        # ----------------------------------------------------------
        # UNIDADE OPERACIONAL
        # ----------------------------------------------------------

        "id_posto_origem": id_posto,

        "posto_nome": texto(
            posto.get("nome")
        ),

        "posto_comercial": booleano(
            posto.get("posto_comercial")
        ),

        "unidade_codigo": unidade_codigo,

        "unidade_nome": unidade_nome,

        "abastecimento_externo": abastecimento_externo,

        # ----------------------------------------------------------
        # EMPRESA DA ORIGEM
        # ----------------------------------------------------------

        "id_empresa_origem": texto(
            empresa.get("id")
        ),

        "empresa_codigo": texto(
            empresa.get("codigo")
        ),

        "empresa_filial": texto(
            empresa.get("filial")
        ),

        "empresa_nome": texto(
            empresa.get("nome")
        ),

        "empresa_uf": texto(
            empresa.get("uf")
        ),

        "empresa_cnpj": texto(
            empresa.get("cnpj")
        ),

        # ----------------------------------------------------------
        # EQUIPAMENTO CONSUMIDOR
        # ----------------------------------------------------------

        "id_equipamento_origem": texto(
            veiculo.get("id")
        ),

        "equipamento_codigo": texto(
            veiculo.get("codigo")
        ),

        "equipamento_frota": texto(
            veiculo.get("frota")
        ),

        "equipamento_nome": texto(
            veiculo.get("nome")
        ),

        "equipamento_categoria": texto(
            veiculo.get("categoria")
        ),

        "equipamento_modelo": texto(
            veiculo.get("modelo")
        ),

        "equipamento_placa": texto(
            veiculo.get("placa")
        ),

        "usa_horimetro": booleano(
            veiculo.get("usa_horimetro")
        ),

        "usa_odometro": booleano(
            veiculo.get("usa_odometro")
        ),

        # ----------------------------------------------------------
        # LOCAL DE ESTOQUE / TANQUE
        # ----------------------------------------------------------

        "id_tanque_origem": texto(
            tanque.get("id")
        ),

        "tanque_codigo": texto(
            tanque.get("codigo")
        ),

        "tanque_nome": texto(
            tanque.get("nome")
        ),

        # IMPORTANTE:
        # não classificamos automaticamente o tanque como fixo ou
        # reservatório móvel apenas pelo nome.
        #
        # Essa classificação será tratada explicitamente no DW.
        "tipo_local_estoque": None,

        # ----------------------------------------------------------
        # BOMBA
        # ----------------------------------------------------------

        "id_bomba_origem": texto(
            bomba.get("id")
        ),

        "bomba_codigo": texto(
            bomba.get("codigo")
        ),

        "bomba_nome": texto(
            bomba.get("nome")
        ),

        "bomba_serial": texto(
            bomba.get("serial")
        ),

        # ----------------------------------------------------------
        # PRODUTO
        # ----------------------------------------------------------

        "id_produto_origem": texto(
            combustivel.get("id")
        ),

        "produto_codigo": texto(
            combustivel.get("codigo")
        ),

        "produto_descricao": texto(
            combustivel.get("descricao")
        ),

        # ----------------------------------------------------------
        # FRENTISTA
        # ----------------------------------------------------------

        "id_operador_origem": texto(
            frentista.get("id")
        ),

        "operador_codigo": texto(
            frentista.get("codigo")
        ),

        "operador_nome": texto(
            frentista.get("nome")
        ),

        # ----------------------------------------------------------
        # MOTORISTA
        # ----------------------------------------------------------

        "id_motorista_origem": texto(
            motorista.get("id")
        ),

        "motorista_nome": texto(
            motorista.get("nome")
        ),

        # ----------------------------------------------------------
        # MEDIDAS
        # ----------------------------------------------------------

        "volume": br_to_float(
            abastecimento.get("volume_fixed")
            or abastecimento.get("volume")
        ),

        "custo_unitario": br_to_float(
            abastecimento.get("custo_unitario")
        ),

        "custo_total": br_to_float(
            abastecimento.get("custo")
        ),

        "horimetro": br_to_float(
            abastecimento.get("horimetro")
        ),

        "odometro": br_to_float(
            abastecimento.get("odometro")
        ),

        "horas_trabalhadas": br_to_float(
            abastecimento.get("horas_trabalhadas")
        ),

        "media_litro_hora": br_to_float(
            abastecimento.get("media_litro_hora")
        ),

        "media_kilometro_litro": br_to_float(
            abastecimento.get("media_kilometro_litro")
        ),

        "encerrante": br_to_float(
            abastecimento.get("encerrante_fixed")
            or abastecimento.get("encerrante")
        ),

        # ----------------------------------------------------------
        # DOCUMENTO FISCAL
        # ----------------------------------------------------------

        "chave_nfe": texto(
            abastecimento.get("chave_nfe")
        ),
    }


# ==================================================================
# 6. PROCESSAMENTO DOS JSONs
# ==================================================================

def main():
    """
    Executa a transformação completa Bronze -> Silver.
    """

    print("=" * 65)
    print("FROTA PRÓ - BRONZE -> SILVER | ABASTECIMENTOS")
    print("=" * 65)

    mapa_unidades = carregar_mapa_unidades()

    arquivos = sorted(
        BRONZE_DIR.rglob("*.json")
    )

    print(
        f"JSONs encontrados: {len(arquivos)}"
    )

    registros = []

    arquivos_erro = 0

    for numero, caminho in enumerate(
        arquivos,
        start=1,
    ):

        try:

            with open(
                caminho,
                "r",
                encoding="utf-8",
            ) as arquivo:

                conteudo = json.load(
                    arquivo
                )

        except Exception as erro:  # noqa: BLE001

            arquivos_erro += 1

            print(
                f"[ERRO] {caminho.name}: {erro}"
            )

            continue

        metadata = (
            conteudo.get("metadata")
            or {}
        )

        dados = (
            conteudo.get("dados")
            or {}
        )

        abastecimentos = (
            dados.get("abastecimentos")
            or []
        )

        for abastecimento in abastecimentos:

            if not isinstance(
                abastecimento,
                dict,
            ):
                continue

            registro = transformar_abastecimento(
                abastecimento,
                metadata,
                caminho.name,
                mapa_unidades,
            )

            registros.append(
                registro
            )

        if numero % 250 == 0:

            print(
                f"Processados: {numero}/{len(arquivos)}"
            )

    if not registros:

        print(
            "Nenhum abastecimento encontrado."
        )

        return

    # --------------------------------------------------------------
    # DATAFRAME SILVER
    # --------------------------------------------------------------

    df = pd.DataFrame(
        registros
    )

    # O ID do abastecimento representa o evento na origem.
    # Se o mesmo JSON tiver sido armazenado duas vezes na Bronze,
    # não queremos duplicá-lo na Silver.
    antes = len(df)

    df = df.drop_duplicates(
        subset=[
            "id_abastecimento_origem"
        ],
        keep="last",
    )

    duplicados = antes - len(df)

    # --------------------------------------------------------------
    # CSV
    # --------------------------------------------------------------

    df.to_csv(
        OUTPUT_CSV,
        sep=";",
        index=False,
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------------
    # PARQUET
    # --------------------------------------------------------------

    try:

        df.to_parquet(
            OUTPUT_PARQUET,
            index=False,
        )

        parquet_ok = True

    except Exception as erro:  # noqa: BLE001

        parquet_ok = False

        print(
            f"\n[AVISO] Parquet não gerado: {erro}"
        )

    # --------------------------------------------------------------
    # RESUMO
    # --------------------------------------------------------------

    print()
    print("=" * 65)
    print("RESULTADO")
    print("=" * 65)

    print(
        f"Arquivos processados       : {len(arquivos)}"
    )

    print(
        f"Arquivos com erro          : {arquivos_erro}"
    )

    print(
        f"Registros encontrados      : {antes}"
    )

    print(
        f"Duplicidades removidas     : {duplicados}"
    )

    print(
        f"Registros Silver           : {len(df)}"
    )

    print(
        "Abastecimentos externos   : "
        f"{int(df['abastecimento_externo'].sum())}"
    )

    print(
        "Unidades identificadas    : "
        f"{df['unidade_codigo'].nunique(dropna=True)}"
    )

    print()
    print(
        f"CSV     : {OUTPUT_CSV}"
    )

    if parquet_ok:

        print(
            f"Parquet : {OUTPUT_PARQUET}"
        )

    print("=" * 65)


# ==================================================================
# 7. PONTO DE ENTRADA
# ==================================================================

if __name__ == "__main__":
    main()