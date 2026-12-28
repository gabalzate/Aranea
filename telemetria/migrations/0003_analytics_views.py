"""Create aggregate-only PostgreSQL views for the Metabase reader."""

from django.db import migrations


FORWARD_SQL = r"""
CREATE SCHEMA analytics;

CREATE VIEW analytics.embudo AS
WITH altas AS (
    SELECT empresa_id, MIN(date_joined) AS alta
    FROM cuentas_usuario
    GROUP BY empresa_id
),
origenes AS (
    SELECT
        empresa_id,
        BOOL_OR(origen = 'cliente') AS con_cliente,
        BOOL_OR(origen IN ('evaluacion', 'demo')) AS con_no_cliente
    FROM informes_ejecucionanalisis
    GROUP BY empresa_id
),
altas_cliente AS (
    SELECT a.empresa_id, a.alta
    FROM altas a
    LEFT JOIN origenes o ON o.empresa_id = a.empresa_id
    WHERE NOT (
        COALESCE(o.con_no_cliente, FALSE)
        AND NOT COALESCE(o.con_cliente, FALSE)
    )
),
cohortes AS (
    SELECT
        a.empresa_id,
        a.alta,
        a.alta::date - (EXTRACT(ISODOW FROM a.alta)::integer - 1) AS cohorte
    FROM altas_cliente a
),
primeros_borradores AS (
    SELECT empresa_id, MIN(fecha) AS primera
    FROM productos_version
    GROUP BY empresa_id
),
primeros_diagnosticos AS (
    SELECT empresa_id, MIN(fecha) AS primera
    FROM informes_ejecucionanalisis
    WHERE tipo = 'diagnostico' AND origen = 'cliente'
    GROUP BY empresa_id
)
SELECT
    c.cohorte,
    COUNT(*) AS empresas,
    COUNT(*) FILTER (
        WHERE b.primera BETWEEN c.alta::date
            AND (c.alta + INTERVAL '30 days')::date
    ) AS con_borrador,
    COUNT(*) FILTER (
        WHERE d.primera >= c.alta
            AND d.primera <= c.alta + INTERVAL '30 days'
    ) AS con_diagnostico_30_dias,
    (COUNT(*) FILTER (
        WHERE b.primera BETWEEN c.alta::date
            AND (c.alta + INTERVAL '30 days')::date
    ))::numeric / NULLIF(COUNT(*), 0) AS tasa_borrador,
    (COUNT(*) FILTER (
        WHERE d.primera >= c.alta
            AND d.primera <= c.alta + INTERVAL '30 days'
    ))::numeric / NULLIF(COUNT(*), 0) AS tasa_diagnostico_30_dias
FROM cohortes c
LEFT JOIN primeros_borradores b ON b.empresa_id = c.empresa_id
LEFT JOIN primeros_diagnosticos d ON d.empresa_id = c.empresa_id
WHERE c.cohorte + 37 <= CURRENT_DATE
GROUP BY c.cohorte
HAVING COUNT(*) >= 3
ORDER BY c.cohorte;

CREATE VIEW analytics.tiempos_cola AS
WITH ejecuciones AS (
    SELECT id, empresa_id, fecha, estado
    FROM informes_ejecucionanalisis
    WHERE tipo = 'diagnostico' AND origen = 'cliente'
),
decisiones_ordenadas AS (
    SELECT
        r.id,
        r.ejecucion_id,
        r.fecha_decision,
        ROW_NUMBER() OVER (
            PARTITION BY r.ejecucion_id
            ORDER BY r.fecha_decision, r.id
        ) AS posicion
    FROM informes_revisioninforme r
    JOIN ejecuciones e ON e.id = r.ejecucion_id
    WHERE r.fecha_decision IS NOT NULL
),
primeras_decisiones AS (
    SELECT id, ejecucion_id, fecha_decision
    FROM decisiones_ordenadas
    WHERE posicion = 1
),
publicaciones_ordenadas AS (
    SELECT
        r.id,
        r.ejecucion_id,
        r.fecha_decision,
        ROW_NUMBER() OVER (
            PARTITION BY r.ejecucion_id
            ORDER BY r.fecha_decision, r.id
        ) AS posicion
    FROM informes_revisioninforme r
    JOIN ejecuciones e ON e.id = r.ejecucion_id
    WHERE r.estado = 'publicada' AND r.fecha_decision IS NOT NULL
),
primeras_publicaciones AS (
    SELECT id, ejecucion_id, fecha_decision
    FROM publicaciones_ordenadas
    WHERE posicion = 1
),
cohorte AS (
    SELECT COUNT(DISTINCT empresa_id) AS empresas
    FROM ejecuciones
)
SELECT
    c.empresas,
    (
        SELECT percentile_cont(0.5) WITHIN GROUP (
            ORDER BY EXTRACT(EPOCH FROM (p.fecha_decision - e.fecha)) / 3600.0
        )
        FROM primeras_publicaciones p
        JOIN ejecuciones e ON e.id = p.ejecucion_id
    ) AS mediana_horas_hasta_publicacion,
    (
        SELECT COUNT(*)
        FROM ejecuciones e
        WHERE e.estado IN ('pendiente', 'ejecutando')
    ) AS solicitudes_abiertas,
    (
        SELECT percentile_cont(0.5) WITHIN GROUP (
            ORDER BY EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - e.fecha)) / 3600.0
        )
        FROM ejecuciones e
        WHERE e.estado IN ('pendiente', 'ejecutando')
    ) AS antiguedad_mediana_abiertas_horas,
    (
        SELECT MAX(EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - e.fecha)) / 3600.0)
        FROM ejecuciones e
        WHERE e.estado IN ('pendiente', 'ejecutando')
    ) AS antiguedad_maxima_abiertas_horas,
    (
        SELECT percentile_cont(0.5) WITHIN GROUP (
            ORDER BY EXTRACT(EPOCH FROM (d.fecha_decision - e.fecha)) / 3600.0
        )
        FROM primeras_decisiones d
        JOIN ejecuciones e ON e.id = d.ejecucion_id
    ) AS mediana_horas_espera_revision
FROM cohorte c
WHERE c.empresas >= 3;

CREATE VIEW analytics.tasa_correccion AS
WITH ejecuciones AS (
    SELECT id, empresa_id
    FROM informes_ejecucionanalisis
    WHERE tipo = 'diagnostico' AND origen = 'cliente'
),
decisiones_ordenadas AS (
    SELECT
        r.id,
        r.ejecucion_id,
        r.estado,
        r.fecha_decision,
        r.motivo,
        e.empresa_id,
        ROW_NUMBER() OVER (
            PARTITION BY r.ejecucion_id
            ORDER BY r.fecha_decision, r.id
        ) AS posicion
    FROM informes_revisioninforme r
    JOIN ejecuciones e ON e.id = r.ejecucion_id
    WHERE r.fecha_decision IS NOT NULL
),
primeras_decisiones AS (
    SELECT
        ejecucion_id,
        empresa_id,
        estado,
        translate(
            lower(COALESCE(motivo, '')),
            'áéíóúüñ',
            'aeiouun'
        ) ~ 'editorial|ortograf|gramatic|redaccion|estilo|formato|tipograf|puntuacion|acentuacion'
            AS es_editorial
    FROM decisiones_ordenadas
    WHERE posicion = 1
),
ediciones AS (
    SELECT
        a.ejecucion_id,
        BOOL_OR(
            translate(
                lower(COALESCE(ed.motivo, '')),
                'áéíóúüñ',
                'aeiouun'
            ) !~ 'editorial|ortograf|gramatic|redaccion|estilo|formato|tipograf|puntuacion|acentuacion'
        ) AS cientifica,
        BOOL_OR(
            translate(
                lower(COALESCE(ed.motivo, '')),
                'áéíóúüñ',
                'aeiouun'
            ) ~ 'editorial|ortograf|gramatic|redaccion|estilo|formato|tipograf|puntuacion|acentuacion'
        ) AS editorial
    FROM informes_edicionaseveracion ed
    JOIN informes_aseveracion a ON a.id = ed.aseveracion_id
    JOIN primeras_decisiones d ON d.ejecucion_id = a.ejecucion_id
    GROUP BY a.ejecucion_id
),
base AS (
    SELECT
        d.ejecucion_id,
        d.empresa_id,
        d.estado,
        d.es_editorial,
        COALESCE(e.cientifica, FALSE) AS edicion_cientifica,
        COALESCE(e.editorial, FALSE) AS edicion_editorial
    FROM primeras_decisiones d
    LEFT JOIN ediciones e ON e.ejecucion_id = d.ejecucion_id
),
cohorte AS (
    SELECT COUNT(DISTINCT empresa_id) AS empresas
    FROM ejecuciones
),
metricas AS (
    SELECT
        COUNT(*) AS informes_con_decision,
        COUNT(*) FILTER (WHERE estado = 'devuelta') AS informes_devueltos,
        COUNT(*) FILTER (
            WHERE edicion_cientifica OR edicion_editorial
        ) AS informes_corregidos,
        COUNT(*) FILTER (
            WHERE (estado = 'devuelta' AND NOT es_editorial)
                OR edicion_cientifica
        ) AS informes_cientificos,
        COUNT(*) FILTER (
            WHERE (estado = 'devuelta' AND es_editorial)
                OR edicion_editorial
        ) AS informes_editoriales
    FROM base
)
SELECT
    c.empresas,
    m.informes_con_decision,
    m.informes_devueltos,
    m.informes_corregidos,
    m.informes_cientificos,
    m.informes_editoriales,
    m.informes_devueltos::numeric
        / NULLIF(m.informes_con_decision, 0) AS tasa_devolucion,
    m.informes_cientificos::numeric
        / NULLIF(m.informes_con_decision, 0) AS tasa_cientifica,
    m.informes_editoriales::numeric
        / NULLIF(m.informes_con_decision, 0) AS tasa_editorial
FROM cohorte c
CROSS JOIN metricas m
WHERE c.empresas >= 3
    AND (
        m.informes_con_decision = 0
        OR (SELECT COUNT(DISTINCT empresa_id) FROM base) >= 3
    );

CREATE VIEW analytics.costo_por_diagnostico AS
WITH cerradas AS (
    SELECT DISTINCT e.id, e.empresa_id
    FROM informes_ejecucionanalisis e
    JOIN informes_revisioninforme r ON r.ejecucion_id = e.id
    WHERE e.tipo = 'diagnostico'
        AND e.origen = 'cliente'
        AND r.estado IN ('devuelta', 'publicada', 'sustituida', 'invalidada')
        AND r.fecha_decision IS NOT NULL
),
intentos AS (
    SELECT i.costo_api, i.costo_compute, i.estimado
    FROM telemetria_intentocosto i
    JOIN cerradas c ON c.id = i.ejecucion_id
    WHERE i.origen = 'cliente' AND i.moneda = 'COP'
),
costos AS (
    SELECT
        COALESCE(SUM(costo_api), 0) + COALESCE(SUM(costo_compute), 0) AS total,
        COALESCE(SUM(costo_api) FILTER (WHERE estimado), 0)
            + COALESCE(SUM(costo_compute) FILTER (WHERE estimado), 0) AS estimado,
        COUNT(*) FILTER (WHERE costo_api IS NULL)
            + COUNT(*) FILTER (WHERE costo_compute IS NULL) AS faltantes
    FROM intentos
),
minutos AS (
    SELECT COALESCE(SUM(t.minutos), 0) AS total
    FROM telemetria_trabajorevision t
    JOIN informes_revisioninforme r ON r.id = t.revision_id
    JOIN cerradas c ON c.id = r.ejecucion_id
    WHERE t.origen = 'cliente'
),
solicitudes AS (
    SELECT COUNT(*) AS cerradas FROM cerradas
),
aprobados AS (
    SELECT COUNT(*) AS total
    FROM cerradas c
    WHERE EXISTS (
        SELECT 1
        FROM informes_revisioninforme r
        WHERE r.ejecucion_id = c.id
            AND r.estado = 'publicada'
            AND r.fecha_decision IS NOT NULL
    )
),
totales AS (
    SELECT
        s.cerradas AS solicitudes_cerradas,
        a.total AS diagnosticos_aprobados,
        round(c.total + m.total * 90000::numeric / 60, 2) AS costo_total,
        c.estimado AS costo_estimado,
        c.faltantes AS importes_faltantes
    FROM solicitudes s
    CROSS JOIN aprobados a
    CROSS JOIN costos c
    CROSS JOIN minutos m
)
SELECT
    'COP'::text AS moneda,
    t.solicitudes_cerradas,
    t.diagnosticos_aprobados,
    t.costo_total,
    CASE
        WHEN t.diagnosticos_aprobados > 0
        THEN round(t.costo_total / t.diagnosticos_aprobados, 2)
        ELSE NULL
    END AS costo_unitario,
    CASE
        WHEN t.costo_total <> 0
        THEN (t.costo_estimado / t.costo_total)::double precision
        ELSE NULL
    END AS proporcion_estimada,
    t.importes_faltantes
FROM totales t;

CREATE VIEW analytics.reuso_acervo AS
WITH aprobadas AS (
    SELECT DISTINCT e.id, e.empresa_id
    FROM informes_ejecucionanalisis e
    JOIN informes_revisioninforme r ON r.ejecucion_id = e.id
    WHERE e.tipo = 'diagnostico'
        AND e.origen = 'cliente'
        AND r.estado = 'publicada'
        AND r.fecha_decision IS NOT NULL
),
cohorte AS (
    SELECT
        COUNT(DISTINCT empresa_id) AS empresas,
        COUNT(*) AS diagnosticos_aprobados
    FROM aprobadas
),
series AS (
    SELECT *
    FROM (VALUES
        (1, 'operaciones'::text, 'operacion'::text),
        (2, 'compuestos'::text, 'compuesto'::text),
        (3, 'referencias'::text, 'referencia'::text)
    ) AS s(orden, serie, tipo)
)
SELECT
    s.serie,
    c.empresas,
    c.diagnosticos_aprobados,
    COUNT(r.id) FILTER (WHERE r.resultado = 'acervo') AS acervo,
    COUNT(r.id) FILTER (WHERE r.resultado = 'nuevo') AS nuevo,
    COUNT(r.id) FILTER (WHERE r.resultado = 'mixto') AS mixto,
    COUNT(r.id) FILTER (WHERE r.resultado = 'pendiente') AS pendientes,
    (COUNT(r.id) FILTER (WHERE r.resultado = 'acervo'))::numeric
        / NULLIF(
            COUNT(r.id) FILTER (
                WHERE r.resultado IN ('acervo', 'nuevo', 'mixto')
            ),
            0
        ) AS tasa_reuso
FROM series s
CROSS JOIN cohorte c
LEFT JOIN telemetria_resolucionelemento r
    ON r.tipo = s.tipo
    AND r.ejecucion_id IN (SELECT id FROM aprobadas)
WHERE c.empresas >= 3
GROUP BY s.orden, s.serie, c.empresas, c.diagnosticos_aprobados
ORDER BY s.orden;

CREATE VIEW analytics.uso_posterior AS
SELECT
    tipo,
    COUNT(DISTINCT empresa_id) AS empresas,
    COUNT(*) AS hitos,
    MIN(fecha) AS primer_hito,
    MAX(fecha) AS ultimo_hito
FROM telemetria_hitouso
WHERE origen = 'cliente'
GROUP BY tipo
HAVING COUNT(DISTINCT empresa_id) >= 3
ORDER BY tipo;
"""


REVERSE_SQL = r"""
DROP VIEW analytics.uso_posterior;
DROP VIEW analytics.reuso_acervo;
DROP VIEW analytics.costo_por_diagnostico;
DROP VIEW analytics.tasa_correccion;
DROP VIEW analytics.tiempos_cola;
DROP VIEW analytics.embudo;
DROP SCHEMA analytics;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("telemetria", "0002_intentocosto_resolucionelemento_trabajorevision"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
