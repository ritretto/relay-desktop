"""Generate a Windows ICO using only the standard library."""
import struct, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ui_helpers import pixels
p=pixels()
xor=b"".join(bytes((b,g,r,a)) for row in reversed(p) for r,g,b,a in row)
mask=bytearray()
for row in reversed(p):
    v=0
    for r,g,b,a in row:v=(v<<1)|(a==0)
    mask.extend(v.to_bytes(4,"big"))
dib=struct.pack("<IIIHHIIIIII",40,32,64,1,32,0,len(xor),0,0,0,0)+xor+mask
ico=struct.pack("<HHH",0,1,1)+struct.pack("<BBBBHHII",32,32,0,0,1,32,len(dib),22)+dib
out=Path(sys.argv[1] if len(sys.argv)>1 else "relay.ico");out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(ico)
