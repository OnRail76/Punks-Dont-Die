from pathlib import Path
import struct, zipfile, json
import numpy as np
from PIL import Image,ImageDraw,ImageFont
OUT=Path(__file__).parent
# Tiny Z80 assembler, explicit opcodes + labels.
class Asm:
 def __init__(s):s.b=bytearray();s.labels={};s.fix=[]
 def emit(s,*a):s.b.extend(a)
 def label(s,n): assert n not in s.labels,n;s.labels[n]=0x6000+len(s.b)
 def word(s,x):
  if isinstance(x,str):s.fix.append((len(s.b),x));x=0
  s.b.extend(struct.pack('<H',x))
 def op(s,o,x):s.emit(o);s.word(x)
 def jp(s,l,c=0xc3):s.op(c,l)
 def call(s,l):s.op(0xcd,l)
 def lda(s,l):s.op(0x3a,l)
 def sta(s,l):s.op(0x32,l)
 def hl(s,l):s.op(0x21,l)
 def de(s,l):s.op(0x11,l)
 def bc(s,l):s.op(0x01,l)
 def ix(s,l):s.emit(0xdd,0x21);s.word(l)
 def finish(s):
  for p,l in s.fix:struct.pack_into('<H',s.b,p,s.labels[l])
  return bytes(s.b)
a=Asm(); e=a.emit; L=a.label; J=a.jp; C=a.call; A=a.lda; S=a.sta; H=a.hl; D=a.de; B=a.bc; X=a.ix
# Resident code 6000-7FFF; original active map in bank 2, preshifted copy in bank 3.
# Resources packed into banks 0/1/2/3/4/6; active-map prefixes are reserved.
from scipy.ndimage import binary_dilation
from pack_lossless import compress
WIDTH=816; STRIDE=WIDTH//8; MAPSIZE=STRIDE*160; CHUNK=2040; NCHUNKS=MAPSIZE//CHUNK; END=STRIDE-32; DELTA=96-END
raw=np.fromfile(OUT/'frames_nuevos.bin',np.uint8).reshape(-1,2,48,6)
sprites=bytearray();ptr=[]
for i in range(19):
 if i in (14,15):
  ptr.extend(ptr[(i-2)*2:(i-2)*2+2]);continue
 for direction in range(2):
  f=raw[i].copy();pix,mask=np.unpackbits(f,axis=2).astype(bool);halo=binary_dilation(~mask,structure=np.array([[1,1,1]]));halo[-1,:]=False
  f=np.packbits(np.stack([pix&~mask,~halo]),axis=2)
  if direction:f=np.packbits(np.unpackbits(f,axis=2)[:,:,::-1],axis=2)
  ptr.append(0xdb00+len(sprites));active=np.flatnonzero(np.any(f[1]!=255,axis=1));top,bottom=int(active[0]),int(active[-1])+1;sprites.extend((top,bottom-top))
  for y in range(top,bottom):
   pix,mask=f[:,y];nz=np.flatnonzero(mask!=255)
   if len(nz)==0:sprites.append(0);continue
   lo,hi=int(nz[0]),int(nz[-1]);sprites.append(lo*8+hi-lo+1)
   for j in range(lo,hi+1):sprites.extend((int(mask[j]),int(pix[j])&(~int(mask[j])&255)))
sprpages=(len(sprites)+255)//256;assert sprpages*256<=0x2500
hudsrc=0xc000;rowsrc=hudsrc+1024;gosrc=rowsrc+384
# Phase assets and secondary actor frames use the spare banks. Each object stays inside a bank.
# The two active maps occupy only 12800 bytes each. Their tails hold immutable resources.
titlepack=compress((OUT/'TITULO.scr').read_bytes())
banks={0:bytearray(1024+384+288),1:bytearray(titlepack),2:bytearray(MAPSIZE),3:bytearray(MAPSIZE),4:bytearray(),6:bytearray()}
records=[]; pending={}
def store(name,data):
 pending[name]=bytes(data);return name
