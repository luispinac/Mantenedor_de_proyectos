import streamlit as st
import pandas as pd
from procesamiento_snow import ejecutar_procesamiento_snow
from pathlib import Path

from db import (
    STATUS_OPTIONS,
    TIPO_OPTIONS,
    get_projects,
    get_project,
    get_activos,
    get_categorias,
    get_current_status,
    get_current_etapa,
    get_etapas_disponibles,
    update_latest_status,
    update_latest_etapa,
    update_project_code,
    update_project_fields,
    create_project,
    delete_project,
    get_budget,
    get_costos_full,
    refresh_status_etapa_actual_projects,
    refresh_estimados_actual_projects,
    refresh_in_year_budget_projects,
    refresh_all_project_flags,
)


st.set_page_config(
    page_title="CRP - Gestión Operativa",
    page_icon="🛠️",
    layout="wide",
)

BASE_DIR = Path(__file__).parent
SNOW_EXCEL_PATH = BASE_DIR / "datos_servicenow_procesado.xlsx"


def safe_index(options, value):
    if value in options:
        return options.index(value)
    return 0


def clean_text(value):
    if value is None or pd.isna(value):
        return ""
    return str(value)


def to_int_or_none(value):
    if value in [None, ""]:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def to_float_or_none(value):
    if value in [None, ""]:
        return None
    try:
        return float(value)
    except ValueError:
        return None

def add_servicenow_columns(projects_df):
    df = projects_df.copy()

    # Asegurar que no vengan columnas previas duplicadas
    cols_to_drop = [
        "existe_en_servicenow",
        "monto_snow",
        "tipo_proyecto_snow",
        "budget_allocation_type_snow",
        "approval_snow",
        "monto_snow_snow_excel",
        "tipo_proyecto_snow_snow_excel",
        "budget_allocation_type_snow_excel",
        "approval_snow_excel",
    ]

    df = df.drop(
        columns=[col for col in cols_to_drop if col in df.columns],
        errors="ignore",
    )

    if not SNOW_EXCEL_PATH.exists():
        df["existe_en_servicenow"] = 0
        df["monto_snow"] = None
        df["tipo_proyecto_snow"] = None
        df["budget_allocation_type_snow"] = None
        df["approval_snow"] = None
        return df

    snow_df = pd.read_excel(SNOW_EXCEL_PATH)

    required_cols = [
        "Code",
        "Capital Expenditure Amount (USD)",
        "Project Type",
        "Budget Allocation Type",
        "Approval",
    ]

    for col in required_cols:
        if col not in snow_df.columns:
            df["existe_en_servicenow"] = 0
            df["monto_snow"] = None
            df["tipo_proyecto_snow"] = None
            df["budget_allocation_type_snow"] = None
            df["approval_snow"] = None
            return df

    snow_df = snow_df[
        snow_df["Code"].notna()
        & (snow_df["Code"].astype(str).str.strip() != "")
    ].copy()

    snow_df["Code"] = snow_df["Code"].astype(str).str.strip()

    snow_df = (
        snow_df
        .sort_values("Code")
        .drop_duplicates(subset=["Code"], keep="first")
    )

    snow_df = snow_df[
        [
            "Code",
            "Capital Expenditure Amount (USD)",
            "Project Type",
            "Budget Allocation Type",
            "Approval",
        ]
    ].rename(
        columns={
            "Code": "proyecto",
            "Capital Expenditure Amount (USD)": "monto_snow",
            "Project Type": "tipo_proyecto_snow",
            "Budget Allocation Type": "budget_allocation_type_snow",
            "Approval": "approval_snow",
        }
    )

    df["proyecto"] = df["proyecto"].astype(str).str.strip()

    df = df.merge(
        snow_df,
        on="proyecto",
        how="left",
    )

    df["existe_en_servicenow"] = df["monto_snow"].notna().astype(int)

    return df

