import pdfplumber
from docx import Document
import json

def extract_text_from_pdf(path):
    pages=[]
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            pages.append(p.extract_text() or "")
    return "\n\n".join(pages)

def extract_text_from_docx(path):
    doc = Document(path)
    return "\n\n".join(p.text for p in doc.paragraphs)

def save_json(obj, path):
    with open(path,"w",encoding="utf-8") as f:
        json.dump(obj,f,indent=2)

def load_json(path):
    with open(path,"r",encoding="utf-8") as f:
        return json.load(f)
