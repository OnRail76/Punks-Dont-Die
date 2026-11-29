from collections import defaultdict
# 0 terminator; 1..127 literal run; 128..191 short match; 192..255 long match.
# Match length 3..66; distance minus one stored in 1 or 2 little-endian bytes.
def compress(data):
 out=bytearray(); lit=bytearray(); pos=defaultdict(list); i=0
 def flush():
  while lit:
   n=min(127,len(lit));out.append(n);out.extend(lit[:n]);del lit[:n]
 while i<len(data):
  best=0;distance=0
  key=data[i:i+3]
  if len(key)==3:
   for j in reversed(pos[key][-100:]):
    n=3;limit=min(66,len(data)-i)
    while n<limit and data[j+n]==data[i+n]:n+=1
    if n>best:best=n;distance=i-j
    if n==limit:break
  if best>=4 or (best>=3 and distance<=256):
   flush();out.append((128 if distance<=256 else 192)+best-3);out.extend((distance-1).to_bytes(1 if distance<=256 else 2,'little'));n=best
  else:lit.append(data[i]);n=1
  for k in range(i,i+n):pos[data[k:k+3]].append(k)
  i+=n
 flush();out.append(0);return bytes(out)