def project_form(defaults=None, mode="edit", key_prefix="form"):
    defaults = defaults or {}

    activos = [""] + get_activos()
    categorias = [""] + get_categorias()
    tipos = TIPO_OPTIONS
    estado_codigo_options = ["TEMPORAL", "OFICIAL"]
    bit_options = [0, 1]

    col1, col2, col3 = st.columns(3)

    with col1:
        proyecto = st.text_input(
            "Código proyecto",
            value=clean_text(defaults.get("proyecto")),
            disabled=(mode == "edit"),
            key=f"{key_prefix}_proyecto",
        )

        sap = st.text_input(
            "SAP",
            value=clean_text(defaults.get("sap")),
            key=f"{key_prefix}_sap",
        )

        nombre_proyecto = st.text_input(
            "Nombre proyecto",
            value=clean_text(defaults.get("nombre_proyecto")),
            key=f"{key_prefix}_nombre_proyecto",
        )

        nombre_abreviado = st.text_input(
            "Nombre abreviado",
            value=clean_text(defaults.get("nombre_abreviado")),
            key=f"{key_prefix}_nombre_abreviado",
        )

        estado_codigo_actual = clean_text(defaults.get("estado_codigo")) or "TEMPORAL"
        estado_codigo = st.selectbox(
            "Estado código",
            estado_codigo_options,
            index=safe_index(estado_codigo_options, estado_codigo_actual),
            key=f"{key_prefix}_estado_codigo",
        )

    with col2:
        activo_actual = clean_text(defaults.get("activo"))
        activo = st.selectbox(
            "Activo",
            activos,
            index=safe_index(activos, activo_actual),
            key=f"{key_prefix}_activo",
        )

        categoria_actual = clean_text(defaults.get("categoria"))
        categoria = st.selectbox(
            "Categoría",
            categorias,
            index=safe_index(categorias, categoria_actual),
            key=f"{key_prefix}_categoria",
        )

        tipo_actual = clean_text(defaults.get("tipo")) or "No definido"
        tipo = st.selectbox(
            "Tipo",
            tipos,
            index=safe_index(tipos, tipo_actual),
            key=f"{key_prefix}_tipo",
        )

        departamento = st.text_input(
            "Departamento",
            value=clean_text(defaults.get("departamento")),
            key=f"{key_prefix}_departamento",
        )

        estimados_activo = st.text_input(
            "Estimados activo",
            value=clean_text(defaults.get("estimados_activo")),
            key=f"{key_prefix}_estimados_activo",
            help="Ejemplo: 202603, 202604, 202605",
        )

    with col3:
        gerente = st.text_input(
            "Gerente",
            value=clean_text(defaults.get("gerente")),
            key=f"{key_prefix}_gerente",
        )

        sponsor = st.text_input(
            "Sponsor",
            value=clean_text(defaults.get("sponsor")),
            key=f"{key_prefix}_sponsor",
        )

        anio = st.text_input(
            "Año",
            value=clean_text(defaults.get("anio")),
            key=f"{key_prefix}_anio",
        )

        monto_total = st.text_input(
            "Monto total",
            value=clean_text(defaults.get("monto_total")),
            key=f"{key_prefix}_monto_total",
        )

        incluido_actual = defaults.get("incluido_en_ultimo_estimado")
        incluido_en_ultimo_estimado = st.selectbox(
            "Incluido en último estimado",
            bit_options,
            index=safe_index(bit_options, int(incluido_actual) if incluido_actual not in [None, ""] and not pd.isna(incluido_actual) else 0),
            key=f"{key_prefix}_incluido_en_ultimo_estimado",
        )

        iyb_actual = defaults.get("in_year_budget")
        in_year_budget = st.selectbox(
            "In year budget",
            bit_options,
            index=safe_index(bit_options, int(iyb_actual) if iyb_actual not in [None, ""] and not pd.isna(iyb_actual) else 0),
            key=f"{key_prefix}_in_year_budget",
        )

    return {
        "proyecto": proyecto.strip(),
        "sap": sap.strip() or None,
        "nombre_proyecto": nombre_proyecto.strip() or None,
        "activo": activo or None,
        "categoria": categoria or None,
        "departamento": departamento.strip() or None,
        "tipo": tipo or None,
        "gerente": gerente.strip() or None,
        "sponsor": sponsor.strip() or None,
        "anio": to_int_or_none(anio),
        "nombre_abreviado": nombre_abreviado.strip() or None,
        "monto_total": to_float_or_none(monto_total),
        "estado_codigo": estado_codigo,
        "incluido_en_ultimo_estimado": incluido_en_ultimo_estimado,
        "estimados_activo": estimados_activo.strip() or None,
        "in_year_budget": in_year_budget,
    }


