import pandas as pd
import re
from datetime import datetime
import pytz
import streamlit as st
from io import BytesIO
import requests
from requests.auth import HTTPBasicAuth
import urllib3
from config import SNOW_USER, SNOW_PASSWORD, SNOW_URL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- FUNCIONES DE LÓGICA ---

def procesar_historial_old(texto):
    """ Extrae aprobador, fecha y pendiente del historial """
    if not isinstance(texto, str):
        return pd.Series([None, None, None])

    patron_fecha = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
    patron_aprobado = re.compile(r"^\s*(.*?)\s+approved the task", re.IGNORECASE)
    patron_solicitado = re.compile(r"^\s*(.*?)\s+requested to approve task", re.IGNORECASE)

    eventos = []
    fecha_actual = None

    lineas = texto.split('\n')
    for linea in lineas:
        linea = linea.strip()
        if not linea: continue

        match_fecha = patron_fecha.search(linea)
        if match_fecha:
            fecha_actual = match_fecha.group(1)
            continue 

        if fecha_actual:
            if match_aprobado := patron_aprobado.search(linea):
                eventos.append({'fecha': fecha_actual, 'tipo': 'aprobacion', 'nombre': match_aprobado.group(1).strip()})
            if match_solicitado := patron_solicitado.search(linea):
                eventos.append({'fecha': fecha_actual, 'tipo': 'solicitud', 'nombre': match_solicitado.group(1).strip()})

    aprobaciones = sorted([e for e in eventos if e['tipo'] == 'aprobacion'], key=lambda x: x['fecha'], reverse=True)
    solicitudes = sorted([e for e in eventos if e['tipo'] == 'solicitud'], key=lambda x: x['fecha'], reverse=True)
    
    ultimo = aprobaciones[0]['nombre'] if aprobaciones else None
    fecha_ult = aprobaciones[0]['fecha'] if aprobaciones else None
    pendiente = solicitudes[0]['nombre'] if solicitudes else None

    return pd.Series([ultimo, fecha_ult, pendiente])

def procesar_historial(texto):
    """
    Extrae:
    - Último aprobador
    - Fecha última aprobación
    - Última persona pendiente de aprobación
    Adaptado al formato real ServiceNow (2 líneas por evento).
    """

    if not isinstance(texto, str):
        return pd.Series([None, None, None])

    patron_fecha = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
    patron_aprobado = re.compile(r"has been approved by\s+(.+)", re.IGNORECASE)
    patron_solicitado = re.compile(r"Approval has been requested from\s+(.+)", re.IGNORECASE)

    eventos = []

    lineas = [l.strip() for l in texto.split("\n") if l.strip()]

    for i in range(len(lineas) - 1):
        linea_actual = lineas[i]
        linea_siguiente = lineas[i + 1]

        match_fecha = patron_fecha.search(linea_actual)

        if match_fecha:
            fecha = match_fecha.group(1)

            # Buscar aprobación
            match_aprobado = patron_aprobado.search(linea_siguiente)
            if match_aprobado:
                eventos.append({
                    "fecha": fecha,
                    "tipo": "aprobacion",
                    "nombre": match_aprobado.group(1).strip()
                })

            # Buscar solicitud
            match_solicitado = patron_solicitado.search(linea_siguiente)
            if match_solicitado:
                eventos.append({
                    "fecha": fecha,
                    "tipo": "solicitud",
                    "nombre": match_solicitado.group(1).strip()
                })

    if not eventos:
        return pd.Series([None, None, None])

    # Ordenamos por fecha descendente
    eventos = sorted(eventos, key=lambda x: x["fecha"], reverse=True)

    ultimo_aprobador = None
    fecha_ult_aprobacion = None
    pendiente = None

    for evento in eventos:
        if evento["tipo"] == "aprobacion" and not ultimo_aprobador:
            ultimo_aprobador = evento["nombre"]
            fecha_ult_aprobacion = evento["fecha"]

        if evento["tipo"] == "solicitud" and not pendiente:
            pendiente = evento["nombre"]

        if ultimo_aprobador and pendiente:
            break

    return pd.Series([ultimo_aprobador, fecha_ult_aprobacion, pendiente])



def calcular_rango_monto(monto):
    """ Clasifica el dinero: <1m, 1m-2m, 2m-10m """
    if pd.isna(monto): return "Sin monto"
    try: monto = float(monto)
    except: return "Formato inválido"

    if monto < 1_000_000: return "<1m"
    elif 1_000_000 <= monto <= 2_000_000: return "1m - 2m"
    else: return "2m - 10m"

