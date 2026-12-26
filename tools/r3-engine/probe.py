"""Local-only R3 engine tests for the installed vanilla 1.16.1 client. Python 3.11+, JDK 11."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess,datetime,tempfile
BASE=Path(__file__).resolve().parent
def require(ok,why):
    if not ok: raise RuntimeError(why)
def sha(path,kind="sha256"):
    with open(path,'rb') as f: return hashlib.file_digest(f,kind).hexdigest()
def cp_for(mc):
    mc=mc.resolve(strict=True)
    folder=mc/'versions/1.16.1'
    meta=json.loads((folder/'1.16.1.json').read_bytes())
    require(meta['id']=='1.16.1','Expected release 1.16.1')
    libs=[]
    for item in meta['libraries']:
        art=item['downloads'].get('artifact')
        if not art or item['name'].startswith(('org.lwjgl:','ca.weblite:','com.mojang:text2speech:')):continue
        lib=(mc/'libraries'/art['path']).resolve(strict=True)
        require(lib.is_relative_to(mc) and sha(lib,'sha1')==art['sha1'],'Wrong library: '+lib.name)
        libs.append(lib)
    client=folder/'1.16.1.jar'
    require(sha(client,'sha1')==meta['downloads']['client']['sha1'],'Wrong client')
    return os.pathsep.join(map(str,[client]+libs))
def write_plan(case,plan,side):
    if side not in ('west','north'):
        if side=='C04':
            xyz=plan['nether_gate']['from']
            frame=[[x,y,-320] for x in (167,168) for y in (50,54)]+[[x,y,-320] for x in (166,169) for y in range(51,54)]
        else:
            g=plan['return_portal_options'][side]
            xyz=g['target']
            frame=g['frame']
        (case/'gate.tsv').write_text('\n'.join('\t'.join(map(str,row)) for row in [xyz]+frame)+'\n','ascii')
        return
    e=plan['frame_fill'][side]
    lines=['\t'.join(map(str,e['feet']))]
    for row in e['sequence']:
        lines.append('\t'.join(map(str,[*row['frame'],row['yaw'] or 0,row['pitch']])))
    (case/'eyes.tsv').write_text('\n'.join(lines)+'\n','ascii')
def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--root',type=Path,default=Path('D:/1_MC_Spdrun'))
    cli.add_argument('--minecraft',type=Path,default=Path(os.environ.get('APPDATA',str(Path.home())))/'.minecraft')
    cli.add_argument('--route',type=Path,default=BASE/'MC-Route-R3-1764513580.json')
    cli.add_argument('--output',type=Path,default=BASE/'results')
    eyes=['west','north']
    gates=['C04','A_prime','A_low','B']
    groups={'both':eyes,'portals':gates,'all':eyes+gates}
    cli.add_argument('--case',choices=eyes+gates+list(groups),default='all')
    args=cli.parse_args()
    save=(args.root/'game/1.16.1/saves/Survey').resolve(strict=True)
    out=args.output.resolve()
    require(not out.is_relative_to(save.parent),'Choose output outside saves')
    manifest=args.root/'runs/survey/20261223-164854-468453/evidence/primary-sha256.json'
    require(sha(manifest)=='b806b1708ac3392c959994d5276da16ade6b2f76ce6e2a7a17991223f68b4dcb','Different survey manifest')
    expected=json.loads(manifest.read_bytes())
    def verify():
        for rel,h in expected.items():
            f=(save/rel).resolve(strict=True)
            require(f.is_relative_to(save) and sha(f)==h,'Survey changed: '+rel)
    verify()
    require(sha(args.route)=='37df3b9013bdd97479e25fba5641041f88006bf1b96bde214cb2deb6b6386730','Use original R3 JSON')
    meta=json.loads(args.route.read_bytes())
    require(meta['seed']==1764513580 and meta['edition']=='Java 1.16.1','Incorrect plan')
    cp=cp_for(args.minecraft)
    out.mkdir(exist_ok=True,parents=True)
    job=Path(tempfile.mkdtemp(dir=out,prefix=datetime.datetime.now().strftime('engine-%Y%m%d-%H%M%S-')))
    print('RUN',job,flush=True)
    plug=job/'tests';start=job/'boot'
    for dst,src in ((start,'Launch.java'),(plug,'WorldProbe.java')):
        dst.mkdir()
        build=subprocess.run(['javac','-J-Dfile.encoding=UTF-8','-proc:none','-encoding','UTF-8','-cp',cp,'-d',str(dst),str(BASE/src)],cwd=job,timeout=80)
        require(build.returncode==0,src+" compilation failed")
    for case in groups.get(args.case,[args.case]):
        d=job/case
        d.mkdir()
        copy=d/'saves/Lab'
        for rel,h in expected.items():
            if not (rel=='level.dat' or rel.endswith('.mca') and rel.startswith(('region/','DIM-1/region/','poi/','DIM-1/poi/'))):continue
            tgt=copy/rel
            tgt.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(save/rel,tgt)
            require(sha(tgt)==h,'Copy mismatch')
        require((copy/'level.dat').is_file() and (copy/'region').is_dir(),'Missing save')
        (d/'trial-copy.marker').write_text('R3','ascii')
        write_plan(d,meta,case)
        cmd=['java','-Djava.awt.headless=true','-Dfile.encoding=UTF-8','-XX:ActiveProcessorCount=4','-Xmx1800m','-cp',str(start)+os.pathsep+cp,'trial.Launch',str(plug),case]
        try:
            with (d/'run.log').open('wb') as log:
                ret=subprocess.run(cmd,cwd=d,stdout=log,stderr=subprocess.STDOUT,timeout=150)
        finally:
            verify()
        if ret.returncode:
            print((d/'run.log').read_text('utf8',errors='replace')[-2500:])
            raise RuntimeError('Case failed: '+case)
        events=[json.loads(s) for s in (d/'trace.jsonl').read_text('utf8').splitlines()]
        require(events[-1]['event']=='pass' and len(events)==(14 if case in eyes else 3),'No complete trace')
        if case not in eyes:
            anchors={'C04':[20,50,-39],'A_prime':[-1336,31,731],'A_low':[-1336,31,731],'B':[-1317,37,701]}
            actual=events[-2]
            if actual['lowest_min']!=anchors[case] or actual['axis']!='z':
                print('R3 prediction diverged, keep actual trace for analysis!',flush=True)
        print(case,events[-2],flush=True)
    print('Completed',len(groups.get(args.case,[args.case])),'fixture(s). Survey manifest OK:',len(expected),flush=True)
if __name__=='__main__':main()