finalref=store('final',compress((OUT/'FINAL.scr').read_bytes()))
maprefs=[]
mapdirs=[d for d in sorted((OUT/'maps').glob('[0-9][0-9]_*')) if 'UNDERGROUND' not in d.name and 'GROUND_ZERO' not in d.name]
for i,d in enumerate(mapdirs,1):
 # Exact contiguous original pixels: remove the metro entrance entirely in phase 1.
 src=Image.open(d/'TRAMADO_SIN_REDUCCION.png').convert('1') if i!=1 else Image.open(OUT/'MAPA_NO_FUTURE_ORIGINAL.png').convert('1')
 x=0 if i==1 else 1024-WIDTH
 im=src.crop((x,0,x+WIDTH,160));im.save(OUT/f'original_fase{i}_{WIDTH}x160.png')
 data=np.packbits(np.asarray(im),axis=1).tobytes();assert len(data)==MAPSIZE
 for off in range(0,len(data),CHUNK):maprefs.append(store(d.name+'/'+str(off//CHUNK),compress(data[off:off+CHUNK])))
# John uses the actual V12 frames; others use the converted bank. Select meaningful poses.
# order idle, windup, attack high, attack low, recovery, death, move1, move2
bossnames=['john','kowalsky','jesus']
bossposes=[['idle','windup','high_attack','low_attack','hit','death','walk1','walk2'],['idle','windup','throw','charge1','hit','death','walk1','walk2'],['idle','high_ready','high_attack','low_attack','recover','death','walk1','walk2'],['idle','cup_ready','cup_attack','cup_high','hit','death','walk1','walk2'],['idle','energy_ready','energy1','energy2','hit','death','float1','float2']]
def frame(folder,name):
 d=OUT/folder;meta={x['name']:x for x in json.loads((d/'frames.json').read_text())};m=meta[name];b=(d/'frames_sparse.bin').read_bytes();return b[m['packed_offset']:m['packed_offset']+m['packed_length']]
bossrefs=[]
for folder,poses in zip(bossnames,[bossposes[i] for i in (0,2,4)]):
 refs=[store(folder+'/'+pose,frame(folder,pose)) for pose in poses[:6]];bossrefs+=refs
gunposes=['walk1_L','walk2_L','aim2_L','shot2_L','run1_R','run2_R','death3_L','death4_L']
gunrefs=[store('pistolitas/'+pose,frame('pistolitas',pose)) for pose in gunposes]
bombposes=['fall','fuse1','fuse2','warning','blast','smoke1','smoke2']
bombrefs=[store('dinamita/'+pose,frame('dinamita',pose)) for pose in bombposes]
# Allocate all variable resources largest first, minimizing unusable tails.
fontbin=(OUT/'FUENTE_PUNK_8x8.bin').read_bytes();fontorder=(OUT/'FUENTE_orden.txt').read_text();fontmap={ch:fontbin[i*8:i*8+8] for i,ch in enumerate(fontorder)}
cardrefs=[]
for i in range(1,4):
 im=np.concatenate([np.unpackbits(np.frombuffer(fontmap[ch],np.uint8)).reshape(8,8) for ch in f'FASE 0{i}'],axis=1)
 cardrefs.append(store('card'+str(i),np.packbits(im.repeat(2,axis=1).repeat(2,axis=0),axis=1).tobytes()))
alloc={}
for name,data in sorted(pending.items(),key=lambda z:-len(z[1])):
 choices=sorted((16384-len(v)-len(data),k) for k,v in banks.items() if len(v)+len(data)<=16384)
 if not choices:raise ValueError(('out of bank space',name,len(data),{k:len(v) for k,v in banks.items()}))
 _,k=choices[0];o=len(banks[k]);banks[k].extend(data);records.append((name,k,o,len(data)));alloc[name]=(k,0xc000+o,len(data))
maprefs,bossrefs,gunrefs,bombrefs,cardrefs=[[alloc[n] for n in refs] for refs in (maprefs,bossrefs,gunrefs,bombrefs,cardrefs)]
finalbank,finaladdr,finallen=alloc[finalref]
print('base sprite bytes',len(sprites),'banks', {k:len(v) for k,v in banks.items()})
# helpers
# paging: A=page register; keep BANKM in sync
L('start');e(0xf3,0xed,0x56,0xaf);S('titleactive');e(0xf3);a.op(0x31,0x5fff);e(0x3e,0x10);C('page');H(rowsrc);D(0x5b80);B(384);e(0xed,0xb0);C('reset');C('im2');C('phasecard');C('loadphase');e(0x3e,3);S('lives');e(0x3e,0x80);S('target');e(0xaf);S('tick');S('beat');S('stepmusic');e(0x3c);S('playing')
# copy bank0 sprite payload to bank7 in chunks through screen RAM 4000
# always use chunked copy
# sprite > screen RAM: chunk via fixed map data? use 512-byte temporary in 6E00; loop 17 pages, last padded.
# discard above erroneous unused register loads, no LDIR executed for >6912.
L('startinit');e(0xaf,0xd3,0xfe);C('init');C('im2');J('loop')
L('im2')
# private IM2 handler: no ROM paging or keyboard interrupts during play
H(0x5e00);D(0x5e01);B(256);e(0x36,0x5f,0xed,0xb0);e(0x3e,0xc3);S(0x5f5f);H('irq');a.op(0x22,0x5f60);e(0x3e,0x5e,0xed,0x47,0xed,0x5e,0xc9)
L('loop');e(0xfb);C('keys');C('update');C('hazards');A('cheat');e(0xb7);J('nocure',0xca);e(0x3e,8);S('health');L('nocure');C('background');C('actors');C('hud');e(0xfb,0x76,0xf3);A('target');e(0xb7);J('shownormal',0xca);e(0x3e,0x1f);C('page');e(0xaf);S('target');J('loop')
L('shownormal');e(0x3e,0x17);C('page');e(0x3e,0x80);S('target');J('loop')
L('page');S(0x5b5c);B(0x7ffd);e(0xed,0x79,0xc9)
L('init');
# Init both attribute planes while bank 7 is paged in.
for base in [0x4000,0xc000]:
 H(base+0x1800);D(base+0x1801);B(767);e(0x36,0x47,0xed,0xb0)
 H(base+0x1800+640);D(base+0x1800+641);B(127);e(0x36,0x46,0xed,0xb0)
# Load the original-derived HUD from bank 0, after the sprite payload, into normal screen.
e(0x3e,0x10);C('page');H(hudsrc);X('rows');B(320);e(0xdd,0x09,0x3e,32)
L('hudinitnormal');e(0xf5,0xdd,0x5e,0,0xdd,0x56,1,0xdd,0x23,0xdd,0x23);B(32);e(0xed,0xb0,0xf1,0x3d);J('hudinitnormal',0xc2)
# Mirror normal HUD to shadow screen in bank 7, preserving fixed row layout.
e(0x3e,0x17);C('page');X('rows');B(320);e(0xdd,0x09,0x3e,32)
L('hudinitalt');e(0xf5,0xdd,0x5e,0,0xdd,0x56,1,0xdd,0x23,0xdd,0x23,0xeb,0x54,0x5d,0xcb,0xfa);B(32);e(0xed,0xb0,0xf1,0x3d);J('hudinitalt',0xc2)
e(0xc9)
# Keyboard and Kempston, C=bit mask
L('keys');e(0x0e,0,0x3e,0xdf,0xdb,0xfe,0xcb,0x47);J('kleft',0xc2);e(0xcb,0xc1)
L('kleft');e(0xcb,0x4f);J('kup',0xc2);e(0xcb,0xc9)
L('kup');e(0x3e,0xfb,0xdb,0xfe,0xcb,0x47);J('kdown',0xc2);e(0xcb,0xd9)
L('kdown');e(0x3e,0xfd,0xdb,0xfe,0xcb,0x47);J('kfire',0xc2);e(0xcb,0xd1)
L('kfire');e(0x3e,0x7f,0xdb,0xfe,0xcb,0x47);J('kjoy',0xc2);e(0xcb,0xe1)
L('kjoy');e(0xdb,0x1f,0x57,0xe6,0xe0);J('keydone',0xc2);e(0x7a,0xe6,0x1f,0xb1,0x4f)
L('keydone');e(0x79);S('input');e(0xc9)
# gameplay. input flags; every second render move. jumping height table.
L('update');e(0xaf);S('camchanged');A('tick');e(0x3c);S('tick');A('health');e(0xb7);J('alive',0xc2);A('deathseen');e(0xb7);J('deathwait',0xc2);e(0x3e,1);S('deathseen');e(0x3e,8);S('sfx');A('lives');e(0xb7);J('deathwait',0xca);e(0x3d);S('lives')
L('deathwait');A('deathseen');e(0x3c);S('deathseen');A('lives');e(0xb7);J('gameoverwait',0xca);A('deathseen');e(0xfe,13);J('updateend',0xda)
e(0x3e,8);S('health');e(0x3e,100);S('respawn');e(0x3e,6);S('safe');e(0x3e,5);S('sfx');e(0xaf);[S(x) for x in ('deathseen','grab','attack','jump','landing','eg0','eg1','eg2','struggle')];e(0xc9)
L('gameoverwait');A('deathseen');e(0xfe,13);J('updateend',0xda);J('gameover')
L('newgame');J('returntitle')
L('alive');A('won');e(0xb7);J('notwon',0xca);e(0x3c);S('won');e(0xfe,12);J('updateend',0xda);A('phase');e(0xfe,3);J('finalwait',0xca);e(0x3c);S('phase');e(0xf3);A('score');e(0xf5);C('reset');e(0xf1);S('score');C('phasecard');C('loadphase');e(0x3e,0x17);C('page');C('init');e(0x3e,0x80);S('target');e(0x3e,1);S('playing');e(0xfb,0xc9)
L('finalwait');e(0xf3);C('mute');e(0x3e,0x10+finalbank);C('page');H(finaladdr);D(0x4000);C('decompress');e(0xaf);S('beat');S('stepmusic');e(0x3e,4);S('playing');e(0x06,50,0xfb);L('finaldelay');e(0x76,0x05);J('finaldelay',0xc2);L('finalrelease');C('keys');A('input');e(0xe6,16);J('finalrelease',0xc2);L('finalpress');C('keys');A('input');e(0xe6,16);J('finalpress',0xca);J('returntitle')
L('notwon');
# Timers are measured in logic updates, not 50 Hz hardware frames.
for timer in ('safe','landing','attack'):
 A(timer);e(0xb7);J('timer_'+timer,0xca);e(0x3d);S(timer);L('timer_'+timer)
# Keep direction stable during a swing; otherwise turn immediately.
A('attack');e(0xfe,4);J('faceok',0xd2)
A('input');e(0xe6,2);J('faceright',0xca);e(0x3e,1);S('face');J('faceok')
L('faceright');A('input');e(0xe6,1);J('faceok',0xca);e(0xaf);S('face')
# Jump only on a fresh press. Landing has a short recovery.
L('faceok');A('jump');e(0xb7);J('jumpstart',0xca);e(0x3c,0xfe,10);J('jumpstore',0xda);e(0x3e,3);S('landing');e(0xaf);J('jumpstore')
L('jumpstart');A('grab');e(0xb7);J('nojump',0xc2);A('landing');e(0xb7);J('nojump',0xc2);A('previnput');e(0xe6,8);J('nojump',0xc2);A('input');e(0xe6,8);J('nojump',0xca);e(0xaf);S('airused');e(0x3e,1);J('jumpstore')
L('nojump');e(0xaf)
L('jumpstore');S('jump');A('input');S('previnput')
# Ground attacks auto-repeat at a controlled cadence; one air attack per jump.
A('grab');e(0xb7);J('movetick',0xc2);A('attack');e(0xb7);J('movetick',0xc2);A('landing');e(0xb7);J('movetick',0xc2);A('input');e(0xe6,16);J('movetick',0xca)
A('jump');e(0xb7);J('groundattack',0xca);A('airused');e(0xb7);J('movetick',0xc2);e(0x3e,1);S('airused');e(0x3e,2);J('attackstart')
L('groundattack');A('input');e(0xe6,4);J('attackstart',0xca);e(0x3e,1)
L('attackstart');S('kind');e(0x3e,5);S('attack');e(0xaf);S('hitdone')
L('movetick');A('grab');e(0xb7);J('moveparity',0xca);A('input');e(0xe6,16);J('enemyupdate',0xca);A('input');e(0xe6,3);J('enemyupdate',0xca);A('struggle');e(0x3c);S('struggle');e(0xfe,2);J('enemyupdate',0xda)
L('breakgrab');e(0xaf);S('grab');S('struggle');e(0x3e,1);S('release');e(0x3e,10);S('safe');e(0x3e,3);S('sfx');J('enemyupdate')
L('moveparity');A('target');e(0xb7);J('enemyupdate',0xc2)
L('move');A('landing');e(0xb7);J('enemyupdate',0xc2);A('jump');e(0xb7);J('movetest',0xc2);A('input');e(0xe6,4);J('enemyupdate',0xc2);A('attack');e(0xfe,4);J('enemyupdate',0xd2)
L('movetest');A('input');e(0xe6,2);J('mright',0xca);e(0x3e,1);S('movedir');C('bodyblock');J('enemyupdate',0xda);A('boss');e(0xb7);J('leftnormal',0xca);A('px');e(0xfe,99-DELTA);J('enemyupdate',0xda);J('enemyupdate',0xca);L('leftnormal');A('px');e(0xfe,3);J('enemyupdate',0xca);e(0x3d);S('px');J('enemyupdate')
L('mright');A('input');e(0xe6,1);J('enemyupdate',0xca);e(0xaf);S('movedir');C('bodyblock');J('enemyupdate',0xda);A('px');e(0xfe,117-DELTA);J('enemyupdate',0xd2);e(0x3c);S('px');J('enemyupdate')
L('enemyupdate');A('boss');e(0xb7);J('bossupdate',0xc2);A('px');e(0xfe,111-DELTA);J('bossenter',0xd2)
A('px');e(0xd6,15);J('camzero',0xda);e(0xfe,END+1);J('camstore',0xda);e(0x3e,END);J('camstore')
L('camzero');e(0xaf)
L('camstore');e(0x47);A('camera');e(0xb8);J('camsame',0xca);e(0x78);S('camera');e(0x3e,1);S('camchanged');L('camsame');e(0xaf);S('grab')
# Three independent enemies; work registers reused for all slots.
for i in range(3):
 for n in ('ex','dead','eg'):
  A(n+str(i));S(n)
 e(0x3e,i);S('slot');C('gunone' if i==1 else 'enemyone')
 for n in ('ex','dead','eg'):
  A(n);S(n+str(i))
# Swing after movement/approach, before resolving new grabs.
C('hitcheck')
for i in range(3):
 if i==1:A('gunmode');e(0xb7);J('nograb1',0xc2)
 A('dead'+str(i));e(0xb7);J('nograb'+str(i),0xc2)
 A('eg'+str(i));e(0xb7);J('countgrab'+str(i),0xc2)
 A('respawn');e(0xb7);J('nograb'+str(i),0xc2);A('safe');e(0xb7);J('nograb'+str(i),0xc2)
 A('jump');e(0xfe,3);J('lowgrab'+str(i),0xda);e(0xfe,8);J('nograb'+str(i),0xda);L('lowgrab'+str(i))
 A('px');e(0x47);A('ex'+str(i));e(0x90);J('absgrab'+str(i),0xd2);e(0xed,0x44)
 L('absgrab'+str(i));e(0xfe,3);J('nograb'+str(i),0xd2);e(0x3e,1);S('eg'+str(i));e(0xaf);S('jump');S('attack')
 L('countgrab'+str(i));A('grab');e(0x3c);S('grab')
 L('nograb'+str(i))
e(0xaf);S('release');A('grab');e(0xb7);J('nograbs',0xca);A('tick');e(0xe6,15);J('updateend',0xc2);A('health');e(0xb7);J('updateend',0xca);e(0x47);A('grab');e(0x4f,0x78,0x91);J('healthok',0xd2);e(0xaf);L('healthok');S('health');e(0x3e,5);S('sfx');J('updateend')
L('nograbs');e(0xaf);S('struggle')
L('updateend');e(0xc9)
L('enemyone');A('release');e(0xb7);J('enorelease',0xca);A('eg');e(0xb7);J('enorelease',0xca);e(0xaf);S('eg');A('px');e(0x47);A('ex');e(0xb8);J('pushleft',0xda);e(0xc6,5,0xfe,125);J('pushstore',0xda);e(0x3e,124);J('pushstore')
L('pushleft');e(0xd6,5);J('pushstore',0xd2);e(0x3e,0)
L('pushstore');S('ex');e(0xc9)
L('enorelease');A('dead');e(0xb7);J('enemylive',0xca);e(0x3c,0xfe,10);J('deadstore',0xda);e(0xaf);S('dead');S('eg');A('slot');e(0xfe,2);J('spawnleft',0xca);e(0x87,0x87,0xc6,20,0x47);A('px');e(0x80,0xfe,125);J('spawnstore',0xda);e(0x3e,124);J('spawnstore')
L('spawnleft');A('px');e(0xd6,24);J('spawnstore',0xd2);e(0x3e,0)
L('spawnstore');S('ex');e(0xc9)
L('deadstore');S('dead');e(0xc9)
L('enemylive');A('eg');e(0xb7,0xc0)
# Keep a little distance rather than overlapping the player on the ground.
A('tick');e(0xe6,1,0xc0);A('px');e(0x47);A('ex');e(0x90);J('chaseright',0xda);e(0xfe,3,0xd8);A('ex');e(0x3d);S('ex');e(0xc9)
L('chaseright');e(0xed,0x44,0xfe,3,0xd8);A('ex');e(0x3c);S('ex');e(0xc9)
# Body collision when grounded or low in jump. Carry means blocked.
L('bodyblock');A('boss');e(0xb7);J('bodyclear',0xc2);A('jump');e(0xfe,3);J('bodylow',0xda);e(0xfe,8);J('bodyclear',0xda)
L('bodylow');
for i in range(3):
 A('dead'+str(i));e(0xb7);J('body_skip'+str(i),0xc2);A('ex'+str(i));S('ex');C('bodyone');e(0xd8);L('body_skip'+str(i))
L('bodyclear');e(0xaf,0xc9)
L('bodyone');A('px');e(0x47);A('ex');e(0x90);J('bodyleft',0xda);e(0x47);A('movedir');e(0xb7);J('miss',0xc2);e(0x78,0xfe,3,0xc9)
L('bodyleft');e(0xed,0x44,0x47);A('movedir');e(0xb7);J('miss',0xca);e(0x78,0xfe,3,0xc9)
# Active window 5,4; choose nearest target facing SID; max one per swing.
L('hitcheck');A('attack');e(0xfe,4,0xd8);A('hitdone');e(0xb7,0xc0)
for i in range(3): A('eg'+str(i));e(0xb7,0xc0)
A('kind');e(0xfe,2);J('hitground',0xc2);A('jump');e(0xb7,0xc8,0xfe,4);J('hitfind',0xda);e(0xfe,7,0xd8);J('hitfind')
L('hitground');A('jump');e(0xb7,0xc0)
L('hitfind');e(0x3e,255);S('best');S('bestslot')
for i in range(3):
 A('dead'+str(i));e(0xb7);J('skip_hit'+str(i),0xc2);A('ex'+str(i));S('ex');C('hitone');J('skip_hit'+str(i),0xd2);e(0x47);A('best');e(0xb8);J('skip_hit'+str(i),0xda);J('skip_hit'+str(i),0xca);e(0x78);S('best');e(0x3e,i);S('bestslot');L('skip_hit'+str(i))
for i in range(3):
 A('bestslot');e(0xfe,i);J('nextkill'+str(i),0xc2);e(0x3e,1);S('dead'+str(i));S('hitdone');e(0x3e,3);S('sfx');e(0x3e,2);S('safe');A('score');e(0x3c);S('score');e(0xc9);L('nextkill'+str(i))
e(0xc9)
L('hitone');A('px');e(0x47);A('ex');e(0x90);J('hitright',0xd2);e(0xed,0x44,0x47);A('face');e(0xb7);J('miss',0xca);e(0x78);J('hitdist')
L('hitright');e(0x47);A('face');e(0xb7);J('miss',0xc2);e(0x78)
L('hitdist');e(0xfe,5,0xc9)
L('miss');e(0xaf,0xc9)
L('reset');e(0xaf);[S(x) for x in ('camera','face','attack','jump','grab','won','score','struggle','release','dead0','dead1','dead2','eg0','eg1','eg2','safe','landing','previnput','airused','deathseen','boss','bossclock','sfx','respawn','gunmode','gunclock','bullet','bombclock','bomb','camchanged')];e(0x3e,8);S('px');e(0x3e,23);S('ex0');e(0x3e,28);S('ex1');e(0x3e,0);S('ex2');e(0x3e,8);S('health');e(0xc9)
# background redraw 32 LDI per line; 160 scanlines
L('background');A('target');e(0xb7);J('bgfull',0xc2);A('camchanged');e(0xb7);J('bgfull',0xca);A('boss');e(0xb7);J('bgfull',0xc2);A('movedir');e(0xb7);J('bghalfleft',0xc2);A('camera');e(0x3d);J('bghalfstore');L('bghalfleft');A('camera');L('bghalfstore');S('camrender');e(0x3e,0x1b);C('page');H(0xc000);A('camrender');e(0x5f,0x16,0,0x19);X('rows');e(0x3e,160);C('bgrow');e(0x3e,0x1f);C('page');e(0xc9)
L('bgfull');H(0x8000);A('camera');e(0x5f,0x16,0,0x19);X('rows');e(0x3e,160);J('bgrow')
L('bgrow');e(0xf5,0xdd,0x5e,0,0xdd,0x56,1,0xdd,0x23,0xdd,0x23);A('target');e(0xb2,0x57);B(32)
for _ in range(32):e(0xed,0xa0)
B(STRIDE-32);e(0x09,0xf1,0x3d);J('bgrow',0xc2);e(0xc9)

# actor renderer: choose frame index in A (within ids), dir from dir, x from drawx, y from drawy.
L('actors');A('respawn');e(0xb7);J('sidvis',0xca);e(0xe6,8);J('drawothers',0xc2);L('sidvis');A('health');e(0xb7);J('siddead',0xca);A('won');e(0xb7);J('sidwin',0xc2);A('jump');e(0xb7);J('sidjump',0xc2);A('grab');e(0xb7);J('sidhit',0xc2);A('attack');e(0xfe,4);J('sidattack',0xd2);A('input');e(0xe6,4);J('sidlow',0xc2);A('input');e(0xe6,3);J('sididle',0xca);A('tick');e(0xe6,6,0xcb,0x3f,0x3c);J('siddraw')
L('sididle');e(0xaf);J('siddraw')
L('sidlow');A('attack');e(0xfe,4,0x3e,6);J('siddraw',0xda);A('kind');e(0xfe,1,0x3e,6);J('siddraw',0xc2);e(0x3e,7);J('siddraw')
L('sidattack');A('attack');e(0xfe,4,0x3e,0);J('siddraw',0xda);A('kind');e(0xfe,1,0x3e,5);J('siddraw',0xc2);e(0x3e,7);J('siddraw')
L('sidjump');A('attack');e(0xfe,4,0x3e,8);J('siddraw',0xda);A('kind');e(0xfe,2,0x3e,8);J('siddraw',0xc2);e(0x3e,9);J('siddraw')
L('sidhit');e(0x3e,10);J('siddraw')
L('siddead');e(0x3e,18);J('siddraw')
L('sidwin');e(0x3e,11)
L('siddraw');S('frame');A('face');S('dir');A('camera');e(0x47);A('px');e(0x90,0xd6,3);S('drawx');A('jump');e(0x5f,0x16,0);H('jumpheights');e(0x19,0x7e,0x47,0x3e,96,0x90);S('drawy');A('frame');C('sprite')
# Draw three enemies, skip off-screen and avoid cell overruns.
L('drawothers');A('boss');e(0xb7);J('bossdraw',0xc2)
for i in range(3):
 for n in ('ex','dead','eg'):
  A(n+str(i));S(n)
 C('drawgun' if i==1 else 'drawenemy')
C('drawhazards');e(0xc9)
L('drawenemy');A('dead');e(0xfe,5,0xd0);A('camera');e(0x47);A('ex');e(0x90,0xd8,0xfe,3,0xd8,0xfe,30,0xd0,0xd6,3);S('drawx');e(0x3e,96);S('drawy');A('px');e(0x47);A('ex');e(0xb8,0x3e,0);J('edir',0xda);e(0x3c)
L('edir');S('dir');A('dead');e(0xb7);J('edead',0xc2);A('eg');e(0xb7);J('egrab',0xc2);A('tick');e(0xe6,12,0xcb,0x3f,0xcb,0x3f,0xc6,12);J('edraw')
L('egrab');e(0x3e,16);J('edraw')
L('edead');e(0x3e,17)
L('edraw');C('sprite');e(0xc9)
# sprite draw: each row [offset*8+count,mask,pix...] . IX points to screen rows.
L('sprite');e(0x87,0x47);A('dir');e(0x80,0x87,0x5f,0x16,0);H('ptrs');e(0x19,0x5e,0x23,0x56,0xeb);L('spritehl');e(0x7e,0x23,0x87,0x4f,0x06,0,0x7e,0x23);S('sheight');e(0xe5);A('drawy');e(0x87,0x5f,0x16,0);H('rows');e(0x19,0xe5,0xdd,0xe1,0xdd,0x09,0xe1);A('sheight');e(0x47)
L('srow');e(0xc5,0x7e,0x23,0xb7);J('snext',0xca);e(0x4f,0xe6,7,0x47,0x79,0x0f,0x0f,0x0f,0xe6,7,0x4f);A('drawx');e(0x81,0xdd,0x86,0,0x5f,0xdd,0x56,1);A('target');e(0xb2,0x57)
L('spix');e(0x1a,0xa6,0x23,0xb6,0x23,0x12,0x13,0x10);# djnz rel
# compute offset
rel=a.labels['spix']-(0x6000+len(a.b)+1);e(rel&255)
L('snext');e(0xdd,0x23,0xdd,0x23,0xc1,0x05);J('srow',0xc2);e(0xc9)
# Dynamic HUD: 8 segments of six pixels, rendered as six packed bytes.
L('hud');A('boss');e(0xb7);J('hudnormal',0xca);C('hudboss');L('hudnormal');A('health');e(0x87,0x47,0x87,0x80,0x5f,0x16,0);H('energytable');e(0x19);A('target');e(0xf6,0x50,0x57,0x1e,0xc9,0x06,8)
L('hrow');e(0xc5,0xd5,0xe5);B(6);e(0xed,0xb0,0xe1,0xd1,0x14,0xc1,0x05);J('hrow',0xc2)
# Convert 8-bit kills to hundreds/tens/ones; digit routine preserves C (remainder).
A('score');e(0x0e,0)
L('hundred');e(0xfe,100);J('hundreddone',0xda);e(0xd6,100,0x0c);J('hundred')
L('hundreddone');e(0x47,0x79,0x48,0x1e,0xd6);C('digit');e(0x79,0x0e,0)
L('ten');e(0xfe,10);J('tendone',0xda);e(0xd6,10,0x0c);J('ten')
L('tendone');e(0x47,0x79,0x48,0x1e,0xd7);C('digit');e(0x79,0x1e,0xd8);C('digit');e(0xaf,0x1e,0xd9);C('digit');e(0xaf,0x1e,0xda);C('digit');e(0xaf,0x1e,0xdd);C('digit');A('phase');e(0x1e,0xde);C('digit')
for i in range(3):
 A('lives');e(0xfe,i+1,0x3e,11);J('skull'+str(i),0xda);e(0x3e,10);L('skull'+str(i));e(0x1e,0xd1+i);C('digit')
e(0xc9)
L('digit');e(0xc5,0x87,0x87,0x87,0x4f,0x06,0);H('digits');e(0x09);A('target');e(0xf6,0x50,0x57,0x06,8)
L('digitrow');e(0x7e,0x12,0x23,0x14,0x05);J('digitrow',0xc2);e(0xc1,0xc9)
# End-of-stage duel. John holds the right end of the arena and alternates high/low chain strikes.
L('bossenter');e(0x3e,1);S('boss');e(0x3e,15);S('bosshp');e(0x3e,END);S('camera');e(0xaf);[S(x) for x in ('grab','bossclock','eg0','eg1','eg2','bullet','bomb')];e(0xc9)
L('bossupdate');A('bossclock');e(0x3c);S('bossclock');e(0xe6,31,0x47);A('bosshp');e(0xb7,0xc8)
# Player hits during recovery, within reach, facing right, once per swing.
A('attack');e(0xfe,4);J('bosshitplayer',0xda);A('hitdone');e(0xb7);J('bosshitplayer',0xc2);A('face');e(0xb7);J('bosshitplayer',0xc2);A('px');e(0xfe,115-DELTA);J('bosshitplayer',0xda);A('jump');e(0xb7);J('bosshitplayer',0xc2);A('bossclock');e(0xe6,31,0xfe,16);J('bosshitplayer',0xda);e(0x3e,1);S('hitdone');e(0x3e,4);S('sfx');A('bosshp');e(0x3d);S('bosshp');J('bosshitplayer',0xc2);e(0x3e,1);S('won');A('score');e(0xc6,10);S('score');e(0x3e,8);S('sfx');e(0xc9)
L('bosshitplayer');A('bossclock');e(0xe6,31,0xfe,12,0xc0);A('respawn');e(0xb7,0xc0);A('safe');e(0xb7,0xc0);A('phase');e(0xfe,1);J('bossranged',0xc2);A('px');e(0xfe,113-DELTA,0xd8);J('bossdodge');L('bossranged');A('phase');e(0xfe,2,0xc0);A('px');e(0xfe,112-DELTA,0xd8);L('bossdodge');A('bossclock');e(0xe6,32);J('bosslow',0xc2);A('input');e(0xe6,4,0xc0);J('bossdamage');L('bosslow');A('jump');e(0xfe,2);J('bossdamage',0xda);e(0xfe,9,0xd8)
L('bossdamage');A('health');e(0xb7,0xc8,0x3d);S('health');e(0x3e,5);S('sfx');e(0x3e,8);S('safe');e(0xc9)
L('bossdraw');e(0x3e,21);S('drawx');A('phase');e(0xfe,2);J('bossxok',0xc2);A('bossclock');e(0xe6,63,0xfe,44);J('bossxok',0xda);e(0xfe,48);J('bossxok',0xd2);e(0x3e,18);S('drawx');L('bossxok');e(0x3e,96);S('drawy');A('bosshp');e(0xb7,0x3e,5);J('bossrender',0xca);A('bossclock');e(0xe6,31,0xfe,8,0x3e,0);J('bossrender',0xda);A('bossclock');e(0xe6,31,0xfe,12,0x3e,1);J('bossrender',0xda);A('bossclock');e(0xe6,31,0xfe,16,0x3e,4);J('bossrender',0xd2);A('bossclock');e(0xe6,32,0x3e,2);J('bossrender',0xca);e(0x3e,3);L('bossrender');e(0x47);A('phase');e(0x3d,0x87,0x4f,0x87,0x81,0x80);H('bossrefs');C('extrasprite');J('drawbossbullet')
# Original short AY punk pulse. IRQ driven: B bass, C sparse fifths, A noise/SFX.
L('sound');A('playing');e(0xb7,0xc8,0xfe,1);J('gameaudio',0xca);J('jingle');L('gameaudio');A('beat');e(0xb7);J('musicdec',0xc2)
A('stepmusic');e(0xe6,15,0x87,0x87,0x5f,0x16,0);H('riff');e(0x19)
for reg in (2,3,4,5):
 e(0x56,0x23,0x3e,reg);C('ay')
A('stepmusic');e(0x3c);S('stepmusic');e(0x3e,6);S('beat')
L('musicdec');A('beat');e(0x3d);S('beat');e(0xc6,3,0x57,0x3e,9);C('ay');A('beat');e(0x57,0x3e,10);C('ay')
e(0x16,0x31,0x3e,7);C('ay');A('sfx');e(0xb7);J('drum',0xca);e(0x3d);S('sfx');e(0xc6,7,0x57,0x3e,8);C('ay');A('sfx');e(0x87,0xc6,5,0x57,0x3e,6);J('ay')
L('drum');A('beat');e(0xfe,5,0x16,0);J('drumvol',0xc2);e(0x16,4);L('drumvol');e(0x3e,8);C('ay');e(0x16,12,0x3e,6);J('ay')
L('ay');B(0xfffd);e(0xed,0x79);B(0xbffd);e(0x7a,0xed,0x79,0xc9)
L('mute');e(0xaf);S('playing');e(0x16,0)
for reg in (8,9,10):e(0x3e,reg);C('ay')
e(0xc9)
L('irq');e(0xf5,0xc5,0xd5,0xe5);A('respawn');e(0xb7);J('irqdone',0xca);e(0x3d);S('respawn');L('irqdone');C('sound');C('blinktitle');e(0xe1,0xd1,0xc1,0xf1,0xfb,0xed,0x4d)
L('blinktitle');A('titleactive');e(0xb7,0xc8);A('titleclock');e(0x3c);S('titleclock');e(0xe6,16,0x3e,0x45);J('blinkcolor',0xca);e(0x3e,0x46);L('blinkcolor');e(0x57)
# write fourteen cells in each of two title rows, preserve original black paper
H(0x5a2c);e(0x06,14);L('blinkrow1');e(0x72,0x23,0x05);J('blinkrow1',0xc2);H(0x5a4c);e(0x06,14);L('blinkrow2');e(0x72,0x23,0x05);J('blinkrow2',0xc2);e(0xc9)
# Keep a copy of the title in unused bank 1; restore without another tape load.
L('titleentry');e(0xf3,0xaf,0xd3,0xfe);a.op(0x31,0x5fff);e(0x3e,0x11);C('page');C('im2');J('titlemusic')
L('titlemusic');e(0x3e,1);S('titleactive');e(0xaf);[S(x) for x in ('beat','stepmusic','respawn','cheat','cheatcount','titleprev')];e(0x3e,1);S('phase');e(0x3e,2);S('playing');e(0xfb);L('titlewait');C('keys');A('input');e(0xe6,16);J('titlewait',0xc2)
L('titlepress');C('keys');C('titlecontrol');A('input');e(0xe6,16);J('titlepress',0xca);A('cheatcount');e(0xfe,2);J('titlestart',0xda);A('cheat');e(0xb7);J('titlestart',0xc2);e(0x3e,1);S('cheat');C('cheatnotice');J('titlewait');L('titlestart');e(0xf3);C('mute');J('start')
L('titlecontrol');A('input');e(0xe6,4,0x47);A('titleprev');e(0xb7);J('titlestore',0xc2);e(0x78,0xb7);J('titlestore',0xca);A('cheatcount');e(0xfe,2);J('titlestore',0xd2);e(0x3c);S('cheatcount');L('titlestore');e(0x78);S('titleprev');e(0x3e,0xf7,0xdb,0xfe,0x47)
for i in range(3):
 e(0x78,0xe6,1<<i);J('selectnext'+str(i),0xc2);e(0x3e,i+1);S('phase');e(0xc9);L('selectnext'+str(i))
e(0xc9)
L('cheatnotice');e(0xf3);C('mute');H('cheattext');X(0x5b80);B(0);e(0xdd,0x09);H('cheattext');D(0x4000+10);e(0x06,8);L('cheatrow');e(0xc5,0xd5);B(12);e(0xed,0xb0,0xd1,0x14,0xc1,0x05);J('cheatrow',0xc2);H(0x580a);D(0x580b);B(11);e(0x36,0x44,0xed,0xb0);e(0x16,0x80,0x3e,0);C('ay');e(0x16,0,0x3e,1);C('ay');e(0x16,0x3e,0x3e,7);C('ay');e(0x16,12,0x3e,8);C('ay');e(0xfb,0x76,0x76,0x76);e(0x16,0,0x3e,8);C('ay');e(0xc9)
# Arcade GAME OVER, red on black, 150 interrupts, then restore title.
L('gameover');e(0xf3);a.op(0x31,0x5fff);C('mute');e(0x3e,0x10);C('page');H(0x4000);D(0x4001);B(6143);e(0x36,0,0xed,0xb0);H(0x5800);D(0x5801);B(767);e(0x36,0x42,0xed,0xb0)
H(gosrc);X(0x5b80+80*2);e(0x3e,16)
L('go_row');e(0xf5,0xdd,0x5e,0,0xdd,0x56,1,0xdd,0x23,0xdd,0x23,0x7b,0xc6,7,0x5f);B(18);e(0xed,0xb0,0xf1,0x3d);J('go_row',0xc2)
# B preserved by interrupt. Count 150 real 50Hz HALTs.
e(0xaf);S('beat');S('stepmusic');e(0x3e,3);S('playing');e(0x06,150,0xfb);L('go_wait');e(0x76,0x05);J('go_wait',0xc2);L('returntitle');e(0xf3);a.op(0x31,0x5fff);C('mute');e(0x3e,0x11);C('page');H(0xc000);D(0x4000);C('decompress');J('titlemusic')
# 16-step riff: original, dry syncopated power-fifth pulse, no source material.
L('riff');
for note in [40,40,43,40,46,45,40,40,43,40,48,46,45,43,41,40]:
 for pitch in (note,note+19):
  period=round(1773400/(16*440*2**((pitch-69)/12)));a.word(period)
# BASIC bank selectors (fixed code, ROM 48, maintain BANKM).
for bank in (0,1,2,3,4,6,7):
 L('loadbank'+str(bank));e(0x3e,0x10+bank);J('page')
# Pistolitas occasionally replaces the second front minion after a kill.
L('gunone');A('gunmode');e(0xb7);J('guninactive',0xca);A('dead');e(0xb7);J('gundeath',0xc2);A('gunclock');e(0xb7);J('gunapproach',0xca);e(0x3c);S('gunclock');e(0xfe,13);J('gunfire',0xca);e(0xfe,14);J('gunwait',0xda);e(0xfe,32);J('gunretire',0xd2);A('ex');e(0xc6,2,0xfe,125);J('gunretire',0xd2);S('ex');e(0xc9)
L('gunfire');A('ex');S('bx');e(0x3e,1);S('bullet');e(0x3e,4);S('sfx');L('gunwait');e(0xc9)
L('gunapproach');A('px');e(0x47);A('ex');e(0x90);J('gunretire',0xda);e(0xfe,9);J('gunaim',0xda);A('tick');e(0xe6,1,0xc0);A('ex');e(0x3d);S('ex');e(0xc9)
L('gunaim');e(0x3e,1);S('gunclock');e(0xc9)
L('gundeath');e(0x3c);S('dead');e(0xfe,6,0xd8);L('gunretire');e(0xaf);S('gunmode');S('gunclock');e(0x3e,9);S('dead');J('enemyone')
L('guninactive');A('dead');e(0xfe,9);J('enemyone',0xc2);A('tick');e(0xe6,32);J('enemyone',0xca);C('enemyone');e(0x3e,1);S('gunmode');e(0xaf);S('gunclock');e(0xc9)
L('drawgun');A('gunmode');e(0xb7);J('drawenemy',0xca);A('camera');e(0x47);A('ex');e(0x90,0xd8,0xfe,3,0xd8,0xfe,30,0xd0,0xd6,3);S('drawx');e(0x3e,96);S('drawy');A('dead');e(0xb7);J('gundrawalive',0xca);e(0xfe,4,0x3e,6);J('gunrender',0xda);e(0x3c);J('gunrender');L('gundrawalive');A('gunclock');e(0xfe,14);J('gunwalkout',0xd2);e(0xfe,13,0x3e,3);J('gunrender',0xca);A('gunclock');e(0xb7,0x3e,2);J('gunrender',0xc2);A('tick');e(0xe6,4,0xcb,0x3f,0xcb,0x3f);J('gunrender');L('gunwalkout');A('tick');e(0xe6,4,0xcb,0x3f,0xcb,0x3f,0xc6,4);L('gunrender');H('gunrefs');J('extrasprite')
L('bossprojectile');A('won');e(0xb7);J('clearhaz',0xc2);A('phase');e(0xfe,3,0xd8);L('bossprojactive');A('bossclock');e(0xe6,31,0xfe,12);J('bossprojmove',0xc2);A('bossclock');e(0xe6,32,0x3e,1);J('bossprojtype',0xca);e(0x3c);L('bossprojtype');S('bullet');e(0x3e,118-DELTA);S('bx');e(0x3e,4);S('sfx');e(0xc9)
L('bossprojmove');A('bullet');e(0xb7,0xc8);A('bx');e(0x3d);S('bx');e(0xfe,END+1);J('bossprojclear',0xda);e(0x47);A('px');e(0x90);J('bossprojabs',0xd2);e(0xed,0x44);L('bossprojabs');e(0xfe,2,0xd0);A('respawn');e(0xb7);J('bossprojclear',0xc2);A('bullet');e(0xfe,2);J('bossprojlow',0xca);A('input');e(0xe6,4);J('bossprojclear',0xc2);J('bossprojhit');L('bossprojlow');A('jump');e(0xfe,2);J('bossprojhit',0xda);e(0xfe,9);J('bossprojclear',0xda);L('bossprojhit');A('health');e(0xb7);J('bossprojclear',0xca);e(0x3d);S('health');e(0x3e,5);S('sfx');L('bossprojclear');e(0xaf);S('bullet');e(0xc9)
L('drawbossbullet');A('bullet');e(0xb7,0xc8,0xfe,2,0x3e,108);J('bossprojy',0xc2);e(0x3e,132);L('bossprojy');S('smally');A('bx');S('smallx');H('bossink');J('smallgraphic')
L('bossink');e(0x00,0x3c,0x7e,0x66,0x66,0x7e,0x3c,0x00)
# Universal environmental hazard, no explosives in boss arena.
L('hazards');A('boss');e(0xb7);J('bossprojectile',0xc2);A('health');e(0xb7,0xc8);A('bullet');e(0xb7);J('bombupdate',0xca);A('bx');e(0xd6,2);J('bulletclear',0xda);S('bx');e(0x47);A('px');e(0x90);J('bulletabs',0xd2);e(0xed,0x44);L('bulletabs');e(0xfe,2);J('bombupdate',0xd2);A('respawn');e(0xb7);J('bulletclear',0xc2);A('input');e(0xe6,4);J('bulletclear',0xc2);A('jump');e(0xfe,3);J('bulletkill',0xda);e(0xfe,8);J('bulletclear',0xda);L('bulletkill');e(0xaf);S('health');L('bulletclear');e(0xaf);S('bullet')
L('bombupdate');A('bomb');e(0xb7);J('bombactive',0xc2);A('bombclock');e(0x3c);S('bombclock');e(0xfe,100,0xd8);e(0xaf);S('bombclock');A('px');e(0xc6,4);S('bombx');e(0x3e,1);S('bomb');e(0xc9)
L('bombactive');e(0x3c);S('bomb');e(0xfe,33);J('bombexplode',0xca);e(0xfe,39,0xd8);e(0xaf);S('bomb');e(0xc9)
L('bombexplode');e(0x3e,9);S('sfx');A('respawn');e(0xb7,0xc0);A('safe');e(0xb7,0xc0);A('bombx');e(0x47);A('px');e(0x90);J('bombabs',0xd2);e(0xed,0x44);L('bombabs');e(0xfe,3,0xd0);A('jump');e(0xfe,3);J('bombhurt',0xda);e(0xfe,8,0xd8);L('bombhurt');A('health');e(0xd6,3);J('bombhp',0xd2);e(0xaf);L('bombhp');S('health');e(0x3e,8);S('safe');e(0xc9)
L('clearhaz');e(0xaf);S('bullet');S('bomb');S('bombclock');e(0xc9)
L('drawhazards');A('bullet');e(0xb7);J('drawbomb',0xca);A('bx');S('smallx');e(0x3e,108);S('smally');H('bulletink');C('smallgraphic')
L('drawbomb');A('bomb');e(0xb7,0xc8);A('camera');e(0x47);A('bombx');e(0x90,0xd8,0xfe,3,0xd8,0xfe,29,0xd0,0xd6,3);S('drawx');A('bomb');e(0xfe,23);J('bombfall',0xda);e(0x3e,96);S('drawy');A('bomb');e(0xfe,33);J('bombburst',0xd2);e(0xe6,1,0xc6,1);J('bombdraw');L('bombfall');e(0x47,0x87,0x80,0x87,0xfe,96);J('bombfallstore',0xda);e(0x3e,96);L('bombfallstore');S('drawy');e(0xaf);J('bombdraw');L('bombburst');e(0xd6,33,0xcb,0x3f,0xc6,4,0xfe,7);J('bombdraw',0xda);e(0x3e,6);L('bombdraw');H('bombrefs');J('extrasprite')
L('smallgraphic');A('camera');e(0x47);A('smallx');e(0x90,0xd8,0xfe,32,0xd0);S('smallx');e(0xe5);A('smally');e(0x4f,0x06,0);X('rows');e(0xdd,0x09,0xdd,0x09,0xe1,0x06,8);L('smallrow');A('smallx');e(0xdd,0x86,0,0x5f,0xdd,0x56,1);A('target');e(0xb2,0x57,0x7e,0x12,0x23,0xdd,0x23,0xdd,0x23,0x05);J('smallrow',0xc2);e(0xc9)
for name,rows in [('bulletink',[0,0,0,0x7e,0x3c,0,0,0]),]:L(name);e(*rows)
# Dynamic HUD: panel overwrites portrait/anarchy only. Red attribute on 8 columns.
L('hudboss');A('won');e(0xb7);J('bossname',0xca);H('label3');J('bosslabelstart');L('bossname');A('phase');e(0x3d,0x87,0x5f,0x16,0);H('bosslabelptr');e(0x19,0x5e,0x23,0x56,0xeb);L('bosslabelstart');X('rows');e(0x3e,8);L('bosslabelcopy');e(0xf5,0xdd,0x5e,0,0xdd,0x56,1,0xdd,0x23,0xdd,0x23,0x7b,0xc6,16,0x5f);A('target');e(0xb2,0x57);B(16);e(0xed,0xb0,0xf1,0x3d);J('bosslabelcopy',0xc2)
A('bosshp');e(0x87,0x87,0x87,0x87,0x5f,0x16,0);H('bossbars');e(0x19);A('target');e(0xf6,0x40,0x57,0x1e,0x30,0x06,8);C('bossbarrow');A('target');e(0xf6,0x47,0x57,0x1e,0x30);e(0x06,16,0x3e,255);L('bossbottom');e(0x12,0x13,0x05);J('bossbottom',0xc2)
# attributes: white name on black, red bar on black. 16x3 cells.
A('target');e(0xf6,0x58,0x57,0x1e,16);e(0x06,1);L('bossattrrow');e(0xc5,0xd5,0x06,16,0x3e,0x47);L('bossattrcell');e(0x12,0x13,0x05);J('bossattrcell',0xc2);e(0xd1,0x7b,0xc6,32,0x5f,0xc1,0x05);J('bossattrrow',0xc2);e(0x06,16,0x3e,0x42);L('bossattrred');e(0x12,0x13,0x05);J('bossattrred',0xc2);e(0xc9)
L('bossbarrow');e(0xc5,0xd5,0xe5);B(16);e(0xed,0xb0,0xe1,0xd1,0x14,0xc1,0x05);J('bossbarrow',0xc2);e(0xc9)
# Extra sprite record table [bank,address,length], copied to fixed scratch and drawn from there.
L('extrasprite');e(0x47,0x87,0x87,0x80,0x5f,0x16,0,0x19,0x7e,0x23,0xf5,0x5e,0x23,0x56,0x23,0x4e,0x23,0x46,0xeb,0xf1,0xe5,0xc5,0xf6,0x10,0x57);A('target');e(0xb7,0x7a);J('extraspage',0xc2);e(0xf6,8);L('extraspage');C('page');e(0xc1,0xe1);D('scratch');e(0xed,0xb0);A('target');e(0xb7,0x3e,0x17);J('extrasrestore',0xc2);e(0x3e,0x1f);L('extrasrestore');C('page');H('scratch');J('spritehl')
# Decode independent lossless chunks of the exact cropped original panorama.
L('loadphase');e(0xf3);A('phase');e(0x3d,0x47,0x87,0x87,0x80,0x87,0x87,0x87,0x5f,0x16,0);H('maprefs');e(0x19);a.op(0x22,'tileids');D(0x8000);e(0xed,0x53);a.word('dst');e(0x3e,NCHUNKS);S('tilelines')
L('mapchunk');a.op(0x2a,'tileids');e(0x7e,0xf6,0x10,0xf5,0x23,0x5e,0x23,0x56,0x23,0x23,0x23);a.op(0x22,'tileids');e(0xd5,0xf1) if False else None
# AF is below DE on stack only if pushed DE; instead exchange HL and DE, then pop AF.
e(0xeb,0xf1);C('page');e(0xed,0x5b);a.word('dst');C('decompress');e(0xed,0x53);a.word('dst');A('tilelines');e(0x3d);S('tilelines');J('mapchunk',0xc2)
e(0x3e,0x13);C('page');H(0x8000);D(0xc000);B(MAPSIZE);C('shiftmap');e(0x3e,0x17);C('page');e(0xc9)
# Lossless LZ: literal runs and backreferences (short/long distance); no quantization.
L('decompress');e(0x7e,0x23,0xb7,0xc8,0xfe,128);J('lzmatch',0xd2);e(0x4f,0x06,0,0xed,0xb0);J('decompress')
L('lzmatch');e(0x4f,0xe6,63,0xc6,3,0x47,0xc5,0x79,0xfe,192,0x4e,0x23,0x06,0);J('lzshort',0xda);e(0x46,0x23);L('lzshort');e(0x03);a.op(0x22,'src');e(0x62,0x6b,0xb7,0xed,0x42,0xc1,0x48,0x06,0,0xed,0xb0);a.op(0x2a,'src');J('decompress')
# phase card: black, centered double-size punk font, 50 interrupt wait, release then fire.
L('phasecard');e(0xf3);C('mute');e(0x3e,0x10);C('page');H(0x4000);D(0x4001);B(6143);e(0x36,0,0xed,0xb0);H(0x5800);D(0x5801);B(767);e(0x36,0x46,0xed,0xb0)
A('phase');e(0x3d,0x47,0x87,0x87,0x80,0x5f,0x16,0);H('cardrefs');e(0x19,0x7e,0xf6,0x10,0xf5,0x23,0x5e,0x23,0x56,0xeb,0xf1);C('page');X(0x5b80+88*2);e(0x3e,16)
L('cardrow');e(0xf5,0xdd,0x5e,0,0xdd,0x56,1,0xdd,0x23,0xdd,0x23,0x7b,0xc6,9,0x5f);B(14);e(0xed,0xb0,0xf1,0x3d);J('cardrow',0xc2)
# short AY chord, silenced before awaiting input; IRQ music stays off.
e(0x16,0x90,0x3e,0);C('ay');e(0x16,1,0x3e,1);C('ay');e(0x16,0x3e,0x3e,7);C('ay');e(0x16,9,0x3e,8);C('ay');e(0x06,12,0xfb);L('cardtone');e(0x76,0x05);J('cardtone',0xc2);C('mute');e(0x06,38);L('cardwait');e(0x76,0x05);J('cardwait',0xc2);L('cardrelease');C('keys');A('input');e(0xe6,16);J('cardrelease',0xc2);L('cardpress');C('keys');A('input');e(0xe6,16);J('cardpress',0xca);e(0xf3,0xc9)
# Four pixel preshift: read consecutive bytes; last byte in row unused at max half-step.
L('shiftmap');e(0xc5,0x7e,0x87,0x87,0x87,0x87,0x47,0x23,0x7e,0x0f,0x0f,0x0f,0x0f,0xe6,15,0xb0,0x12,0x13,0xc1,0x0b,0x78,0xb1);J('shiftmap',0xc2);e(0xc9)
for name,refs in [('maprefs',maprefs),('bossrefs',bossrefs),('gunrefs',gunrefs),('bombrefs',bombrefs),('cardrefs',cardrefs)]:
 L(name)
 for bank,addr,length in refs:e(bank);a.word(addr);a.word(length)

# Jingles use original notes; finite sequence, IRQ-timed, no looping.
L('jingle');A('beat');e(0xb7);J('jingledec',0xc2);A('playing');e(0xfe,2);J('jingleover',0xc2);A('stepmusic');e(0xfe,24);J('mute',0xd2);H('title_riff');e(0x06,12);J('jingleload');L('jingleover');A('playing');e(0xfe,4);J('jingleloss',0xc2);A('stepmusic');e(0xfe,12);J('mute',0xd2);H('win_riff');e(0x06,10);J('jingleload');L('jingleloss');A('stepmusic');e(0xfe,15);J('mute',0xd2);H('over_riff');e(0x06,10);L('jingleload');e(0x87,0x87,0x5f,0x16,0,0x19,0x78);S('beat')
for reg in (2,3,4,5):e(0x56,0x23,0x3e,reg);C('ay')
A('stepmusic');e(0x3c);S('stepmusic');e(0x16,0x31,0x3e,7);C('ay');e(0x16,8,0x3e,9);C('ay');e(0x16,6,0x3e,10);C('ay');e(0x16,8,0x3e,6);C('ay');e(0x16,5,0x3e,8);C('ay')
L('jingledec');A('beat');e(0x3d);S('beat');e(0xfe,3,0xd0);e(0x57,0x3e,8);C('ay');e(0xc9)
for name,notes in [('title_riff',[40,40,47,40,43,43,50,43,45,45,52,45,46,46,53,46,40,40,47,52,46,43,41,40]),('over_riff',[40,40,39,39,37,37,35,35,34,34,32,32,31,30,28]),('win_riff',[40,40,43,47,45,47,52,52,50,47,52,52])]:
 L(name)
 for note in notes:
  for pitch in (note,note+19):a.word(round(1773400/(16*440*2**((pitch-69)/12))))
# data
L('jumpheights');e(0,8,16,32,40,44,40,32,16,8)
L('ptrs');[a.word(p) for p in ptr]
for n,v in [('src',0),('dst',0),('bgsource',0),('tileids',0)]:L(n);a.word(v)
for n,v in [('titleactive',0),('titleclock',0),('phase',1),('cheat',0),('cheatcount',0),('titleprev',0),('tileplane',0),('tilelines',0),('bgcount',0),('chunks',0),('target',0x80),('input',0),('tick',0),('px',8),('ex',28),('camera',0),('face',0),('attack',0),('jump',0),('health',8),('dead',0),('grab',0),('won',0),('score',0),('frame',0),('dir',0),('drawx',0),('drawy',96),('slot',0),('eg',0),('release',0),('struggle',0),('ex0',23),('ex1',28),('ex2',0),('dead0',0),('dead1',0),('dead2',0),('eg0',0),('eg1',0),('eg2',0),('safe',0),('landing',0),('previnput',0),('airused',0),('kind',0),('hitdone',0),('best',0),('bestslot',0),('movedir',0),('sheight',0),('lives',3),('deathseen',0),('boss',0),('bosshp',15),('bossclock',0),('sfx',0),('respawn',0),('playing',0),('beat',0),('stepmusic',0),('gunmode',0),('gunclock',0),('bullet',0),('bx',0),('bombclock',0),('bomb',0),('bombx',0),('camchanged',0),('camrender',0),('smallx',0),('smally',0)]:L(n);e(v)
a.labels['rows']=0x5b80
rowdata=b''.join(struct.pack('<H',0x4000+((y&0xc0)<<5)+((y&7)<<8)+((y&0x38)<<2)) for y in range(192))
# HUD pixel typography, no antialiasing. A shared digit atlas is used by the live renderer.
from PIL import ImageFont
hud=Image.new('1',(256,32)); dr=ImageDraw.Draw(hud)
# 5x7 custom bitmap alphabet. Narrow, bold pixel lettering.
glyphs={'A': ['01110', '11011', '11011', '11111', '11011', '11011', '11011'], 'B': ['11110', '11011', '11011', '11110', '11011', '11011', '11110'], 'C': ['01111', '11000', '11000', '11000', '11000', '11000', '01111'], 'D': ['11110', '11011', '11011', '11011', '11011', '11011', '11110'], 'E': ['11111', '11000', '11000', '11110', '11000', '11000', '11111'], 'F': ['11111', '11000', '11000', '11110', '11000', '11000', '11000'], 'G': ['01111', '11000', '11000', '11011', '11011', '11011', '01111'], 'H': ['11011', '11011', '11011', '11111', '11011', '11011', '11011'], 'I': ['111', '010', '010', '010', '010', '010', '111'], 'J': ['00111', '00011', '00011', '00011', '11011', '11011', '01110'], 'K': ['11011', '11011', '11110', '11100', '11110', '11011', '11011'], 'L': ['11000', '11000', '11000', '11000', '11000', '11000', '11111'], 'M': ['11011', '11111', '10101', '10101', '10001', '10001', '10001'], 'N': ['11001', '11101', '11101', '11011', '11011', '11001', '11001'], 'O': ['01110', '11011', '11011', '11011', '11011', '11011', '01110'], 'P': ['11110', '11011', '11011', '11110', '11000', '11000', '11000'], 'Q': ['01110', '11011', '11011', '11011', '11011', '11110', '01101'], 'R': ['11110', '11011', '11011', '11110', '11100', '11010', '11011'], 'S': ['01111', '11000', '11000', '01110', '00011', '00011', '11110'], 'T': ['11111', '00100', '00100', '00100', '00100', '00100', '00100'], 'U': ['11011', '11011', '11011', '11011', '11011', '11011', '01110'], 'V': ['11011', '11011', '11011', '11011', '11011', '01010', '00100'], 'W': ['10001', '10001', '10101', '10101', '10101', '11011', '10001'], 'X': ['11011', '11011', '01010', '00100', '01010', '11011', '11011'], 'Y': ['11011', '11011', '01010', '00100', '00100', '00100', '00100'], 'Z': ['11111', '00011', '00110', '01100', '11000', '11000', '11111'], '0': ['01110', '11011', '11011', '11011', '11011', '11011', '01110'], '1': ['01100', '11100', '01100', '01100', '01100', '01100', '11110'], '2': ['01110', '11011', '00011', '00110', '01100', '11000', '11111'], '3': ['11110', '00011', '00011', '01110', '00011', '00011', '11110'], '4': ['11011', '11011', '11011', '11111', '00011', '00011', '00011'], '5': ['11111', '11000', '11000', '11110', '00011', '00011', '11110'], '6': ['01111', '11000', '11000', '11110', '11011', '11011', '01110'], '7': ['11111', '00011', '00110', '00110', '01100', '01100', '01100'], '8': ['01110', '11011', '11011', '01110', '11011', '11011', '01110'], '9': ['01110', '11011', '11011', '01111', '00011', '00011', '11110'], ' ': ['00000', '00000', '00000', '00000', '00000', '00000', '00000'], '!': ['11', '11', '11', '11', '11', '00', '11'], '?': ['01110', '11011', '00011', '00110', '00100', '00000', '00100'], '.': ['0', '0', '0', '0', '0', '0', '1'], ',': ['00', '00', '00', '00', '00', '01', '10'], ':': ['00', '11', '11', '00', '11', '11', '00'], ';': ['00', '11', '11', '00', '00', '11', '10'], "'": ['1', '1', '0', '0', '0', '0', '0'], '"': ['101', '101', '000', '000', '000', '000', '000'], '-': ['00000', '00000', '00000', '11111', '00000', '00000', '00000'], '+': ['00000', '00100', '00100', '11111', '00100', '00100', '00000'], '/': ['00001', '00011', '00110', '01100', '11000', '10000', '00000'], '=': ['00000', '11111', '00000', '00000', '11111', '00000', '00000'], '(': ['001', '010', '100', '100', '100', '010', '001'], ')': ['100', '010', '001', '001', '001', '010', '100'], '[': ['111', '100', '100', '100', '100', '100', '111'], ']': ['111', '001', '001', '001', '001', '001', '111'], '*': ['00000', '10101', '01110', '11111', '01110', '10101', '00000'], '#': ['01010', '01010', '11111', '01010', '11111', '01010', '01010'], '%': ['11001', '11010', '00010', '00100', '01000', '01011', '10011'], '&': ['01100', '11010', '11000', '01100', '11011', '11010', '01101'], '@': ['01110', '10001', '10111', '10101', '10111', '10000', '01111'], '<': ['00001', '00010', '00100', '01000', '00100', '00010', '00001'], '>': ['10000', '01000', '00100', '00010', '00100', '01000', '10000'], '_': ['00000', '00000', '00000', '00000', '00000', '00000', '11111'], 'Ñ': ['10101', '11001', '11101', '11101', '11011', '11001', '11001'], 'Á': ['00110', '01110', '11011', '11011', '11011', '11011', '11011'], 'É': ['00110', '11111', '11000', '11000', '11000', '11000', '11111'], 'Í': ['011', '111', '010', '010', '010', '010', '111'], 'Ó': ['00110', '01110', '11011', '11011', '11011', '11011', '01110'], 'Ú': ['00110', '11011', '11011', '11011', '11011', '11011', '01110'], 'Ü': ['01010', '11011', '11011', '11011', '11011', '11011', '01110'], '¡': ['11', '00', '11', '11', '11', '11', '11'], '¿': ['00100', '00000', '00100', '00110', '00011', '11011', '01110']}
fontbin=(OUT/'FUENTE_PUNK_8x8.bin').read_bytes();fontorder=(OUT/'FUENTE_orden.txt').read_text();fontmap={ch:fontbin[i*8:i*8+8] for i,ch in enumerate(fontorder)}
L('bosslabelptr');[a.word('label'+str(i)) for i in range(3)]
for i,text in enumerate(['JOHN EL HEAVY','TONY KOWALSKY','JESUS CRISTO MAL','VICTORIA']):
 L('label'+str(i));panel=np.zeros((8,128),np.uint8);panel[0,:]=1;panel[:,0]=1;panel[:,-1]=1
 for j,ch in enumerate(text):
  glyph=np.unpackbits(np.frombuffer(fontmap[ch],np.uint8)).reshape(8,8);x=(128-len(text)*8)//2+j*8;panel[:,x:x+8]=glyph
 panel[0,:]=1;panel[:,0]=1;panel[:,-1]=1;a.b.extend(np.packbits(panel,axis=1).tobytes())
L('bossbars');
for hp in range(16):
 row=[1,0,0,0]+[v for i in range(15) for v in ([1]*7+[0] if i<hp else [0]*8)]+[0,0,0,1];a.b.extend(np.packbits(np.array(row,np.uint8)).tobytes())
L('cheattext');
for y in range(8):
 for ch in 'TRUCO ACTIVO':a.b.append(fontmap[ch][y])
L('digits');
for k in range(10):a.b.extend(fontmap[str(k)])
a.b.extend(fontmap['☠']+bytes(8))
L('energytable');
for hp in range(9):
 row=[]
 for i in range(8):row.extend([0,1,1,1,1,0] if i<hp else [0]*6)
 a.b.extend(np.packbits(np.array(row,np.uint8)).tobytes())
L('scratch');a.b.extend(bytes(512));main=a.finish();print('resident',len(main));assert len(main)<=8192,hex(len(main));main=main.ljust(8192,b'\0')
# ZX TAP block and autostart BASIC
# 128K use 48 BASIC mode; CLEAR 24575, LOAD "" CODE twice, RANDOMIZE USR 24576
# numbers encoded in ZX integer representation
num=lambda n: str(n).encode()+b'\x0e\x00\x00'+struct.pack('<H',n)+b'\x00'
lines=[(10,b'\xfd '+num(24575)),(20,b'\xef "" \xaf')]
for i,bank in enumerate(tuple(k for k in (0,1,2,3,4,6) if len(banks[k])>(MAPSIZE if k in (2,3) else 0))+(7,)):
 lines.extend([(30+i*20,b'\xf9 \xc0 '+num(a.labels['loadbank'+str(bank)])),(40+i*20,b'\xef "" \xaf')])
lines.extend([(170,b'\xef "" \xaa'),(180,b'\xf9 \xc0 '+num(a.labels['titleentry']))])
prog=b''.join(struct.pack('>H',n)+struct.pack('<H',len(b)+1)+b+b'\r' for n,b in lines)
def block(flag,data):
 d=bytes([flag])+data;chk=0
 for x in d:chk^=x
 d+=bytes([chk]);return struct.pack('<H',len(d))+d
def file(t,name,data,p1,p2):return block(0,bytes([t])+name.encode().ljust(10,b' ')[:10]+struct.pack('<HHH',len(data),p1,p2))+block(255,data)
# load payload into bank0 C000, pad to 256 pages for copy
go=Image.new('1',(72,8));gd=ImageDraw.Draw(go)
for i,ch in enumerate('GAME OVER'):
 go.paste(Image.fromarray(np.unpackbits(np.frombuffer(fontmap[ch],np.uint8)).reshape(8,8).astype(bool)),(i*8,0))
gobits=np.packbits(np.asarray(go.resize((144,16),Image.Resampling.NEAREST),dtype=np.uint8),axis=1).tobytes()
assert len(gobits)==288
sp=(OUT/'hud.raw').read_bytes()+rowdata+gobits
banks[0][:len(sp)]=sp
assert banks[1][:len(titlepack)]==titlepack
tap=file(0,'PUNKS DIE',prog,10,len(prog))+file(3,'PDD MAIN',main,0x6000,0x8000)
for bank in (0,1,2,3,4,6):
 payload=bytes(banks[bank]);(OUT/f'bank{bank}.bin').write_bytes(payload);offset=MAPSIZE if bank in (2,3) else 0;
 if payload[offset:]:tap+=file(3,'PDD BANK'+str(bank),payload[offset:],0xc000+offset,0x8000)
(OUT/'bank7.bin').write_bytes(bytes(0x1b00)+sprites);tap+=file(3,'PDD SPRITE',bytes(sprites),0xdb00,0x8000)
tap+=file(3,'PDD TITLE',(OUT/'TITULO.scr').read_bytes(),0x4000,0x8000)
(OUT/'PUNKS_DONT_DIE_V15_3_FASES.tap').write_bytes(tap);(OUT/'main.bin').write_bytes(main);(OUT/'symbols.json').write_text(json.dumps(a.labels,indent=2));(OUT/'memoria.json').write_text(json.dumps({'resident':len(a.b),'banks':{k:len(v) for k,v in banks.items()},'records':records},indent=2));print('TAP',len(tap))
# structural validation
p=0;blocks=[]
while p<len(tap):
 n=int.from_bytes(tap[p:p+2],'little');d=tap[p+2:p+2+n];assert len(d)==n;v=0
 for x in d:v^=x
 assert v==0;blocks.append(n);p+=n+2
assert p==len(tap) and len(blocks)==16; print('TAP blocks',blocks)
