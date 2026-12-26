"""Make a local index for the unmodified trial recordings. No external resources."""
import argparse
import json
from pathlib import Path
from fixed_compare import HISTORY, RUNS, ROOT, read

def entry(name, label, tape, group):
    folder=RUNS/name
    v=read(folder/'verification.json')
    if not v['checks']['video'] or not (folder/'window.mp4').exists():
        raise ValueError(name+' video unavailable')
    return dict(name=name,label=label,tape=tape,group=group,n=v['ticks'],
                age=v['serverStart'],passed=v['passed'],reason=v['stopReason'],marks=v['milestones'])

def generate(batches):
    rows=[entry(name,f'历史主版 {i}','main','历史') for i,name in enumerate(HISTORY,1)]
    for folder in batches:
        report=read(folder/'summary.json')
        if not report['formal'] or not report.get('originalsUnchanged') or not report.get('environmentUnchanged'):
            raise ValueError('expected a completed formal batch')
        for tr in report['trials']:
            title=('主版 ' if tr['tape']=='main' else tr['tape']+' ')+tr['group']+str(tr['index'])
            rows.append(entry(tr['run'],title,tr['tape'],tr['group']))
    data=read(ROOT/'tas/fixed/main-case.json')['failure']
    output=ROOT/'tas/fixed/trials.js'
    output.write_text('const catalogue='+json.dumps(dict(rows=rows,failure=data),ensure_ascii=False)+';\n', encoding='utf8')
    return output

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('batches',type=Path,nargs='+')
    print(generate(cli.parse_args().batches))
