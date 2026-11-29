from pathlib import Path
from PIL import Image
import numpy as np
P=Path(__file__).parent
im=np.asarray(Image.open(P/'FINAL_original.png').convert('RGB').resize((256,192),Image.Resampling.LANCZOS),dtype=np.float32)
pal=np.array([[0,0,0],[0,0,255],[255,0,0],[255,0,255],[0,255,0],[0,255,255],[255,255,0],[255,255,255]],np.float32)
bits=np.zeros((192,256),np.uint8); attrs=np.zeros((24,32),np.uint8)
for y in range(24):
 for x in range(32):
  tile=im[y*8:y*8+8,x*8:x*8+8]; d=((tile[:,:,None,:]-pal[None,None,:,:])**2).sum(axis=3)
  err,a,b=min((np.minimum(d[:,:,a],d[:,:,b]).sum(),a,b) for a in range(8) for b in range(a+1,8))
  bits[y*8:y*8+8,x*8:x*8+8]=d[:,:,b]<d[:,:,a];attrs[y,x]=64+a*8+b
scr=bytearray(6912)
for y in range(192):
 o=((y&192)<<5)+((y&7)<<8)+((y&56)<<2);scr[o:o+32]=np.packbits(bits[y]).tobytes()
scr[6144:]=attrs.tobytes();(P/'FINAL.scr').write_bytes(scr)
aa=attrs.repeat(8,0).repeat(8,1);Image.fromarray(pal[np.where(bits,aa&7,(aa>>3)&7)].astype('uint8')).resize((768,576),Image.Resampling.NEAREST).save(P/'FINAL_PREVIA.png')
