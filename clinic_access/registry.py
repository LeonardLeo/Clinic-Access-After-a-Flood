"""Fetch official ODS reports as distinct, hashed inputs for the facility audit."""
import argparse,csv,hashlib,io,json
from pathlib import Path
from datetime import datetime,timezone
from .acquire import request
URL="https://www.odsdatasearchandexport.nhs.uk/api/getReport"
def acquire(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    manifest={"sources":{},"failures":{}}
    for report in ("epraccur","ebranchs"):
        url=URL+"?report="+report
        try:
            raw=request(url)
            rows=csv.reader(io.StringIO(raw.decode("utf-8-sig")))
            records=list(rows)
            count=len(records)
            if count<100 or any(len(row)!=27 for row in records) or "<html" in raw[:500].decode("utf-8",errors="ignore").lower():
                raise ValueError("Unexpected ODS response")
            filename=report+".csv"
            (root/filename).write_bytes(raw)
            manifest["sources"][filename]={"url":url,"retrieved_utc":datetime.now(timezone.utc).isoformat(),"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"rows":count,"columns":27,"headerless":True}
            print(report,"rows",count,"columns",27,flush=True)
        except (OSError,ValueError,StopIteration) as e:
            manifest["failures"][report]=str(e)
            print("ODS report unavailable",report,str(e),flush=True)
    (root/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    if manifest["failures"]:raise RuntimeError("Incomplete official registry download")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("results/registry"))
    acquire(p.parse_args().output)
