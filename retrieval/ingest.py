import csv
import io
import json
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET
import yaml
from config import MAX_ROWS,MAX_CHUNKS

TEXT_FORMATS={".txt",".md",".json",".yaml",".yml",".xml",".sql",".csv",".pdf",".docx",".xlsx"}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def decode(data):
    try: return data.decode("utf-8-sig")
    except UnicodeDecodeError: raise ValueError("Please save text as UTF-8.")

def parse_csv(data):
    reader=csv.DictReader(io.StringIO(decode(data)))
    if not reader.fieldnames or len(reader.fieldnames)<2:
        raise ValueError("CSV must contain a header and at least two columns.")
    if len(set(reader.fieldnames))!=len(reader.fieldnames) or any(not x.strip() for x in reader.fieldnames):
        raise ValueError("CSV headers must be unique and nonempty.")
    rows=[]
    for row in reader:
        if None in row or None in row.values(): raise ValueError("CSV row has wrong number of fields.")
        rows.append(row)
        if len(rows)>MAX_ROWS: raise ValueError(f"Maximum {MAX_ROWS} rows per upload; split by experiment or time segment.")
    if not rows: raise ValueError("CSV contains no data.")
    return rows

def split_text(text,location,size=2400):
    """Group intact paragraphs; a large paragraph is never silently sliced."""
    import re
    text=text.replace("\r\n","\n").replace("\r","\n").strip()
    if not text: return []
    paragraphs=[part.strip() for part in re.split(r"\n[ \t]*\n+",text) if part.strip()]
    groups=[]
    current=[]
    for paragraph in paragraphs:
        if current and sum(len(p)+2 for p in current)+len(paragraph)>size:
            groups.append("\n\n".join(current)); current=[]
        current.append(paragraph)
    if current: groups.append("\n\n".join(current))
    return [(f"{location}, part {i}",group) for i,group in enumerate(groups,1)]

def extract(name,data):
    ext=Path(name).suffix.lower()
    if ext not in TEXT_FORMATS: raise ValueError("Unsupported file type. Scanned PDFs/images need OCR to text before upload.")
    if ext==".pdf":
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF: unlock a permitted copy before upload.")
        # Physical PDF page numbers (1-indexed); retain complete page text
        # and line/paragraph structure instead of character-window slicing.
        units=[]
        for i,page in enumerate(reader.pages,1):
            text=page.extract_text(extraction_mode="layout") or ""
            if not text.strip(): text=page.extract_text() or ""
            if text.strip(): units.append((f"page {i}",text.strip()))
    elif ext==".docx":
        from docx import Document
        doc=Document(io.BytesIO(data))
        units=[("document","\n\n".join(p.text for p in doc.paragraphs))]
        for i,t in enumerate(doc.tables,1):
            units.append((f"table {i}","\n".join(" | ".join(c.text for c in r.cells) for r in t.rows)))
    elif ext==".xlsx":
        from openpyxl import load_workbook
        wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
        units=[]
        try:
            for sheet in wb:
                for i,row in enumerate(sheet.iter_rows(values_only=True),1):
                    if i>MAX_ROWS: raise ValueError("Spreadsheet exceeds row limit.")
                    units.append((f"{sheet.title} row {i}"," | ".join(str(x) if x is not None else "" for x in row)))
        finally: wb.close()
    elif ext==".csv":
        units=[(f"row {i}", " | ".join(f"{k}: {v}" for k,v in row.items())) for i,row in enumerate(parse_csv(data),2)]
    elif ext==".json":
        units=[("JSON",json.dumps(json.loads(decode(data)),ensure_ascii=False,indent=2))]
    elif ext in {".yaml",".yml"}:
        # Safe parse validates YAML; original text avoids recursively expanding aliases.
        text=decode(data); yaml.safe_load(text); units=[("YAML",text)]
    elif ext==".xml":
        text=decode(data)
        if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper(): raise ValueError("XML entities/DOCTYPE not supported.")
        ET.fromstring(text); units=[("XML",text)]
    else:
        units=[("text",decode(data))]
    chunks=[]
    for loc,text in units:
        if ext==".pdf":
            if len(text)>50000:
                raise ValueError(f"{loc} has unusually large extracted text; split or simplify the PDF.")
            chunks.append((loc,text))
        else:
            chunks.extend(split_text(text,loc))
        if len(chunks)>MAX_CHUNKS: raise ValueError("Document too large; split into smaller files.")
    if not chunks: raise ValueError("No extractable text. OCR the document first.")
    return chunks
