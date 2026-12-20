import json
import random
from pathlib import Path
from datetime import date, timedelta
from collections import defaultdict

random.seed(42)

BASE = Path(__file__).resolve().parent
BRONZE = BASE / "data_lake" / "bronze" / "combustivel"
CONFIG = BASE / "config"

BRONZE.mkdir(parents=True, exist_ok=True)
CONFIG.mkdir(parents=True, exist_ok=True)

TOTAL = 50000
INICIO = date(2025, 1, 1)

unidades = {
    str(i): {
        "codigo": f"BR{i:02d}",
        "nome": f"Britagem{i}",
        "tipo": "UNIDADE_OPERACIONAL",
    }
    for i in range(1, 6)
}

equipamentos = [
    {
        "id": str(i),
        "codigo": f"EQ{i:03d}",
        "frota": f"FROTA{i:03d}",
        "nome": f"Equipamento{i:03d}",
        "categoria": (
            "COMBOIO" if i <= 5 else
            random.choice([
                "ESCAVADEIRA",
                "CARREGADEIRA",
                "CAMINHAO",
                "PERFURATRIZ",
            ])
        ),
        "modelo": "MODELO-DEMO",
        "usa_horimetro": True,
        "usa_odometro": False,
    }
    for i in range(1, 101)
]

def numero_br(valor):
    return f"{valor:.2f}".replace(".", ",")

registros = defaultdict(list)

for i in range(1, TOTAL + 1):
    dia = INICIO + timedelta(days=(i - 1) % 730)
    unidade = random.randint(1, 5)
    operador = random.randint(1, 25)
    equipamento = random.choice(equipamentos)

    externo = random.random() < 0.01
    movel = random.random() < 0.15

    tanque = unidade + 5 if movel else unidade

    volume = round(random.uniform(30, 350), 2)
    preco = round(random.uniform(5, 7), 2)

    evento = {
        "id": f"DEMO{i:07d}",
        "data_inicio": dia.strftime("%d/%m/%Y"),
        "data_fim": dia.strftime("%d/%m/%Y"),
        "hora_inicio": "08:00:00",
        "hora_fim": "08:10:00",
        "ORIGEM": (
            "LANCAMENTO_MANUAL" if externo else "AUTOMATICO"
        ),
        "completo": True,
        "empresa": {
            "id": "1",
            "codigo": "EMP001",
            "nome": "Mineradora Demo",
        },
        "posto": {
            "id": "999" if externo else str(unidade),
            "nome": "EXTERNO" if externo else f"Posto{unidade:02d}",
            "posto_comercial": externo,
        },
        "tanque": {
            "id": str(tanque),
            "codigo": f"TQ{tanque:02d}",
            "nome": f"Tanque{tanque:02d}",
        },
        "bomba": {
            "id": str(tanque),
            "codigo": f"BM{tanque:02d}",
            "nome": f"Bomba{tanque:02d}",
        },
        "veiculo": equipamento,
        "combustivel": {
            "id": "1",
            "codigo": "DSL",
            "descricao": "Diesel S10",
        },
        "frentista": {
            "id": str(operador),
            "codigo": f"OP{operador:03d}",
            "nome": f"Operador{operador:03d}",
        },
        "volume": numero_br(volume),
        "custo_unitario": numero_br(preco),
        "custo": numero_br(volume * preco),
    }

    registros[dia].append(evento)

for dia, eventos in sorted(registros.items()):
    pasta = BRONZE / str(dia.year) / f"{dia.month:02d}"
    pasta.mkdir(parents=True, exist_ok=True)

    documento = {
        "metadata": {
            "fonte": "SYNTHETIC_DEMO",
            "camada": "bronze",
            "dominio": "combustivel",
            "data_referencia": dia.isoformat(),
            "tipo_carga": "demo",
        },
        "dados": {
            "abastecimentos": eventos,
        },
    }

    arquivo = pasta / f"abastecimentos_{dia.isoformat()}.json"

    arquivo.write_text(
        json.dumps(documento, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

(CONFIG / "unidade_mapping.json").write_text(
    json.dumps(unidades, indent=2),
    encoding="utf-8",
)

print("Synthetic dataset generated successfully")
print(f"Records: {TOTAL}")
print(f"Daily JSON files: {len(registros)}")
print(f"Output: {BRONZE}")
