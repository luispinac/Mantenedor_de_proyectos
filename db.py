import pyodbc
import pandas as pd
from config import DB_SERVER, DB_NAME, DB_USER, DB_PASSWORD


STATUS_OPTIONS = ["Active", "On hold", "Canceled", "Completed"]
TIPO_OPTIONS = ["Sustaining", "No definido", "Expansionary"]


def get_connection():
    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={DB_SERVER};"
        f"DATABASE={DB_NAME};"
        f"UID={DB_USER};"
        f"PWD={DB_PASSWORD};"
        "TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str)


def read_df(query, params=None):
    with get_connection() as conn:
        return pd.read_sql(query, conn, params=params)


def execute_query(query, params=None):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, params or [])
        conn.commit()


def get_projects():
    query = """
        WITH budget_2026 AS (
            SELECT
                proyecto,
                SUM(COALESCE(budget, 0)) AS budget_2026
            FROM dbo.budget
            WHERE anio = 2026
            GROUP BY proyecto
        )
        SELECT
            p.proyecto,
            p.sap,
            p.nombre_proyecto,
            p.activo,
            p.categoria,
            p.departamento,
            p.tipo,
            p.gerente,
            p.sponsor,
            p.anio,
            p.nombre_abreviado,
            p.monto_total,
            p.status_actual,
            p.etapa_actual,
            p.incluido_en_ultimo_estimado,
            p.estimados_activo,
            p.in_year_budget,
            COALESCE(b.budget_2026, 0) AS budget_2026
        FROM dbo.projects p
        LEFT JOIN budget_2026 b
            ON b.proyecto = p.proyecto
        ORDER BY p.proyecto;
    """
    return read_df(query)


def get_project(proyecto):
    query = """
        SELECT
            proyecto,
            sap,
            nombre_proyecto,
            activo,
            categoria,
            departamento,
            tipo,
            gerente,
            sponsor,
            anio,
            nombre_abreviado,
            monto_total,
            incluido_en_ultimo_estimado,
            estimados_activo,
            in_year_budget
        FROM dbo.projects
        WHERE proyecto = ?;
    """
    df = read_df(query, [proyecto])
    return df.iloc[0].to_dict() if not df.empty else None

def get_activos():
    query = """
        SELECT activo
        FROM dbo.activos
        WHERE activo IS NOT NULL
        ORDER BY activo;
    """
    return read_df(query)["activo"].dropna().tolist()


def get_categorias():
    query = """
        SELECT categoria
        FROM dbo.categorias
        WHERE categoria IS NOT NULL
        ORDER BY categoria;
    """
    return read_df(query)["categoria"].dropna().tolist()


def get_current_status(proyecto):
    query = """
        SELECT TOP 1 status
        FROM dbo.statusVigente
        WHERE proyecto = ?
        ORDER BY reporte DESC;
    """
    df = read_df(query, [proyecto])

    if df.empty:
        return None

    return df.iloc[0]["status"]


def update_latest_status(proyecto, nuevo_status):
    query = """
        UPDATE dbo.statusVigente
        SET status = ?
        WHERE proyecto = ?
          AND reporte = (
              SELECT MAX(reporte)
              FROM dbo.statusVigente
              WHERE proyecto = ?
          );
    """
    execute_query(query, [nuevo_status, proyecto, proyecto])


def update_project_code(proyecto_actual, proyecto_nuevo):
    query = """
        UPDATE dbo.projects
        SET proyecto = ?
        WHERE proyecto = ?;
    """
    execute_query(query, [proyecto_nuevo, proyecto_actual])


def update_project_fields(proyecto_original, data):
    query = """
        UPDATE dbo.projects
        SET
            sap = ?,
            nombre_proyecto = ?,
            activo = ?,
            categoria = ?,
            departamento = ?,
            tipo = ?,
            gerente = ?,
            sponsor = ?,
            anio = ?,
            nombre_abreviado = ?,
            monto_total = ?,
            estado_codigo = ?,
            incluido_en_ultimo_estimado = ?,
            estimados_activo = ?,
            in_year_budget = ?
        WHERE proyecto = ?;
    """

    params = [
        data.get("sap"),
        data.get("nombre_proyecto"),
        data.get("activo"),
        data.get("categoria"),
        data.get("departamento"),
        data.get("tipo"),
        data.get("gerente"),
        data.get("sponsor"),
        data.get("anio"),
        data.get("nombre_abreviado"),
        data.get("monto_total"),
        data.get("estado_codigo"),
        data.get("incluido_en_ultimo_estimado"),
        data.get("estimados_activo"),
        data.get("in_year_budget"),
        proyecto_original,
    ]

    execute_query(query, params)

def create_project(data):
    query = """
        INSERT INTO dbo.projects (
            proyecto,
            sap,
            nombre_proyecto,
            activo,
            categoria,
            departamento,
            tipo,
            gerente,
            sponsor,
            anio,
            nombre_abreviado,
            monto_total,
            estado_codigo,
            incluido_en_ultimo_estimado,
            estimados_activo,
            in_year_budget
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """

    params = [
        data.get("proyecto"),
        data.get("sap"),
        data.get("nombre_proyecto"),
        data.get("activo"),
        data.get("categoria"),
        data.get("departamento"),
        data.get("tipo"),
        data.get("gerente"),
        data.get("sponsor"),
        data.get("anio"),
        data.get("nombre_abreviado"),
        data.get("monto_total"),
        data.get("estado_codigo"),
        data.get("incluido_en_ultimo_estimado"),
        data.get("estimados_activo"),
        data.get("in_year_budget"),
    ]

    execute_query(query, params)


