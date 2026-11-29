# Minimal instruction-level validation harness for this prototype. Not a timing/ULA emulator.
from pathlib import Path
import json
from PIL import Image
import numpy as np
P=Path(__file__).parent
labels=json.loads((P/'symbols.json').read_text())
class CPU:
 def __init__(self):
  self.r=[0]*8;self.pc=0x6000;self.sp=0x5fff;self.ix=0;self.z=0;self.c=0;self.page=0;self.ram=[bytearray(16384) for _ in range(8)];self.halts=0;self.keys=0;self.ay_register=0;self.ay=[0]*16;self.ay_writes=[];self.i=0;self.ram[5][0x2000:]=(P/'main.bin').read_bytes();
  for k in (0,1,2,3,4,6,7):
   b=(P/f'bank{k}.bin').read_bytes();self.ram[k][:len(b)]=b
  self.number=0
 def bank(self,a):return (5 if a<0x8000 else 2 if a<0xc000 else self.page&7,a&0x3fff)
 def m(self,a):
  if a<0x4000: return 0
  b,o=self.bank(a);return self.ram[b][o]
 def w(self,a,v):
  assert a>=0x4000,hex(a);b,o=self.bank(a);self.ram[b][o]=v&255
 def f(self):v=self.m(self.pc);self.pc=(self.pc+1)&65535;return v
 def fw(self):return self.f()|(self.f()<<8)
 def pair(self,n):return (self.r[2*n]<<8)|self.r[2*n+1] if n<3 else self.sp
 def setpair(self,n,v):
  v&=65535
  if n<3:self.r[2*n]=v>>8;self.r[2*n+1]=v&255
  else:self.sp=v
 def get(self,n):return self.m(self.pair(2)) if n==6 else self.r[n]
 def set(self,n,v):
  if n==6:self.w(self.pair(2),v)
  else:self.r[n]=v&255
 def push(self,v):self.sp=(self.sp-2)&65535;self.w(self.sp,v);self.w(self.sp+1,v>>8)
 def pop(self):v=self.m(self.sp)|(self.m(self.sp+1)<<8);self.sp+=2;return v
 def alu(self,n,v):
  a=self.r[7]
  if n==0:t=a+v;self.c=t>255
  elif n==2 or n==7:t=a-v;self.c=t<0
  elif n==4:t=a&v;self.c=0
  elif n==5:t=a^v;self.c=0
  elif n==6:t=a|v;self.c=0
  else:raise ValueError(n)
  self.z=(t&255)==0
  if n!=7:self.r[7]=t&255
 def cond(self,n):return [not self.z,self.z,not self.c,self.c][n]
 def step(self):
  ip=self.pc;o=self.f()
  if o in (0x00,0xf3,0xfb):return
  if o==0x76:self.halts+=1;return
  if o==0xdd:
   q=self.f()
   if q==0x21:self.ix=self.fw()
   elif q==0x09:self.ix=(self.ix+self.pair(0))&65535
   elif q==0x23:self.ix+=1
   elif q==0xe1:self.ix=self.pop()
   elif q in (0x5e,0x56,0x86):
    v=self.m(self.ix+self.f());self.alu(0,v) if q==0x86 else self.set((q>>3)&7,v)
   else:raise ValueError(hex(ip),hex(o),hex(q))
  elif o==0xed:
   q=self.f()
   if q in (0x56,0x5e,0x47):pass
   elif q==0x79:
    if self.pair(0)==0x7ffd:self.page=self.r[7]
    elif self.pair(0)==0xfffd:self.ay_register=self.r[7]&15
    elif self.pair(0)==0xbffd:self.ay[self.ay_register]=self.r[7];self.ay_writes.append((self.ay_register,self.r[7]))
   elif q==0x5b:
    a=self.fw();self.setpair(1,self.m(a)|(self.m(a+1)<<8))
   elif q==0x53:
    a=self.fw();v=self.pair(1);self.w(a,v);self.w(a+1,v>>8)
   elif q in (0xa0,0xb0):
    n=self.pair(0) if q==0xb0 else 1
    assert n<=24576,n
    for _ in range(n):
     h=self.pair(2);d=self.pair(1);self.w(d,self.m(h));self.setpair(2,h+1);self.setpair(1,d+1)
    self.setpair(0,self.pair(0)-n)
   elif q==0x42:
    t=self.pair(2)-self.pair(0)-int(self.c);self.setpair(2,t);self.c=t<0;self.z=(t&65535)==0
   elif q==0x44:v=self.r[7];self.r[7]=(-v)&255;self.z=v==0;self.c=v!=0
   else:raise ValueError(hex(ip),hex(o),hex(q))
  elif o==0xcb:
   q=self.f();g=q>>6;n=q&7;bit=(q>>3)&7;v=self.get(n)
   if g==1:self.z=not bool(v&(1<<bit))
   elif g==3:self.set(n,v|(1<<bit))
   elif g==0 and bit==7:self.c=v&1;self.set(n,v>>1);self.z=(v>>1)==0
   else:raise ValueError(hex(ip),hex(o),hex(q))
  elif o==0x0f:v=self.r[7];self.c=v&1;self.r[7]=(v>>1)|((v&1)<<7)
  elif o==0xdb:
   port=self.f();a=self.r[7];v=255
   if port==0x1f:v=0
   elif port==0xfe:
    if a==0xf7 and self.number:v^=1<<(self.number-1)
    if a==0xdf:v^=(1 if self.keys&1 else 0)|(2 if self.keys&2 else 0)
    if a==0xfb and self.keys&8:v^=1
    if a==0xfd and self.keys&4:v^=1
    if a==0x7f and self.keys&16:v^=1
   self.r[7]=v
  elif o==0xd3:self.f()
  elif o==0x10:
   d=self.f();self.r[0]=(self.r[0]-1)&255
   if self.r[0]:self.pc=(self.pc+(d if d<128 else d-256))&65535
  elif o in (0x01,0x11,0x21,0x31):self.setpair(o>>4,self.fw())
  elif o in (0x09,0x19,0x29,0x39):t=self.pair(2)+self.pair(o>>4);self.setpair(2,t);self.c=t>65535
  elif o==0x0b:self.setpair(0,self.pair(0)-1)
  elif o in (0x03,0x13,0x23):n=o>>4;self.setpair(n,self.pair(n)+1)
  elif o in (0x12,0x1a):
   if o==0x12:self.w(self.pair(1),self.r[7])
   else:self.r[7]=self.m(self.pair(1))
  elif o in (0x22,0x2a,0x32,0x3a):
   a=self.fw()
   if o==0x22:v=self.pair(2);self.w(a,v);self.w(a+1,v>>8)
   elif o==0x2a:self.setpair(2,self.m(a)|(self.m(a+1)<<8))
   elif o==0x32:self.w(a,self.r[7])
   else:self.r[7]=self.m(a)
  elif o==0xeb:v=self.pair(1);self.setpair(1,self.pair(2));self.setpair(2,v)
  elif o in (0xc5,0xd5,0xe5,0xf5):
   n=(o>>4)&3;self.push(self.pair(n) if n<3 else (self.r[7]<<8)|(int(self.z)<<6)|int(self.c))
  elif o in (0xc1,0xd1,0xe1,0xf1):
   n=(o>>4)&3;v=self.pop()
   if n<3:self.setpair(n,v)
   else:self.r[7]=v>>8;self.z=bool(v&64);self.c=bool(v&1)
  elif o==0xcd:a=self.fw();self.push(self.pc);self.pc=a
  elif o==0xc9:self.pc=self.pop()
  elif o in (0xc0,0xc8,0xd0,0xd8):
   if self.cond((o-0xc0)//8):self.pc=self.pop()
  elif o==0xc3:self.pc=self.fw()
  elif o in (0xc2,0xca,0xd2,0xda):
   a=self.fw()
   if self.cond((o-0xc2)//8):self.pc=a
  elif 0x40<=o<0x80:self.set((o>>3)&7,self.get(o&7))
  elif 0x80<=o<0xc0:self.alu((o>>3)&7,self.get(o&7))
  elif o&0xc7==0x06:self.set((o>>3)&7,self.f())
  elif o&0xc7 in (0x04,0x05):n=(o>>3)&7;v=(self.get(n)+(1 if o&7==4 else -1))&255;self.set(n,v);self.z=v==0
  elif o in (0xc6,0xd6,0xe6,0xee,0xf6,0xfe):self.alu((o>>3)&7,self.f())
  else:raise ValueError(hex(ip),hex(o))
 def run_frame(self,keys):
  self.keys=keys;goal=self.halts+1
  for _ in range(1500000):
   self.step()
   if self.halts==goal:return
  raise RuntimeError('no halt')
 def val(self,n):return self.m(labels[n])
 def screen(self,path):
  # At HALT just before swap: target screen is fully drawn.
  b=7 if self.val('target') else 5
  data=self.ram[b];v=np.zeros((192,32),np.uint8)
  for y in range(192):
   o=((y&0xc0)<<5)+((y&7)<<8)+((y&0x38)<<2);v[y]=np.frombuffer(data[o:o+32],np.uint8)
  Image.fromarray(np.unpackbits(v,axis=1)*255).resize((768,576),Image.Resampling.NEAREST).save(path)
if __name__=='__main__':
 c=CPU();c.run_frame(0);c.screen(P/'prueba_frame_inicio.png')
 for i in range(65):c.run_frame(1 if i<32 else 0)
 c.screen(P/'prueba_frame_minions.png');print('frames',c.halts,'camera',c.val('camera'),'player',c.val('px'),'enemies',[c.val('ex'+str(i)) for i in range(3)],'health',c.val('health'),'grab',c.val('grab'))
 for i in range(30):c.run_frame(16|(1 if i%4<2 else 2))
 print('post struggle',c.val('grab'),c.val('health'),c.val('score'));c.screen(P/'prueba_frame_combate.png')
