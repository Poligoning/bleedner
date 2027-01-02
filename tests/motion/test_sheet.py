"""The picture of a motion: its size, that it is the same each time, that the version before shows, and what is refused."""
import os,struct,subprocess,sys,tempfile,zlib
B=os.environ.get('BLEEDNER') or 'bleedner'; D=tempfile.mkdtemp()
BODY='body = box(0.3,0.2,1.7,at=(0,0,0.9)) | bind(p)\nsword = box(0.03,0.9,0.05,at=(-0.45,-0.5,0.8)) | bind(p,"hand_r")\n'
def script(name,motion,clips='clips(cut=0.8, once=["cut"])',body=BODY):
    f=os.path.join(D,name+'.pipe'); open(f,'w').write(f'{clips}\nrig = skeleton("biped",1.8)\n{motion}\n{body}'); return f
def run(*a,ok=True):
    r=subprocess.run([B,'motion',*a],capture_output=True,text=True,cwd=D,timeout=60); out=r.stdout+r.stderr
    assert (r.returncode==0)==ok,(a,out[-600:]); assert 'panic' not in out and 'trap' not in out,out; return out
def png(f):
    b=open(f,'rb').read(); assert b[:8]==b'\x89PNG\r\n\x1a\n'; w,h=struct.unpack('>II',b[16:24]); i=8; z=b''
    while i<len(b):
        n,=struct.unpack('>I',b[i:i+4]); z+=b[i+8:i+8+n] if b[i+4:i+8]==b'IDAT' else b''; i+=12+n
    raw=zlib.decompress(z); px=bytearray(); s=w*3
    for y in range(h):
        row=bytearray(raw[y*(s+1)+1:(y+1)*(s+1)]); assert raw[y*(s+1)]==1
        for x in range(3,s): row[x]=(row[x]+row[x-3])&255
        px+=row
    return w,h,bytes(px)
def sheet(f,*a,name='o'):
    o=os.path.join(D,name+'.png'); run(f,'--out',o,*a); return png(o)
CUT='k = keys(t,[(0,0),(0.3,-1),(0.45,1,"in"),(0.8,0)])\np = pose(rig, arm_r=(60*k,%d+40*k,0))'
GHOST=bytes((226,219,238))
def test_picture():
    f=script('a',CUT%10); a=sheet(f,'--clip','cut'); assert a[0]==1200 and 500<a[1]<1300,a[:2]
    assert sheet(f,'--clip','cut')==a and GHOST not in a[2]
def test_before():
    f,g=script('a',CUT%10),script('b',CUT%60); a=sheet(f,'--clip','cut','--since',g); assert GHOST in a[2]
    # The same version twice: no ghost looks out from behind the body.
    same=sheet(f,'--clip','cut','--since',f); assert same[2].count(GHOST)<a[2].count(GHOST)/20
def test_same_ends():
    # The left hand is the fastest now, but the picture goes on with the right one, seen from the right.
    f=script('r','k = keys(t,[(0,0),(0.4,1),(0.8,0)])\np = pose(rig, arm_r=(60*k,0,0), arm_l=(10*k,0,0))',body=''); g=script('s','k = keys(t,[(0,0),(0.4,1),(0.8,0)])\np = pose(rig, arm_r=(60*k,0,0), arm_l=(110*k,0,0))',body='')
    assert sheet(g,'--since',f)==sheet(g,'--since',f,'--trace','hand_r,hand_l')!=sheet(g,'--since',f,'--trace','hand_l,hand_r')
def test_ends_and_times():
    f=script('a',CUT%10); a=sheet(f,'--clip','cut'); b=sheet(f,'--clip','cut','--trace','head,foot_l'); assert a!=b
    c=sheet(f,'--clip','cut','--times','0,0.2,0.4,0.8'); assert c[0]==1200
    sheet(f,'--clip','cut','--trace','sword')
def test_only_bones():
    sheet(script('c',CUT%10,body=''),'--clip','cut')
    sheet(script('d','p = cycle(rig,clip)',clips='clips("walk")',body=''))
    sheet(script('e','p = pose(rig)',clips='clips(still=1)',body=''))
def test_other_skeletons():
    for kind,move in (('quadruped','walk'),('bird','flap')):
        f=os.path.join(D,kind+'.pipe'); open(f,'w').write(f'clips("{move}")\nrig = skeleton("{kind}",1)\np = cycle(rig,clip)\n'); sheet(f)
    f=os.path.join(D,'own.pipe'); open(f,'w').write('clips(swing=1)\nrig = skeleton([("a",(0,0,0),(0,0,1),0),("b",0,(0,0,2),"a")])\np = pose(rig,b=40*sin(6.2832*t))\nrod = cylinder(0.1,2,at=(0,0,1)) | bind(p)\n'); sheet(f)
def test_loose_sword():
    f=script('l','p = pose(rig, arm_r=(200*t,0,0))',body='body = box(0.3,0.2,1.7,at=(0,0,0.9)) | bind(p)\nblade = box(0.03,0.9,0.05) | move(*bone(p,"hand_r"))\n'); sheet(f,'--clip','cut','--trace','blade')
def test_refused():
    f=script('a',CUT%10); o=os.path.join(D,'x.png')
    assert 'no bone or part' in run(f,'--clip','cut','--out',o,'--trace','wing',ok=False)
    assert 'no clip is named' in run(f,'--clip','jump','--out',o,ok=False)
    assert 'at most' in run(f,'--clip','cut','--out',o,'--trace','head,hand_l,hand_r,foot_l',ok=False)
    g=os.path.join(D,'n.pipe'); open(g,'w').write('clips(a=1)\nb = box(1,1,1)\n'); assert 'no skeleton' in run(g,'--out',o,ok=False)
    run(f,'--since',os.path.join(D,'gone.pipe'),'--clip','cut','--out',o,ok=False)
if __name__=='__main__':
    bad=0
    for k,v in list(globals().items()):
        if k.startswith('test_'):
            try: v(); print('ok',k)
            except Exception as e: bad=1; print('FAILED',k,str(e)[:700])
    sys.exit(bad)