def calcular_dias_transcurridos(row):
    inicio = row['Opened']
    estado = row.get('Approval', '')
    fin_aprobacion = row.get('Fecha ultima aprobación', None)

    if pd.isna(inicio):
        return None

    tz_utc = pytz.UTC
    tz_chile = pytz.timezone("America/Santiago")

    # Asumimos que Opened viene en UTC
    if inicio.tzinfo is None:
        inicio = tz_utc.localize(inicio)

    inicio = inicio.astimezone(tz_chile)

    fecha_fin = datetime.now(tz_chile)

    if estado == 'Approved':
        if pd.isna(fin_aprobacion):
            return None
        if fin_aprobacion.tzinfo is None:
            fin_aprobacion = tz_utc.localize(fin_aprobacion)
        fecha_fin = fin_aprobacion.astimezone(tz_chile)

    elif estado == 'Requested':
        fecha_fin = datetime.now(tz_chile)

    # Cálculo por días calendario (no horas)
    return (fecha_fin.date() - inicio.date()).days


def calcular_rango_dias(dias):
    """ 
    Clasifica los días transcurridos según el gráfico de Aging:
    0-7d, 8-15d, 16-30d, >30 d
    """
    if pd.isna(dias):
        return "Sin datos"
    
    try:
        dias = int(dias)
    except:
        return "Error"

    if dias <= 7:
        return "0-7d"
    elif 8 <= dias <= 15:
        return "8-15d"
    elif 16 <= dias <= 30:
        return "16-30d"
    else:
        return ">30 d"

