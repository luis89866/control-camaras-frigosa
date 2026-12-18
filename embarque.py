import streamlit as st
import pandas as pd
from datetime import date, datetime
import io
import base64
from PIL import Image as PILImage, ImageOps
import pypdf
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image as RLImage
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

ID_SPREADSHEET_PRODUCCION = "1cX-C1Lrgp8SznxDs-_cjiMN6DptNusCmNoNopxBmJlg"

LISTA_PRESENTACIONES_FRIGOSA = [
    "AF 300 - 500 g/pza",
    "AF 500- 1000 g/pza",
    "AF 1000 g/pza - UP",
    "AF 1000 g/pza - CV",
    "APC 300 g/pza - UP",
    "ANILLAS S/M S/T",
    "BOTONES S/M S/T",
    "CONOS",
    "FF S/M S/T 2000-4000 g/pza",
    "FF C/M C/T 500 g/pza - 1000 g/pz",
    "FF C/M C/T 1000 g/pza - 2000 g/pza",
    "FF C/M C/T 2000 g/pza - 4000 g/pza",
    "FF C/M C/T 2000 g/pza - 4000 g/pza MANTO ",
    "FF C/M C/T 2000 g/pza - 4000 g/pza CORTADO ",
    "FPC 7mm - 10 mm",
    "FPC PANZA 7mm - 10 mm",
    "FPC MEMBRANA 7mm - 10 mm",
    "FPC PANZA 8 mm - 14 mm",
    "FPC MEMBRANA 8 mm - 14 mm",
    "FPC MEMBRANA 5 mm - 6 mm",
    "DESHILACHADO",
    "DESHILACHADO F2",
    "FPC 10mm - 14 mm",
    "NF 100 g/pza - 300 g/pza",
    "NF 300 g/pza - 500 g/pza",
    "NF 500g/pza -UP",
    "NF 0 -50 g/pza",
    "RECORTE PRECOCIDO",
    "RECORTE FRESCO S/M S/T",
    "REPRODUCTOR MAYOR A 50 cm",
    "REPRODUCTOR MENOR A 50 cm",
    "TB C/U C/V 300 g/pza - 500 g/pza",
    "TB C/U C/V 500 g/pza - 1000 g/pza",
    "TB S/U S/V 300 g/pza - 500 g/pza",
    "TB S/U S/V 2000 g/pza - 3000 g/pza",
    "TB S/U S/V 1000g /pza-UP",
    "TB C/U C/V 1000g /pza-UP",
    "OTRO (Digitar manualmente)"
]

MESES_ESP = {
    1: "ENERO", 2: "FEBRERO", 3: "MARZO", 4: "ABRIL", 5: "MAYO", 6: "JUNIO",
    7: "JULIO", 8: "AGOSTO", 9: "SETIEMBRE", 10: "OCTUBRE", 11: "NOVIEMBRE", 12: "DICIEMBRE"
}

def obtener_peso_sugerido_presentacion(nombre_corte):
    nombre_limpio = str(nombre_corte).strip().upper()
    if "BOTONES" in nombre_limpio or "CAJA" in nombre_limpio:
        return 10.00
    return 20.00

def optimizar_bytes_imagen(b_in, max_side=950, calidad=70):
    if not b_in:
        return None
    try:
        img = PILImage.open(io.BytesIO(b_in))
        img = ImageOps.exif_transpose(img)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        orig_w, orig_h = img.size
        if max(orig_w, orig_h) > max_side:
            ratio = max_side / float(max(orig_w, orig_h))
            nuevo_tamano = (int(orig_w * ratio), int(orig_h * ratio))
            img = img.resize(nuevo_tamano, PILImage.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=calidad, optimize=True)
        return buf.getvalue()
    except Exception:
        return b_in

def generar_lote_juliano(fecha_obj):
    try:
        yy = str(fecha_obj.year)[-2:]
        juliano = fecha_obj.timetuple().tm_yday
        return f"LT {yy} {juliano:03d}"
    except Exception:
        return "LT 26 001"

def calcular_matriz_estiba(filas_capacidades, lista_elementos):
    num_filas = len(filas_capacidades)
    num_cols = len(lista_elementos)
    matriz = [[0 for _ in range(num_cols)] for _ in range(num_filas)]
    col_idx = 0
    remanente = lista_elementos[col_idx]['cantidad'] if num_cols > 0 else 0

    for f_idx in range(num_filas):
        espacio_fila = filas_capacidades[f_idx]
        while espacio_fila > 0 and col_idx < num_cols:
            if remanente <= 0:
                col_idx += 1
                if col_idx < num_cols:
                    remanente = lista_elementos[col_idx]['cantidad']
                else:
                    break
            asignar = min(espacio_fila, remanente)
            matriz[f_idx][col_idx] += asignar
            espacio_fila -= asignar
            remanente -= asignar
    return matriz

# =========================================================================
# GESTIÓN DE ADJUNTOS EN SHEETS (6 ARCHIVOS PDF O IMAGEN)
# =========================================================================
def obtener_hoja_adjuntos_fotos(get_gspread_client):
    client = get_gspread_client()
    try:
        sh = client.open_by_key(ID_SPREADSHEET_PRODUCCION)
    except Exception:
        sh = client.open("BD_PRODUCCION_ARCHI_001")
    try:
        return sh.worksheet("ADJUNTOS_FOTOS")
    except Exception:
        ws = sh.add_worksheet(title="ADJUNTOS_FOTOS", rows=3500, cols=6)
        ws.append_row(["CONTENEDOR", "TIPO_FOTO", "PARTE", "FECHA_REGISTRO", "BASE64_DATA"])
        return ws

def eliminar_foto_de_sheets(get_gspread_client, num_contenedor, tipo_foto):
    if not num_contenedor or not tipo_foto:
        return
    try:
        ws = obtener_hoja_adjuntos_fotos(get_gspread_client)
        registros = ws.get_all_values()
        num_c_clean = str(num_contenedor).strip().upper()
        tipo_clean = str(tipo_foto).strip().upper()
        filas_a_eliminar = []
        for idx, r in enumerate(registros):
            if len(r) > 1 and r[0].strip().upper() == num_c_clean and r[1].strip().upper() == tipo_clean and idx > 0:
                filas_a_eliminar.append(idx + 1)
        for f_del in reversed(filas_a_eliminar):
            ws.delete_rows(f_del)
    except Exception as e:
        st.caption(f"Nota al eliminar adjunto: {e}")

def guardar_foto_en_sheets(get_gspread_client, num_contenedor, tipo_foto, b_data):
    if not b_data or not num_contenedor:
        return
    try:
        ws = obtener_hoja_adjuntos_fotos(get_gspread_client)
        num_c_clean = str(num_contenedor).strip().upper()
        tipo_clean = str(tipo_foto).strip().upper()
        fec_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        eliminar_foto_de_sheets(get_gspread_client, num_c_clean, tipo_clean)
        b64_full = base64.b64encode(b_data).decode('utf-8')
        tamano_chunk = 30000
        partes = [b64_full[i:i + tamano_chunk] for i in range(0, len(b64_full), tamano_chunk)]

        nuevas_filas = []
        for idx_p, trozo in enumerate(partes):
            nuevas_filas.append([num_c_clean, tipo_clean, str(idx_p + 1), fec_actual, trozo])
        if nuevas_filas:
            ws.append_rows(nuevas_filas)
    except Exception as e:
        st.caption(f"Nota al guardar adjunto: {e}")

def recuperar_fotos_de_sheets(get_gspread_client, num_contenedor):
    resultado = {
        "IR": None, "TEMP": None, "PACK": None, 
        "INVOLUCRADO": None, "TOLVA": None, "OTROS": None
    }
    if not num_contenedor:
        return resultado
    try:
        ws = obtener_hoja_adjuntos_fotos(get_gspread_client)
        registros = ws.get_all_values()
        num_c_clean = str(num_contenedor).strip().upper()
        chunks_dict = {
            "IR": {}, "TEMP": {}, "PACK": {}, 
            "INVOLUCRADO": {}, "TOLVA": {}, "OTROS": {}
        }

        for r in registros[1:]:
            if len(r) > 4 and r[0].strip().upper() == num_c_clean:
                t_f = r[1].strip().upper()
                try:
                    num_parte = int(r[2].strip())
                except Exception:
                    num_parte = 1
                trozo = r[4].strip()
                if t_f in chunks_dict:
                    chunks_dict[t_f][num_parte] = trozo

        for clave in ["IR", "TEMP", "PACK", "INVOLUCRADO", "TOLVA", "OTROS"]:
            partes_ord = chunks_dict[clave]
            if partes_ord:
                b64_unido = "".join([partes_ord[k] for k in sorted(partes_ord.keys())])
                try:
                    resultado[clave] = base64.b64decode(b64_unido)
                except Exception:
                    pass
        return resultado
    except Exception:
        return resultado

def crear_imagen_maximizada(b_data, max_w=540, max_h=510):
    try:
        pil_img = PILImage.open(io.BytesIO(b_data))
        orig_w, orig_h = pil_img.size
        ratio = min(max_w / orig_w, max_h / orig_h)
        final_w = orig_w * ratio
        final_h = orig_h * ratio
        img_io = io.BytesIO(b_data)
        return RLImage(img_io, width=final_w, height=final_h)
    except Exception:
        return None

def obtener_estilo_color_margen(margen_val):
    if margen_val < 0:
        return colors.HexColor("#FED7D7"), colors.HexColor("#9B2C2C"), "MARGEN (EN CONTRA):"
    elif margen_val <= 500:
        return colors.HexColor("#EBF8FF"), colors.HexColor("#2B6CB0"), "MARGEN (AL LÍMITE):"
    else:
        return colors.HexColor("#C6F6D5"), colors.HexColor("#22543D"), "MARGEN (A FAVOR):"

# =========================================================================
# REPORTE DE PESOS Y BALANZA
# =========================================================================
def generar_pdf_pesos_solos(cabecera, presentaciones_data, resumen):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, leftMargin=20, rightMargin=20, topMargin=20, bottomMargin=20)
    story = []
    styles = getSampleStyleSheet()

    titulo_style = ParagraphStyle('TitF', parent=styles['Heading1'], fontSize=11.5, leading=13.5, textColor=colors.HexColor("#0D3B66"), alignment=1)
    sub_style = ParagraphStyle('SubF', parent=styles['Heading2'], fontSize=8, leading=10, textColor=colors.HexColor("#2B6CB0"), alignment=1)
    cell_head_style = ParagraphStyle('CH', parent=styles['Normal'], fontSize=6.0, leading=7.5, textColor=colors.white, alignment=1, fontName="Helvetica-Bold")

    story.append(Paragraph("SEGUIMIENTO DE CONTROL DE PESO Y BALANZA - FRIGOSA SAC", titulo_style))
    story.append(Paragraph(f"CONTENEDOR: {cabecera['contenedor']} | PI: {cabecera.get('pi', '-')} | BOOKING: {cabecera.get('booking', '-')}", sub_style))
    story.append(Spacer(1, 6))

    tipo_env = resumen.get('tipo_envase_display', 'Saco')
    prom_saco_v = resumen.get('promedio_saco', 0.0)
    prom_caja_v = resumen.get('promedio_caja', 0.0)
    block_txt = f"{resumen.get('peso_block_planta', 0.0):.3f} KG" if resumen.get('peso_block_planta', 0.0) > 0 else "-"
    
    if resumen.get('es_mixto', False):
        lbl_prom = "PROM. SACO / CAJA:"
        val_prom = f"{prom_saco_v:.3f} K / {prom_caja_v:.3f} K"
    elif prom_caja_v > 0 and prom_saco_v == 0:
        lbl_prom = "PROM. CAJA (MUESTREO):"
        val_prom = f"{prom_caja_v:.3f} KG"
    else:
        lbl_prom = "PROM. SACO (MUESTREO):"
        val_prom = f"{prom_saco_v:.3f} KG"

    margen_v = resumen.get('peso_a_favor', 0.0)
    bg_margen, txt_margen, lbl_margen = obtener_estilo_color_margen(margen_v)

    peso_wincha_v = resumen.get('peso_wincha', 0.0)
    peso_wincha_txt = f"{peso_wincha_v:,.2f} KG" if peso_wincha_v > 0 else "NO REGISTRADO"
    
    prom_saco_wincha_v = resumen.get('peso_saco_wincha', 0.0)
    prom_caja_wincha_v = resumen.get('peso_caja_wincha', 0.0)
    if resumen.get('es_mixto', False):
        lbl_wincha_prom = "PROM. SACO / CAJA WINCHA:"
        val_wincha_prom = f"{prom_saco_wincha_v:.3f} K / {prom_caja_wincha_v:.3f} K" if peso_wincha_v > 0 else "-"
    elif prom_caja_wincha_v > 0 and prom_saco_wincha_v == 0:
        lbl_wincha_prom = "PROM. CAJA WINCHA:"
        val_wincha_prom = f"{prom_caja_wincha_v:.3f} KG" if peso_wincha_v > 0 else "-"
    else:
        lbl_wincha_prom = "PROM. SACO WINCHA:"
        val_wincha_prom = f"{prom_saco_wincha_v:.3f} KG" if peso_wincha_v > 0 else "-"

    data_cab = [
        ["FECHA:", cabecera['fecha'], "N° CONTENEDOR:", cabecera['contenedor']],
        ["CLIENTE:", cabecera.get('cliente', '-'), "DESTINO:", cabecera.get('destino', '-')],
        ["BOOKING:", cabecera.get('booking', '-'), "P.I. (PEDIDO):", cabecera.get('pi', '-')],
        ["PAYLOAD MÁX (KG):", f"{cabecera['payload']:,.2f}", "PESO BRUTO ESTIMADO:", f"{resumen['peso_total']:,.2f} KG"],
        ["TOTAL BULTOS:", f"{resumen['total_bultos']:,}", lbl_margen, f"{abs(margen_v):,.2f} KG"],
        ["SUPERVISOR:", "LUIS ENRIQUE FIESTAS ECA", "TIPO ENVASE:", tipo_env],
        [lbl_prom, val_prom, "PESO BLOCK ESTIMADO:", block_txt],
        ["PESO BALANZA / WINCHA:", peso_wincha_txt, lbl_wincha_prom, val_wincha_prom],
        ["ESTADO EMBARQUE:", "DESPACHADO / CONFORME", "ESTADO PESAJE:", "CONFORME / EMBARQUE"]
    ]
    t_cab = Table(data_cab, colWidths=[140, 140, 115, 177])
    t_cab.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 6.5),
        ('TOPPADDING', (0, 0), (-1, -1), 1.6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.6),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#F4F6F9")),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('ALIGN', (3, 0), (3, -1), 'CENTER'),
        ('BACKGROUND', (2, 4), (3, 4), bg_margen),
        ('TEXTCOLOR', (2, 4), (3, 4), txt_margen),
        ('BACKGROUND', (0, 6), (-1, 7), colors.HexColor("#EBF8FF")),
        ('TEXTCOLOR', (0, 6), (-1, 7), colors.HexColor("#2B6CB0")),
    ]))
    story.append(t_cab)
    story.append(Spacer(1, 8))

    headers = [Paragraph(f"<b>{p['nombre'].strip()}</b>", cell_head_style) for p in presentaciones_data]
    matrix_pesos = [headers]
    for r in range(20):
        fila = [f"{p['pesos'][r]:.2f}" if r < len(p['pesos']) and p['pesos'][r] > 0 else "-" for p in presentaciones_data]
        matrix_pesos.append(fila)

    matrix_pesos.append([f"Bultos: {p['bultos']}" for p in presentaciones_data])
    matrix_pesos.append([f"Prom: {p['promedio']:.3f}" for p in presentaciones_data])
    matrix_pesos.append([f"Total: {p['total_kg']:,.1f} kg" for p in presentaciones_data])

    ancho_col = 572 / max(len(presentaciones_data), 1)
    t_muestreo = Table(matrix_pesos, colWidths=[ancho_col] * len(presentaciones_data))
    t_muestreo.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, -1), 6.5),
        ('TOPPADDING', (0, 0), (-1, -1), 1.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1A365D")),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ('BACKGROUND', (0, -3), (-1, -1), colors.HexColor("#EDF2F7")),
        ('FONTNAME', (0, -3), (-1, -1), 'Helvetica-Bold'),
    ]))
    story.append(t_muestreo)
    doc.build(story)
    buffer.seek(0)
    return buffer

