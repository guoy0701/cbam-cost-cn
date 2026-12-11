import zipfile, re, sys, json
import xml.etree.ElementTree as ET
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
def col(ref):
    s=re.match(r'[A-Z]+',ref).group(); n=0
    for ch in s: n=n*26+ord(ch)-64
    return n-1
def read(path):
    z=zipfile.ZipFile(path)
    ss=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',NS):
            ss.append(''.join(t.text or '' for t in si.iter('{%s}t'%NS['m'])))
    wb=ET.fromstring(z.read('xl/workbook.xml'))
    rels=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    rmap={r.get('Id'):r.get('Target') for r in rels}
    out={}
    for sh in wb.find('m:sheets',NS):
        tgt=rmap[sh.get('{%s}id'%NS['r'])]; tgt=tgt.lstrip('/'); 
        if not tgt.startswith('xl/'): tgt='xl/'+tgt
        rows=[]
        for row in ET.fromstring(z.read(tgt)).iter('{%s}row'%NS['m']):
            vals={}
            for c in row.findall('m:c',NS):
                v=c.find('m:v',NS); t=c.get('t')
                if t=='inlineStr':
                    x=''.join(tt.text or '' for tt in c.iter('{%s}t'%NS['m']))
                elif v is None: continue
                elif t=='s': x=ss[int(v.text)]
                else: x=v.text
                vals[col(c.get('r'))]=x
            if vals:
                m=max(vals); rows.append([vals.get(i,'') for i in range(m+1)])
        out[sh.get('name')]=rows
    return out
if __name__=='__main__':
    d=read(sys.argv[1])
    json.dump(d,open(sys.argv[2],'w',encoding='utf-8'),ensure_ascii=False)
    for k,v in d.items(): print(k,len(v))
