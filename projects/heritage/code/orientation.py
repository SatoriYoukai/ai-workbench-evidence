from pathlib import Path
from PIL import Image
from io import BytesIO
import numpy as np,hashlib,json
base=Path(__file__).resolve().parents[1]/'original'
a=[]; report={}
for name in ['Fang.jpg','ct003295.jpg']:
 b=(base/name).read_bytes()
 im=Image.open(BytesIO(b))
 im.load()
 print(name,im.size,len(b),im.getexif().get(274),flush=True)
 report[name]={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'dimensions':im.size,'exif_orientation':im.getexif().get(274)}
 a.append(np.asarray(im.convert('L'),dtype=np.uint8)[8::16,8::16].copy().astype(float))
report['check']={'x0_y0_step':(8,8,16),'sample_pixels':a[0].size}
for label,axis in [('direct',()),('horizontal',(1,)),('vertical',(0,)),('both',(0,1))]:
 # Apply possible reversal in source frame to preserve exact coordinate pairing.
 im2=np.asarray(im.convert('L'),dtype=np.uint8)
 b=np.flip(im2,axis)[8::16,8::16].astype(float)
 report['check'][label]={'correlation':float(np.corrcoef(a[0].ravel(),b.ravel())[0,1]),'mean_abs_grayscale_difference':float(np.abs(a[0]-b).mean())}
print(report)
(base.parent/'data'/'audit'/'orientation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