def generar_pdf_estiba_presentaciones_solo(cabecera, df_pres, df_lotes=None, foto_pack_bytes=None):
    buffer_pres = io.BytesIO()
    doc = SimpleDocTemplate(buffer_pres, pagesize=letter, leftMargin=18, rightMargin=18, topMargin=18, bottomMargin=18)
    story = []
    styles = getSampleStyleSheet()

    titulo_style = ParagraphStyle('TitF_Pre', parent=styles['Heading1'], fontSize=10.5, leading=12, textColor=colors.HexColor("#0D3B66"), alignment=1)
    sub_style = ParagraphStyle('SubF_Pre', parent=styles['Heading2'], fontSize=7.5, leading=9.5, textColor=colors.HexColor("#2B6CB0"), alignment=1)

    # 1. PLANO DE ESTIBA POR PRESENTACIONES
    story.extend(construir_flowables_tabla_estiba(df_pres, "PLANO DE ESTIBA POR PRESENTACIONES - FRIGOSA SAC", "#2F855A", cabecera, styles))

    # 2. PLANO DE ESTIBA POR LOTES Y FECHAS
    if df_lotes is not None and not df_lotes.empty:
        story.append(PageBreak())
        story.extend(construir_flowables_tabla_estiba(df_lotes, "PLANO DE ESTIBA POR FECHAS Y LOTES - FRIGOSA SAC", "#2B6CB0", cabecera, styles))

    # 3. ANEXO: LISTA DE EMPAQUE (PACKING LIST) SI ES IMAGEN
    es_pack_pdf = foto_pack_bytes and foto_pack_bytes.startswith(b'%PDF')
    if foto_pack_bytes and not es_pack_pdf:
        story.append(PageBreak())
        story.append(Paragraph("ANEXO: LISTA DE EMPAQUE / PACKING LIST OFICIAL", titulo_style))
        story.append(Paragraph(f"CONTENEDOR: {cabecera['contenedor']} | PI: {cabecera.get('pi', '-')}", sub_style))
        story.append(Spacer(1, 4))
        rl_img = crear_imagen_maximizada(foto_pack_bytes, max_w=540, max_h=510)
        if rl_img:
            lbl = Paragraph("<b>REGISTRO DEL PACKING LIST OFICIAL DE PLANTA</b>", ParagraphStyle('LblT_Pre', parent=styles['Normal'], fontSize=7.5, leading=9.5, alignment=1, textColor=colors.HexColor("#1A365D")))
            t_foto = Table([[rl_img], [lbl]], colWidths=[540])
            t_foto.setStyle(TableStyle([
                ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E0")),
                ('BACKGROUND', (0,1), (-1,1), colors.HexColor("#F7FAFC")),
                ('TOPPADDING', (0,0), (-1,-1), 2),
                ('BOTTOMPADDING', (0,0), (-1,-1), 2),
            ]))
            story.append(t_foto)

    doc.build(story)
    buffer_pres.seek(0)

    # Si la lista de empaque se subió en formato PDF, la acoplamos al final
    if es_pack_pdf:
        try:
            merger = pypdf.PdfWriter()
            reader_main = pypdf.PdfReader(buffer_pres)
            for page in reader_main.pages:
                merger.add_page(page)

            reader_pack = pypdf.PdfReader(io.BytesIO(foto_pack_bytes))
            for page_pk in reader_pack.pages:
                merger.add_page(page_pk)

            out_buf = io.BytesIO()
            merger.write(out_buf)
            out_buf.seek(0)
            return out_buf
        except Exception:
            buffer_pres.seek(0)
            return buffer_pres

    return buffer_pres

def construir_flowables_tabla_estiba(df_in, titulo_tab, color_header, cabecera, styles):
    elementos = []
    if df_in is None or df_in.empty:
        return elementos

    df_trabajo = df_in.copy()
    col_primera = df_trabajo.columns[0]
    df_trabajo = df_trabajo[~df_trabajo[col_primera].astype(str).str.upper().str.contains("TOTAL|TOTALES", na=False)]

    titulo_style = ParagraphStyle('TitF', parent=styles['Heading1'], fontSize=10.5, leading=12, textColor=colors.HexColor("#0D3B66"), alignment=1)
    sub_style = ParagraphStyle('SubF', parent=styles['Heading2'], fontSize=7.5, leading=9.5, textColor=colors.HexColor("#2B6CB0"), alignment=1)
    
    cols_totales = list(df_trabajo.columns)
    cols_fijas = ["N° FILA", "TM", "CANT/FILA"] if "CANT/FILA" in cols_totales else ["N° FILA", "TM ESTIMADO", "TOTAL BULTOS"]
    cols_dinamicas = [c for c in cols_totales if c not in cols_fijas]
    num_lotes = len(cols_dinamicas)

    tamano_bloque = 8 if num_lotes <= 8 else 5
    bloques = [cols_dinamicas[i:i + tamano_bloque] for i in range(0, len(cols_dinamicas), tamano_bloque)]
    if not bloques:
        bloques = [[]]

    for num_b, bloque_cols in enumerate(bloques):
        if num_b > 0:
            elementos.append(PageBreak())
        sub_sufijo = f" (PARTE {num_b + 1} DE {len(bloques)})" if len(bloques) > 1 else ""
        elementos.append(Paragraph(titulo_tab + sub_sufijo, titulo_style))
        elementos.append(Paragraph(f"CONTENEDOR: {cabecera['contenedor']} | FECHA: {cabecera['fecha']} | CLIENTE: {cabecera.get('cliente', '-')}", sub_style))
        elementos.append(Spacer(1, 4))

        cols_actuales = cols_fijas + bloque_cols
        total_cols = len(cols_actuales)

        if total_cols > 9:
            f_size = 4.8
            leading_h = 5.8
            w_fijas = [28, 40, 42]
        elif total_cols > 6:
            f_size = 5.3
            leading_h = 6.4
            w_fijas = [32, 44, 46]
        else:
            f_size = 6.0
            leading_h = 7.2
            w_fijas = [38, 50, 52]

        cell_head_style = ParagraphStyle('CH', parent=styles['Normal'], fontSize=f_size, leading=leading_h, textColor=colors.white, alignment=1, fontName="Helvetica-Bold")
        num_din = len(bloque_cols)
        w_resto = (576 - sum(w_fijas)) / max(num_din, 1)
        col_widths = w_fijas + [w_resto] * num_din

        header_row = [Paragraph(str(c).replace(" | ", "<br/>").replace("\n", "<br/>"), cell_head_style) for c in cols_actuales]
        t_data = [header_row]

        color_resaltado = colors.HexColor("#EBF8FF") if "LOTES" in titulo_tab.upper() else colors.HexColor("#E6FFFA")
        estilos_celdas = [
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, -1), f_size),
            ('TOPPADDING', (0, 0), (-1, -1), 1.1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.1),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(color_header)),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#FEFCBF")),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor("#F7FAFC")]),
        ]

        fila_num_pdf = 1
        for row_idx, r in df_trabajo.iterrows():
            row_vals = []
            for col_idx_actual, c in enumerate(cols_actuales):
                val = r[c]
                if isinstance(val, (int, float)):
                    if c in bloque_cols and val > 0:
                        row_vals.append(str(int(val)))
                        estilos_celdas.append(('BACKGROUND', (col_idx_actual, fila_num_pdf), (col_idx_actual, fila_num_pdf), color_resaltado))
                        estilos_celdas.append(('FONTNAME', (col_idx_actual, fila_num_pdf), (col_idx_actual, fila_num_pdf), 'Helvetica-Bold'))
                    elif c in bloque_cols and val == 0:
                        row_vals.append("-")
                    else:
                        row_vals.append(f"{val:.2f}" if ("TM" in c.upper()) else str(int(val)))
                else:
                    row_vals.append(str(val))
            
            if row_idx < len(df_trabajo) - 1:
                fila_actual_vals = [r[c] for c in bloque_cols]
                fila_sig_vals = [df_trabajo.iloc[row_idx + 1][c] for c in bloque_cols]
                if (any(x > 0 for x in fila_actual_vals) and any(y > 0 for y in fila_sig_vals) and fila_actual_vals != fila_sig_vals):
                    estilos_celdas.append(('LINEBELOW', (0, fila_num_pdf), (-1, fila_num_pdf), 1.2, colors.HexColor("#2B6CB0")))
            
            t_data.append(row_vals)
            fila_num_pdf += 1

        tot_row = []
        for idx_c, col_name in enumerate(cols_actuales):
            if idx_c == 0:
                tot_row.append("TOTAL")
            else:
                try:
                    sum_val = pd.to_numeric(df_trabajo[col_name], errors='coerce').fillna(0).sum()
                    tot_row.append(f"{sum_val:,.2f}" if "TM" in col_name.upper() else f"{int(sum_val):,}")
                except Exception:
                    tot_row.append("-")
        t_data.append(tot_row)

        t_pdf = Table(t_data, colWidths=col_widths)
        t_pdf.setStyle(TableStyle(estilos_celdas))
        elementos.append(t_pdf)

    return elementos

