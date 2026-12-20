-- FROTA PRO - DIMENSAO CALENDARIO
-- Periodo: 2020 a 2030
-- Padrao ISO: segunda = 1, domingo = 7

INSERT INTO core.dim_data (
    data_sk,
    data,
    ano,
    mes,
    dia,
    trimestre,
    dia_semana
)
SELECT
    TO_CHAR(d, 'YYYYMMDD')::integer,
    d::date,
    EXTRACT(YEAR FROM d)::smallint,
    EXTRACT(MONTH FROM d)::smallint,
    EXTRACT(DAY FROM d)::smallint,
    EXTRACT(QUARTER FROM d)::smallint,
    EXTRACT(ISODOW FROM d)::smallint
FROM GENERATE_SERIES(
    DATE '2020-01-01',
    DATE '2030-12-31',
    INTERVAL '1 day'
) AS calendario(d)
ON CONFLICT (data_sk) DO NOTHING;
