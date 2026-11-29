from pathlib import Path
import struct
from test_cpu import CPU,labels
P=Path(__file__).parent
p=(P/'PUNKS_DONT_DIE_V15_3_FASES.tap').read_bytes(); blocks=[]; i=0
while i<len(p):
 n=int.from_bytes(p[i:i+2],'little'); b=p[i+2:i+2+n]; assert len(b)==n
 chk=0
 for v in b: chk^=v
 assert chk==0;blocks.append(b);i+=n+2
assert i==len(p) and len(blocks)==16
files=[]
for h,d in zip(blocks[::2],blocks[1::2]):
 assert h[0]==0 and d[0]==255 and len(h)==19
 typ=h[1];name=h[2:12].decode().strip();size,addr,extra=struct.unpack('<HHH',h[12:18]);data=d[1:-1];assert size==len(data)>0;files.append((name,addr,data))
assert [n for n,_,_ in files]==['PUNKS DIE','PDD MAIN','PDD BANK0','PDD BANK1','PDD BANK4','PDD BANK6','PDD SPRITE','PDD TITLE']
# Compare actual TAP payloads against built files, not just preloaded simulator banks.
for name,addr,data in files[1:]:
 if name=='PDD MAIN': assert addr==0x6000 and data==(P/'main.bin').read_bytes()
 elif name=='PDD SPRITE': assert addr==0xdb00 and data==(P/'bank7.bin').read_bytes()[0x1b00:]
 elif name=='PDD TITLE': assert addr==0x4000 and data==(P/'TITULO.scr').read_bytes()
 else: assert addr==0xc000 and data==(P/f'bank{name[-1]}.bin').read_bytes()
# Independently invoke AY sound routine 130 times for victory (no automatic IRQ in harness).
c=CPU()
for n in ('beat','stepmusic'):c.w(labels[n],0)
c.w(labels['playing'],4)
for i in range(130):
 c.push(0x5d10);c.pc=labels['sound']
 for _ in range(1000):
  if c.pc==0x5d10:break
  c.step()
 else:raise AssertionError('sound did not return')
assert c.val('stepmusic')==12 and c.val('playing')==0
assert c.ay[8:11]==[0,0,0]
print('PASS: 8 valid nonempty TAP files; victory AY 12 steps, stops once.')
