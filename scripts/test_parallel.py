"""Run independent unittest modules in parallel, with per-module logs and bounded timeouts."""
import argparse,concurrent.futures,json,os,re,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--pattern',default='test_*.py')
    parser.add_argument('--timeout',type=int,default=240)
    parser.add_argument('--reports',type=Path,default=ROOT/'test-results/parallel')
    args=parser.parse_args()
    if not 1<=args.workers<=16 or args.timeout<1:parser.error('Use 1–16 workers and a positive timeout.')
    reports=args.reports.resolve();reports.mkdir(parents=True,exist_ok=True)
    modules=sorted((ROOT/'tests').glob(args.pattern))
    if not modules:parser.error('No test modules match.')
    def run(module):
        started=time.monotonic();log=reports/(module.stem+'.log')
        with log.open('wb') as stream:
            try:
                result=subprocess.run([sys.executable,'-X','faulthandler','-u','-m','unittest','discover','-s','tests','-p',module.name,'-v'],
                                      cwd=ROOT,env={**os.environ,'PYTHONIOENCODING':'utf-8'},stdout=stream,stderr=subprocess.STDOUT,timeout=args.timeout)
                status=result.returncode
            except subprocess.TimeoutExpired:status=124
        text=log.read_text('utf-8',errors='replace');count=re.search(r'^Ran (\d+) tests?',text,re.M)
        skipped=re.search(r'skipped=(\d+)',text)
        return {'module':module.name,'exit_code':status,'tests':int(count[1]) if count else 0,
                'skipped':int(skipped[1]) if skipped else 0,'seconds':round(time.monotonic()-started,3),'log':str(log)}
    results=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(run,modules):
            results.append(result)
            print(('PASS' if result['exit_code']==0 else 'FAIL')+' '+result['module'],flush=True)
    summary={'modules':len(results),'tests':sum(r['tests'] for r in results),'skipped':sum(r['skipped'] for r in results),
             'failed':[r['module'] for r in results if r['exit_code']],'results':results}
    (reports/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='results'}),flush=True)
    return bool(summary['failed'])
if __name__=='__main__':sys.exit(main())
