"""Motion: planted feet, loops, files with movement (good and broken ones), layers, look and shapes in the .glb."""
import json,math,os,struct,subprocess,sys,tempfile
B=os.environ.get('BLEEDNER') or 'bleedner'; D=tempfile.mkdtemp()
def run(src,*a,name='a',ok=True):
    f=os.path.join(D,name+'.pipe'); open(f,'w').write(src); r=subprocess.run([B,'eval',*a,f],capture_output=True,text=True,cwd=D,timeout=60)
    assert (r.returncode==0)==ok,(src[:200],r.stdout[-400:],r.stderr[-400:]); return r.stdout+r.stderr
def glb(src,name='a'):
    o=os.path.join(D,name+'.glb'); out=run(src,'--scene','--out',o,name=name); b=open(o,'rb').read(); n=struct.unpack_from('<I',b,12)[0]; return json.loads(b[20:20+n]),b[28+n:],out
def acc(j,b,i):
    a=j['accessors'][i]; v=j['bufferViews'][a['bufferView']]; k={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]; assert a['componentType']==5126
    x=struct.unpack_from(f"<{a['count']*k}f",b,v['byteOffset']); return [x[i:i+k] for i in range(0,len(x),k)]
def nums(src): return [float(x) for x in run(src).split('NUMS')[1].split('END')[0].replace('(',' ').replace(')',' ').replace('[',' ').replace(']',' ').replace(',',' ').split()]
ONCE='jump turn wave attack hit pickup'.split(); LOOPS='walk run idle crouch climb swim sit fall dance'.split()
J='["hips","head","hand_l","hand_r","foot_l","foot_r"]'
def joints(p): return nums(f'rig = skeleton("biped",1.8)\np = {p}\nprint("NUMS",[bone(p,j) for j in {J}],"END")\n')
def far(a,b): return max(abs(x-y) for x,y in zip(a,b))
def test_loops():
    for w in LOOPS: assert far(joints(f'cycle(rig,"{w}",0)'),joints(f'cycle(rig,"{w}",1)'))<1e-6,w
def test_once():
    still=joints('cycle(rig,"idle",0)')
    for w in ONCE:
        assert far(joints(f'cycle(rig,"{w}",0)'),still)<2e-3,w
        if w!='turn': assert far(joints(f'cycle(rig,"{w}",1)'),still)<2e-3,w
        assert joints(f'cycle(rig,"{w}",1)')==joints(f'cycle(rig,"{w}",3)'),w
    assert far(joints('cycle(rig,"sitdown",1)'),joints('cycle(rig,"sit",0)'))<2e-2
def test_planted():
    # Flat on the ground from .2 to .28 of a cycle: the ankle stays where it is.
    for w in ('walk','crouch'): assert far(joints(f'cycle(rig,"{w}",.2,travel=true)')[12:15],joints(f'cycle(rig,"{w}",.28,travel=true)')[12:15])<1e-3,w
BVH='''HIERARCHY
ROOT Hips
{
 OFFSET 0 0 0
 CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation
 JOINT Spine
 {
  OFFSET 0 10 0
  CHANNELS 3 Zrotation Xrotation Yrotation
  JOINT Head
  {
   OFFSET 0 40 0
   CHANNELS 3 Zrotation Xrotation Yrotation
   End Site
   {
    OFFSET 0 20 0
   }
  }
  JOINT LeftArm
  {
   OFFSET 18 35 0
   CHANNELS 3 Zrotation Xrotation Yrotation
   JOINT LeftForeArm
   {
    OFFSET 28 0 0
    CHANNELS 3 Zrotation Xrotation Yrotation
    JOINT LeftHand
    {
     OFFSET 25 0 0
     CHANNELS 3 Zrotation Xrotation Yrotation
     End Site
     {
      OFFSET 10 0 0
     }
    }
   }
  }
 }
 JOINT LeftUpLeg
 {
  OFFSET 9 0 0
  CHANNELS 3 Zrotation Xrotation Yrotation
  JOINT LeftLeg
  {
   OFFSET 0 -42 0
   CHANNELS 3 Zrotation Xrotation Yrotation
   JOINT LeftFoot
   {
    OFFSET 0 -42 0
    CHANNELS 3 Zrotation Xrotation Yrotation
    End Site
    {
     OFFSET 0 -5 12
    }
   }
  }
 }
}
MOTION
Frames: 3
Frame Time: 0.5
'''
def bvh(rows): return BVH+''.join(' '.join(map(str,r))+'\n' for r in rows)
N=6+3*8
def row(**k):
    r=[0]*N; r[1]=90
    for a,v in k.items(): r[int(a[1:])]=v
    return r
def test_bvh():
    # LeftArm (its numbers start at 12) goes from straight out to straight up.
    open(D+'/a.bvh','w').write(bvh([row(),row(c12=45),row(c12=90)]))
    at=lambda t:nums(f'rig = skeleton("biped",1.8)\np = motion(rig,"a.bvh",{t})\nprint("NUMS",bone(p,"arm_l"),bone(p,"hand_l"),"END")\n')
    a=at(0); c=at(1); assert a[3]-a[0]>.4 and abs(a[5]-a[2])<.02,a; assert c[5]-c[2]>.4 and abs(c[3]-c[0])<.02,c
