"""Cria uma planilha de evidências CVM com CNPJ preservado como texto."""
from pathlib import Path
import sqlite3
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parent / "data"
DB = ROOT / "radar.sqlite3"
OUT = ROOT / "exports" / "radar_cedentes_cvm_set_out_2026.xlsx"
HEADERS = ["CNPJ do cedente", "Razão social do cedente", "Competência", "Data evidência",
           "Nome FIDC/classe informado", "CNPJ do fundo (contexto)", "CNPJ da classe (contexto)",
           "Tipo entidade reportada", "Percentual reportado", "Bloco de risco", "Administrador",
           "CNPJ administrador", "Campo CVM do CNPJ cedente", "Campo CVM do percentual",
           "Trecho/campos que identificam cedente", "URL oficial da fonte", "Arquivo CSV",
           "Registro CSV", "SHA-256 do ZIP", "Alertas de validação"]

con = sqlite3.connect(DB)
evidence = con.execute("""SELECT e.cnpj,c.razao_social,e.competencia,e.data_evidencia,
 e.fundo_ou_operacao,e.cnpj_fundo,e.cnpj_classe,e.tipo_entidade,e.percentual_concentracao,
 e.bloco_riscos_beneficios,e.administrador,e.cnpj_administrador,e.campo_identificacao,
 e.campo_percentual,e.trecho_evidencia,e.url_fonte,e.arquivo_csv,e.registro_csv,
 e.arquivo_sha256,e.alertas_json FROM evidencias e LEFT JOIN cedentes c ON c.cnpj=e.cnpj
 WHERE e.competencia IN ('202609','202610') AND e.vigente_na_fonte=1
 ORDER BY e.competencia,e.cnpj,e.fundo_ou_operacao,e.registro_csv,e.campo_identificacao""").fetchall()
con.close()
registry_path = ROOT / "exports" / "empresas_cedentes.json"
registry = {x["cnpj"]: x.get("razao_social") for x in json.loads(registry_path.read_text(encoding="utf-8"))}
evidence = [tuple([r[0], r[1] or registry.get(r[0]), *r[2:]]) for r in evidence]
industry_path = ROOT / "exports" / "industrias_cvm_set_out.json"
industry_rows = json.loads(industry_path.read_text(encoding="utf-8"))
industry = {x["cnpj"]: x for x in industry_rows}
evidence = [r for r in evidence if r[0] in industry]

companies = {}
for r in evidence:
    item = companies.setdefault(r[0], {"cnpj": r[0], "razao": r[1], "set": set(), "count": 0})
    if not item["razao"] and r[1]: item["razao"] = r[1]
    item["set"].add(r[2]); item["count"] += 1

wb = Workbook()
summary = wb.active
summary.title = "Cedentes únicos"
summary.append(["CNPJ do cedente", "Razão social do cedente", "CNAE industrial", "Competências", "Nº de evidências", "Fonte CNAE"])
for cnpj, item in sorted(companies.items(), key=lambda pair: ((pair[1]["razao"] or "").casefold(), pair[0])):
    summary.append([str(cnpj), item["razao"] or "", industry[cnpj]["cnae_industrial"], ", ".join(sorted(item["set"])), item["count"], industry[cnpj]["url"]])

detail = wb.create_sheet("Evidências CVM")
detail.append(HEADERS)
for row in evidence:
    detail.append([str(row[0]), *row[1:]])

for ws in (summary, detail):
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="17365D")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 32

for ws, name in ((summary, "CedentesSetOut"), (detail, "EvidenciasSetOut")):
    tab = Table(displayName=name, ref=ws.dimensions)
    tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True,
                                        showColumnStripes=False, showFirstColumn=False,
                                        showLastColumn=False)
    ws.add_table(tab)

summary.column_dimensions["A"].width = 22
summary.column_dimensions["B"].width = 55
summary.column_dimensions["C"].width = 20
summary.column_dimensions["D"].width = 23
summary.column_dimensions["E"].width = 18
summary.column_dimensions["F"].width = 50
widths = [22,42,14,16,60,24,24,20,18,44,50,24,42,38,95,75,43,16,66,40]
for i, width in enumerate(widths, 1):
    detail.column_dimensions[detail.cell(1, i).column_letter].width = width
detail.sheet_view.showGridLines = False
summary.sheet_view.showGridLines = False
OUT.parent.mkdir(parents=True, exist_ok=True)
wb.save(OUT)
print(f"{OUT}\ncedentes={len(companies)} evidencias={len(evidence)}")