def delete_project(proyecto):
    query = """
        DELETE FROM dbo.projects
        WHERE proyecto = ?;
    """
    execute_query(query, [proyecto])


def get_budget(proyecto):
    query = """
        SELECT
            id_budget,
            proyecto,
            anio,
            in_year_budget,
            budget,
            periodo,
            etapa
        FROM dbo.budget
        WHERE proyecto = ?
        ORDER BY periodo, etapa;
    """
    return read_df(query, [proyecto])


def get_costos_full(proyecto):
    query = """
        SELECT
            id_costos_full,
            proyecto,
            etapa,
            wbs,
            reporte,
            periodo,
            actuales,
            compromisos,
            forecast,
            budget,
            eac,
            activo,
            categoria,
            etapaCosto,
            statusVigente,
            anio,
            in_year_budget,
            anio_periodo
        FROM dbo.costos_full
        WHERE proyecto = ?
        ORDER BY periodo DESC, reporte DESC;
    """
    return read_df(query, [proyecto])

def get_current_etapa(proyecto):
    query = """
        SELECT TOP 1 etapa
        FROM dbo.etapaVigente
        WHERE proyecto = ?
        ORDER BY reporte DESC;
    """
    df = read_df(query, [proyecto])

    if df.empty:
        return None

    return df.iloc[0]["etapa"]


def get_etapas_disponibles():
    query = """
        SELECT DISTINCT etapa
        FROM dbo.etapaVigente
        WHERE etapa IS NOT NULL
        ORDER BY etapa;
    """
    df = read_df(query)

    if df.empty:
        return []

    return df["etapa"].dropna().tolist()


def update_latest_etapa(proyecto, nueva_etapa):
    query = """
        UPDATE dbo.etapaVigente
        SET etapa = ?
        WHERE proyecto = ?
          AND reporte = (
              SELECT MAX(reporte)
              FROM dbo.etapaVigente
              WHERE proyecto = ?
          );
    """
    execute_query(query, [nueva_etapa, proyecto, proyecto])


def refresh_status_etapa_actual_projects():
    query = """
        UPDATE p
        SET
            p.status_actual = sv.status,
            p.etapa_actual = ev.etapa
        FROM dbo.projects p
        OUTER APPLY (
            SELECT TOP 1 status
            FROM dbo.statusVigente sv
            WHERE sv.proyecto = p.proyecto
            ORDER BY sv.reporte DESC
        ) sv
        OUTER APPLY (
            SELECT TOP 1 etapa
            FROM dbo.etapaVigente ev
            WHERE ev.proyecto = p.proyecto
            ORDER BY ev.reporte DESC
        ) ev;
    """
    execute_query(query)

def refresh_estimados_actual_projects():
    query = """
        DECLARE @anio_actual INT = YEAR(GETDATE());

        DECLARE @ultimo_reporte INT;

        SELECT @ultimo_reporte = MAX(reporte)
        FROM dbo.costos_full
        WHERE anio_periodo = @anio_actual
          AND reporte >= @anio_actual * 100
          AND reporte <  (@anio_actual + 1) * 100;

        WITH estimados AS (
            SELECT
                proyecto,
                STRING_AGG(CAST(reporte AS VARCHAR(6)), ', ')
                    WITHIN GROUP (ORDER BY reporte) AS estimados_activo
            FROM (
                SELECT DISTINCT
                    proyecto,
                    reporte
                FROM dbo.costos_full
                WHERE anio_periodo = @anio_actual
                  AND reporte >= @anio_actual * 100
                  AND reporte <  (@anio_actual + 1) * 100
            ) x
            GROUP BY proyecto
        ),
        ultimo AS (
            SELECT DISTINCT
                proyecto
            FROM dbo.costos_full
            WHERE anio_periodo = @anio_actual
              AND reporte = @ultimo_reporte
        )
        UPDATE p
        SET
            p.incluido_en_ultimo_estimado =
                CASE WHEN u.proyecto IS NOT NULL THEN 1 ELSE 0 END,
            p.estimados_activo = e.estimados_activo
        FROM dbo.projects p
        LEFT JOIN estimados e
            ON e.proyecto = p.proyecto
        LEFT JOIN ultimo u
            ON u.proyecto = p.proyecto;
    """
    execute_query(query)

def refresh_in_year_budget_projects():
    query = """
        DECLARE @anio_actual INT = YEAR(GETDATE());

        WITH budget_anual AS (
            SELECT
                proyecto,
                SUM(COALESCE(budget, 0)) AS budget_total
            FROM dbo.budget
            WHERE anio = @anio_actual
            GROUP BY proyecto
        )
        UPDATE p
        SET p.in_year_budget =
            CASE
                WHEN COALESCE(b.budget_total, 0) <> 0 THEN 1
                ELSE 0
            END
        FROM dbo.projects p
        LEFT JOIN budget_anual b
            ON b.proyecto = p.proyecto;
    """
    execute_query(query)

def refresh_all_project_flags():
    refresh_status_etapa_actual_projects()
    refresh_estimados_actual_projects()
    refresh_in_year_budget_projects()