def test_broken():
    good=bvh([row(),row(),row()])
    for k,s in enumerate([good[:300],good[:-60],good.replace('Frames: 3','Frames: 99999999999'),good.replace('CHANNELS 6','CHANNELS 99999999'),good.replace('Frame Time: 0.5','Frame Time: nan'),'','}'*1000,'HIERARCHY\n'+'ROOT a\n{\n'*5000]):
        open(D+f'/b{k}.bvh','w').write(s); out=run(f'rig=skeleton("biped",1)\np=motion(rig,"b{k}.bvh",0)\n',ok=False); assert 'error' in out and 'panic' not in out,out
    j,b,_=glb('clips("walk")\nrig=skeleton("biped",1.8)\np=cycle(rig,"walk")\nx=sphere(0.1,at=(0,0,1.7))|bind(p)\n','good'); raw=open(D+'/good.glb','rb').read()
    import random; random.seed(1)
    for k in range(30):
        c=bytearray(raw)
        for _ in range(20): c[random.randrange(20,len(c))]=random.randrange(256)
        open(D+'/c.glb','wb').write(c[:random.randrange(40,len(c))] if k%3==0 else c); f=D+'/c.pipe'; open(f,'w').write('rig=skeleton("biped",1)\np=motion(rig,"c.glb",0.3)\nx=sphere(0.1,at=(0,0,0.9))|bind(p)\n')
        r=subprocess.run([B,'eval',f],capture_output=True,text=True,cwd=D,timeout=30); assert r.returncode in (0,1) and 'panic' not in r.stderr,r.stderr[-300:]
def test_back():
    # A clip that Bleedner wrote comes back as it was.
    glb('clips("walk")\nrig=skeleton("biped",1.8,names="mixamo")\np=cycle(rig,"walk")\nx=sphere(0.1,at=(0,0,1.7))|bind(p)\n','w')
    a=joints('motion(rig,"w.glb",0.3,clip="walk")'); b=joints('cycle(rig,"walk",0.3/1.1)'); d=[a[0]-b[0],a[1]-b[1]]
    a=[x-(d[i%3] if i%3<2 else 0) for i,x in enumerate(a)]; assert far(a,b)<.02,(a,b)
def test_layer_look():
    w=joints('cycle(rig,"walk",.3)'); l=joints('layer(cycle(rig,"walk",.3),cycle(rig,"wave",.5),["arm_r"])'); assert far(w[:9],l[:9])<1e-9 and far(w[12:],l[12:])<1e-9 and far(w[9:12],l[9:12])>.2
    n=nums('rig=skeleton("biped",1.8)\np=look(rig,(5,0,1.7))\nprint("NUMS",bone(p,"head"),bone(p,"head",1),"END")'); assert all(map(math.isfinite,n))
FACE='clips(talk=1)\nrig=skeleton("biped",1.8)\np=pose(rig,head=(0,0,20*sin(2*pi*t)))\nx=sphere(0.1,at=(0,0,1.7))|morph("aa",[((0,-0.1,1.7),(0,0.03,0),0.05)],sin(pi*t))|morph("blink",[((0,-0.1,1.75),(0,0,-0.02),0.03)],0)%s\n'
def test_morph():
    for tail in ('','|bind(p,"head")'):
        j,b,_=glb(FACE%tail); m=j['meshes'][0]; assert m['extras']['targetNames']==['aa','blink'] and m['weights']==[0,0] and len(m['primitives'][0]['targets'])==2
        c=[(c,a) for a in j['animations'] for c in a['channels'] if c['target']['path']=='weights']; assert len(c)==1; s=c[0][1]['samplers'][c[0][0]['sampler']]
        w=[x[0] for x in acc(j,b,s['output'])]; assert len(w)==2*len(acc(j,b,s['input'])) and abs(max(w[::2])-1)<.01 and max(w[1::2])==0
        d=max(math.dist(x,(0,0,0)) for x in acc(j,b,m['primitives'][0]['targets'][0]['POSITION'])); assert .025<d<=.0301,d
    assert 'two shapes' in run('x=sphere(1)|morph("a",[((0,0,1),(0,0,1),1)])|morph("a",[((0,0,1),(0,0,1),1)])\n',ok=False)
def test_moving_points():
    j,b,out=glb('render(frames=12,fps=12)\nx=sphere(0.3)|deform(twist,angle=60*sin(2*pi*t))|scale(1,1,1+0.3*sin(2*pi*t))\n'); assert j['meshes'][0].get('extras') and 'stills' not in out
    a=j['animations'][0]; c=a['channels'][0]; s=a['samplers'][c['sampler']]; T=[acc(j,b,t['POSITION']) for t in j['meshes'][0]['primitives'][0]['targets']]; w=acc(j,b,s['output']); assert len(w)%len(T)==0 and 0<=min(x[0] for x in w) and max(x[0] for x in w)<=1.0001
    j,b,_=glb('render(frames=12,fps=12)\nrig=skeleton("biped",1)\np=pose(rig,head=(0,0,20*sin(2*pi*t)))\neye=sphere(0.03)|scale(1,1,1-0.8*sin(pi*t)**2)|move(0,-0.06,0.9)|bind(p,"head")\n'); assert j['meshes'][0].get('extras') and j['skins']
    _,_,out=glb('render(frames=4,fps=4)\nx=cyl(0.3,1,segs=8+4*frame)\n'); assert 'stills' in out
if __name__=='__main__':
    for k,f in list(globals().items()):
        if k.startswith('test_') and (len(sys.argv)<2 or k in sys.argv[1:]): f(); print('ok',k)