def generar_dossier_unificado(cabecera, df_lotes, df_pres, df_sistema, presentaciones_data, resumen, 
                              foto_ir_bytes=None, foto_temp_bytes=None, foto_pack_bytes=None, 
                              foto_invol_bytes=None, foto_tolva_bytes=None, foto_otros_bytes=None):
    buffer_dossier = io.BytesIO()
    doc = SimpleDocTemplate(buffer_dossier, pagesize=letter, leftMargin=18, rightMargin=18, topMargin=18, bottomMargin=18)
    story = []
    styles = getSampleStyleSheet()

    titulo_style = ParagraphStyle('TitD', parent=styles['Heading1'], fontSize=11.5, leading=13.5, textColor=colors.HexColor("#0D3B66"), alignment=1)
    sub_style = ParagraphStyle('SubD', parent=styles['Heading2'], fontSize=8, leading=10, textColor=colors.HexColor("#2B6CB0"), alignment=1)
    cell_head_style = ParagraphStyle('CHD', parent=styles['Normal'], fontSize=6.0, leading=7.5, textColor=colors.white, alignment=1, fontName="Helvetica-Bold")

    story.append(Paragraph("REPORTE DE EMBARQUE - FRIGOSA SAC", titulo_style))
    story.append(Paragraph(f"CONTENEDOR: {cabecera['contenedor']} | PI: {cabecera.get('pi', '-')} | BOOKING: {cabecera.get('booking', '-')}", sub_style))
    story.append(Spacer(1, 5))

    tipo_env = resumen.get('tipo_envase_display', 'Saco')
    prom_saco_v = resumen.get('promedio_saco', 0.0)
    prom_caja_v = resumen.get('promedio_caja', 0.0)
    block_txt = f"{resumen.get('peso_block_planta', 0.0):.3f} KG" if resumen.get('peso_block_planta', 0.0) > 0 else "-"

    if resumen.get('es_mixto', False):
        lbl_prom = "PROM. SACO / CAJA:"
        val_prom = f"{prom_saco_v:.3f} K / {prom_caja_v:.3f} K"
    elif prom_caja_v > 0 and prom_saco_v == 0:
        lbl_prom = "PROM. CAJA (MUESTREO):"
        val_prom = f"{prom_caja_v:.3f} KG"
    else:
        lbl_prom = "PROM. SACO (MUESTREO):"
        val_prom = f"{prom_saco_v:.3f} KG"

    margen_v = resumen.get('peso_a_favor', 0.0)
    bg_margen, txt_margen, lbl_margen = obtener_estilo_color_margen(margen_v)

    peso_wincha_v = resumen.get('peso_wincha', 0.0)
    peso_wincha_txt = f"{peso_wincha_v:,.2f} KG" if peso_wincha_v > 0 else "NO REGISTRADO"

    prom_saco_wincha_v = resumen.get('peso_saco_wincha', 0.0)
    prom_caja_wincha_v = resumen.get('peso_caja_wincha', 0.0)
    if resumen.get('es_mixto', False):
        lbl_wincha_prom = "PROM. SACO / CAJA WINCHA:"
        val_wincha_prom = f"{prom_saco_wincha_v:.3f} K / {prom_caja_wincha_v:.3f} K" if peso_wincha_v > 0 else "-"
    elif prom_caja_wincha_v > 0 and prom_saco_wincha_v == 0:
        lbl_wincha_prom = "PROM. CAJA WINCHA:"
        val_wincha_prom = f"{prom_caja_wincha_v:.3f} KG" if peso_wincha_v > 0 else "-"
    else:
        lbl_wincha_prom = "PROM. SACO WINCHA:"
        val_wincha_prom = f"{prom_saco_wincha_v:.3f} KG" if peso_wincha_v > 0 else "-"

    data_cab = [
        ["FECHA:", cabecera['fecha'], "N° CONTENEDOR:", cabecera['contenedor']],
        ["CLIENTE:", cabecera.get('cliente', '-'), "DESTINO:", cabecera.get('destino', '-')],
        ["BOOKING:", cabecera.get('booking', '-'), "P.I. (PEDIDO):", cabecera.get('pi', '-')],
        ["PAYLOAD MÁX (KG):", f"{cabecera['payload']:,.2f}", "PESO BRUTO PLANTA:", f"{resumen['peso_total']:,.2f} KG"],
        ["TOTAL BULTOS:", f"{resumen['total_bultos']:,}", lbl_margen, f"{abs(margen_v):,.2f} KG"],
        ["SUPERVISOR:", "LUIS ENRIQUE FIESTAS ECA", "TIPO ENVASE:", tipo_env],
        [lbl_prom, val_prom, "PESO BLOCK ESTIMADO:", block_txt],
        ["PESO BALANZA / WINCHA:", peso_wincha_txt, lbl_wincha_prom, val_wincha_prom],
        ["ESTADO EMBARQUE:", "DESPACHADO / CONFORME", "CONTROL TARA:", "INSPECCIONADO"]
    ]
    t_cab = Table(data_cab, colWidths=[140, 140, 115, 177])
    t_cab.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 6.5),
        ('TOPPADDING', (0, 0), (-1, -1), 1.6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.6),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#F4F6F9")),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('ALIGN', (3, 0), (3, -1), 'CENTER'),
        ('BACKGROUND', (2, 4), (3, 4), bg_margen),
        ('TEXTCOLOR', (2, 4), (3, 4), txt_margen),
        ('BACKGROUND', (0, 6), (-1, 7), colors.HexColor("#EBF8FF")),
        ('TEXTCOLOR', (0, 6), (-1, 7), colors.HexColor("#2B6CB0")),
    ]))
    story.append(t_cab)
    story.append(Spacer(1, 6))

    if presentaciones_data:
        headers_w = [Paragraph(f"<b>{p['nombre'].strip()}</b>", cell_head_style) for p in presentaciones_data]
        matrix_pesos = [headers_w]
        for r in range(20):
            fila = [f"{p['pesos'][r]:.2f}" if r < len(p['pesos']) and p['pesos'][r] > 0 else "-" for p in presentaciones_data]
            matrix_pesos.append(fila)

        matrix_pesos.append([f"Bultos: {p['bultos']}" for p in presentaciones_data])
        matrix_pesos.append([f"Prom: {p['promedio']:.3f}" for p in presentaciones_data])
        matrix_pesos.append([f"Total: {p['total_kg']:,.1f} kg" for p in presentaciones_data])

        ancho_col = 572 / max(len(presentaciones_data), 1)
        t_muestreo = Table(matrix_pesos, colWidths=[ancho_col] * len(presentaciones_data))
        t_muestreo.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, -1), 6.5),
            ('TOPPADDING', (0, 0), (-1, -1), 1.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1A365D")),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ('BACKGROUND', (0, -3), (-1, -1), colors.HexColor("#EDF2F7")),
            ('FONTNAME', (0, -3), (-1, -1), 'Helvetica-Bold'),
        ]))
        story.append(t_muestreo)

    if df_lotes is not None and not df_lotes.empty:
        story.append(PageBreak())
        story.extend(construir_flowables_tabla_estiba(df_lotes, "PLANO DE ESTIBA POR FECHAS Y LOTES - FRIGOSA SAC", "#2B6CB0", cabecera, styles))

    if df_pres is not None and not df_pres.empty:
        story.append(PageBreak())
        story.extend(construir_flowables_tabla_estiba(df_pres, "PLANO DE ESTIBA POR PRESENTACIONES - FRIGOSA SAC", "#2F855A", cabecera, styles))

    if df_sistema is not None and not df_sistema.empty:
        story.append(PageBreak())
        story.append(Paragraph("DISTRIBUCIÓN POR SISTEMA: PLACAS / TÚNEL / IQF", titulo_style))
        story.append(Paragraph(f"CONTENEDOR: {cabecera['contenedor']} | FECHA: {cabecera['fecha']} | CLIENTE: {cabecera.get('cliente', '-')}", sub_style))
        story.append(Spacer(1, 6))

        df_sist_limpio = df_sistema.copy()
        df_sist_limpio = df_sist_limpio[~df_sist_limpio.iloc[:, 0].astype(str).str.upper().str.contains("TOTAL|TOTALES", na=False)]
        cols_s = list(df_sist_limpio.columns)
        w_s = 572 / len(cols_s)
        h_s = [Paragraph(str(c), cell_head_style) for c in cols_s]
        t_s_data = [h_s]
        for _, r in df_sist_limpio.iterrows():
            t_s_data.append([str(r[c]) for c in cols_s])

        tot_s = ["TOTAL"]
        for c in cols_s[1:]:
            try:
                val_s = pd.to_numeric(df_sist_limpio[c], errors='coerce').fillna(0).sum()
                tot_s.append(f"{val_s:,.2f}" if "TM" in c.upper() else f"{int(val_s):,}")
            except Exception:
                tot_s.append("-")
        t_s_data.append(tot_s)

        t_s_pdf = Table(t_s_data, colWidths=[w_s] * len(cols_s))
        t_s_pdf.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, -1), 6.5),
            ('TOPPADDING', (0, 0), (-1, -1), 1.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#D69E2E")),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor("#FEFCBF")),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor("#F7FAFC")]),
        ]))
        story.append(t_s_pdf)

    es_ir_pdf = foto_ir_bytes and foto_ir_bytes.startswith(b'%PDF')
    es_pack_pdf = foto_pack_bytes and foto_pack_bytes.startswith(b'%PDF')
    es_tolva_pdf = foto_tolva_bytes and foto_tolva_bytes.startswith(b'%PDF')
    es_otros_pdf = foto_otros_bytes and foto_otros_bytes.startswith(b'%PDF')

    fotos_anexo = [
        ("ANEXO: REPORTE DE INSPECCIÓN (IR / EIR)", "REGISTRO FOTOGRÁFICO DE INSPECCIÓN TÉCNICA DEL CONTENEDOR", foto_ir_bytes if not es_ir_pdf else None),
        ("ANEXO: CONTROL DE TEMPERATURA / TERMOKING", "REGISTRO VISUAL DEL DISPLAY DE TEMPERATURA DE SETEO / SALIDA", foto_temp_bytes),
        ("ANEXO: PACKING LIST / GUÍA DE EMBARQUE", "REGISTRO FOTOGRÁFICO DEL PACKING LIST OFICIAL DE PLANTA", foto_pack_bytes if not es_pack_pdf else None),
        ("ANEXO: CONSTANCIA FOTOGRÁFICA DE SUPERVISIÓN EN PLANTA", "EVIDENCIA DE CONTROL DIRECTO Y SUPERVISIÓN EN DESPACHO", foto_invol_bytes),
        ("ANEXO: WINCHA DE PESAJE DE TOLVA", "REGISTRO DE TICKETS / WINCHA DE TOLVA EN PLANTA", foto_tolva_bytes if not es_tolva_pdf else None),
        ("ANEXO: OTROS REGISTROS Y CERTIFICADOS", "DOCUMENTACIÓN COMPLEMENTARIA DE DESPACHO", foto_otros_bytes if not es_otros_pdf else None)
    ]

    for tit_anexo, sub_rotulo, b_img in fotos_anexo:
        if b_img:
            story.append(PageBreak())
            story.append(Paragraph(tit_anexo, titulo_style))
            story.append(Paragraph(f"CONTENEDOR: {cabecera['contenedor']} | PI: {cabecera.get('pi', '-')}", sub_style))
            story.append(Spacer(1, 4))
            rl_img = crear_imagen_maximizada(b_img, max_w=540, max_h=510)
            if rl_img:
                lbl = Paragraph(f"<b>{sub_rotulo}</b>", ParagraphStyle('LblT', parent=styles['Normal'], fontSize=7.5, leading=9.5, alignment=1, textColor=colors.HexColor("#1A365D")))
                t_foto = Table([[rl_img], [lbl]], colWidths=[540])
                t_foto.setStyle(TableStyle([
                    ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                    ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                    ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E0")),
                    ('BACKGROUND', (0,1), (-1,1), colors.HexColor("#F7FAFC")),
                    ('TOPPADDING', (0,0), (-1,-1), 2),
                    ('BOTTOMPADDING', (0,0), (-1,-1), 2),
                ]))
                story.append(t_foto)

    doc.build(story)
    buffer_dossier.seek(0)

    lista_pdfs_extra = [
        (es_ir_pdf, foto_ir_bytes),
        (es_pack_pdf, foto_pack_bytes),
        (es_tolva_pdf, foto_tolva_bytes),
        (es_otros_pdf, foto_otros_bytes)
    ]

    if any(item[0] for item in lista_pdfs_extra):
        try:
            merger = pypdf.PdfWriter()
            reader_dossier = pypdf.PdfReader(buffer_dossier)
            for page in reader_dossier.pages:
                merger.add_page(page)

            for is_pdf, raw_b in lista_pdfs_extra:
                if is_pdf and raw_b:
                    reader_extra = pypdf.PdfReader(io.BytesIO(raw_b))
                    for p_e in reader_extra.pages:
                        merger.add_page(p_e)

            out_buf = io.BytesIO()
            merger.write(out_buf)
            out_buf.seek(0)
            return out_buf
        except Exception as e_pdf_merge:
            st.caption(f"Nota en acople de PDFs: {e_pdf_merge}")
            buffer_dossier.seek(0)
            return buffer_dossier

    return buffer_dossier

# =========================================================================
# HOJA DISTRIBUCIONES (MAPEO EXACTO HASTA AY Y AZ - 52 COLUMNAS)
# =========================================================================
def obtener_hoja_distribuciones(get_gspread_client):
    client = get_gspread_client()
    try:
        sh = client.open_by_key(ID_SPREADSHEET_PRODUCCION)
    except Exception:
        sh = client.open("BD_PRODUCCION_ARCHI_001")
    return sh.worksheet("DISTRIBUCIONES")

def guardar_o_actualizar_contenedor(get_gspread_client, datos_fila, forzar_nuevo=False):
    try:
        ws = obtener_hoja_distribuciones(get_gspread_client)
        col_a_ids = ws.col_values(1)
        col_b_conts = ws.col_values(2)
        
        target_id = str(datos_fila[0]).strip().upper()
        target_cont = str(datos_fila[1]).strip().upper()

        fila_idx = None

        if not forzar_nuevo and target_id:
            for idx, id_val in enumerate(col_a_ids):
                if str(id_val).strip().upper() == target_id and idx > 0:
                    fila_idx = idx + 1
                    break

        if fila_idx is None:
            for idx, c_val in enumerate(col_b_conts):
                if str(c_val).strip().upper() == target_cont and idx > 0:
                    fila_idx = idx + 1
                    break

        datos_limpios = []
        for val in datos_fila:
            if isinstance(val, (date, datetime)):
                datos_limpios.append(str(val))
            elif isinstance(val, (int, float)):
                datos_limpios.append(val)
            elif val is None:
                datos_limpios.append("")
            else:
                datos_limpios.append(str(val))

        while len(datos_limpios) < 56:
            datos_limpios.append("")
        datos_limpios = datos_limpios[:56]

        if fila_idx:
            rango_exacto = f"A{fila_idx}:BD{fila_idx}"
            try:
                ws.update(range_name=rango_exacto, values=[datos_limpios])
            except Exception:
                ws.update(rango_exacto, [datos_limpios])
            return True, f"Contenedor '{target_cont}' actualizado exitosamente en la fila {fila_idx}."
        else:
            siguiente_fila = max(len(col_a_ids), len(col_b_conts)) + 1
            rango_nuevo = f"A{siguiente_fila}:BD{siguiente_fila}"
            try:
                ws.update(range_name=rango_nuevo, values=[datos_limpios])
            except Exception:
                ws.update(rango_nuevo, [datos_limpios])
            return True, f"Contenedor '{target_cont}' registrado exitosamente en la fila {siguiente_fila}."

    except Exception as e:
        return False, f"Error en Google Sheets: {str(e)}"

