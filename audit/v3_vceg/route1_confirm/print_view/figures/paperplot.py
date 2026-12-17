"""Deterministic vector forest plots. A point is a plotted aggregate, never a pseudo-replicate.
Coordinates in PDF points, measured down from the top left. No network or font downloads.
"""
import csv, hashlib, json, math, os, platform, re
from pathlib import Path
from importlib.metadata import version
import numpy as np
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from pypdf import PdfReader
from pypdf.generic import ContentStream
import pdfplumber, pypdfium2 as pdfium

ROOT = Path(__file__).absolute().parent
BLUE, VERM, GREEN, PURPLE = '#0072B2', '#D55E00', '#009E73', '#CC79A7'
INK, MUTED, HAIR = '#192733', '#445866', '#D4DEE2'
FONTS = [Path('/System/Library/Fonts/Supplemental') / f'Arial{weight}.ttf' for weight in ['', ' Bold']]
for name, path in zip(('Areg', 'Abold'), FONTS):
    fm.registerFont(TTFont(name, str(path)))

def check(path):
    path = Path(os.path.abspath(path))
    if any(t.is_symlink() for t in [path, *path.parents]):
        raise ValueError(f'Unexpected symlink {path}')
    return path

def local(path):
    p = check(ROOT / path)
    if not p.is_relative_to(ROOT): raise ValueError(p)
    return p

def digest(path):
    return hashlib.sha256(check(path).read_bytes()).hexdigest()

def write_csv(path, rows):
    with local(path).open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def variants(pdf, png, qa):
    with pdfium.PdfDocument(str(pdf)) as doc:
        page = doc[0]
        im = page.render(scale=math.nextafter(300/72,0)).to_pil().convert('RGB')
        page.close()
    im.save(png, dpi=(300,300))
    # Linear-light luminance and full-severity Machado et al. 2009 matrices.
    v = np.arange(256, dtype=np.float32) / 255
    linear = np.where(v<=.04045, v/12.92, ((v+.055)/1.055)**2.4)
    mats = {'gray': [[.2126,.7152,.0722]]*3,
            'protan': [[.152286,1.052583,-.204868],[.114503,.786281,.099216],[-.003882,-.048116,1.051998]],
            'deutan': [[.367322,.860646,-.227968],[.280085,.672501,.047413],[-.011820,.042940,.968881]]}
    rgb = np.asarray(im)
    for name, mat in mats.items():
        out = np.empty_like(rgb)
        for i in range(0,im.height,128):
            a = linear[rgb[i:i+128]] @ np.asarray(mat,dtype=np.float32).T
            a = a.clip(0,1)
            out[i:i+128] = np.rint(255*np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055))
        Image.fromarray(out).save(local(qa/f'{name}.png'),dpi=(300,300))
    return im.size

