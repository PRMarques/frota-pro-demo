import sys
import unittest
from pathlib import Path

import psycopg2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from demo.run_pipeline import CONFIG, carregar_gold, validar_gold


def snapshot():
    resultado = {}

    with psycopg2.connect(**CONFIG) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            assert cur.fetchone()[0] == "frota_pro_demo"

            for tabela in [
                "fato_abastecimento",
                "fato_movimentacao",
            ]:
                cur.execute(f"""
                    SELECT COUNT(*),
                        MD5(STRING_AGG(
                            MD5(TO_JSONB(t)::text),
                            '' ORDER BY MD5(TO_JSONB(t)::text)
                        ))
                    FROM combustivel.{tabela} t
                """)

                resultado[tabela] = cur.fetchone()

    return resultado


class TestIdempotencia(unittest.TestCase):

    def test_reprocessamento(self):
        validar_gold()

        antes = snapshot()

        carregar_gold()

        validar_gold()

        depois = snapshot()

        self.assertEqual(antes, depois)


if __name__ == "__main__":
    unittest.main(verbosity=2)
