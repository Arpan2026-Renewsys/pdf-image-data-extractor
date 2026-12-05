import os,re,io,uuid
from pathlib import Path
from flask import Flask,render_template,request,send_file,jsonify
import fitz,pytesseract
from PIL import Image
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
app=Flask(__name__)
app.config["MAX_CONTENT_LENGTH"]=150*1024*1024
tmp=Path("/tmp/extractor_uploads");tmp.mkdir(exist_ok=True)
allowed={".pdf",".png",".jpg",".jpeg",".tif",".tiff",".bmp",".webp"}
def ocr(im): return pytesseract.image_to_string(im.convert("RGB"),config="--oem 3 --psm 6")
def readfile(p,e):
 if e==".pdf":
  d=fitz.open(p); t="\\n".join(x.get_text("text") for x in d)
  if len(re.sub(r"\\s+","",t))>25:return t,"PDF text"
  return "\\n".join(ocr(Image.open(io.BytesIO(x.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False).tobytes("png")))) for x in d),"OCR"
 with Image.open(p) as im:return ocr(im),"OCR"
def fields_from(t):
 out=[];seen=set()
 for line in t.replace("\\r","\\n").splitlines():
  for part in re.split(r"\\s{2,}",line.strip()):
   if ":" not in part:continue
   k,v=[re.sub(r"\\s+"," ",x).strip(" :;|") for x in part.split(":",1)]
   if not k or not v or len(k)>65 or len(v)>180 or not re.search("[A-Za-z]",k):continue
   sig=(k.casefold(),v.casefold())
   if sig not in seen:seen.add(sig);out.append({"field":k,"value":v})
 return out
def special(fs,term):
 return next((x["value"] for x in fs if term in x["field"].casefold()),"Not found")
@app.get("/")
def home():return render_template("index.html")
@app.post("/extract")
def extract():
 fs=request.files.getlist("files")
 if not fs or all(not x.filename for x in fs):return jsonify(error="Select files first"),400
 out=[]
 for f in fs:
  if not f.filename:continue
  name=Path(f.filename).name;e=Path(name).suffix.lower()
  if e not in allowed:out.append({"file_name":name,"fields":[],"method":"Unsupported","pmax":"-","serial":"-","tag_id":"-","full_text":""});continue
  p=tmp/(uuid.uuid4().hex+e);f.save(p)
  try:
   t,m=readfile(p,e);a=fields_from(t)
   out.append({"file_name":name,"fields":a,"method":m,"pmax":special(a,"pmax"),"serial":special(a,"serial"),"tag_id":special(a,"tag id"),"full_text":t})
  except Exception as ex:out.append({"file_name":name,"fields":[],"method":"Error","pmax":"-","serial":str(ex)[:100],"tag_id":"-","full_text":""})
  finally:
   try:p.unlink()
   except:pass
 return jsonify(results=out)
@app.post("/export")
def export():
 rs=(request.get_json(silent=True) or {}).get("results",[])
 w=Workbook();s=w.active;s.title="All Extracted Fields";s.append(["File Name","Field / Parameter","Extracted Value","Method"])
 for c in s[1]:c.font=Font(bold=True,color="FFFFFF");c.fill=PatternFill("solid",fgColor="1F4E78")
 for r in rs:
  for x in r.get("fields",[]):s.append([r.get("file_name",""),x["field"],x["value"],r.get("method","")])
 for i,n in enumerate([42,32,55,18],1):s.column_dimensions[get_column_letter(i)].width=n
 s.freeze_panes="A2";s.auto_filter.ref=s.dimensions
 k=w.create_sheet("Key Fields");k.append(["File Name","Pmax","Module Serial Number","Tag ID","Method"])
 for c in k[1]:c.font=Font(bold=True,color="FFFFFF");c.fill=PatternFill("solid",fgColor="1F4E78")
 for r in rs:k.append([r.get("file_name",""),r.get("pmax",""),r.get("serial",""),r.get("tag_id",""),r.get("method","")])
 for i,n in enumerate([42,20,30,32,18],1):k.column_dimensions[get_column_letter(i)].width=n
 raw=w.create_sheet("Full Text");raw.append(["File Name","Extracted Text"])
 for r in rs:raw.append([r.get("file_name",""),r.get("full_text","")])
 raw.column_dimensions["A"].width=42;raw.column_dimensions["B"].width=110
 b=io.BytesIO();w.save(b);b.seek(0)
 return send_file(b,as_attachment=True,download_name="complete_extraction_results.xlsx",mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
if __name__=="__main__":app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
