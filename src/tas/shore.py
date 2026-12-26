"""Additional fixed shoreline alignment tested after the sheep contact in full-3."""
from main import *
def aligned():
    # From x=170.3 at rest, brace against the south step, then move north while
    # pressing into the west face. No reads or conditional change of heading.
    a=read(OUT/'main-A.json')
    t=5496
    block=Tape().walk(8,20,rest=4).walk(156.25579833984375,18,rest=11).data()
    extra=block['length']
    rows=edit(a,t,t,block)
    cut=next(s for s in a['sections'] if s['t']==t)
    index=a['sections'].index(cut)
    for r in a['sections'][index:]: r['t']+=extra
    a['sections'].insert(index,dict(t=t,length=extra,name='south-step'))
    a.update(rows)
    return join(a,read(OUT/'return/natural-aligned.json'))
if __name__=='__main__': write(OUT/'shore.json',aligned())