class Paper:
    def __init__(self, stem, height, title='', width=486):
        if not re.fullmatch(r'[A-Za-z0-9_-]+',stem): raise ValueError(stem)
        self.stem, self.h, self.w = stem,height,width
        self.pdf = local(stem+'.pdf')
        self.png = local(stem+'.png')
        self.qa = local(Path('qa')/stem)
        self.qa.mkdir(exist_ok=True,parents=True)
        self.c = Canvas(str(self.pdf), pagesize=(width,height), invariant=1,
                        initialFontName='Areg',initialFontSize=9,pageCompression=1)
        self.c.setTitle(title or stem)
        self.c.setAuthor('Route 1')
        self.rows = []
        self.axes = []
        self.text_boxes = []
    def text(self,x,y,text,size=9,bold=False,color=INK,align='left'):
        font='Abold' if bold else 'Areg'
        t=str(text)
        length=fm.stringWidth(t,font,size)
        x-=length*{'left':0,'center':.5,'right':1}[align]
        assert x>=0 and x+length<=self.w and 0<y<self.h, (x,y,t,x+length)
        if any(ord(ch) not in fm.getFont(font).face.charToGlyph for ch in t):
            raise ValueError(f'Unsupported glyph in {t!r}')
        self.text_boxes.append((x,y,length,size,t))
        self.c.setFont(font,size)
        self.c.setFillColor(HexColor(color))
        self.c.drawString(x,self.h-y-size*.34,t)
    def line(self,x1,y1,x2,y2,color=HAIR,width=.65,dash=None):
        c=self.c
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(width)
        c.setDash(dash or [])
        c.line(x1,self.h-y1,x2,self.h-y2)
    def rect(self,x,y,w,h,fill='#F0F0F0'):
        c=self.c
        c.setFillColor(HexColor(fill))
        c.rect(x,self.h-y-h,w,h,stroke=0,fill=1)
    def marker(self,x,y,shape='circle',color=BLUE,r=3,open=False):
        c=self.c
        c.setFillColor(HexColor('#FFFFFF' if open else color))
        c.setStrokeColor(HexColor(color if open else '#FFFFFF'))
        c.setLineWidth(1.3 if open else .6)
        c.setDash([])
        v=self.h-y
        if shape=='circle': c.circle(x,v,r,stroke=1,fill=1)
        elif shape=='square': c.rect(x-r,v-r,2*r,2*r,stroke=1,fill=1)
        else:
            pts={'diamond':[(0,1.26),(1.26,0),(0,-1.26),(-1.26,0)],
                 'triangle':[(0,1.2),(1.2,-1),(-1.2,-1)]}[shape]
            p=c.beginPath()
            for j,(a,b) in enumerate(pts):
                (p.moveTo if not j else p.lineTo)(x+r*a,v+r*b)
            p.close()
            c.drawPath(p,stroke=1,fill=1)
    def axis(self,x1,x2,y1,y2,lo,hi,ticks,labels=True):
        def axis(v): return x1+(v-lo)*(x2-x1)/(hi-lo)
        axis.bounds=(x1,x2,lo,hi)
        for v in ticks:
            x=axis(v)
            self.line(x,y1,x,y2,color='#8396A1' if v==0 else HAIR,width=.88 if v==0 else .55)
            if labels: self.text(x,y2+8,str(v).replace('-','−'),color=MUTED,align='center')
        return axis
    def point(self,a,y,value,low=None,high=None,color=BLUE,shape='circle',r=3,open=False,key='',unit='pp',source=''):
        x1,x2,lo,hi=a.bounds
        assert (low is None)==(high is None)
        # Percentile intervals do not mathematically have to contain the estimate.
        assert lo <= value <= hi, (key,value,lo,hi)
        if low is not None:
            assert lo <= low <= high <= hi, (key,low,high,lo,hi)
        k=len(self.rows)
        assert key and key not in {row['key'] for row in self.rows}, key
        self.rows.append(dict(key=key,source=source,unit=unit,value=value,low=low,high=high,
                              shape=shape,color=color,hollow=open,x1=x1,x2=x2,axis_min=lo,axis_max=hi,y=y))
        self.axes.append(a)
        # Tags identify final vector paths for independent PDF readback.
        if low is not None:
            self.c.addLiteral(f'/Interval{k} BMC')
            self.line(a(low),y,a(high),y,color=color,width=1.5)
            self.c.addLiteral('EMC')
            small = key.startswith('b_all_closed_')
            cap = 4.2 if small else 2.25
            if small: r = 1.65
            for v in (low,high): self.line(a(v),y-cap,a(v),y+cap,color=color,width=.72 if small else 1)
        self.c.addLiteral(f'/Point{k} BMC')
        self.marker(a(value),y,shape,color,r,open)
        self.c.addLiteral('EMC')
    def _readback(self, reader):
        paths={}
        cur=None
        for args,op in ContentStream(reader.pages[0].get_contents(),reader).operations:
            if op==b'BMC':
                cur=str(args[0]); paths[cur]=[]
            elif op==b'EMC': cur=None
            elif cur and op in (b'm',b'l',b'c',b're'):
                q=list(map(float,args))
                if op==b're': q=[q[0],q[1],q[0]+q[2],q[1]+q[3]]
                paths[cur].extend(zip(q[::2],q[1::2]))
        out=[]
        for j,row in enumerate(self.rows):
            def score(x):
                return row['axis_min']+(x-row['x1'])*(row['axis_max']-row['axis_min'])/(row['x2']-row['x1'])
            xs,ys=zip(*paths[f'/Point{j}'])
            x=(min(xs)+max(xs))/2
            center=score(x)
            assert abs(x-self.axes[j](row['value']))<.001
            if row['shape']!='triangle': assert abs(self.h-(min(ys)+max(ys))/2-row['y'])<.001
            low=high=None
            if row['low'] is not None:
                (l,y),(u,v)=paths[f'/Interval{j}']
                assert abs(y-v)<.001 and abs(self.h-y-row['y'])<.001
                low,high=score(l),score(u)
                assert abs(l-self.axes[j](row['low']))<.001 and abs(u-self.axes[j](row['high']))<.001
            out.append(dict(key=row['key'],unit=row['unit'],mean=center,low=low,high=high))
        if out:
            write_csv(self.qa/'runs.csv',self.rows)
            write_csv(self.qa/'artist-marks.csv',out)
    def finish(self,sources=(),caption='',alt=''):
        self.c.showPage()
        self.c.save()
        reader=PdfReader(self.pdf)
        assert len(reader.pages)==1
        page=reader.pages[0]
        assert abs(float(page.cropbox.width)-self.w)<.01 and abs(float(page.cropbox.height)-self.h)<.01
        assert not page.images
        fonts=[]
        for obj in page['/Resources']['/Font'].get_object().values():
            f=obj.get_object()
            assert f['/Subtype']=='/TrueType' and '/FontFile2' in f['/FontDescriptor'],f
            fonts.append(str(f['/BaseFont']))
        self._readback(reader)
        with pdfplumber.open(self.pdf) as doc:
            chars=doc.pages[0].chars
            minimum=min(c['size'] for c in chars)
            assert minimum>=8.999,minimum
            assert all(c['x0']>=0 and c['x1']<=self.w and c['top']>=0 and c['bottom']<=self.h for c in chars)
        for j,(x,y,w,s,t) in enumerate(self.text_boxes):
            for x2,y2,w2,s2,t2 in self.text_boxes[:j]:
                assert abs(y-y2)>=.45*(s+s2) or x+w<=x2 or x2+w2<=x, ('Text overlap',t,t2)
        px=variants(self.pdf,self.png,self.qa)
        assert abs(px[0]-self.w/72*300)<=1
        cap=local(self.qa/'caption.md')
        cap.write_text(f'{caption}\n\n**Alt text**\n\n{alt}\n',encoding='utf8')
        # Retain the intended typesetting so the verifier can check every exported glyph.
        labels=local(self.qa/'labels.csv')
        write_csv(labels,[dict(x=x,y=y,width=w,size=s,text=t) for x,y,w,s,t in self.text_boxes])
        files=[self.pdf,self.png,cap,labels,Path(__file__),*sources]
        files.extend(self.qa/f'{name}.png' for name in ('gray','protan','deutan'))
        if self.rows: files.extend(self.qa/n for n in ('runs.csv','artist-marks.csv'))
        rel=lambda f:os.path.relpath(f,self.qa)
        manifest=dict(kind='quant',figure=rel(self.pdf),source=rel(sources[0]),width_in=self.w/72,
            height_in=self.h/72,labels='labels.csv',text_elements=len(self.text_boxes),
            runs='runs.csv',artist_marks='artist-marks.csv',group_cols=['key'],metric_col='value',
            evidence='Published or frozen aggregate estimates. Each runs.csv row is one plotted estimate, not an independent replicate.',
            qa='Custom PDF path check against source estimates and asymmetric endpoints within 0.001 bp. Manual manuscript and author review pending.',
            vector_paths_read=len(self.rows),embedded_truetype=fonts,min_size_bp=round(minimum,4),
            pdf_images=0,render_dpi=300,pixels=px,python=platform.python_version(),
            packages={p:version(p) for p in ('numpy','Pillow','reportlab','pypdf','pdfplumber','pypdfium2')},
            font_hashes={str(f):digest(f) for f in FONTS},
            sha256={rel(f):digest(f) for f in files})
        local(self.qa/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
        print(f'{self.stem}: {len(self.rows)} PDF points verified, {px}, embedded fonts, min {minimum:g} bp')