st.title("🛠️ CRP - Gestión Operativa de Proyectos")

menu = st.sidebar.radio(
    "Menú",
    [
        "Gestión de proyectos",
        "ServiceNow",
        "Dashboard",
    ],
    key="menu_principal",
)


if menu == "Dashboard":
    st.subheader("Dashboard")

    st.markdown("### Alertas de consistencia")

    try:
        dashboard_df = get_projects()
        dashboard_df = add_servicenow_columns(dashboard_df)
    except Exception as e:
        st.error(f"No se pudieron cargar los datos del dashboard: {e}")
        st.stop()

    required_cols = [
        "budget_allocation_type_snow",
        "in_year_budget",
    ]

    missing_cols = [
        col for col in required_cols
        if col not in dashboard_df.columns
    ]

    if missing_cols:
        st.warning(
            "No se puede calcular la alerta porque faltan columnas: "
            + ", ".join(missing_cols)
        )
        st.stop()

    alerta_budgeted_sin_budget = dashboard_df[
        (
            dashboard_df["budget_allocation_type_snow"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.lower()
            == "budgeted"
        )
        &
        (
            dashboard_df["in_year_budget"]
            .fillna(0)
            .astype(int)
            != 1
        )
    ].copy()

    col_alerta_1, col_alerta_2, col_alerta_3 = st.columns(3)

    with col_alerta_1:
        st.metric(
            "Budgeted en SNOW sin budget BD",
            len(alerta_budgeted_sin_budget),
        )

    with col_alerta_2:
        monto_snow_total = 0

        if "monto_snow" in alerta_budgeted_sin_budget.columns:
            monto_snow_total = pd.to_numeric(
                alerta_budgeted_sin_budget["monto_snow"],
                errors="coerce",
            ).fillna(0).sum()

        st.metric(
            "Monto SNOW observado",
            f"{monto_snow_total:,.0f}",
        )

    with col_alerta_3:
        st.metric(
            "Total proyectos revisados",
            len(dashboard_df),
        )

    st.markdown("#### Alerta 1: proyectos Budgeted en ServiceNow sin in-year budget")

    st.info(
        "Esta alerta muestra proyectos que en ServiceNow vienen clasificados como "
        "'Budgeted', pero en dbo.projects tienen in_year_budget distinto de 1. "
        "Esto sugiere una posible mala clasificación por parte del usuario o una diferencia "
        "entre ServiceNow y la tabla budget."
    )

    if alerta_budgeted_sin_budget.empty:
        st.success("No se encontraron proyectos con esta inconsistencia.")
    else:
        columnas_alerta = [
            "proyecto",
            "sap",
            "nombre_proyecto",
            "activo",
            "categoria",
            "status_actual",
            "etapa_actual",
            "in_year_budget",
            "budget_2026",
            "existe_en_servicenow",
            "budget_allocation_type_snow",
            "approval_snow",
            "monto_snow",
            "tipo_proyecto_snow",
        ]

        columnas_alerta = [
            col for col in columnas_alerta
            if col in alerta_budgeted_sin_budget.columns
        ]

        st.dataframe(
            alerta_budgeted_sin_budget[columnas_alerta],
            use_container_width=True,
            hide_index=True,
        )

    st.stop()

if menu == "ServiceNow":
    st.subheader("Procesamiento ServiceNow")

    st.info(
        "Esta sección consulta la API de ServiceNow, procesa los datos, "
        "genera el archivo Excel y muestra los códigos autogenerados que conviene revisar."
    )

    if st.button(
        "Procesar ServiceNow",
        type="primary",
        key="btn_procesar_snow_page",
    ):
        try:
            with st.spinner("Consultando ServiceNow y procesando datos..."):
                df_snow, df_autog, output_path = ejecutar_procesamiento_snow(
                    output_path=str(SNOW_EXCEL_PATH)
                )

            st.success(f"ServiceNow procesado correctamente. Archivo generado: {output_path}")

            if not df_autog.empty:
                st.warning(
                    "Hay códigos autogenerados que conviene revisar/actualizar en ServiceNow."
                )

                st.dataframe(
                    df_autog[["Number", "Code"]],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("No se detectaron códigos autogenerados.")

            st.markdown("### Vista previa de datos procesados")

            st.dataframe(
                df_snow.head(100),
                use_container_width=True,
                hide_index=True,
            )

        except Exception as e:
            st.error("No se pudo procesar ServiceNow.")
            st.code(str(e), language="text")

    st.stop()

st.subheader("Gestión de proyectos")

try:
    projects_df = get_projects()
    projects_df = add_servicenow_columns(projects_df)
except Exception as e:
    st.error(f"No se pudo conectar a la base de datos: {e}")
    st.stop()

col_refresh_1, col_refresh_2, col_refresh_3, col_refresh_4, col_info = st.columns([1, 1, 1, 1, 3])

with col_refresh_1:
    if st.button(
        "Actualizar status_actual y etapa_actual",
        type="primary",
        key="btn_refresh_status_etapa_actual",
    ):
        try:
            refresh_status_etapa_actual_projects()
            st.success("Columnas status_actual y etapa_actual actualizadas correctamente.")
            st.rerun()
        except Exception as e:
            st.error(f"No se pudieron actualizar las columnas: {e}")

with col_refresh_2:
    if st.button(
        "Actualizar estimados",
        type="primary",
        key="btn_refresh_estimados_actual",
    ):
        try:
            refresh_estimados_actual_projects()
            st.success("Columnas incluido_en_ultimo_estimado y estimados_activo actualizadas correctamente.")
            st.rerun()
        except Exception as e:
            st.error(f"No se pudieron actualizar las columnas de estimados: {e}")

with col_refresh_3:
    if st.button(
        "Actualizar in_year_budget",
        type="primary",
        key="btn_refresh_in_year_budget",
    ):
        try:
            refresh_in_year_budget_projects()
            st.success("Columna in_year_budget actualizada correctamente.")
            st.rerun()
        except Exception as e:
            st.error(f"No se pudo actualizar in_year_budget: {e}")

with col_refresh_4:
    if st.button(
        "Actualizar todo",
        type="primary",
        key="btn_refresh_all",
    ):
        try:
            refresh_all_project_flags()
            st.success("Status, etapa, estimados e in_year_budget actualizados correctamente.")
            st.rerun()
        except Exception as e:
            st.error(f"No se pudo ejecutar la actualización completa: {e}")

with col_info:
    st.info(
        "Estos botones actualizan dbo.projects usando la información vigente "
        "de status/etapa, la presencia de cada proyecto en dbo.costos_full "
        "para los reportes del año en curso, y el budget total del año actual "
        "desde dbo.budget."
    )

if projects_df.empty:
    st.warning("No hay proyectos cargados en dbo.projects.")
else:
    st.markdown("### Listado de proyectos")

    filtered_projects_df = projects_df.copy()

    # Columna calculada solo para filtros / visualización
    if "estimados_activo" in filtered_projects_df.columns:
        filtered_projects_df["tiene_estimado_activo"] = (
            filtered_projects_df["estimados_activo"]
            .fillna("")
            .astype(str)
            .str.strip()
            .ne("")
        )
    else:
        filtered_projects_df["tiene_estimado_activo"] = False


    col_search, col_activo, col_categoria, col_status = st.columns([2.5, 1, 1, 1])
    col_etapa, col_ultimo_estimado, col_in_year_budget, col_tiene_estimado = st.columns([1, 1, 1, 1])
    col_snow_existe, col_snow_tipo, col_snow_budget_type, col_snow_approval = st.columns([1, 1, 1, 1])

    with col_search:
        search_text = st.text_input(
            "Búsqueda general",
            placeholder="Busca por proyecto, SAP, nombre, activo o categoría...",
            key="search_projects",
        )

    with col_activo:
        activos_filtro = ["Todos"] + sorted(
            filtered_projects_df["activo"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        filtro_activo = st.selectbox(
            "Activo",
            activos_filtro,
            key="filtro_activo",
        )

    with col_categoria:
        categorias_filtro = ["Todos"] + sorted(
            filtered_projects_df["categoria"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        filtro_categoria = st.selectbox(
            "Categoría",
            categorias_filtro,
            key="filtro_categoria",
        )

    with col_status:
        status_filtro = ["Todos"] + sorted(
            filtered_projects_df["status_actual"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        filtro_status = st.selectbox(
            "Status",
            status_filtro,
            key="filtro_status",
        )

    with col_etapa:
        etapas_filtro = ["Todos"] + sorted(
            filtered_projects_df["etapa_actual"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        filtro_etapa = st.selectbox(
            "Etapa",
            etapas_filtro,
            key="filtro_etapa",
        )

    with col_ultimo_estimado:
        filtro_ultimo_estimado = st.selectbox(
            "En último estimado",
            ["Todos", "Sí", "No"],
            key="filtro_incluido_ultimo_estimado",
        )

    with col_in_year_budget:
        filtro_in_year_budget = st.selectbox(
            "Con budget año actual",
            ["Todos", "Sí", "No"],
            key="filtro_in_year_budget",
        )

    with col_tiene_estimado:
        filtro_tiene_estimado = st.selectbox(
            "Con estimado activo",
            ["Todos", "Sí", "No"],
            key="filtro_tiene_estimado_activo",
        )
    
    with col_snow_existe:
        filtro_existe_servicenow = st.selectbox(
            "Existe en ServiceNow",
            ["Todos", "Sí", "No"],
            key="filtro_existe_servicenow",
        )

    with col_snow_tipo:
        if "tipo_proyecto_snow" in filtered_projects_df.columns:
            tipos_snow_filtro = ["Todos"] + sorted(
                filtered_projects_df["tipo_proyecto_snow"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )
        else:
            tipos_snow_filtro = ["Todos"]

        filtro_tipo_proyecto_snow = st.selectbox(
            "Tipo proyecto SNOW",
            tipos_snow_filtro,
            key="filtro_tipo_proyecto_snow",
        )

    with col_snow_budget_type:
        if "budget_allocation_type_snow" in filtered_projects_df.columns:
            budget_type_snow_filtro = ["Todos"] + sorted(
                filtered_projects_df["budget_allocation_type_snow"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )
        else:
            budget_type_snow_filtro = ["Todos"]

        filtro_budget_allocation_type_snow = st.selectbox(
            "Budget allocation SNOW",
            budget_type_snow_filtro,
            key="filtro_budget_allocation_type_snow",
        )

    with col_snow_approval:
        if "approval_snow" in filtered_projects_df.columns:
            approval_snow_filtro = ["Todos"] + sorted(
                filtered_projects_df["approval_snow"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )
        else:
            approval_snow_filtro = ["Todos"]

        filtro_approval_snow = st.selectbox(
            "Approval SNOW",
            approval_snow_filtro,
            key="filtro_approval_snow",
        )

    if search_text.strip():
        search = search_text.strip().lower()

        search_columns = [
            "proyecto",
            "sap",
            "nombre_proyecto",
            "activo",
            "categoria",
        ]

        mask = pd.Series(False, index=filtered_projects_df.index)

        for col in search_columns:
            if col in filtered_projects_df.columns:
                mask = mask | (
                    filtered_projects_df[col]
                    .fillna("")
                    .astype(str)
                    .str.lower()
                    .str.contains(search, na=False)
                )

        filtered_projects_df = filtered_projects_df[mask]

    if filtro_activo != "Todos":
        filtered_projects_df = filtered_projects_df[
            filtered_projects_df["activo"].fillna("").astype(str) == filtro_activo
        ]

    if filtro_categoria != "Todos":
        filtered_projects_df = filtered_projects_df[
            filtered_projects_df["categoria"].fillna("").astype(str) == filtro_categoria
        ]

    if filtro_status != "Todos":
        filtered_projects_df = filtered_projects_df[
            filtered_projects_df["status_actual"].fillna("").astype(str) == filtro_status
        ]

    if filtro_etapa != "Todos":
        filtered_projects_df = filtered_projects_df[
            filtered_projects_df["etapa_actual"].fillna("").astype(str) == filtro_etapa
        ]

    if filtro_ultimo_estimado != "Todos":
        valor = 1 if filtro_ultimo_estimado == "Sí" else 0
        filtered_projects_df = filtered_projects_df[
            filtered_projects_df["incluido_en_ultimo_estimado"].fillna(0).astype(int) == valor
        ]

    if filtro_in_year_budget != "Todos":
        valor = 1 if filtro_in_year_budget == "Sí" else 0
        filtered_projects_df = filtered_projects_df[
            filtered_projects_df["in_year_budget"].fillna(0).astype(int) == valor
        ]

    if filtro_tiene_estimado != "Todos":
        valor = True if filtro_tiene_estimado == "Sí" else False
        filtered_projects_df = filtered_projects_df[
            filtered_projects_df["tiene_estimado_activo"] == valor
        ]
    
    if filtro_existe_servicenow != "Todos":
        valor = 1 if filtro_existe_servicenow == "Sí" else 0

        if "existe_en_servicenow" in filtered_projects_df.columns:
            filtered_projects_df = filtered_projects_df[
                filtered_projects_df["existe_en_servicenow"]
                .fillna(0)
                .astype(int) == valor
            ]

    if filtro_tipo_proyecto_snow != "Todos":
        if "tipo_proyecto_snow" in filtered_projects_df.columns:
            filtered_projects_df = filtered_projects_df[
                filtered_projects_df["tipo_proyecto_snow"]
                .fillna("")
                .astype(str) == filtro_tipo_proyecto_snow
            ]

    if filtro_budget_allocation_type_snow != "Todos":
        if "budget_allocation_type_snow" in filtered_projects_df.columns:
            filtered_projects_df = filtered_projects_df[
                filtered_projects_df["budget_allocation_type_snow"]
                .fillna("")
                .astype(str) == filtro_budget_allocation_type_snow
            ]

    if filtro_approval_snow != "Todos":
        if "approval_snow" in filtered_projects_df.columns:
            filtered_projects_df = filtered_projects_df[
                filtered_projects_df["approval_snow"]
                .fillna("")
                .astype(str) == filtro_approval_snow
            ]

    st.caption(
        f"Mostrando {len(filtered_projects_df)} de {len(projects_df)} proyectos."
    )

    st.dataframe(
        filtered_projects_df,
        use_container_width=True,
        hide_index=True,
    )


tab_editar, tab_crear = st.tabs(
    [
        "Editar / eliminar proyecto",
        "Crear nuevo proyecto",
    ]
)


with tab_editar:
    if filtered_projects_df.empty:
        st.info("No hay proyectos que coincidan con los filtros seleccionados.")
    else:
        opciones_proyectos = filtered_projects_df["proyecto"].dropna().tolist()

        proyecto_seleccionado = st.selectbox(
            "Selecciona un proyecto",
            opciones_proyectos,
            key="select_proyecto_edicion",
        )

        proyecto_data = get_project(proyecto_seleccionado)

        if proyecto_data is None:
            st.warning("No se encontró el proyecto seleccionado.")
            st.stop()

        nombre_proyecto_label = proyecto_data.get("nombre_proyecto") or "Sin nombre"
        sap_label = proyecto_data.get("sap") or "Sin IO"
        categoria_label = proyecto_data.get("categoria") or "Sin categoría"
        tipo_label = proyecto_data.get("tipo") or "Sin tipo"

        st.markdown(
            f"""
            <div style="
                margin-top: 18px;
                margin-bottom: 24px;
                padding: 18px 22px;
                border-radius: 12px;
                background-color: #f5f7fa;
                border: 1px solid #d9dee7;
            ">
                <div style="
                    font-size: 26px;
                    font-weight: 800;
                    color: #1f2937;
                    margin-bottom: 8px;
                ">
                    {nombre_proyecto_label}
                </div>
                <div style="
                    font-size: 17px;
                    font-weight: 600;
                    color: #374151;
                ">
                    IO: {sap_label} &nbsp;&nbsp;|&nbsp;&nbsp;
                    Categoría: {categoria_label} &nbsp;&nbsp;|&nbsp;&nbsp;
                    Tipo: {tipo_label}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("### Estado y etapa vigente")

        status_actual = get_current_status(proyecto_seleccionado)
        etapa_actual = get_current_etapa(proyecto_seleccionado)
        etapas_disponibles = get_etapas_disponibles()

        if etapa_actual and etapa_actual not in etapas_disponibles:
            etapas_disponibles = [etapa_actual] + etapas_disponibles

        col_status, col_etapa = st.columns(2)

        with col_status:
            st.write(f"Status actual último reporte: **{status_actual or 'Sin status'}**")

            nuevo_status = st.selectbox(
                "Nuevo status",
                STATUS_OPTIONS,
                index=safe_index(STATUS_OPTIONS, status_actual),
                key=f"nuevo_status_{proyecto_seleccionado}",
            )

            if st.button(
                "Actualizar status",
                type="primary",
                key=f"btn_update_status_{proyecto_seleccionado}",
            ):
                try:
                    update_latest_status(proyecto_seleccionado, nuevo_status)
                    st.success(f"Status actualizado a {nuevo_status}.")
                    st.rerun()
                except Exception as e:
                    st.error(f"No se pudo actualizar el status: {e}")


        with col_etapa:
            st.write(f"Etapa actual último reporte: **{etapa_actual or 'Sin etapa'}**")

            if etapas_disponibles:
                nueva_etapa = st.selectbox(
                    "Nueva etapa",
                    etapas_disponibles,
                    index=safe_index(etapas_disponibles, etapa_actual),
                    key=f"nueva_etapa_{proyecto_seleccionado}",
                )
            else:
                nueva_etapa = st.text_input(
                    "Nueva etapa",
                    value=etapa_actual or "",
                    key=f"nueva_etapa_{proyecto_seleccionado}",
                )

            if st.button(
                "Actualizar etapa",
                type="primary",
                key=f"btn_update_etapa_{proyecto_seleccionado}",
            ):
                if not nueva_etapa:
                    st.warning("Debes ingresar o seleccionar una etapa.")
                else:
                    try:
                        update_latest_etapa(proyecto_seleccionado, nueva_etapa)
                        st.success(f"Etapa actualizada a {nueva_etapa}.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"No se pudo actualizar la etapa: {e}")


        st.markdown("---")
        st.markdown("### Modificar código del proyecto")

        nuevo_codigo = st.text_input(
            "Nuevo código proyecto",
            value=proyecto_seleccionado,
            key=f"nuevo_codigo_{proyecto_seleccionado}",
        )

        if st.button(
            "Cambiar código",
            key=f"btn_change_code_{proyecto_seleccionado}",
        ):
            if not nuevo_codigo.strip():
                st.warning("El nuevo código no puede estar vacío.")
            elif nuevo_codigo.strip() == proyecto_seleccionado:
                st.info("El código nuevo es igual al actual.")
            else:
                try:
                    update_project_code(proyecto_seleccionado, nuevo_codigo.strip())
                    st.success(
                        f"Código actualizado de {proyecto_seleccionado} a {nuevo_codigo.strip()}."
                    )
                    st.rerun()
                except Exception as e:
                    st.error(f"No se pudo modificar el código: {e}")

        st.markdown("---")
        st.markdown("### Editar datos del proyecto")

        edited_data = project_form(
            proyecto_data,
            mode="edit",
            key_prefix=f"edit_{proyecto_seleccionado}",
        )

        if st.button(
            "Guardar cambios del proyecto",
            type="primary",
            key=f"btn_save_project_{proyecto_seleccionado}",
        ):
            try:
                update_project_fields(proyecto_seleccionado, edited_data)
                st.success("Proyecto actualizado correctamente.")
                st.rerun()
            except Exception as e:
                st.error(f"No se pudo actualizar el proyecto: {e}")

        st.markdown("---")
        st.markdown("### Eliminar proyecto")

        confirmar_eliminacion = st.checkbox(
            f"Confirmo que quiero eliminar el proyecto {proyecto_seleccionado}",
            key=f"confirm_delete_{proyecto_seleccionado}",
        )

        if st.button(
            "Eliminar proyecto",
            type="secondary",
            key=f"btn_delete_project_{proyecto_seleccionado}",
        ):
            if not confirmar_eliminacion:
                st.warning("Debes confirmar la eliminación antes de continuar.")
            else:
                try:
                    delete_project(proyecto_seleccionado)
                    st.success(f"Proyecto {proyecto_seleccionado} eliminado.")
                    st.rerun()
                except Exception as e:
                    st.error(
                        "No se pudo eliminar el proyecto. "
                        "Puede que existan registros relacionados sin DELETE CASCADE. "
                        f"Detalle: {e}"
                    )

        st.markdown("---")
        st.markdown("### Tablas relacionadas")

        tab_budget, tab_costos = st.tabs(["Budget", "Costos full"])

        with tab_budget:
            try:
                budget_df = get_budget(proyecto_seleccionado)

                if budget_df.empty:
                    st.info("Este proyecto no tiene registros en dbo.budget.")
                else:
                    st.dataframe(
                        budget_df,
                        use_container_width=True,
                        hide_index=True,
                    )

            except Exception as e:
                st.error(f"No se pudo cargar budget: {e}")

        with tab_costos:
            try:
                costos_df = get_costos_full(proyecto_seleccionado)

                if costos_df.empty:
                    st.info("Este proyecto no tiene registros en dbo.costos_full.")
                else:
                    st.dataframe(
                        costos_df,
                        use_container_width=True,
                        hide_index=True,
                    )

            except Exception as e:
                st.error(f"No se pudo cargar costos_full: {e}")


with tab_crear:
    st.markdown("### Crear nuevo proyecto")

    st.info(
        "Completa los datos principales del proyecto. "
        "Los campos Activo, Categoría y Tipo usan los mismos listados disponibles en la edición."
    )

    new_data = project_form(
        defaults={
            "estado_codigo": "TEMPORAL",
            "incluido_en_ultimo_estimado": 0,
            "in_year_budget": 0,
        },
        mode="create",
        key_prefix="create",
    )

    if st.button(
        "Crear proyecto",
        type="primary",
        key="btn_create_project",
    ):
        if not new_data["proyecto"]:
            st.warning("El código del proyecto es obligatorio.")
        else:
            try:
                create_project(new_data)
                st.success(f"Proyecto {new_data['proyecto']} creado correctamente.")
                st.rerun()
            except Exception as e:
                st.error(f"No se pudo crear el proyecto: {e}")