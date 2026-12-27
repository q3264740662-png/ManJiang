"""Numbered clipboard/TXT exchange. Never contacts a translation service."""
import re
def targets(pages,scope):
    return {(i+1,j+1):b for i,p in enumerate(pages) if scope is None or p is scope
            for j,b in enumerate(p['blocks']) if b['src'].strip() and not b.get('effect')}
def key(k):return f'[P{k[0]:03d}-{k[1]:02d}]'
def source(rows,prompt=True):
    intro='请将下列漫画对白翻成自然的简体中文，保持人名和语气一致。每条只输出原编号和译文，一条一行，切勿省略、合并或改动编号，不加说明。需要手动换行时用字面量 \\n 。\n\n' if prompt else ''
    return intro+'\n'.join(key(k)+' '+' '.join(b['src'].split()) for k,b in rows.items())
def parse(text,rows,plain=False):
    lines=[l.strip().strip('\ufeff') for l in text.splitlines() if l.strip() and not l.strip().startswith('```')]
    if not lines:raise ValueError('请粘贴译文，或载入 UTF-8 文本。')
    pattern=r'^\s*(?:[-*•]\s*)?(?:\*\*)?[\[【（(]?\s*[Pp](\d+)\s*[-—_－–]\s*(\d+)\s*[\]】）)]?(?:\*\*)?\s*[:：]?\s*(.*)$'
    values={}
    if plain:
        if len(lines)!=len(rows):raise ValueError(f'无编号模式要求恰好 {len(rows)} 行，当前 {len(lines)} 行。')
        if any(re.match(pattern,l) for l in lines):raise ValueError('检测到编号。请取消勾选无编号模式。')
        values=dict(zip(rows,lines))
    else:
        for i,line in enumerate(lines,1):
            m=re.match(pattern,line)
            if not m:raise ValueError(f'第 {i} 行没有有效编号，请使用 [P001-01] 译文。')
            k=(int(m[1]),int(m[2]))
            if k not in rows:raise ValueError(key(k)+' 不在当前范围，请核对页码、原文和框号。')
            if k in values:raise ValueError('编号重复 '+key(k))
            if not m[3].strip():raise ValueError(key(k)+' 没有译文。')
            values[k]=m[3].strip()
        missing=[key(k) for k in rows if k not in values]
        if missing:raise ValueError('缺少 '+', '.join(missing[:6])+'，尚未写入。')
    if any(len(v)>500 for v in values.values()):raise ValueError('单框译文不能超过 500 字，请分框。')
    if all(v.strip()==rows[k]['src'].strip() for k,v in values.items()):
        raise ValueError('与原文完全相同，请检查剪贴板。')
    return {k:v.replace('\\n','\n') for k,v in values.items()},list(values)!=list(rows)
