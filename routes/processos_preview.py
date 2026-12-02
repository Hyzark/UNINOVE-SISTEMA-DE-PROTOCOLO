"""Pré-visualização dos arquivos anexados a processos."""

import csv
import logging
import mimetypes
import posixpath
from itertools import islice
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from repositories.processos_repository import obter_documento
from routes.processos_common import _nome_com_extensao, require_operador

router = APIRouter()
logger = logging.getLogger(__name__)


def _valor_celula(cell, shared_strings):
    value = cell.find("{*}v")
    if value is not None and value.text is not None:
        if cell.get("t") == "s":
            try:
                return shared_strings[int(value.text)]
            except (ValueError, IndexError):
                pass
        return value.text
    inline = cell.find("{*}is")
    if inline is not None:
        return "".join(node.text or "" for node in inline.iter() if node.tag.endswith("}t"))
    return ""


def _preview_xlsx(caminho):
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    with ZipFile(caminho) as workbook:
        shared = []
        if "xl/sharedStrings.xml" in workbook.namelist():
            root = ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in item.findall(".//m:t", ns)) for item in root.findall("m:si", ns)]
        book = ElementTree.fromstring(workbook.read("xl/workbook.xml"))
        sheets = book.findall("m:sheets/m:sheet", ns)
        if not sheets:
            return {"kind": "spreadsheet", "sheet": "Planilha", "rows": []}
        rels = ElementTree.fromstring(workbook.read("xl/_rels/workbook.xml.rels"))
        relation_map = {r.get("Id"): r.get("Target") for r in rels}
        target = relation_map.get(sheets[0].get(f"{{{ns['r']}}}id"), "worksheets/sheet1.xml")
        sheet_path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
        sheet = ElementTree.fromstring(workbook.read(sheet_path))
        rows = [[_valor_celula(cell, shared) for cell in row.findall("m:c", ns)[:20]]
                for row in sheet.findall(".//m:sheetData/m:row", ns)[:100]]
        return {"kind": "spreadsheet", "sheet": sheets[0].get("name", "Planilha"), "rows": rows,
                "message": "Prévia limitada às primeiras 100 linhas e 20 colunas da primeira aba."}


def _preview_zip(caminho):
    with ZipFile(caminho) as archive:
        items = [{"name": info.filename, "size": info.file_size, "compressed_size": info.compress_size}
                 for info in archive.infolist()[:300]]
        return {"kind": "archive", "entries": items,
                "message": f"Mostrando até 300 itens. Total no arquivo: {len(archive.infolist())}."}


def _preview_docx(caminho):
    with ZipFile(caminho) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs = ["".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
                  for paragraph in root.findall(".//w:p", ns)]
    return {"kind": "text", "text": "\n".join(paragraphs[:1000]), "message": "Prévia do texto do documento."}


def _preview_pptx(caminho):
    with ZipFile(caminho) as archive:
        slides = sorted(name for name in archive.namelist()
                        if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        text = []
        for index, slide in enumerate(slides[:50], start=1):
            root = ElementTree.fromstring(archive.read(slide))
            lines = [node.text or "" for node in root.findall(".//a:t", ns)]
            text.append(f"Slide {index}\n" + "\n".join(lines))
    return {"kind": "text", "text": "\n\n".join(text), "message": "Prévia do texto das primeiras 50 páginas."}


def _preview_ods(caminho):
    ns = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
          "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
    with ZipFile(caminho) as archive:
        root = ElementTree.fromstring(archive.read("content.xml"))
    sheets = root.findall(".//table:table", ns)
    if not sheets:
        return {"kind": "spreadsheet", "sheet": "Planilha", "rows": []}
    rows = []
    for row in sheets[0].findall("table:table-row", ns)[:100]:
        values = []
        for cell in row.findall("table:table-cell", ns):
            repeated = min(int(cell.get(f"{{{ns['table']}}}number-columns-repeated", "1")), 20 - len(values))
            text = " ".join("".join(node.itertext()) for node in cell.findall(".//text:p", ns))
            value = cell.get(f"{{{ns['table']}}}value") or cell.get(f"{{{ns['table']}}}date-value") or text
            values.extend([value] * max(0, repeated))
            if len(values) >= 20:
                break
        rows.append(values)
    return {"kind": "spreadsheet", "sheet": sheets[0].get(f"{{{ns['table']}}}name", "Planilha"),
            "rows": rows, "message": "Prévia limitada às primeiras 100 linhas e 20 colunas da primeira aba."}


@router.get("/documentos/{documento_id}/preview")
def visualizar_documento(documento_id: int, request: Request, user_id: int = Depends(require_operador)):
    documento = obter_documento(user_id, documento_id, request.session.get("mesa_id"))
    if documento is None:
        raise HTTPException(status_code=404, detail="Documento não encontrado no seu setor.")
    caminho = Path(documento[2])
    if not caminho.is_file():
        raise HTTPException(status_code=404, detail="O arquivo não está disponível no servidor.")
    extensao = caminho.suffix.lower()
    if extensao == ".pdf" or extensao in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
        media_type = "application/pdf" if extensao == ".pdf" else mimetypes.guess_type(caminho.name)[0]
        nome_preview = _nome_com_extensao(documento[1], extensao)
        return FileResponse(caminho, filename=nome_preview, media_type=media_type,
                            content_disposition_type="inline", headers={"X-Content-Type-Options": "nosniff"})
    try:
        if extensao == ".zip":
            preview = _preview_zip(caminho)
        elif extensao in {".xlsx", ".xlsm"}:
            preview = _preview_xlsx(caminho)
        elif extensao == ".docx":
            preview = _preview_docx(caminho)
        elif extensao == ".pptx":
            preview = _preview_pptx(caminho)
        elif extensao == ".ods":
            preview = _preview_ods(caminho)
        elif extensao == ".csv":
            with caminho.open("r", encoding="utf-8-sig", errors="replace", newline="") as arquivo:
                rows = list(islice(csv.reader(arquivo), 100))
            preview = {"kind": "spreadsheet", "sheet": "CSV", "rows": rows,
                       "message": "Prévia limitada às primeiras 100 linhas."}
        elif extensao in {".txt", ".log", ".json", ".xml", ".md"}:
            preview = {"kind": "text", "text": caminho.read_text(encoding="utf-8-sig", errors="replace")[:100000],
                       "message": "Prévia limitada a 100 mil caracteres."}
        else:
            preview = {"kind": "unsupported", "message": "Este formato não tem prévia disponível. Use o botão Baixar para abrir o arquivo no aplicativo adequado."}
    except (BadZipFile, KeyError, ElementTree.ParseError, OSError, ValueError, IndexError, csv.Error) as exc:
        logger.info("Falha ao gerar prévia do documento %s: %s", documento_id, exc)
        preview = {"kind": "unsupported", "message": "Não foi possível montar uma prévia deste arquivo. Baixe-o para abrir no aplicativo adequado."}
    return {"titulo": documento[1], "tipo": documento[3], "tamanho_bytes": documento[4], **preview}
