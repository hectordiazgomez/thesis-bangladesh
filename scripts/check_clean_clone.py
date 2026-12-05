"""Audit every current analysis script in a disposable clean clone.

The original checkout is never executed. Acquisition and host-bound entry
points are classified separately from local analysis and verification.
"""
from pathlib import Path
import argparse
import importlib.util
import re
import json
import os
import subprocess
import sys
import tempfile

# The uncredentialed clean-clone test records these imports independently.
# Several of these legacy downloaders do not implement a safe --help path.
ACQUISITION = {
    "retrieve_international.py": ("google.cloud.bigquery",),
    "account_metadata.py": ("requests",),
    "fetch_public_evidence.py": ("requests",),
    "sector_classify.py": ("requests",),
    "repo_sector_pipeline.py": ("requests",),
    "repo_sector_stream.py": ("requests",),
}
SAFE_HELP = {"repo_sector_pipeline.py", "repo_sector_stream.py"}
HOST_BOUND = {"package_revision.py"}


def import_available(module):
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:
        return False


def classify(exit_code, output, *, help_only=False):
    if exit_code == 0:
        return "help_only" if help_only else "passed"
    if exit_code == 124:
        return "timeout"
    if re.search(r"ModuleNotFoundError|No module named|cannot import name|Missing optional dependency|ImportError: .*failed", output, re.I):
        return "missing_dependency"
    if re.search(r"DefaultCredentialsError|PermissionDenied|invalid_grant|HTTP Error (401|403)|403 Client Error|401 Client Error|Access Denied|permission denied|gh auth login", output, re.I):
        return "credential_or_permission_error"
    if re.search(r"rate.?limit|quota exceeded|HTTP Error 429|429 Client Error", output, re.I):
        return "quota_error"
    if re.search(r"ConnectionError|Connection refused|ConnectTimeout|ReadTimeout|HTTP Error 5[0-9]{2}|[5][0-9]{2} Server Error|name resolution|Failed to establish a new connection|certificate verify failed", output, re.I):
        return "network_error"
    return "execution_failure"


def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
 repo=Path(__file__).resolve().parents[1];tmp=Path(tempfile.mkdtemp(prefix='thesis-round2-'));clone=tmp/'repo'
 subprocess.run(['git','clone','--quiet','--no-hardlinks',str(repo),str(clone)],check=True)
 env=os.environ.copy();env['MPLCONFIGDIR']=str(tmp/'mpl');env['PYTHONDONTWRITEBYTECODE']='1'
 subprocess.run([sys.executable,'scripts/materialize_sector_inputs.py'],cwd=clone,check=True,capture_output=True)
 rows=[]
 scripts = sorted((clone/'analysis').rglob('*.py'))
 # Verify shipped digests before generators rewrite files inside this clone.
 scripts.sort(key=lambda path: path.name != 'verify_evidence.py')
 for p in scripts:
  rel=str(p.relative_to(clone));help_only=p.name in SAFE_HELP
  if p.name in HOST_BOUND:
   rows.append(dict(script=rel,status="host_bound_not_run"))
   print("host_bound_not_run",rel,flush=True)
   continue
  dependencies=ACQUISITION.get(p.name, ())
  missing=[module for module in dependencies if not import_available(module)]
  if missing:
   status="missing_dependency"
   rows.append(dict(script=rel,status=status,missing_dependencies=missing))
   print(status,rel,flush=True)
   continue
  if p.name in ACQUISITION and not help_only:
   status="acquisition_not_run"
   rows.append(dict(script=rel,status=status,dependencies=list(dependencies)))
   print(status,rel,flush=True)
   continue
  extra=[]
  if p.name.startswith(('06_', '07_', '08_', '09_')) and 'sector_recovery' in rel:
   extra=['--events','data/sector_recovery/bd_preactive20000_repo_event_day_metadata.parquet','--db','data/sector_recovery/repo_sector.sqlite','--outdir',str(tmp/p.stem)]
   if p.name.startswith('09_'):extra+=['--sample','data/sector_recovery/bangladesh_preactive_sample_20000.parquet']
  cmd=[sys.executable,rel]+(['--help'] if help_only else extra)
  try:
   r=subprocess.run(cmd,cwd=clone,env=env,capture_output=True,text=True,timeout=180)
   output=r.stdout+r.stderr;code=r.returncode
  except subprocess.TimeoutExpired as exc:output=str(exc);code=124
  status=classify(code,output,help_only=help_only)
  log=tmp/(rel.replace('/','_')+'.log');log.write_text(output)
  rows.append(dict(script=rel,status=status,exit_code=code,invocation=' '.join(cmd),output_tail=output[-1800:]))
  print(status,rel,flush=True)
 report=dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=clone,text=True).strip(),clone=str(clone),python=sys.version,results=rows)
 args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2))
 print('Detailed logs:',tmp)
if __name__=='__main__':main()
