import re, zipfile, sys
src, out = sys.argv[1], sys.argv[2]
zin=zipfile.ZipFile(src); zout=zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED)
for it in zin.infolist():
    if it.filename.endswith('/'): continue
    d=zin.read(it.filename)
    if it.filename=='word/document.xml':
        x=d.decode(); cnt={}
        def rep(m):
            lab=m.group(1); cnt[lab]=cnt.get(lab,0)+1
            return f'<w:r><w:rPr><w:i/><w:iCs/><w:color w:val="595959"/><w:sz w:val="19"/><w:szCs w:val="19"/></w:rPr><w:t>{cnt[lab]}</w:t>'
        x=re.sub(r'<w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/><w:instrText xml:space="preserve">SEQ (\w+)</w:instrText><w:fldChar w:fldCharType="separate"/><w:fldChar w:fldCharType="end"/>',rep,x)
        def tag(m):
            p=m.group(0)
            lab='TableCaption' if '<w:t xml:space="preserve">Table </w:t>' in p else 'FigureCaption' if '<w:t xml:space="preserve">Figure </w:t>' in p else None
            if lab and '<w:pStyle' not in p and re.search(r'<w:t>\d+</w:t>',p):
                p=p.replace('<w:pPr>',f'<w:pPr><w:pStyle w:val="{lab}"/>',1)
            return p
        x=re.sub(r'<w:p>(?:(?!</w:p>).)*?</w:p>|<w:p [^>]*>(?:(?!</w:p>).)*?</w:p>', tag, x, flags=re.S)
        x=x.replace('TOC \\c &quot;Table&quot; \\h','TOC \\h \\t &quot;Table Caption,1&quot;').replace('TOC \\c &quot;Figure&quot; \\h','TOC \\h \\t &quot;Figure Caption,1&quot;')
        print('numbered', cnt, 'SEQ left', x.count('SEQ '))
        d=x.encode()
    if it.filename=='word/styles.xml':
        x=d.decode()
        x=x.replace('</w:styles>',''.join(f'<w:style w:type="paragraph" w:customStyle="1" w:styleId="{i}"><w:name w:val="{n}"/><w:basedOn w:val="Normal"/><w:qFormat/></w:style>' for i,n in [('TableCaption','Table Caption'),('FigureCaption','Figure Caption')])+'</w:styles>'); d=x.encode()
    zout.writestr(it,d)
zout.close()
