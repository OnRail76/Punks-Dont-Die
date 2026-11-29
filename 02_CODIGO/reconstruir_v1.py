from pathlib import Path
import subprocess,sys,hashlib,shutil
p=Path(__file__).parent
for script in ("build.py","test_v15.py","verificar_tap.py"):
 subprocess.run([sys.executable,str(p/script)],cwd=p,check=True)
s=p/"PUNKS_DONT_DIE_V15_3_FASES.tap"
assert hashlib.sha256(s.read_bytes()).hexdigest()=="4ca6c0be874a6d053fc5e33560e1572153712b32dbe9d1ed047f65edfc638458"
shutil.copy2(s,p/"PUNKS_DONT_DIE_V1.0.tap")
print("V1.0 reproducida byte por byte")