def procesar_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Procesa el DataFrame importado desde ServiceNow y devuelve el DataFrame procesado."""
    df = df.copy()

    # Filtramos aquellos que tienen sponsor definido (no nulo ni vacío)
    df = df[df["u_sponsor"].notna() & (df["u_sponsor"].str.strip() != "")]

    # NOMBRE: Diccionario de códigos manuales
    codigos_manuales = {
        "CR0001011": "ANTA-26-1011",
        "CR0001012": "ANTA-26-1012",
        "CR0001013": "ANTA-26-1013",
        "CR0001394": "LOBA-26-1394",
        "CR0001464": "ALTO-26-1464",
        "CR0001466": "ALTO-26-1466",
        "CR0001439": "ALTO-26-1439",
        "CR0001438": "ALTO-26-1438",
        "CR0001467": "ALTO-26-1467",
        "CR0001459": "ALTO-26-1459",
        "CR0001491": "LOBA-26-1491",
        "CR0001494": "LOBA-26-1494",
        "CR0001516": "ANTA-26-1516",
        "CR0001517": "ANTA-26-1517"
    }

    if "Code" not in df.columns:
        df["Code"] = None

    for number_id, new_code in codigos_manuales.items():
        df.loc[df["Number"] == number_id, "Code"] = new_code

    # 1. Historial
    if "Approval history" in df.columns:
        cols = df["Approval history"].apply(procesar_historial)
        df["Ultimo aprobador"] = cols[0]
        df["Fecha ultima aprobación"] = cols[1]
        df["Pendiente aprobación"] = cols[2]

    # 2. Rango Monto
    if "Capital Expenditure Amount (USD)" in df.columns:
        df["Rango monto"] = df["Capital Expenditure Amount (USD)"].apply(calcular_rango_monto)

    # 3. Días Transcurridos
    df['Opened'] = pd.to_datetime(df.get('Opened'), errors='coerce')
    if "Fecha ultima aprobación" in df.columns:
        df['Fecha ultima aprobación'] = pd.to_datetime(df['Fecha ultima aprobación'], errors='coerce')

    df["Dias transcurridos"] = df.apply(calcular_dias_transcurridos, axis=1)

    # 4. Rango Días (Aging)
    df["rango días"] = df["Dias transcurridos"].apply(calcular_rango_dias)

    # ---------------------------------------------------
    # RENOMBRE FINAL Y ORDENAMIENTO DEFINITIVO DE COLUMNAS
    # ---------------------------------------------------

    rename_final = {
        "number": "Number",
        "u_code": "Code",
        "budget_cost": "Capital Expenditure Amount (USD)",
        "u_investment": "Project Name",
        "u_project_type": "Project Type",         
        "u_project_phase": "Project Phase",        
        "u_related_project": "Related Project",
        "location": "Site",
        "u_budget_allocation_type": "Budget Allocation Type",
        "assignment_group": "Assignment group",
        "approval": "Approval",
        "comments_and_work_notes": "Approval history",
        "u_requseted_for": "Opened by",
        "sys_created_on": "Opened",
        "u_sponsor": "Sponsor",
        "u_project_manager": "Project Manager",
        "sys_id": "Orig sys ID",
        "u_cost_center": "Cost Center"
    }


    df = df.rename(columns=rename_final)

    columnas_finales = [
        "Number",
        "Code",
        "Capital Expenditure Amount (USD)",
        "Project Name",
        "Project Phase",
        "Project Type",
        "Related Project",
        "Site",
        "Budget Allocation Type",
        "Assignment group",
        "Approval",
        "Approval history",
        "Opened by",
        "Opened",
        "Sponsor",
        "Project Manager",
        "Orig sys ID",
        "Cost Center",
        "Ultimo aprobador",
        "Fecha ultima aprobación",
        "Pendiente aprobación",
        "Rango monto",
        "Dias transcurridos",
        "rango días",
        "Sys_id"
    ]

    # Crear columnas faltantes si alguna no existe
    for col in columnas_finales:
        if col not in df.columns:
            df[col] = None

    df = df[columnas_finales]


    # ---------------------------------------------------
    # AUTOGENERAR CODE SI ESTÁ VACÍO
    # ---------------------------------------------------

    mapa_sitios = {
        "Altonorte": "ALTO",
        "Lomas Bayas": "LOBA",
        "Antapaccay": "ANTA",
        "Alumbrera": "ALUM"
    }

    df["_Code_autogenerado"] = False  # bandera interna

    for idx, row in df.iterrows():
        code_actual = row.get("Code")

        if pd.isna(code_actual) or str(code_actual).strip() == "":
            sitio = row.get("Site")
            number = row.get("Number")

            if pd.notna(sitio) and pd.notna(number):
                prefijo = mapa_sitios.get(sitio)

                if prefijo:
                    correlativo = str(number)[-4:]
                    nuevo_code = f"{prefijo}-26-{correlativo}"

                    df.at[idx, "Code"] = nuevo_code
                    df.at[idx, "_Code_autogenerado"] = True
    return df

def _to_excel_bytes(df: pd.DataFrame) -> bytes:
    buffer = BytesIO()
    df.to_excel(buffer, index=False)
    buffer.seek(0)
    return buffer.read()

def obtener_datos_api():

    user = SNOW_USER
    password = SNOW_PASSWORD
    url = SNOW_URL

    if not user or not password or not url:
        raise Exception("Faltan variables SNOW_USER, SNOW_PASSWORD o SNOW_URL en la configuración.")
    
    headers = {"Accept": "application/json"}

    response = requests.get(
        url,
        auth=HTTPBasicAuth(user, password),
        headers=headers,
        verify=False
    )

    if response.status_code != 200:
        raise Exception(
            f"ServiceNow respondió status {response.status_code}: {response.text}"
        )

    records = response.json()["result"]
    df = pd.DataFrame(records)

    # Extraer display_value
    def extract_display(x):
        if isinstance(x, dict):
            return x.get("display_value", None)
        return x

    df = df.applymap(extract_display)

    # Limpiar montos USD
    def clean_currency(x):
        if isinstance(x, str) and x.startswith("USD"):
            return float(x.replace("USD", "").replace(",", ""))
        return x

    if "budget_cost" in df.columns:
        df["budget_cost"] = df["budget_cost"].apply(clean_currency)

    # --- RENOMBRE CRÍTICO PARA COMPATIBILIDAD ---
    rename_map = {
        "number": "Number",
        "u_code": "Code",
        "approval": "Approval",
        "sys_created_on": "Opened",
        "comments_and_work_notes": "Approval history",
        "budget_cost": "Capital Expenditure Amount (USD)",
        "sys_id": "Sys_id"
    }

    df = df.rename(columns=rename_map)

    return df

# def main_streamlit():
#     st.title("Procesamiento ServiceNow — v3.2 (API automática)")

#     if st.button("Traer datos desde ServiceNow"):
#         try:
#             with st.spinner("Consultando API y procesando..."):
#                 df_in = obtener_datos_api()
#                 df_out = procesar_dataframe(df_in)

#                 # Detectar códigos autogenerados
#                 df_autog = df_out[df_out["_Code_autogenerado"] == True]

#                 if not df_autog.empty:
#                     st.warning("Gianni, recuerda actualizar los siguientes Códigos en Service Now 😉:")
#                     st.dataframe(df_autog[["Number", "Code"]])

#                 nombre_archivo = "datos_servicenow_procesado.xlsx"

#                 df_out.drop(columns=["_Code_autogenerado"], inplace=True)

#                 # Guardar directamente en la carpeta actual
#                 df_out.to_excel(nombre_archivo, index=False)

#                 st.success(f"Archivo generado correctamente: {nombre_archivo}")
#                 st.info("Si el archivo ya existía, fue reemplazado.")

#                 st.dataframe(df_out.head(50))

#         except Exception as e:
#             st.error(f"Error procesando datos: {e}")

def ejecutar_procesamiento_snow(output_path="datos_servicenow_procesado.xlsx"):
    df_in = obtener_datos_api()
    df_out = procesar_dataframe(df_in)

    df_autog = df_out[df_out["_Code_autogenerado"] == True].copy()

    df_export = df_out.drop(columns=["_Code_autogenerado"], errors="ignore")
    df_export.to_excel(output_path, index=False)

    return df_export, df_autog, output_path