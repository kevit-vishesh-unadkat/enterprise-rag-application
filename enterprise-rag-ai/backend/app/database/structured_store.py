"""Typed, local DuckDB tables. All identifiers are catalog-generated or quoted;
only parameterized, compiler-produced SELECTs may execute. Single worker deployment."""
import csv,json,re,hashlib
from datetime import date,datetime
from decimal import Decimal
from pathlib import Path
from contextlib import contextmanager
from threading import RLock,Timer
from app.core.config import settings
from app.observability.tracing import span

_lock=RLock()

def quote(s):return '"'+s.replace('"','""')+'"'
def table_id(doc_id,sheet):return "d_"+hashlib.sha256((doc_id+"\0"+sheet).encode()).hexdigest()[:32]
def path():return settings().data_dir/"structured.duckdb"

@contextmanager
def connection(read_only=False):
    import duckdb
    if not _lock.acquire(timeout=settings().structured_timeout):
        raise TimeoutError("Structured store busy")
    try:
        path().parent.mkdir(parents=True,exist_ok=True)
        conn=duckdb.connect(str(path()),read_only=read_only,config={"enable_external_access":"false","threads":"2","memory_limit":"256MB","autoinstall_known_extensions":"false","autoload_known_extensions":"false"})
        try:
            if not read_only:
                conn.execute("CREATE TABLE IF NOT EXISTS rag_catalog (dataset_id VARCHAR PRIMARY KEY, document_id VARCHAR, sheet VARCHAR, schema_json VARCHAR, row_count BIGINT, sha VARCHAR)")
            yield conn
        finally:conn.close()
    finally:_lock.release()

def infer(values):
    vals=[v for v in values if v is not None and v!=""]
    if not vals:return "VARCHAR"
    if all(isinstance(v,bool) for v in vals):return "BOOLEAN"
    if all(isinstance(v,(dict,list)) for v in vals):return "JSON"
    if all(re.fullmatch(r"-?(0|[1-9]\d{0,17})",str(v)) for v in vals):return "BIGINT"
    if all(re.fullmatch(r"-?(0|[1-9]\d{0,16})(\.\d{1,10})?",str(v)) for v in vals):return "DECIMAL(28,10)"
    try:
        if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}",str(v)) and date.fromisoformat(str(v)) for v in vals):return "DATE"
    except ValueError:pass
    return "VARCHAR"

def cast(v,typ):
    if v is None or v=="":return None
    if typ=="BIGINT":return int(v)
    if typ.startswith("DECIMAL"):return Decimal(str(v))
    if typ=="DATE":return date.fromisoformat(str(v))
    if typ=="BOOLEAN":return v
    if isinstance(v,(dict,list)):return json.dumps(v,ensure_ascii=False,sort_keys=True)
    return str(v)

def tables(file,kind):
    def tabular(headers,rows):
        headers=[str(v).strip() if v is not None and str(v).strip() else f"Column {i+1}" for i,v in enumerate(headers)]
        out=[]
        for n,row in enumerate(rows,2):
            if len(out)>=settings().structured_max_rows:raise ValueError("Structured row limit exceeded")
            if len(row)>len(headers):raise ValueError("Row wider than header")
            if any(v is not None and v!="" for v in row):out.append((n,list(row)+[None]*(len(headers)-len(row))))
        return headers,out
    if kind=="csv":
        with open(file,encoding="utf-8-sig",newline="") as f:
            rows=csv.reader(f);yield "",*tabular(next(rows,[]),rows),"csv"
    elif kind=="xlsx":
        from openpyxl import load_workbook
        wb=load_workbook(file,read_only=True,data_only=True)
        try:
            for sheet in wb:
                rows=sheet.iter_rows(values_only=True)
                yield sheet.title,*tabular(next(rows,[]),rows),"xlsx"
        finally:wb.close()
    elif kind=="json":
        data=json.loads(Path(file).read_text(encoding="utf-8-sig"))
        rows=data if isinstance(data,list) else [data]
        if len(rows)>settings().structured_max_rows:raise ValueError("Structured row limit exceeded")
        rows=[r if isinstance(r,dict) else {"value":r} for r in rows]
        headers=list(dict.fromkeys(k for r in rows for k in r))
        yield "",headers,[(i,[r.get(k) for k in headers]) for i,r in enumerate(rows,1)],"json_array" if isinstance(data,list) else "json_root"

def drop(conn,doc_id):
    for (tid,) in conn.execute("SELECT dataset_id FROM rag_catalog WHERE document_id=?",[doc_id]).fetchall():
        conn.execute("DROP TABLE "+quote(tid))
    conn.execute("DELETE FROM rag_catalog WHERE document_id=?",[doc_id])

def delete(doc_id):
    if not path().exists():return
    with connection() as c:
        c.execute("BEGIN")
        try:drop(c,doc_id);c.execute("COMMIT")
        except Exception:c.execute("ROLLBACK");raise

def index(file,doc):
    if not settings().structured_enabled or doc.file_type not in ("csv","xlsx","json"):return
    with span("structured-ingestion") as obs, connection() as c:
        c.execute("BEGIN")
        try:
            drop(c,doc.document_id)
            total=0
            for sheet,headers,rows,origin in tables(file,doc.file_type):
                if not headers:continue
                if len(headers)>256 or len(set(h.casefold() for h in headers))!=len(headers) or any(h.casefold()=="_row_id" for h in headers):
                    raise ValueError("Unsupported duplicate/reserved/too many columns")
                types={h:infer([r[i] for _,r in rows]) for i,h in enumerate(headers)}
                tid=table_id(doc.document_id,sheet)
                c.execute("CREATE TABLE "+quote(tid)+" (_row_id BIGINT, "+", ".join(quote(h)+" "+types[h] for h in headers)+")")
                if rows:c.executemany("INSERT INTO "+quote(tid)+" VALUES ("+",".join("?" for _ in range(len(headers)+1))+")",[(n,*[cast(v,types[h]) for h,v in zip(headers,row)]) for n,row in rows])
                c.execute("INSERT INTO rag_catalog VALUES (?,?,?,?,?,?)",[tid,doc.document_id,sheet,json.dumps({"columns":types,"origin":origin}),len(rows),doc.sha256])
                total+=len(rows)
            c.execute("COMMIT");obs.update(metadata={"row_count":total})
        except Exception:c.execute("ROLLBACK");raise

def catalog(docs,filters):
    if not path().exists():return []
    fs=filters.model_dump(exclude_none=True)
    docs={d.document_id:d for d in docs if d.status=="ready" and all(
        getattr(d,k,getattr(d.metadata,k,None))==v for k,v in fs.items() if k!="sheet_name")}
    if not docs:return []
    with connection(True) as c:
        rows=c.execute("SELECT dataset_id,document_id,sheet,schema_json,row_count,sha FROM rag_catalog").fetchall()
    out=[]
    for tid,did,sheet,schema,n,sha in rows:
        if did not in docs or docs[did].sha256!=sha or ("sheet_name" in fs and sheet!=fs["sheet_name"]):continue
        parsed=json.loads(schema)
        out.append(dict(id=tid,document=docs[did],sheet=sheet,columns=parsed.get("columns",parsed),origin=parsed.get("origin"),count=n,sha=sha))
    return out

def query(sql,params):
    # Only called by the typed compiler; never exposed as an API.
    with connection(True) as c:
        timer=Timer(settings().structured_timeout,c.interrupt);timer.daemon=True;timer.start()
        try:return c.execute(sql,params).fetchall()
        finally:timer.cancel();timer.join()
