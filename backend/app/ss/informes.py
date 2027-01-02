"""Informes sin coordenadas, fotos, nombres de personas ni narraciones libres."""

from io import BytesIO

from fastapi import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from app.crud.auditoria import auditar
from app.ss.analisis import generar


def tablas(datos):
    yield "Selección", ["Desde", "Hasta", "Territorio", "Tipo", "Prioridad", "Responsable"], [datos["seleccion"]]

    def fila(x):
        return [
            x.get("nombre", "Total"),
            x["hallazgos"],
            x["casos"],
            x["criticos"],
            x["resueltos"],
            x["tasa"],
            x["reincidentes"],
            x["tasa_reincidencia"],
            x["reaperturas"],
            x["media_s"],
            x["cumplimiento"],
        ]

    yield (
        "Desempeño",
        [
            "Territorio",
            "Hallazgos",
            "Casos",
            "Críticos",
            "Resueltos",
            "Resol. %",
            "Reincid.",
            "Reincid. %",
            "Reapert.",
            "Media (s)",
            "A tiempo %",
        ],
        [fila(datos["total"]), *[fila(x) for x in datos["territorios"]]],
    )
    yield "Estados", ["Estado", "Casos"], [[k.replace("_", " "), v] for k, v in datos["estados"].items()]
    yield "Tipos", ["Tipo", "Casos"], list(datos["tipos"].items())
    yield (
        "Casos",
        ["Código", "Creación (VE)", "Territorio", "Tipo", "Prioridad", "Estado", "Reincidente", "Ciclos"],
        datos["detalle"],
    )
    yield (
        "Tendencia",
        ["Fecha", "Hallazgos", "Casos"],
        [[str(d["dia"]), d["hallazgos"], d["casos"]] for d in datos["tendencia"]],
    )


def excel(datos, buf, *, secciones=tablas):
    libro = Workbook()
    libro.remove(libro.active)
    for titulo, campos, filas in secciones(datos):
        hoja = libro.create_sheet(titulo)
        for i, fila in enumerate([campos, *filas], 1):
            for j, valor in enumerate(fila, 1):
                celda = hoja.cell(i, j, valor)
                if isinstance(valor, str):
                    celda.data_type = "s"
                celda.alignment = Alignment(vertical="center", wrap_text=True)
                if i == 1:
                    celda.font = Font(bold=True, color="FFFFFF")
                    celda.fill = PatternFill("solid", fgColor="123455")
                    hoja.column_dimensions[get_column_letter(j)].width = (
                        26 if j == 1 or valor in ("Tipo", "Territorio") or valor.endswith("(VE)") else 18
                    )
                elif i % 2 == 0:
                    celda.fill = PatternFill("solid", fgColor="E7F3F2")
        hoja.auto_filter.ref = hoja.dimensions
        hoja.freeze_panes = "B2"
        hoja.sheet_view.showGridLines = False
    libro.save(buf)


def pdf(
    datos,
    buf,
    *,
    secciones=tablas,
    titulo_informe="Informe gerencial",
    pie="Media de primera atención en segundos. "
    "Reincidencia por territorio y tipo en los 30 días posteriores a un cierre.",
):

    ancho, alto = landscape(A4)
    doc = Canvas(buf, pagesize=(ancho, alto))
    doc.setTitle("Sala Situacional | " + titulo_informe)

    def pagina():
        doc.setFillColor(HexColor("#10243E"))
        doc.rect(0, alto - 62, ancho, 62, fill=1, stroke=0)
        doc.setFillColorRGB(1, 1, 1)
        doc.setFont("Helvetica-Bold", 17)
        doc.drawString(28, alto - 37, "SISCAP    /    Sala Situacional")
        doc.setFont("Helvetica", 11)
        doc.drawRightString(
            ancho - 28, alto - 37, titulo_informe + "    |    " + "   a   ".join(datos["seleccion"][:2])
        )
        doc.setFillColor(HexColor("#476178"))
        doc.setFont("Helvetica", 8)
        doc.drawString(
            28,
            21,
            "Uso interno   |   " + pie,
        )
        doc.drawRightString(ancho - 28, 21, "Página " + str(doc.getPageNumber()))
        return alto - 83

    y = pagina()
    for titulo, campos, filas in secciones(datos):
        pesos = [
            2 if x in ("Código", "Territorio", "Tipo") or x.endswith("(VE)") else 1.35 if x == "Estado" else 1
            for x in campos
        ]
        medidas = [(ancho - 56) * p / sum(pesos) for p in pesos]

        def linea(fila, y, encabezado=False, medidas=medidas):
            doc.setFillColor(HexColor("#00766F" if encabezado else "#EFF4F8"))
            doc.rect(28, y - 4, ancho - 56, 16, fill=1, stroke=0)
            fuente = "Helvetica-Bold" if encabezado else "Helvetica"
            doc.setFont(fuente, 8)
            doc.setFillColor(HexColor("#FFFFFF" if encabezado else "#142840"))
            x = 32
            for v, w in zip(fila, medidas, strict=True):
                valor = str(v) if v is not None else "—"
                if stringWidth(valor, fuente, 8) > w - 8:
                    while valor and stringWidth(valor + "...", fuente, 8) > w - 8:
                        valor = valor[:-1]
                    valor += "..."
                doc.drawString(x, y, valor)
                x += w

        for i, fila in enumerate(filas or [["Sin datos"] + [""] * (len(campos) - 1)]):
            if y < (100 if i == 0 else 44):
                doc.showPage()
                y = pagina()
            if i == 0 or y == alto - 83:
                doc.setFont("Helvetica-Bold", 12)
                doc.setFillColor(HexColor("#123455"))
                doc.drawString(28, y, titulo)
                y -= 20
                linea(campos, y, True)
                y -= 17
            linea(fila, y)
            y -= 17
        y -= 12
    doc.save()


def descargar(db, ctx, f, formato):
    datos = generar(db, ctx, f, True)
    buf = BytesIO()
    if formato == "pdf":
        pdf(datos, buf)
        tipo = "application/pdf"
    else:
        excel(datos, buf)
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    auditar(
        db,
        ctx.usuario,
        "SS_EXPORTAR",
        [ctx.sala],
        "Informe gerencial de Sala",
        lectura=True,
        datos=dict(
            **f,
            formato=formato,
            casos=datos["total"]["casos"],
            territorios=sorted(map(str, ctx.exportar if not f["territorio_id"] else [f["territorio_id"]])),
        ),
    )
    db.commit()
    return Response(
        buf.getvalue(),
        media_type=tipo,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="Sala-{f["desde"]}-{f["hasta"]}.{formato}"',
        },
    )
