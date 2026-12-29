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

def split_text(text,location,size=1100,overlap=150):
    text=" ".join(text.split())
    if not text: return []
    chunks=[]
    start=0
    while start<len(text):
        end=min(start+size,len(text))
        if end<len(text):
            split=text.rfind(" ",start+size//2,end)
            if split>start: end=split
        chunks.append((f"{location}, part {len(chunks)+1}",text[start:end]))
        if end==len(text): break
        start=max(start+1,end-overlap)
    return chunks

def extract(name,data):
    ext=Path(name).suffix.lower()
    if ext not in TEXT_FORMATS: raise ValueError("Unsupported file type. Scanned PDFs/images need OCR to text before upload.")
    if ext==".pdf":
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data))
        units=[(f"page {i}",p.extract_text() or "") for i,p in enumerate(reader.pages,1)]
    elif ext==".docx":
        from docx import Document
        doc=Document(io.BytesIO(data))
        units=[("document","\n".join(p.text for p in doc.paragraphs))]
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
        chunks.extend(split_text(text,loc))
        if len(chunks)>MAX_CHUNKS: raise ValueError("Document too large; split into smaller files.")
    if not chunks: raise ValueError("No extractable text. OCR the document first.")
    return chunks
