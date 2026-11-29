from test_cpu import CPU,labels,P
from PIL import Image
import numpy as np,json

def setv(c,**kw):
 for n,v in kw.items():c.w(labels[n],v)
def until(c,name,keys=0,limit=1500000):
 c.keys=keys
 for i in range(limit):
  if c.pc==labels[name]:return
  c.step()
 raise AssertionError((name,hex(c.pc)))
def card(c,n):
 until(c,'cardtone');h=c.halts
 until(c,'cardrelease');assert c.halts-h==50
 until(c,'cardpress');assert c.page&8==0
 # actual visible normal screen, no HUD
 save(c,f'transicion_{n}.png',5)
 until(c,'loop',16)
 c.run_frame(0)
def fresh(n=1):
 c=CPU();setv(c,phase=n);card(c,n);return c
def call(c,name):
 sentinel=0x5d10;oldpc,oldsp=c.pc,c.sp;c.push(sentinel);c.pc=labels[name]
 for _ in range(1500000):
  if c.pc==sentinel:break
  c.step()
 else:raise AssertionError(name+' no return')
 assert c.sp==oldsp;c.pc=oldpc
def bitmap(c,bank):
 data=c.ram[bank];return np.unpackbits(np.stack([np.frombuffer(data[((y&0xc0)<<5)+((y&7)<<8)+((y&0x38)<<2):((y&0xc0)<<5)+((y&7)<<8)+((y&0x38)<<2)+32],np.uint8) for y in range(192)]),axis=1).astype(bool)
def save(c,name,bank=None):
 bank=(7 if c.val('target') else 5) if bank is None else bank;bits=bitmap(c,bank);attr=np.frombuffer(c.ram[bank][6144:6912],np.uint8).reshape(24,32).repeat(8,0).repeat(8,1);pal=np.array([[0,0,0],[0,0,205],[205,0,0],[205,0,205],[0,205,0],[0,205,205],[205,205,0],[205,205,205],[0,0,0],[0,0,255],[255,0,0],[255,0,255],[0,255,0],[0,255,255],[255,255,0],[255,255,255]],np.uint8);Image.fromarray(pal[np.where(bits,attr&7,(attr>>3)&7)+((attr>>6)&1)*8]).resize((768,576),Image.Resampling.NEAREST).save(P/name)
def checkmap(c,n):
 im=np.asarray(Image.open(P/f'original_fase{n}_816x160.png').convert('1'));data=np.packbits(im,axis=1).tobytes();assert c.ram[2][:16320]==data
 shifted=np.packbits(im[:,4:-4],axis=1) if False else None
 return im
def checkresources(c):
 for k in (0,1,2,3,4,6):
  b=(P/f'bank{k}.bin').read_bytes();off=16320 if k in (2,3) else 0;assert c.ram[k][off:len(b)]==b[off:],k
for n in range(1,4):
 c=fresh(n);im=checkmap(c,n);checkresources(c);save(c,f'fase{n}_real.png')
 for cam in (1,24,69,70):
  for target,changed,bank,start in [(128,0,7,cam*8),(0,1,5,cam*8-4)]:
   setv(c,target=target,camchanged=changed,camera=cam,movedir=0,boss=0);c.page=0x17 if target else 0x1f;call(c,'background')
   assert np.array_equal(bitmap(c,bank)[:160],im[:,start:start+256]),(n,cam,target)
 c=fresh(n);setv(c,px=85,grab=0);c.run_frame(0);assert c.val('boss')==1
 setv(c,px=89,bossclock=11,health=8,respawn=0,safe=0);c.run_frame(0);save(c,f'jefe{n}_real.png')
 if n==3:assert c.val('bullet')==1
 setv(c,bossclock=20,px=90,attack=0,hitdone=0,face=0,jump=0,bosshp=1,health=8);c.run_frame(16);assert c.val('won')==1 and c.val('bosshp')==0
 if n<3:
  # hold fire initially, then release during transition; card function verifies timing.
  card(c,n+1);assert c.val('phase')==n+1 and c.val('boss')==0;checkmap(c,n+1);checkresources(c)
 else:
  until(c,'finaldelay',16);h=c.halts;until(c,'finalrelease',16);assert c.halts-h==50;assert c.ram[5][:6912]==(P/'FINAL.scr').read_bytes();save(c,'final_real.png',5);until(c,'finalpress',0);until(c,'titlewait',16);assert c.ram[5][:6912]==(P/'TITULO.scr').read_bytes();checkresources(c)
 print('PASS phase',n,'exact pixels, 4px intermediate scroll, boss, defeat and progression',flush=True)
# title selector and cheat; title initial block is already loaded
c=CPU();c.pc=labels['titleentry'];c.ram[5][:6912]=(P/'TITULO.scr').read_bytes();until(c,'titlepress')
def poll(keys=0,num=0):
 c.keys=keys;c.number=num
 for _ in range(500):c.step()
poll(0,3);assert c.val('phase')==3
poll(4);poll(0);poll(4);poll(0);assert c.val('cheatcount')==2
poll(16);assert c.val('cheat')==1
poll(0);c.keys=16;until(c,'start',16);card(c,3);assert c.val('cheat')==1;checkmap(c,3)
setv(c,px=25,bx=27,bullet=1,health=8,respawn=0);c.run_frame(0);assert c.val('health')==8
print('PASS title selector 1–3, cheat, invulnerability')
# GAME OVER title restoration
c=fresh();setv(c,health=0,lives=1);until(c,'go_wait');h=c.halts;until(c,'titlewait');assert c.halts-h==150;assert c.ram[5][:6912]==(P/'TITULO.scr').read_bytes();checkresources(c)
print('PASS GAME OVER 150 HALTs and lossless title restore')
