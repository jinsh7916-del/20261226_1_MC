"""Drive the live singleplayer window only after checking the isolated lab pack."""
import sys,time,json
from window import ROOT,WORK,find,focus,check,rect,press,entertext,u,ImageGrab
logfile=ROOT/'game/1.16.1/logs/latest.log'
def log():return logfile.read_bytes().decode('gb18030','replace')
def guard():
    check(h,pid)
    w=find().get(h)
    if not w or w[2]!='Minecraft 1.16.1 - Singleplayer':raise SystemExit('Need singleplayer')
    x,y,r,b=rect(h)
    if (r-x,b-y)!=(1920,1080):raise SystemExit('Check window size')
    lines=log().split('Reloading ResourceManager:')[-1]
    if ('SurveyLab-20261223.zip' not in lines or 'Stopping server' in lines or
            'ServerLevel[Survey-Lab-20261223]' not in lines or 'ServerLevel[Survey]' in lines):
        raise SystemExit('Not the test copy')
def func(name,wait=0.2):
    guard()
    start=len(log())
    press(h,pid,191)
    time.sleep(.18)
    entertext(h,pid,'function surveylab:'+name)
    press(h,pid,13)
    marker='[SurveyLab] '+('Survey-Lab-20261223' if name=='verify' else name)
    for _ in range(80):
        if marker in log()[start:]:
            print(marker,flush=True)
            time.sleep(wait)
            return
        time.sleep(.10)
    raise SystemExit('Missing response for '+name)
def use():
    guard()
    u.mouse_event(8,0,0,0,0)
    time.sleep(.07)
    u.mouse_event(16,0,0,0,0)
    time.sleep(.36)
def window_capture():
    guard()
    im=ImageGrab.grab(bbox=rect(h),all_screens=True)
    guard()
    return im
def snap(key):
    im=window_capture()
    im.save(WORK/(key+'.png'))
    print('image=',key,flush=True)
def read_chest():
    im=window_capture()
    for dy in (0,108):
        probes=[(760,206-dy,0),(760,210-dy,255),(1170,244-dy,198),
                (1250,250-dy,198),(760,268-dy,198),(880,500+dy,198),
                (990,510+dy,198),(650,570+dy,139),(730,570+dy,139),
                (1170,570+dy,139),(900,858+dy,198),(900,866+dy,85),(900,870+dy,0)]
        count=sum(im.getpixel((x,y))==(g,g,g) for x,y,g in probes)
        if count>=11:
            return im.crop((608,204-dy,1312,872+dy))
    return None
def finish_chest(n,img,kind='c'):
    (WORK/'chests').mkdir(exist_ok=True)
    img.save(WORK/'chests'/f'{kind}{n:02d}.png')
    print('opened',n,img.size,flush=True)
    press(h,pid,27)
    time.sleep(.22)
def open_all(first,last,kind='c'):
    assert 1<=first<=last<=37
    if (img:=read_chest()) is not None:
        if first!=1 or kind!='c':raise SystemExit('Another chest is open')
        finish_chest(first,img)
        first+=1
    func('verify')
    for n in range(first,last+1):
        func(f'{kind}{n:02d}',3.2 if n in (10,21,25) or (kind=='m' and n==3) else .65)
        for attempt in range(4):
            if (img:=read_chest()) is not None:break
            use()
            if (img:=read_chest()) is not None:break
            time.sleep(.75)
        if img is None:
            snap(f'check{kind}{n:02d}')
            raise SystemExit('Inspect chest '+str(n))
        finish_chest(n,img,kind)
def main():
    global h,pid
    w=[(hw,info[1]) for hw,info in find().items() if info[0]=='game']
    if len(w)!=1:raise SystemExit('Need one game')
    h,pid=w[0]
    focus(h)
    guard()
    if sys.argv[1]=='first':
        func('verify')
        func('c01',1)
        use()
        snap('first')
    elif sys.argv[1]=='open':
        open_all(int(sys.argv[2]),int(sys.argv[3]))
    elif sys.argv[1]=='carts':
        open_all(int(sys.argv[2]),6,'m')
    elif sys.argv[1]=='portal':
        func('verify')
        func('portal_site',3.5)
        func('portal_test',1.0)
        snap('portal_test')
    elif sys.argv[1]=='proof':
        func('verify')
        guard()
        press(h,pid,191)
        time.sleep(.2)
        entertext(h,pid,'tp @s 167.5 49 -314.5 180 -20')
        press(h,pid,13)
        time.sleep(.9)
        press(h,pid,112)
        try:
            time.sleep(.25)
            snap('portal_lit')
        finally:
            press(h,pid,112)
if __name__=='__main__':main()