# =========================================================================
# FUNCIÓN PRINCIPAL DE ENTRADA (NIVEL RAÍZ)
# =========================================================================
def render_module(user, get_gspread_client):
    st.subheader("🚢 Módulo de Despachos, Estiba y Embarques")

    if "form_version" not in st.session_state:
        st.session_state.form_version = 0

    if "emb_id" not in st.session_state:
        st.session_state.emb_id = f"EMB-{datetime.now().strftime('%y%m%d%H%M%S')}"
    if "cont_val" not in st.session_state:
        st.session_state.cont_val = ""
    if "fec_val" not in st.session_state:
        st.session_state.fec_val = date.today()
    if "mes_val" not in st.session_state:
        st.session_state.mes_val = MESES_ESP.get(date.today().month, "SETIEMBRE")
    if "pi_val" not in st.session_state:
        st.session_state.pi_val = ""
    if "bk_val" not in st.session_state:
        st.session_state.bk_val = ""
    if "cli_val" not in st.session_state:
        st.session_state.cli_val = "Shandong sheenier"
    if "dest_val" not in st.session_state:
        st.session_state.dest_val = "Yantai china"
    if "pais_val" not in st.session_state:
        st.session_state.pais_val = "CHINA"
    if "pay_val" not in st.session_state:
        st.session_state.pay_val = 30400.0

    if "nfil_val" not in st.session_state:
        st.session_state.nfil_val = 18
    if "capg_val" not in st.session_state:
        st.session_state.capg_val = 75
    if "capf1_val" not in st.session_state:
        st.session_state.capf1_val = 75
    if "capfu_val" not in st.session_state:
        st.session_state.capfu_val = 75
    if "wstd_val" not in st.session_state:
        st.session_state.wstd_val = 20.00

    if "pesos_wincha_val" not in st.session_state:
        st.session_state.pesos_wincha_val = 0.0

    if "modalidad_cap_selector" not in st.session_state:
        st.session_state["modalidad_cap_selector"] = "Modo Estándar (Fila 1, Centro y Puerta)"

    # Variable para controlar y memorizar el modo de congelación
    if "modo_cong_val" not in st.session_state:
        st.session_state.modo_cong_val = None

    # Almacén de fotos activo global independiente del texto del contenedor
    if "fotos_activas" not in st.session_state:
        st.session_state.fotos_activas = {
            "IR": None, "TEMP": None, "PACK": None,
            "INVOLUCRADO": None, "TOLVA": None, "OTROS": None
        }

    if "tipo_envase_val" not in st.session_state:
        st.session_state.tipo_envase_val = "Saco"
    if "tara_insumos_val" not in st.session_state:
        st.session_state.tara_insumos_val = 0.15
    if "bloques_bulto_val" not in st.session_state:
        st.session_state.bloques_bulto_val = 2

    if "peso_saco_hist" not in st.session_state:
        st.session_state.peso_saco_hist = 0.0
    if "peso_block_hist" not in st.session_state:
        st.session_state.peso_block_hist = 0.0
    if "plus_hist" not in st.session_state:
        st.session_state.plus_hist = 0.0

    if "pres_items" not in st.session_state:
        st.session_state.pres_items = [
            {"nombre": "FF C/M C/T 2000 g/pza - 4000 g/pza MANTO ", "bultos": 800, "peso": 20.00},
            {"nombre": "FF C/M C/T 2000 g/pza - 4000 g/pza CORTADO ", "bultos": 550, "peso": 20.00}
        ]
    if "lotes_items" not in st.session_state:
        st.session_state.lotes_items = [
            {"fecha": date.today(), "lote": generar_lote_juliano(date.today()), "bultos": 650},
            {"fecha": date.today(), "lote": generar_lote_juliano(date.today()), "bultos": 700}
        ]
    if "txt_pesos_mem" not in st.session_state:
        st.session_state.txt_pesos_mem = {}

    v = st.session_state.form_version

    c_btn_c2 = None
    col_sel1, col_sel2 = st.columns([3, 1])
    with col_sel1:
        try:
            ws_d = obtener_hoja_distribuciones(get_gspread_client)
            registros = ws_d.get_all_values()
        except Exception:
            registros = []

        modo_operacion = st.radio(
            "Modo de Trabajo:",
            ["Nuevo Contenedor", "Cargar / Editar Contenedor Existente"],
            horizontal=True
        )

        if modo_operacion == "Cargar / Editar Contenedor Existente" and len(registros) > 1:
            st.markdown("##### 🔍 Buscar Contenedor Registrado")
            c_f1, c_f2 = st.columns([1.5, 2])
            with c_f1:
                ver_todos = st.checkbox("Ver todo el histórico", value=False)
                if not ver_todos:
                    fecha_filtro = st.date_input("Filtrar por Fecha:", value=date.today(), key="f_filtro_cont")
            
            opciones_conts = []
            for r in registros[1:]:
                if len(r) > 3 and r[1].strip():
                    c_num = r[1].strip()
                    c_fec = r[3].strip()
                    c_cli = r[6].strip() if len(r) > 6 else ""
                    if ver_todos or c_fec == str(fecha_filtro):
                        opciones_conts.append((c_num, f"{c_num} | {c_fec} | {c_cli}"))

            with c_f2:
                if opciones_conts:
                    map_display = {disp: c_id for c_id, disp in opciones_conts}
                    sel_display = st.selectbox("Seleccionar Contenedor:", list(map_display.keys()))
                    cont_seleccionado = map_display[sel_display]
                else:
                    st.info("No hay contenedores en la fecha seleccionada.")
                    cont_seleccionado = None

            c_btn_c1, c_btn_c2 = st.columns([1.5, 2])
            with c_btn_c1:
                btn_cargar_datos = st.button("📥 Cargar en Pantalla", use_container_width=True) if cont_seleccionado else False
            with c_btn_c2:
                btn_refrescar_datos = st.button("🔄 Refrescar Datos del Contenedor", use_container_width=True) if cont_seleccionado else False

            if btn_cargar_datos or btn_refrescar_datos:
                fila_encontrada = None
                for r in registros[1:]:
                    if len(r) > 1 and r[1].strip() == cont_seleccionado:
                        fila_encontrada = r
                        break

                if fila_encontrada:
                    st.session_state.emb_id = fila_encontrada[0]
                    num_c_cargado = fila_encontrada[1].strip()
                    st.session_state.cont_val = num_c_cargado
                    st.session_state.mes_val = fila_encontrada[2].strip() if len(fila_encontrada) > 2 and fila_encontrada[2].strip() else "SETIEMBRE"
                    
                    try:
                        st.session_state.fec_val = datetime.strptime(fila_encontrada[3].strip(), "%Y-%m-%d").date()
                    except Exception:
                        st.session_state.fec_val = date.today()

                    st.session_state.pi_val = fila_encontrada[4].strip() if len(fila_encontrada) > 4 else ""
                    st.session_state.bk_val = fila_encontrada[5].strip() if len(fila_encontrada) > 5 else ""
                    st.session_state.cli_val = fila_encontrada[6].strip() if len(fila_encontrada) > 6 else ""
                    st.session_state.dest_val = fila_encontrada[7].strip() if len(fila_encontrada) > 7 else ""
                    st.session_state.pais_val = fila_encontrada[8].strip() if len(fila_encontrada) > 8 else "CHINA"

                    try:
                        st.session_state.pay_val = float(fila_encontrada[26]) if len(fila_encontrada) > 26 and fila_encontrada[26].strip() else 30400.0
                    except Exception:
                        st.session_state.pay_val = 30400.0

                    try:
                        if len(fila_encontrada) > 35 and fila_encontrada[35].strip():
                            st.session_state.nfil_val = int(fila_encontrada[35].strip())
                        if len(fila_encontrada) > 36 and fila_encontrada[36].strip():
                            st.session_state.capg_val = int(fila_encontrada[36].strip())
                        if len(fila_encontrada) > 37 and fila_encontrada[37].strip():
                            st.session_state.capf1_val = int(fila_encontrada[37].strip())
                        if len(fila_encontrada) > 38 and fila_encontrada[38].strip():
                            st.session_state.capfu_val = int(fila_encontrada[38].strip())
                        if len(fila_encontrada) > 39 and fila_encontrada[39].strip():
                            st.session_state.wstd_val = float(fila_encontrada[39].strip())

                        target_filas_cargadas = int(st.session_state.nfil_val)

                        tiene_ax = len(fila_encontrada) > 49 and bool(fila_encontrada[49].strip())

                        if tiene_ax:
                            raw_caps_ax = fila_encontrada[49].strip().split(",")
                            st.session_state.caps_filas_override = [int(x) for x in raw_caps_ax if x.strip().isdigit()][:target_filas_cargadas]
                            while len(st.session_state.caps_filas_override) < target_filas_cargadas:
                                st.session_state.caps_filas_override.append(int(st.session_state.capg_val))
                            st.session_state["modalidad_cap_selector"] = "Digitar Cada Fila Manualmente (Sacos/Cajas)"
                        else:
                            def_caps = [int(st.session_state.capg_val)] * target_filas_cargadas
                            def_caps[0] = int(st.session_state.capf1_val)
                            def_caps[-1] = int(st.session_state.capfu_val)
                            st.session_state.caps_filas_override = def_caps
                            st.session_state["modalidad_cap_selector"] = "Modo Estándar (Fila 1, Centro y Puerta)"
                    except Exception:
                        pass

                    # Recuperación de congelado desde columnas BA (53), BB (54), BC (55), BD (56)
                    try:
                        modo_col_ba = fila_encontrada[52].strip() if len(fila_encontrada) > 52 else ""
                        if "PLACAS" in modo_col_ba.upper() and "SOLO" in modo_col_ba.upper():
                            st.session_state.modo_cong_val = "Solo Placas (100% de la carga)"
                        elif "TUNEL" in modo_col_ba.upper() and "SOLO" in modo_col_ba.upper():
                            st.session_state.modo_cong_val = "Solo Túnel (100% de la carga)"
                        elif "MIXTO" in modo_col_ba.upper():
                            st.session_state.modo_cong_val = "Mixto (Ingreso Manual Fila por Fila)"
                        elif modo_col_ba in ["Solo Placas (100% de la carga)", "Solo Túnel (100% de la carga)", "Mixto (Ingreso Manual Fila por Fila)"]:
                            st.session_state.modo_cong_val = modo_col_ba
                        else:
                            tot_p_hist = int(fila_encontrada[31].strip()) if len(fila_encontrada) > 31 and fila_encontrada[31].strip().isdigit() else 0
                            tot_t_hist = int(fila_encontrada[32].strip()) if len(fila_encontrada) > 32 and fila_encontrada[32].strip().isdigit() else 0
                            tot_i_hist = int(fila_encontrada[33].strip()) if len(fila_encontrada) > 33 and fila_encontrada[33].strip().isdigit() else 0
                            if tot_p_hist > 0 and tot_t_hist == 0 and tot_i_hist == 0:
                                st.session_state.modo_cong_val = "Solo Placas (100% de la carga)"
                            elif tot_t_hist > 0 and tot_p_hist == 0 and tot_i_hist == 0:
                                st.session_state.modo_cong_val = "Solo Túnel (100% de la carga)"
                            elif (tot_p_hist + tot_t_hist + tot_i_hist) > 0:
                                st.session_state.modo_cong_val = "Mixto (Ingreso Manual Fila por Fila)"
                            else:
                                st.session_state.modo_cong_val = None

                        n_filas_target = target_filas_cargadas
                        raw_bb = fila_encontrada[53].strip() if len(fila_encontrada) > 53 else ""
                        raw_bc = fila_encontrada[54].strip() if len(fila_encontrada) > 54 else ""
                        raw_bd = fila_encontrada[55].strip() if len(fila_encontrada) > 55 else ""

                        if "," in raw_bb or "," in raw_bc or "," in raw_bd:
                            p_list = [int(x) for x in raw_bb.split(",") if x.strip().isdigit()]
                            t_list = [int(x) for x in raw_bc.split(",") if x.strip().isdigit()]
                            i_list = [int(x) for x in raw_bd.split(",") if x.strip().isdigit()]
                            
                            filas_restauradas = []
                            for f_i in range(n_filas_target):
                                p_val_f = p_list[f_i] if f_i < len(p_list) else 0
                                t_val_f = t_list[f_i] if f_i < len(t_list) else 0
                                i_val_f = i_list[f_i] if f_i < len(i_list) else 0
                                tot_f = p_val_f + t_val_f + i_val_f
                                tm_f = round((tot_f * float(st.session_state.wstd_val)) / 1000.0, 4)
                                filas_restauradas.append({
                                    "N° FILA": f_i + 1, "TM": tm_f, "PLACAS": p_val_f, "TUNEL": t_val_f, "IQF": i_val_f, "TOTAL": tot_f
                                })
                            st.session_state.df_congelado_edit = pd.DataFrame(filas_restauradas)
                        elif st.session_state.modo_cong_val == "Solo Placas (100% de la carga)":
                            filas_restauradas = []
                            for f_i in range(n_filas_target):
                                cap_f = st.session_state.caps_filas_override[f_i] if f_i < len(st.session_state.caps_filas_override) else int(st.session_state.capg_val)
                                tm_f = round((cap_f * float(st.session_state.wstd_val)) / 1000.0, 4)
                                filas_restauradas.append({"N° FILA": f_i + 1, "TM": tm_f, "PLACAS": cap_f, "TUNEL": 0, "IQF": 0, "TOTAL": cap_f})
                            st.session_state.df_congelado_edit = pd.DataFrame(filas_restauradas)
                        elif st.session_state.modo_cong_val == "Solo Túnel (100% de la carga)":
                            filas_restauradas = []
                            for f_i in range(n_filas_target):
                                cap_f = st.session_state.caps_filas_override[f_i] if f_i < len(st.session_state.caps_filas_override) else int(st.session_state.capg_val)
                                tm_f = round((cap_f * float(st.session_state.wstd_val)) / 1000.0, 4)
                                filas_restauradas.append({"N° FILA": f_i + 1, "TM": tm_f, "PLACAS": 0, "TUNEL": cap_f, "IQF": 0, "TOTAL": cap_f})
                            st.session_state.df_congelado_edit = pd.DataFrame(filas_restauradas)
                    except Exception:
                        st.session_state.modo_cong_val = None

                    cargadas_pres = []
                    for p_i in range(10, 26, 2):
                        if len(fila_encontrada) > p_i + 1:
                            nom_p = fila_encontrada[p_i].strip()
                            cant_str = fila_encontrada[p_i + 1].strip()
                            if nom_p and cant_str:
                                try:
                                    peso_sug = obtener_peso_sugerido_presentacion(nom_p)
                                    cargadas_pres.append({"nombre": nom_p, "bultos": int(cant_str), "peso": peso_sug})
                                except Exception:
                                    pass
                    if cargadas_pres:
                        st.session_state.pres_items = cargadas_pres

                    if len(fila_encontrada) > 34 and fila_encontrada[34].strip():
                        det_lotes_str = fila_encontrada[34].strip()
                        partes_l = det_lotes_str.split(" | ")
                        nuevos_lotes = []
                        for pl in partes_l:
                            try:
                                cod_lote = pl.split(" (")[0].strip()
                                rest = pl.split(" (")[1]
                                fec_str = rest.split("): ")[0].strip()
                                b_val = int(rest.split("): ")[1].replace("b", "").strip())
                                f_obj = datetime.strptime(fec_str, "%d/%m/%Y").date()
                                nuevos_lotes.append({"fecha": f_obj, "lote": cod_lote, "bultos": b_val})
                            except Exception:
                                pass
                        if nuevos_lotes:
                            st.session_state.lotes_items = nuevos_lotes

                    if len(fila_encontrada) > 40 and fila_encontrada[40].strip():
                        raw_pesos = fila_encontrada[40].strip().split(" ;; ")
                        st.session_state.txt_pesos_mem = {}
                        for item_p in raw_pesos:
                            if "::" in item_p:
                                p_idx, p_vals = item_p.split("::", 1)
                                st.session_state.txt_pesos_mem[p_idx.strip()] = p_vals.strip()

                    try:
                        if len(fila_encontrada) > 45 and fila_encontrada[45].strip():
                            st.session_state.pesos_wincha_val = float(fila_encontrada[45].strip())
                        else:
                            st.session_state.pesos_wincha_val = 0.0

                        st.session_state.peso_saco_hist = float(fila_encontrada[46].strip()) if len(fila_encontrada) > 46 and fila_encontrada[46].strip() else 0.0
                        st.session_state.peso_block_hist = float(fila_encontrada[47].strip()) if len(fila_encontrada) > 47 and fila_encontrada[47].strip() else 0.0
                        st.session_state.plus_hist = float(fila_encontrada[48].strip()) if len(fila_encontrada) > 48 and fila_encontrada[48].strip() else 0.0
                    except Exception:
                        pass

                    with st.spinner("Sincronizando fotos y reportes guardados desde la base de datos..."):
                        fotos_recuperadas = recuperar_fotos_de_sheets(get_gspread_client, num_c_cargado)
                        st.session_state.fotos_activas = fotos_recuperadas

                    st.session_state.form_version += 1
                    st.success(f"✅ ¡Contenedor {num_c_cargado} cargado con éxito!")
                    st.rerun()

    with col_sel2:
        if st.button("🧹 Nuevo / Limpiar Formulario"):
            st.session_state.emb_id = f"EMB-{datetime.now().strftime('%y%m%d%H%M%S')}"
            st.session_state.cont_val = ""
            st.session_state.fec_val = date.today()
            st.session_state.mes_val = MESES_ESP.get(date.today().month, "SETIEMBRE")
            st.session_state.pi_val = ""
            st.session_state.bk_val = ""
            st.session_state.cli_val = ""
            st.session_state.dest_val = ""
            st.session_state.pais_val = ""
            st.session_state.pay_val = 30400.0
            st.session_state.nfil_val = 18
            st.session_state.capg_val = 75
            st.session_state.capf1_val = 75
            st.session_state.capfu_val = 75
            st.session_state.wstd_val = 20.00
            st.session_state.pesos_wincha_val = 0.0
            st.session_state.modo_cong_val = None
            st.session_state.fotos_activas = {k: None for k in ["IR", "TEMP", "PACK", "INVOLUCRADO", "TOLVA", "OTROS"]}
            st.session_state.peso_saco_hist = 0.0
            st.session_state.peso_block_hist = 0.0
            st.session_state.plus_hist = 0.0
            st.session_state["modalidad_cap_selector"] = "Modo Estándar (Fila 1, Centro y Puerta)"
            st.session_state.pres_items = [{"nombre": LISTA_PRESENTACIONES_FRIGOSA[0], "bultos": 0, "peso": 20.0}]
            st.session_state.lotes_items = [{"fecha": date.today(), "lote": generar_lote_juliano(date.today()), "bultos": 0}]
            st.session_state.txt_pesos_mem = {}
            if "df_congelado_edit" in st.session_state:
                del st.session_state["df_congelado_edit"]
            if "caps_filas_override" in st.session_state:
                del st.session_state["caps_filas_override"]
            st.session_state.form_version += 1
            st.rerun()

    with st.expander("⚙️ Datos Principales del Contenedor", expanded=True):
        cp1, cp2, cp3, cp4 = st.columns(4)
        with cp1:
            st.session_state.fec_val = st.date_input("Fecha:", value=st.session_state.fec_val, key=f"fec_emb_{v}")
            st.session_state.cont_val = st.text_input("N° Contenedor:", value=st.session_state.cont_val, key=f"cont_emb_{v}").upper().strip()
            mes_idx = list(MESES_ESP.values()).index(st.session_state.mes_val) if st.session_state.mes_val in MESES_ESP.values() else 8
            st.session_state.mes_val = st.selectbox("Mes:", list(MESES_ESP.values()), index=mes_idx, key=f"mes_emb_{v}")
        with cp2:
            st.session_state.bk_val = st.text_input("Booking:", value=st.session_state.bk_val, key=f"bk_emb_{v}").strip()
            st.session_state.pi_val = st.text_input("N° P.I. (Pedido):", value=st.session_state.pi_val, key=f"pi_emb_{v}").strip()
        with cp3:
            st.session_state.cli_val = st.text_input("Cliente:", value=st.session_state.cli_val, key=f"cli_emb_{v}").strip()
            st.session_state.dest_val = st.text_input("Destino (Puerto):", value=st.session_state.dest_val, key=f"dest_emb_{v}").strip()
        with cp4:
            st.session_state.pais_val = st.text_input("País:", value=st.session_state.pais_val, key=f"pais_emb_{v}").strip().upper()
            st.session_state.pay_val = st.number_input("Payload Máx (kg):", min_value=15000.0, max_value=34000.0, value=float(st.session_state.pay_val), step=100.0, key=f"pay_emb_{v}")

    target_nfil = int(st.session_state.nfil_val)
    if "caps_filas_override" not in st.session_state:
        st.session_state.caps_filas_override = [75] * target_nfil
    else:
        while len(st.session_state.caps_filas_override) < target_nfil:
            st.session_state.caps_filas_override.append(int(st.session_state.capg_val))
        if len(st.session_state.caps_filas_override) > target_nfil:
            st.session_state.caps_filas_override = st.session_state.caps_filas_override[:target_nfil]

    caps_reales_actuales = [int(x) for x in st.session_state.caps_filas_override]

    lista_pres_mem = [
        {
            "nombre": p["nombre"],
            "cantidad": int(p["bultos"]),
            "peso_unit": float(p.get("peso", obtener_peso_sugerido_presentacion(p["nombre"])))
        }
        for p in st.session_state.pres_items
    ]
    matriz_pres_auto = calcular_matriz_estiba(caps_reales_actuales, lista_pres_mem)
    headers_pres = [f"{p['nombre']} (P{idx+1})" for idx, p in enumerate(lista_pres_mem)]
    data_pres_tabla = []
    pesos_totales_por_fila = []
    for f_idx in range(len(caps_reales_actuales)):
        b_f = sum(matriz_pres_auto[f_idx])
        tm_f = sum(matriz_pres_auto[f_idx][p_i] * lista_pres_mem[p_i]['peso_unit'] for p_i in range(len(lista_pres_mem))) / 1000.0
        pesos_totales_por_fila.append(tm_f)
        r_d = {"N° FILA": f_idx + 1, "TM ESTIMADO": round(tm_f, 4), "TOTAL BULTOS": b_f}
        for p_i in range(len(lista_pres_mem)):
            r_d[headers_pres[p_i]] = matriz_pres_auto[f_idx][p_i]
        data_pres_tabla.append(r_d)
    df_pres_global = pd.DataFrame(data_pres_tabla)

    lista_lotes_mem = [{"idx": idx + 1, "fecha_txt": l["fecha"].strftime('%d/%m/%Y'), "lote_txt": l["lote"].strip(), "cantidad": int(l["bultos"])} for idx, l in enumerate(st.session_state.lotes_items)]
    headers_l = [f"L{l['idx']}: {l['fecha_txt']} | {l['lote_txt']}" for l in lista_lotes_mem]
    matriz_lotes_auto = calcular_matriz_estiba(caps_reales_actuales, lista_lotes_mem)

    data_filas_tabla = []
    for f_idx in range(target_nfil):
        b_f = caps_reales_actuales[f_idx]
        tm_f_real = pesos_totales_por_fila[f_idx] if f_idx < len(pesos_totales_por_fila) and sum(p['cantidad'] for p in lista_pres_mem) > 0 else round((b_f * float(st.session_state.wstd_val)) / 1000.0, 4)
        r_dict = {"N° FILA": f_idx + 1, "TM": round(tm_f_real, 4), "CANT/FILA": b_f}
        for l_i in range(len(lista_lotes_mem)):
            r_dict[headers_l[l_i]] = matriz_lotes_auto[f_idx][l_i]
        data_filas_tabla.append(r_dict)
    df_lotes_global = pd.DataFrame(data_filas_tabla)

    # Inicialización de la tabla de congelado con persistencia
    if "df_congelado_edit" not in st.session_state or len(st.session_state.df_congelado_edit) != len(caps_reales_actuales):
        filas_sist_init = []
        for f_idx in range(len(caps_reales_actuales)):
            cap_f = caps_reales_actuales[f_idx]
            tm_f_sist = pesos_totales_por_fila[f_idx] if f_idx < len(pesos_totales_por_fila) else round((cap_f * float(st.session_state.wstd_val)) / 1000.0, 4)
            
            p_val = cap_f if st.session_state.modo_cong_val == "Solo Placas (100% de la carga)" else 0
            t_val = cap_f if st.session_state.modo_cong_val == "Solo Túnel (100% de la carga)" else 0
            tot_val = cap_f if st.session_state.modo_cong_val in ["Solo Placas (100% de la carga)", "Solo Túnel (100% de la carga)"] else 0

            filas_sist_init.append({
                "N° FILA": f_idx + 1,
                "TM": round(tm_f_sist, 4),
                "PLACAS": p_val,
                "TUNEL": t_val,
                "IQF": 0,
                "TOTAL": tot_val
            })
        st.session_state.df_congelado_edit = pd.DataFrame(filas_sist_init)

    presentaciones_data_global = []
    for i, p_item in enumerate(lista_pres_mem):
        val_mem = st.session_state.txt_pesos_mem.get(str(i), "20.00, 20.05, 19.98")
        pesos_clean = []
        for p in val_mem.replace("\n", ",").split(","):
            try:
                val_num = float(p.strip())
                if val_num > 0:
                    pesos_clean.append(val_num)
            except Exception:
                pass
        pesos_clean = pesos_clean[:20]
        prom_u = (sum(pesos_clean) / len(pesos_clean)) if pesos_clean else float(p_item["peso_unit"])
        tot_k = prom_u * p_item["cantidad"]
        presentaciones_data_global.append({
            "nombre": p_item["nombre"],
            "bultos": p_item["cantidad"],
            "pesos": pesos_clean,
            "promedio": prom_u,
            "total_kg": tot_k
        })

    # Separación técnica de sacos vs cajas
    pres_sacos = [p for p in presentaciones_data_global if "BOTONES" not in p["nombre"].upper() and "CAJA" not in p["nombre"].upper()]
    pres_cajas = [p for p in presentaciones_data_global if "BOTONES" in p["nombre"].upper() or "CAJA" in p["nombre"].upper()]

    bultos_sacos = sum(p["bultos"] for p in pres_sacos)
    kg_sacos = sum(p["total_kg"] for p in pres_sacos)
    prom_saco_real = (kg_sacos / bultos_sacos) if bultos_sacos > 0 else 0.0

    bultos_cajas = sum(p["bultos"] for p in pres_cajas)
    kg_cajas = sum(p["total_kg"] for p in pres_cajas)
    prom_caja_real = (kg_cajas / bultos_cajas) if bultos_cajas > 0 else 0.0

    es_carga_mixta = (bultos_sacos > 0 and bultos_cajas > 0)
    if es_carga_mixta:
        envase_display = "Saco / Caja"
    elif bultos_cajas > 0:
        envase_display = "Caja"
    else:
        envase_display = "Saco"

    tot_b_gral = sum(p['bultos'] for p in presentaciones_data_global)
    peso_tot_gral = sum(p['total_kg'] for p in presentaciones_data_global)
    prom_global = (peso_tot_gral / tot_b_gral) if tot_b_gral > 0 else 0.0
    peso_a_favor = float(st.session_state.pay_val) - peso_tot_gral

    tara_saco_real = 0.15
    if prom_saco_real > tara_saco_real:
        peso_block_planta = (prom_saco_real - tara_saco_real) / 2.0
    elif prom_caja_real > 0.59:
        peso_block_planta = prom_caja_real - 0.59
    else:
        peso_block_planta = 0.0

    plus_planta = ((peso_block_planta - 10.0) / 10.0) * 100.0 if peso_block_planta > 0 else 0.0

    peso_wincha_num = float(st.session_state.pesos_wincha_val)
    if peso_wincha_num > 0 and peso_tot_gral > 0:
        factor_wincha = peso_wincha_num / peso_tot_gral
        val_prom_saco_wincha = round(prom_saco_real * factor_wincha, 3)
        val_prom_caja_wincha = round(prom_caja_real * factor_wincha, 3)
        val_peso_block_wincha = round((val_prom_saco_wincha - tara_saco_real) / 2.0, 3) if val_prom_saco_wincha > tara_saco_real else 0.0
    else:
        val_prom_saco_wincha = round(prom_saco_real, 3)
        val_prom_caja_wincha = round(prom_caja_real, 3)
        val_peso_block_wincha = round(peso_block_planta, 3)

    bytes_ir_actual = st.session_state.fotos_activas.get("IR")
    bytes_temp_actual = st.session_state.fotos_activas.get("TEMP")
    bytes_pack_actual = st.session_state.fotos_activas.get("PACK")
    bytes_invol_actual = st.session_state.fotos_activas.get("INVOLUCRADO")
    bytes_tolva_actual = st.session_state.fotos_activas.get("TOLVA")
    bytes_otros_actual = st.session_state.fotos_activas.get("OTROS")

    cabecera_pdf_maestra = {
        "fecha": str(st.session_state.fec_val),
        "contenedor": st.session_state.cont_val,
        "payload": float(st.session_state.pay_val),
        "pi": st.session_state.pi_val,
        "booking": st.session_state.bk_val,
        "cliente": st.session_state.cli_val,
        "destino": st.session_state.dest_val
    }
    
    resumen_pdf_maestro = {
        "total_bultos": tot_b_gral,
        "peso_total": peso_tot_gral,
        "promedio_global": prom_global,
        "promedio_saco": prom_saco_real,
        "promedio_caja": prom_caja_real,
        "es_mixto": es_carga_mixta,
        "tipo_envase_display": envase_display,
        "peso_a_favor": peso_a_favor,
        "peso_block_planta": peso_block_planta,
        "porcentaje_plus_planta": plus_planta,
        "tipo_envase": envase_display,
        "tara_descuento": tara_saco_real,
        "bloques_x_bulto": 2,
        "peso_wincha": peso_wincha_num,
        "peso_saco_wincha": val_prom_saco_wincha,
        "peso_caja_wincha": val_prom_caja_wincha,
        "peso_block_wincha": val_peso_block_wincha
    }

    pdf_dossier_bytes_cache = None
    if st.session_state.cont_val:
        try:
            pdf_dossier_bytes_cache = generar_dossier_unificado(
                cabecera_pdf_maestra,
                df_lotes_global,
                df_pres_global,
                st.session_state.df_congelado_edit,
                presentaciones_data_global,
                resumen_pdf_maestro,
                bytes_ir_actual,
                bytes_temp_actual,
                bytes_pack_actual,
                bytes_invol_actual,
                bytes_tolva_actual,
                bytes_otros_actual
            ).getvalue()
        except Exception:
            pdf_dossier_bytes_cache = None

    if c_btn_c2 is not None and st.session_state.cont_val and pdf_dossier_bytes_cache:
        with c_btn_c2:
            st.download_button(
                label=f"📦 Descargar Reporte ({st.session_state.cont_val})",
                data=pdf_dossier_bytes_cache,
                file_name=f"Reporte_Embarque_{st.session_state.cont_val}.pdf",
                mime="application/pdf",
                use_container_width=True
            )

    tab_estiba_lotes, tab_estiba_pres, tab_placa_tunel, tab_pesos, tab_adjuntos = st.tabs([
        "📅 1. Plano Estiba (Lotes)",
        "📦 2. Plano Estiba (Presentaciones)",
        "❄️ 3. Placas / Túnel / IQF",
        "⚖️ 4. Control de Pesos (Balanza)",
        "📸 5. Panel Documental (IR, Temp, Packing, Tolva & Otros)"
    ])

    with tab_estiba_lotes:
        st.markdown("#### Configuración de Filas y Capacidad")
        
        c_top1, c_top2 = st.columns([1.5, 3])
        with c_top1:
            st.session_state.nfil_val = int(st.number_input("Total Filas del Contenedor:", min_value=10, max_value=30, value=int(st.session_state.nfil_val), key=f"nfil_{v}"))
        
        default_idx_m = 1 if st.session_state.get("modalidad_cap_selector") == "Digitar Cada Fila Manualmente (Sacos/Cajas)" else 0
        with c_top2:
            modo_cap_fila = st.radio(
                "Modalidad de Capacidad por Fila:",
                ["Modo Estándar (Fila 1, Centro y Puerta)", "Digitar Cada Fila Manualmente (Sacos/Cajas)"],
                index=default_idx_m,
                horizontal=True,
                key=f"m_cap_fila_{v}"
            )

        if modo_cap_fila == "Modo Estándar (Fila 1, Centro y Puerta)":
            cf1, cf2, cf3, cf4 = st.columns(4)
            with cf1:
                st.session_state.capg_val = int(st.number_input("Capacidad Estándar Fila:", min_value=20, max_value=120, value=int(st.session_state.capg_val), key=f"capg_{v}"))
            with cf2:
                st.session_state.capf1_val = int(st.number_input("Capacidad Fila 1:", min_value=20, max_value=120, value=int(st.session_state.capf1_val), key=f"capf1_{v}"))
            with cf3:
                st.session_state.capfu_val = int(st.number_input(f"Capacidad Fila {target_nfil}:", min_value=20, max_value=120, value=int(st.session_state.capfu_val), key=f"capfu_{v}"))
            with cf4:
                st.session_state.wstd_val = float(st.number_input("Peso Estándar Bulto (kg):", value=float(st.session_state.wstd_val), step=0.1, key=f"wstd_{v}"))
            
            for i in range(target_nfil):
                if i == 0:
                    st.session_state.caps_filas_override[i] = int(st.session_state.capf1_val)
                elif i == target_nfil - 1:
                    st.session_state.caps_filas_override[i] = int(st.session_state.capfu_val)
                else:
                    st.session_state.caps_filas_override[i] = int(st.session_state.capg_val)
        
        else:
            st.info("✍️ **Modo Manual Batch:** Digita directamente los bultos por fila. Al finalizar, presiona el botón verde para confirmar.")
            
            with st.form(f"form_filas_manuales_{v}"):
                c_pstd, _ = st.columns([2, 2])
                with c_pstd:
                    w_man_tmp = st.number_input("Peso Estándar Bulto (kg):", value=float(st.session_state.wstd_val), step=0.1)

                cols_per_row = 6
                grid_cols_f = st.columns(cols_per_row)
                nuevos_valores_buffer = []

                for f_i in range(target_nfil):
                    with grid_cols_f[f_i % cols_per_row]:
                        val_actual_f = int(st.session_state.caps_filas_override[f_i]) if f_i < len(st.session_state.caps_filas_override) else 75
                        v_inp = st.number_input(
                            f"Fila {f_i + 1}:", 
                            min_value=0, 
                            max_value=150, 
                            value=val_actual_f, 
                            step=1, 
                            key=f"manual_f_inp_{f_i}_{v}"
                        )
                        nuevos_valores_buffer.append(int(v_inp))
                
                btn_aplicar_filas = st.form_submit_button(
                    "🔄 Confirmar y Aplicar Capacidades de Filas", 
                    type="primary", 
                    use_container_width=True
                )

                if btn_aplicar_filas:
                    st.session_state.wstd_val = float(w_man_tmp)
                    st.session_state.caps_filas_override = nuevos_valores_buffer
                    st.session_state["modalidad_cap_selector"] = "Digitar Cada Fila Manualmente (Sacos/Cajas)"
                    st.success("✅ ¡Capacidades de filas actualizadas y aplicadas correctamente!")
                    st.rerun()

        with st.expander("⚡ Asignación Rápida por Rangos de Filas (Ej: Fila 2 a 14 = 63, Fila 15 a 19 = 78)", expanded=False):
            cr1, cr2, cr3, cr4 = st.columns([1.5, 1.5, 2, 2])
            with cr1:
                r_ini = st.number_input("Desde Fila:", min_value=1, max_value=target_nfil, value=1, key=f"r_ini_{v}")
            with cr2:
                r_fin = st.number_input("Hasta Fila:", min_value=1, max_value=target_nfil, value=target_nfil, key=f"r_fin_{v}")
            with cr3:
                r_cant = st.number_input("Cantidad Bultos por Fila:", min_value=0, max_value=150, value=63, key=f"r_cant_{v}")
            with cr4:
                st.markdown("<br/>", unsafe_allow_html=True)
                if st.button("Aplicar Rango a Filas", use_container_width=True, key=f"btn_rango_{v}"):
                    if r_ini <= r_fin:
                        for idx_f in range(int(r_ini) - 1, int(r_fin)):
                            st.session_state.caps_filas_override[idx_f] = int(r_cant)
                        st.session_state["modalidad_cap_selector"] = "Digitar Cada Fila Manualmente (Sacos/Cajas)"
                        st.success(f"Filas de {r_ini} a {r_fin} fijadas en {r_cant} bultos.")
                        st.rerun()
                    else:
                        st.error("La fila inicial debe ser menor o igual a la final.")

        st.markdown("---")
        n_lotes = st.number_input("Cantidad de Lotes:", min_value=1, max_value=100, value=max(len(st.session_state.lotes_items), 1), key=f"nlot_c_{v}")
        while len(st.session_state.lotes_items) < n_lotes:
            st.session_state.lotes_items.append({"fecha": date.today(), "lote": generar_lote_juliano(date.today()), "bultos": 0})
        while len(st.session_state.lotes_items) > n_lotes:
            st.session_state.lotes_items.pop()

        lista_lotes_calc = []
        with st.container(height=350):
            cols_l = st.columns(min(int(n_lotes), 4))
            for i in range(int(n_lotes)):
                col_target = cols_l[i % 4]
                item_l = st.session_state.lotes_items[i]
                with col_target:
                    fl = st.date_input(f"Fecha {i+1}:", value=item_l["fecha"], key=f"fl_{i}_{v}")
                    if fl != item_l["fecha"]:
                        item_l["fecha"] = fl
                        item_l["lote"] = generar_lote_juliano(fl)
                        st.session_state[f"cl_{i}_{v}"] = item_l["lote"]

                    lot_txt = st.text_input(f"Lote {i+1}:", value=item_l["lote"], key=f"cl_{i}_{v}").strip().upper()
                    bl = st.number_input(f"Bultos {i+1}:", min_value=0, value=int(item_l["bultos"]), step=10, key=f"bl_{i}_{v}")

                    item_l["fecha"] = fl
                    item_l["lote"] = lot_txt
                    item_l["bultos"] = int(bl)
                    lista_lotes_calc.append({"idx": i + 1, "fecha_txt": fl.strftime('%d/%m/%Y'), "lote_txt": lot_txt, "cantidad": int(bl)})

        st.markdown("##### 📊 Plano de Distribución Calculado (Lotes)")
        st.dataframe(
            df_lotes_global,
            hide_index=True,
            use_container_width=True,
            height=320
        )

        tot_b_cargados = sum(caps_reales_actuales)
        tot_tm_cargados_real = sum(pesos_totales_por_fila) if sum(p['cantidad'] for p in lista_pres_mem) > 0 else (tot_b_cargados * float(st.session_state.wstd_val)) / 1000.0

        m1, m2 = st.columns(2)
        m1.metric("Total Bultos Cargados (Lotes)", f"{tot_b_cargados:,} bultos")
        m1_tm = f"{tot_tm_cargados_real:.3f} TM"
        m2.metric("Tonelaje Total Real", m1_tm)

    with tab_estiba_pres:
        st.markdown("#### Presentaciones a Embarcar (Hasta 8 según la hoja)")
        st.caption("Configura el kilaje unitario exacto por presentación (ej. 10 kg para Botones/Cajas, 20 kg para Sacos).")

        np_m = st.number_input("Número de Presentaciones:", min_value=1, max_value=8, value=max(len(st.session_state.pres_items), 1), key=f"npres_c_{v}")
        while len(st.session_state.pres_items) < np_m:
            st.session_state.pres_items.append({"nombre": LISTA_PRESENTACIONES_FRIGOSA[0], "bultos": 0, "peso": 20.0})
        while len(st.session_state.pres_items) > np_m:
            st.session_state.pres_items.pop()

        cols_p = st.columns(min(int(np_m), 4))
        for i in range(int(np_m)):
            col_target_p = cols_p[i % 4]
            p_item = st.session_state.pres_items[i]
            with col_target_p:
                st.markdown(f"**Presentación {i+1}**")
                idx_p_sel = LISTA_PRESENTACIONES_FRIGOSA.index(p_item["nombre"]) if p_item["nombre"] in LISTA_PRESENTACIONES_FRIGOSA else 0
                sel_nom = st.selectbox(f"Corte {i+1}:", LISTA_PRESENTACIONES_FRIGOSA, index=idx_p_sel, key=f"sp_{i}_{v}")
                
                peso_default_sug = obtener_peso_sugerido_presentacion(sel_nom)
                val_peso_actual = float(p_item.get("peso", peso_default_sug))
                if p_item.get("nombre") != sel_nom:
                    val_peso_actual = peso_default_sug

                cant_b = st.number_input(f"Bultos {i+1}:", min_value=0, value=int(p_item["bultos"]), step=10, key=f"bp_{i}_{v}")
                p_peso = st.number_input(f"Peso Unit (kg) {i+1}:", min_value=1.0, max_value=50.0, value=val_peso_actual, step=0.5, key=f"w_pres_{i}_{v}")

                p_item["nombre"] = sel_nom
                p_item["bultos"] = int(cant_b)
                p_item["peso"] = float(p_peso)

        st.dataframe(df_pres_global, hide_index=True, use_container_width=True, height=280)

        st.markdown("---")
        try:
            pdf_pres_solo_bytes = generar_pdf_estiba_presentaciones_solo(
                cabecera_pdf_maestra, 
                df_pres_global, 
                df_lotes=df_lotes_global, 
                foto_pack_bytes=bytes_pack_actual
            )
            st.download_button(
                label="📑 Descargar Plan de Carga Previo (Presentaciones, Lotes y Packing List) - PDF",
                data=pdf_pres_solo_bytes,
                file_name=f"Plan_Carga_Previo_{st.session_state.cont_val or 'Contenedor'}.pdf",
                mime="application/pdf",
                use_container_width=True
            )
        except Exception as e_pres_pdf:
            st.caption(f"Nota en generación de PDF de presentaciones: {e_pres_pdf}")

    # =========================================================================
    # TAB 3: PLACAS / TÚNEL / IQF (SIN REINICIO AUTOMÁTICO A PLACAS)
    # =========================================================================
    with tab_placa_tunel:
        st.markdown("#### Configuración de Sistema de Congelación")
        num_filas_actual = len(caps_reales_actuales)

        opciones_modo_cong = [
            "Solo Placas (100% de la carga)", 
            "Solo Túnel (100% de la carga)", 
            "Mixto (Ingreso Manual Fila por Fila)"
        ]

        def on_change_radio_congelado():
            nuevo_modo = st.session_state.get(f"rad_cong_{v}")
            st.session_state.modo_cong_val = nuevo_modo
            if nuevo_modo == "Solo Placas (100% de la carga)":
                df_temp = st.session_state.df_congelado_edit.copy()
                for idx in range(num_filas_actual):
                    cap_f = caps_reales_actuales[idx]
                    tm_f_sist = pesos_totales_por_fila[idx] if idx < len(pesos_totales_por_fila) else round((cap_f * float(st.session_state.wstd_val)) / 1000.0, 4)
                    df_temp.at[idx, "PLACAS"] = cap_f
                    df_temp.at[idx, "TUNEL"] = 0
                    df_temp.at[idx, "IQF"] = 0
                    df_temp.at[idx, "TOTAL"] = cap_f
                    df_temp.at[idx, "TM"] = round(tm_f_sist, 4)
                st.session_state.df_congelado_edit = df_temp
            elif nuevo_modo == "Solo Túnel (100% de la carga)":
                df_temp = st.session_state.df_congelado_edit.copy()
                for idx in range(num_filas_actual):
                    cap_f = caps_reales_actuales[idx]
                    tm_f_sist = pesos_totales_por_fila[idx] if idx < len(pesos_totales_por_fila) else round((cap_f * float(st.session_state.wstd_val)) / 1000.0, 4)
                    df_temp.at[idx, "PLACAS"] = 0
                    df_temp.at[idx, "TUNEL"] = cap_f
                    df_temp.at[idx, "IQF"] = 0
                    df_temp.at[idx, "TOTAL"] = cap_f
                    df_temp.at[idx, "TM"] = round(tm_f_sist, 4)
                st.session_state.df_congelado_edit = df_temp

        idx_radio_cong = opciones_modo_cong.index(st.session_state.modo_cong_val) if st.session_state.modo_cong_val in opciones_modo_cong else None

        modo_cong_opc = st.radio(
            "Carga predominante:",
            opciones_modo_cong,
            index=idx_radio_cong,
            horizontal=True,
            key=f"rad_cong_{v}",
            on_change=on_change_radio_congelado
        )

        df_editor_source = st.session_state.df_congelado_edit.copy()

        if modo_cong_opc is None:
            st.info("ℹ️ Seleccione la modalidad de congelado: **Solo Placas**, **Solo Túnel** o **Mixto**.")
            st.dataframe(
                df_editor_source,
                hide_index=True,
                use_container_width=True,
                height=320
            )
        elif modo_cong_opc == "Solo Placas (100% de la carga)":
            st.dataframe(
                df_editor_source,
                hide_index=True,
                use_container_width=True,
                height=320
            )
        elif modo_cong_opc == "Solo Túnel (100% de la carga)":
            st.dataframe(
                df_editor_source,
                hide_index=True,
                use_container_width=True,
                height=320
            )
        else:
            st.info("✍️ **Modo Mixto Activo:** Digita directamente las cantidades de Placas, Túnel e IQF fila por fila. Al finalizar, presiona el botón **'🔄 Confirmar y Calcular Distribución Mixta'** para consolidar los totales.")

            with st.form("form_mixto_congelado"):
                df_grid_ingreso = st.data_editor(
                    df_editor_source,
                    disabled=["N° FILA", "TM", "TOTAL"],
                    hide_index=True,
                    use_container_width=True,
                    height=320,
                    key=f"grid_cong_batch_{v}_{num_filas_actual}"
                )
                
                btn_actualizar_mixto = st.form_submit_button(
                    "🔄 Confirmar y Calcular Distribución Mixta",
                    type="primary",
                    use_container_width=True
                )

                if btn_actualizar_mixto:
                    df_grid_ingreso["TOTAL"] = df_grid_ingreso["PLACAS"] + df_grid_ingreso["TUNEL"] + df_grid_ingreso["IQF"]
                    df_grid_ingreso["TM"] = round((df_grid_ingreso["TOTAL"] * float(st.session_state.wstd_val)) / 1000.0, 4)
                    st.session_state.df_congelado_edit = df_grid_ingreso
                    st.session_state.modo_cong_val = "Mixto (Ingreso Manual Fila por Fila)"
                    st.success("✅ ¡Distribución mixta consolidada y guardada correctamente!")
                    st.rerun()

        df_congelado_resultado = st.session_state.df_congelado_edit
        tot_placas_sum = int(df_congelado_resultado["PLACAS"].sum())
        tot_tunel_sum = int(df_congelado_resultado["TUNEL"].sum())
        tot_iqf_sum = int(df_congelado_resultado["IQF"].sum())

        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Total Placas", f"{tot_placas_sum:,} b")
        s2.metric("Total Túnel", f"{tot_tunel_sum:,} b")
        s3.metric("Total IQF", f"{tot_iqf_sum:,} b")
        s4.metric("Total Congelado", f"{tot_placas_sum + tot_tunel_sum + tot_iqf_sum:,} b")

    # ------------------ TAB 4: CONTROL DE PESOS (BALANZA / WINCHA OFICIAL AT) ------------------
    with tab_pesos:
        st.markdown("#### 1. Muestreo de Control de Pesos en Balanza")
        cols_w = st.columns(max(len(lista_pres_mem), 1))

        for i, col in enumerate(cols_w):
            with col:
                nom_completo = lista_pres_mem[i]['nombre'].strip()
                st.markdown(f"**{nom_completo}**")
                val_mem = st.session_state.txt_pesos_mem.get(str(i), "20.00, 20.05, 19.98")
                txt_p = st.text_area(f"Pesos balanza ({i+1}):", value=val_mem, height=90, key=f"pw_box_{i}_{v}")
                st.session_state.txt_pesos_mem[str(i)] = txt_p

        if peso_a_favor < 0:
            estilo_box = "background-color: #FED7D7; border: 1px solid #E53E3E; padding: 12px; border-radius: 8px; color: #9B2C2C;"
            label_margen = f"🚨 Margen en Contra (Exceso de Payload): {abs(peso_a_favor):,.2f} kg"
        elif peso_a_favor <= 500:
            estilo_box = "background-color: #EBF8FF; border: 1px solid #3182CE; padding: 12px; border-radius: 8px; color: #2B6CB0;"
            label_margen = f"ℹ️ Margen al Límite del Payload: {peso_a_favor:,.2f} kg"
        else:
            estilo_box = "background-color: #C6F6D5; border: 1px solid #38A169; padding: 12px; border-radius: 8px; color: #22543D;"
            label_margen = f"✅ Margen a Favor Holgado: {peso_a_favor:,.2f} kg"

        st.markdown(f"<div style='{estilo_box} font-weight: bold; margin-bottom: 12px;'>{label_margen}</div>", unsafe_allow_html=True)

        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Bultos Totales", f"{tot_b_gral:,}")
        r2.metric("Promedio Global (Muestreo)", f"{prom_global:.3f} kg")
        r3.metric("Peso Bruto Estimado", f"{peso_tot_gral:,.2f} kg")
        r4.metric("Margen Restante", f"{peso_a_favor:,.2f} kg")

        st.markdown("---")
        st.markdown("#### ⚖️ 2. Control de Balanza / Wincha Oficial (Columna AT)")
        st.caption("Ingresa el peso bruto final de balanza / wincha de plataforma. Se respaldará en la columna AT y contrastará con el muestreo.")

        col_w1, col_w2, col_w3 = st.columns(3)
        with col_w1:
            val_wincha_input = st.number_input(
                "Peso Bruto Balanza / Wincha (kg):",
                min_value=0.0,
                max_value=35000.0,
                value=float(st.session_state.pesos_wincha_val),
                step=5.0,
                format="%.2f",
                key=f"wincha_input_{v}"
            )
            st.session_state.pesos_wincha_val = val_wincha_input

        with col_w2:
            if es_carga_mixta:
                st.metric("Prom. Saco / Caja (Wincha)", f"{val_prom_saco_wincha:.3f} k / {val_prom_caja_wincha:.3f} k")
            elif bultos_cajas > 0 and bultos_sacos == 0:
                st.metric("Prom. Caja (Wincha)", f"{val_prom_caja_wincha:.3f} kg")
            else:
                st.metric("Prom. Saco (Wincha)", f"{val_prom_saco_wincha:.3f} kg")

        with col_w3:
            st.metric("Peso Block Real (Wincha)", f"{val_peso_block_wincha:.3f} kg")

        st.markdown("---")
        st.markdown("#### ⚙️ 3. Liquidación Técnica del Muestreo (Block, Tara y Plus)")
        st.caption("Visibilidad interna de supervisión: El plus y el peso block se controlan aquí y se respaldan en Sheets, pero se omiten del PDF.")

        col_cfg1, col_cfg2, col_cfg3 = st.columns(3)
        with col_cfg1:
            idx_env = 0 if st.session_state.tipo_envase_val == "Saco" else 1
            env_sel = st.selectbox("Envase Empleado:", ["Saco", "Caja"], index=idx_env, key=f"env_sel_{v}")
            st.session_state.tipo_envase_val = env_sel
            tara_sugerida = 0.15 if env_sel == "Saco" else 0.59
            bloques_sugeridos = 2 if env_sel == "Saco" else 1

        with col_cfg2:
            st.session_state.tara_insumos_val = st.number_input(
                f"Tara / Insumos ({env_sel} en kg):",
                min_value=0.0,
                max_value=2.0,
                value=tara_sugerida,
                step=0.01,
                format="%.2f",
                key=f"tara_inp_{v}"
            )

        with col_cfg3:
            st.session_state.bloques_bulto_val = st.selectbox(
                f"Bloques por {env_sel}:",
                [1, 2, 4],
                index=[1, 2, 4].index(bloques_sugeridos),
                key=f"blq_inp_{v}"
            )

        t_d = float(st.session_state.tara_insumos_val)
        n_b = int(st.session_state.bloques_bulto_val)
        
        if prom_global > t_d and n_b > 0:
            p_block_disp = (prom_global - t_d) / float(n_b)
            p_plus_disp = ((p_block_disp - 10.0) / 10.0) * 100.0
        else:
            p_block_disp = 0.0
            p_plus_disp = 0.0

        m_res1, m_res2, m_res3 = st.columns(3)
        m_res1.metric(f"Promedio {env_sel} (Muestreo)", f"{prom_global:.3f} kg")
        m_res2.metric("⚖️ Peso Block Neto (Muestreo)", f"{p_block_disp:.3f} kg")
        m_res3.metric("📈 Plus Real (%)", f"{p_plus_disp:+.2f} %", help="Control interno exclusivo de supervisión (no figura en el PDF final)")

        st.markdown("---")
        try:
            pdf_pesos_bytes = generar_pdf_pesos_solos(cabecera_pdf_maestra, presentaciones_data_global, resumen_pdf_maestro)
            st.download_button(
                "📄 Descargar Reporte de Control de Pesos y Balanza (Sin Plus)",
                data=pdf_pesos_bytes,
                file_name=f"Pesos_{st.session_state.cont_val}.pdf",
                mime="application/pdf",
                use_container_width=True
            )
        except Exception as e_pesos:
            st.caption(f"Generando reporte de pesos: {e_pesos}")

    # ------------------ TAB 5: PANEL DOCUMENTAL (6 ARCHIVOS PDF/IMAGEN) ------------------
    with tab_adjuntos:
        st.markdown("#### 📸 Panel Documental del Contenedor (Respaldado en Sheets)")
        st.caption("Sube los documentos de inspección, temperatura, packing, wincha de tolva y otros anexos (PDF o Imagen).")

        c_f1, c_f2 = st.columns(2)
        with c_f1:
            st.markdown("##### 📄 1. Reporte de Inspección (IR / EIR)")
            foto_ir = st.file_uploader("Subir / Reemplazar Reporte IR (PDF o Imagen):", type=["pdf", "jpg", "jpeg", "png"], key=f"up_ir_{v}")
            if foto_ir:
                raw_bytes = foto_ir.getvalue()
                if foto_ir.name.lower().endswith(".pdf") or raw_bytes.startswith(b'%PDF'):
                    st.session_state.fotos_activas["IR"] = raw_bytes
                    st.success(f"📄 Archivo PDF cargado: **{foto_ir.name}**")
                else:
                    b_opt = optimizar_bytes_imagen(raw_bytes)
                    st.session_state.fotos_activas["IR"] = b_opt
                    st.image(b_opt, caption="Foto IR Cargada", use_container_width=True)
            elif st.session_state.fotos_activas.get("IR"):
                b_ir_exist = st.session_state.fotos_activas["IR"]
                if isinstance(b_ir_exist, (bytes, bytearray)) and b_ir_exist.startswith(b'%PDF'):
                    st.success("📄 **Documento PDF del IR activo.**")
                    st.download_button("👁️ Descargar IR (PDF)", data=b_ir_exist, file_name=f"IR_{st.session_state.cont_val or 'Contenedor'}.pdf", mime="application/pdf", use_container_width=True)
                else:
                    st.image(b_ir_exist, caption="Foto IR Activa", use_container_width=True)
                if st.button("🗑️ Quitar Documento IR", key=f"del_ir_{v}"):
                    st.session_state.fotos_activas["IR"] = None
                    if st.session_state.cont_val.strip():
                        eliminar_foto_de_sheets(get_gspread_client, st.session_state.cont_val.strip().upper(), "IR")
                    st.success("Reporte IR eliminado.")
                    st.rerun()

        with c_f2:
            st.markdown("##### ❄️ 2. Foto de Temperatura (Termoking)")
            foto_temp = st.file_uploader("Subir / Reemplazar foto Termoking:", type=["jpg", "jpeg", "png"], key=f"up_temp_{v}")
            if foto_temp:
                b_opt_t = optimizar_bytes_imagen(foto_temp.getvalue())
                st.session_state.fotos_activas["TEMP"] = b_opt_t
                st.image(b_opt_t, caption="Display Termoking Cargado", use_container_width=True)
            elif st.session_state.fotos_activas.get("TEMP"):
                st.image(st.session_state.fotos_activas["TEMP"], caption="Display Termoking Activo", use_container_width=True)
                if st.button("🗑️ Quitar Foto Temp", key=f"del_temp_{v}"):
                    st.session_state.fotos_activas["TEMP"] = None
                    if st.session_state.cont_val.strip():
                        eliminar_foto_de_sheets(get_gspread_client, st.session_state.cont_val.strip().upper(), "TEMP")
                    st.success("Foto de temperatura eliminada.")
                    st.rerun()

        st.markdown("---")
        c_f3, c_f4 = st.columns(2)
        with c_f3:
            st.markdown("##### 📋 3. Lista de Empaque / Packing List (PDF o Imagen)")
            foto_pack = st.file_uploader("Subir / Reemplazar Packing List (PDF o Imagen):", type=["pdf", "jpg", "jpeg", "png"], key=f"up_pack_{v}")
            if foto_pack:
                raw_bytes_p = foto_pack.getvalue()
                if foto_pack.name.lower().endswith(".pdf") or raw_bytes_p.startswith(b'%PDF'):
                    st.session_state.fotos_activas["PACK"] = raw_bytes_p
                    st.success(f"📄 Archivo PDF cargado: **{foto_pack.name}**")
                else:
                    b_opt_p = optimizar_bytes_imagen(raw_bytes_p)
                    st.session_state.fotos_activas["PACK"] = b_opt_p
                    st.image(b_opt_p, caption="Packing List Cargado", use_container_width=True)
            elif st.session_state.fotos_activas.get("PACK"):
                b_pack_exist = st.session_state.fotos_activas["PACK"]
                if isinstance(b_pack_exist, (bytes, bytearray)) and b_pack_exist.startswith(b'%PDF'):
                    st.success("📄 **Documento PDF del Packing List activo.**")
                    st.download_button("👁️ Descargar Packing List (PDF)", data=b_pack_exist, file_name=f"PackingList_{st.session_state.cont_val or 'Contenedor'}.pdf", mime="application/pdf", use_container_width=True)
                else:
                    st.image(b_pack_exist, caption="Packing List Activo", use_container_width=True)
                if st.button("🗑️ Quitar Packing List", key=f"del_pack_{v}"):
                    st.session_state.fotos_activas["PACK"] = None
                    if st.session_state.cont_val.strip():
                        eliminar_foto_de_sheets(get_gspread_client, st.session_state.cont_val.strip().upper(), "PACK")
                    st.success("Foto de packing list eliminada.")
                    st.rerun()

        with c_f4:
            st.markdown("##### 👤 4. Foto de Involucrado / Supervisor en Planta")
            foto_invol = st.file_uploader("Subir / Reemplazar foto Involucrado:", type=["jpg", "jpeg", "png"], key=f"up_invol_{v}")
            if foto_invol:
                b_opt_i = optimizar_bytes_imagen(foto_invol.getvalue())
                st.session_state.fotos_activas["INVOLUCRADO"] = b_opt_i
                st.image(b_opt_i, caption="Foto Involucrado Cargada", use_container_width=True)
            elif st.session_state.fotos_activas.get("INVOLUCRADO"):
                st.image(st.session_state.fotos_activas["INVOLUCRADO"], caption="Foto Involucrado Activa", use_container_width=True)
                if st.button("🗑️ Quitar Foto Involucrado", key=f"del_invol_{v}"):
                    st.session_state.fotos_activas["INVOLUCRADO"] = None
                    if st.session_state.cont_val.strip():
                        eliminar_foto_de_sheets(get_gspread_client, st.session_state.cont_val.strip().upper(), "INVOLUCRADO")
                    st.success("Foto de involucrado eliminada.")
                    st.rerun()

        st.markdown("---")
        c_f5, c_f6 = st.columns(2)
        with c_f5:
            st.markdown("##### ⚖️ 5. Wincha de Pesaje de Tolva (PDF o Imagen)")
            foto_tolva = st.file_uploader("Subir / Reemplazar Wincha de Tolva (PDF o Imagen):", type=["pdf", "jpg", "jpeg", "png"], key=f"up_tolva_{v}")
            if foto_tolva:
                raw_bytes_t = foto_tolva.getvalue()
                if foto_tolva.name.lower().endswith(".pdf") or raw_bytes_t.startswith(b'%PDF'):
                    st.session_state.fotos_activas["TOLVA"] = raw_bytes_t
                    st.success(f"📄 Archivo PDF cargado: **{foto_tolva.name}**")
                else:
                    b_opt_tl = optimizar_bytes_imagen(raw_bytes_t)
                    st.session_state.fotos_activas["TOLVA"] = b_opt_tl
                    st.image(b_opt_tl, caption="Wincha de Tolva Cargada", use_container_width=True)
            elif st.session_state.fotos_activas.get("TOLVA"):
                b_tolva_exist = st.session_state.fotos_activas["TOLVA"]
                if isinstance(b_tolva_exist, (bytes, bytearray)) and b_tolva_exist.startswith(b'%PDF'):
                    st.success("📄 **Documento PDF de Tolva activo.**")
                    st.download_button("👁️ Descargar Wincha Tolva (PDF)", data=b_tolva_exist, file_name=f"WinchaTolva_{st.session_state.cont_val or 'Contenedor'}.pdf", mime="application/pdf", use_container_width=True)
                else:
                    st.image(b_tolva_exist, caption="Wincha de Tolva Activa", use_container_width=True)
                if st.button("🗑️ Quitar Wincha de Tolva", key=f"del_tolva_{v}"):
                    st.session_state.fotos_activas["TOLVA"] = None
                    if st.session_state.cont_val.strip():
                        eliminar_foto_de_sheets(get_gspread_client, st.session_state.cont_val.strip().upper(), "TOLVA")
                    st.success("Documento de Tolva eliminado.")
                    st.rerun()

        with c_f6:
            st.markdown("##### 📁 6. Otros Documentos / Anexos (PDF o Imagen)")
            foto_otros = st.file_uploader("Subir / Reemplazar Otros Documentos (PDF o Imagen):", type=["pdf", "jpg", "jpeg", "png"], key=f"up_otros_{v}")
            if foto_otros:
                raw_bytes_o = foto_otros.getvalue()
                if foto_otros.name.lower().endswith(".pdf") or raw_bytes_o.startswith(b'%PDF'):
                    st.session_state.fotos_activas["OTROS"] = raw_bytes_o
                    st.success(f"📄 Archivo PDF cargado: **{foto_otros.name}**")
                else:
                    b_opt_o = optimizar_bytes_imagen(raw_bytes_o)
                    st.session_state.fotos_activas["OTROS"] = b_opt_o
                    st.image(b_opt_o, caption="Documento Anexo Cargado", use_container_width=True)
            elif st.session_state.fotos_activas.get("OTROS"):
                b_otros_exist = st.session_state.fotos_activas["OTROS"]
                if isinstance(b_otros_exist, (bytes, bytearray)) and b_otros_exist.startswith(b'%PDF'):
                    st.success("📄 **Documento PDF de Anexos activo.**")
                    st.download_button("👁️ Descargar Otros Anexos (PDF)", data=b_otros_exist, file_name=f"OtrosAnexos_{st.session_state.cont_val or 'Contenedor'}.pdf", mime="application/pdf", use_container_width=True)
                else:
                    st.image(b_otros_exist, caption="Otros Anexos Activo", use_container_width=True)
                if st.button("🗑️ Quitar Otros Documentos", key=f"del_otros_{v}"):
                    st.session_state.fotos_activas["OTROS"] = None
                    if st.session_state.cont_val.strip():
                        eliminar_foto_de_sheets(get_gspread_client, st.session_state.cont_val.strip().upper(), "OTROS")
                    st.success("Documento Anexo eliminado.")
                    st.rerun()

    st.markdown("---")
    btn_label = f"💾 Guardar / Actualizar Información de {st.session_state.cont_val or 'Contenedor'} en Sheets"
    if st.button(btn_label, type="primary", use_container_width=True):
        if not st.session_state.cont_val.strip():
            st.warning("⚠️ Debe ingresar el N° de Contenedor antes de guardar.")
        else:
            try:
                num_c_guardar = st.session_state.cont_val.strip().upper()
                db_c_guardar = st.session_state.fotos_activas

                with st.spinner("Guardando archivos y fotos en la base de datos..."):
                    if db_c_guardar.get("IR"):
                        guardar_foto_en_sheets(get_gspread_client, num_c_guardar, "IR", db_c_guardar["IR"])
                    if db_c_guardar.get("TEMP"):
                        guardar_foto_en_sheets(get_gspread_client, num_c_guardar, "TEMP", db_c_guardar["TEMP"])
                    if db_c_guardar.get("PACK"):
                        guardar_foto_en_sheets(get_gspread_client, num_c_guardar, "PACK", db_c_guardar["PACK"])
                    if db_c_guardar.get("INVOLUCRADO"):
                        guardar_foto_en_sheets(get_gspread_client, num_c_guardar, "INVOLUCRADO", db_c_guardar["INVOLUCRADO"])
                    if db_c_guardar.get("TOLVA"):
                        guardar_foto_en_sheets(get_gspread_client, num_c_guardar, "TOLVA", db_c_guardar["TOLVA"])
                    if db_c_guardar.get("OTROS"):
                        guardar_foto_en_sheets(get_gspread_client, num_c_guardar, "OTROS", db_c_guardar["OTROS"])

                pres_cols = []
                for idx in range(8):
                    if idx < len(lista_pres_mem):
                        pres_cols.extend([lista_pres_mem[idx]["nombre"], int(lista_pres_mem[idx]["cantidad"])])
                    else:
                        pres_cols.extend(["", ""])

                detalle_lotes_str = " | ".join([f"{l['lote_txt']} ({l['fecha_txt']}): {l['cantidad']}b" for l in lista_lotes_mem if l['cantidad'] > 0])

                serial_pesos = []
                for k_p, v_p in st.session_state.txt_pesos_mem.items():
                    clean_v = v_p.replace("\n", " ").strip()
                    if clean_v:
                        serial_pesos.append(f"{k_p}::{clean_v}")
                detalle_pesos_str = " ;; ".join(serial_pesos)

                link_ir_final = "REGISTRADO_EN_SHEETS" if db_c_guardar.get("IR") else ""
                link_temp_final = "REGISTRADO_EN_SHEETS" if db_c_guardar.get("TEMP") else ""
                link_pack_final = "REGISTRADO_EN_SHEETS" if db_c_guardar.get("PACK") else ""
                link_invol_final = "REGISTRADO_EN_SHEETS" if db_c_guardar.get("INVOLUCRADO") else ""
                link_tolva_final = "REGISTRADO_EN_SHEETS" if db_c_guardar.get("TOLVA") else ""
                link_otros_final = "REGISTRADO_EN_SHEETS" if db_c_guardar.get("OTROS") else ""

                val_prom_saco_planta = round(prom_saco_real if bultos_sacos > 0 else prom_global, 3)
                val_block_planta = round(peso_block_planta, 3)
                val_plus_planta = round(plus_planta, 2)

                id_embarque_final = st.session_state.emb_id if st.session_state.emb_id else f"EMB-{datetime.now().strftime('%y%m%d%H%M%S')}"

                serial_caps_filas_ax = ",".join([str(int(x)) for x in caps_reales_actuales])

                # Seriales o totales para columnas BB, BC, BD
                df_cong_save = st.session_state.df_congelado_edit
                if st.session_state.modo_cong_val == "Mixto (Ingreso Manual Fila por Fila)":
                    serial_placas_bb = ",".join([str(int(x)) for x in df_cong_save["PLACAS"]])
                    serial_tunel_bc = ",".join([str(int(x)) for x in df_cong_save["TUNEL"]])
                    serial_iqf_bd = ",".join([str(int(x)) for x in df_cong_save["IQF"]])
                elif st.session_state.modo_cong_val == "Solo Placas (100% de la carga)":
                    serial_placas_bb = int(tot_placas_sum)
                    serial_tunel_bc = 0
                    serial_iqf_bd = 0
                elif st.session_state.modo_cong_val == "Solo Túnel (100% de la carga)":
                    serial_placas_bb = 0
                    serial_tunel_bc = int(tot_tunel_sum)
                    serial_iqf_bd = 0
                else:
                    serial_placas_bb = int(tot_placas_sum)
                    serial_tunel_bc = int(tot_tunel_sum)
                    serial_iqf_bd = int(tot_iqf_sum)

                fila_maestra = [
                    id_embarque_final,                             # A: ID_EMBARQUE
                    num_c_guardar,                                 # B: CONTENEDOR
                    str(st.session_state.mes_val),                 # C: MES
                    str(st.session_state.fec_val),                 # D: FECHA
                    str(st.session_state.pi_val).strip(),          # E: N°_PI
                    str(st.session_state.bk_val).strip(),          # F: BOOKING
                    str(st.session_state.cli_val).strip(),         # G: CLIENTE
                    str(st.session_state.dest_val).strip(),        # H: Destino
                    str(st.session_state.pais_val).strip(),        # I: PAIS
                    "LUIS ENRIQUE FIESTAS ECA",                    # J: supervisor
                    *pres_cols,                                    # K a Z: PRESENTACION 1 a 8 y BULTOS 1 a 8
                    float(st.session_state.pay_val),               # AA: payload_contenedor
                    int(tot_b_gral),                               # AB: total_bultos
                    float(round(peso_tot_gral, 2)),                # AC: peso_bruto
                    float(round(peso_a_favor, 2)),                 # AD: margen_a_favor
                    float(round(prom_global, 3)),                  # AE: promedio_global
                    int(tot_placas_sum),                           # AF: placas
                    int(tot_tunel_sum),                            # AG: tunel
                    int(tot_iqf_sum),                              # AH: iqf
                    detalle_lotes_str,                             # AI: detalle_lotes_fechas
                    int(st.session_state.nfil_val),                # AJ: total_filas
                    int(caps_reales_actuales[1]) if len(caps_reales_actuales) > 1 else int(st.session_state.capg_val), # AK: cap_estandar_fila
                    int(caps_reales_actuales[0]),                  # AL: cap_fila_1
                    int(caps_reales_actuales[-1]),                 # AM: cap_fila_puerta
                    float(st.session_state.wstd_val),              # AN: peso_std_bulto
                    detalle_pesos_str,                             # AO: detalle_pesos_balanza
                    link_ir_final,                                 # AP: link_foto_ir
                    link_temp_final,                               # AQ: link_foto_temperatura
                    link_pack_final,                               # AR: link_foto_packing
                    link_invol_final,                              # AS: link_foto_involucrado
                    float(peso_wincha_num),                        # AT: pesos_wincha (BALANZA / WINCHA OFICIAL)
                    float(val_prom_saco_wincha),                   # AU: peso_saco_wincha (PROM. REAL POR SACO)
                    float(val_peso_block_wincha),                  # AV: peso_block real (PESO BLOCK WINCHA)
                    val_plus_planta,                               # AW: porcentaje_plus_planta
                    serial_caps_filas_ax,                          # AX: CAPACIDADES_POR_FILA_SERIAL (Columna 50)
                    link_tolva_final,                              # AY: link_foto_tolva (Columna 51)
                    link_otros_final,                              # AZ: link_foto_otros (Columna 52)
                    str(st.session_state.modo_cong_val or ""),     # BA: MODALIDAD_CONGELACION (Columna 53)
                    serial_placas_bb,                              # BB: PLACAS (Columna 54)
                    serial_tunel_bc,                               # BC: TUNEL (Columna 55)
                    serial_iqf_bd                                  # BD: IQF (Columna 56)
                ]

                es_modo_nuevo = (modo_operacion == "Nuevo Contenedor")
                ok, res_msg = guardar_o_actualizar_contenedor(get_gspread_client, fila_maestra, forzar_nuevo=es_modo_nuevo)

                if ok:
                    st.success(f"🎉 {res_msg}")
                    st.session_state.emb_id = f"EMB-{datetime.now().strftime('%y%m%d%H%M%S')}"
                else:
                    st.error(f"🚫 {res_msg}")
            except Exception as e:
                st.error(f"Error al guardar en Sheets: {e}")
