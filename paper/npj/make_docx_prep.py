import re,sys
src='/home/claude/medscope/paper/npj/'
labels={}
for aux in ['main.aux','supplementary.aux']:
    t=open(src+aux).read()
    for m in re.finditer(r'\\newlabel\{([^}]+)\}\{\{([^}]*)\}\{[^}]*\}\{', t):
        k=m.group(1); e=m.end(); d=1; i=e
        while d and i<len(t):
            d+= (t[i]=='{') - (t[i]=='}'); i+=1
        labels.setdefault(k,(m.group(2),t[e:i-1]))
parts=['00_title_abstract','01_introduction','02_results','03_discussion','04_methods','05_backmatter']
s='\n\n'.join(open(src+f'sections/{p}.tex').read() for p in parts)
s=s.replace(r'\input{sections/abstract_body}', open(src+'sections/abstract_body.tex').read())
s='\n'.join(l for l in s.split('\n') if not l.lstrip().startswith('%'))
names={r'\msp':'MedScope-4B-P',r'\msn':'MedScope-4B-N',r'\ms':'MedScope-4B',r'\base':'Qwen3.5-4B',r'\gem':'gemini-4-argon',r'\opus':'claude-opus-5-5',r'\gpt':'gpt-6-astra'}
for k,v in names.items():
    s=re.sub(re.escape(k)+r'(\{\})?(?![a-zA-Z])', lambda m,v=v: r'\texttt{'+v+'}', s)
s=re.sub(r'\\ci\{([^}]*)\}\{([^}]*)\}', r'[\1, \2]', s)
s=re.sub(r'\\cistack\{([^{}]*)\}\{([^{}]*)\}', r'\1 \2', s)
s=re.sub(r'\\providecommand\{\\cistack\}.*','',s)
s=re.sub(r'\\toconfirm\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}', r'\\textbf{[To confirm: \1]}', s)
s=re.sub(r'\\secref\{([^}]+)\}', lambda m: r'\textit{'+labels[m.group(1)][1]+'}', s)
s=re.sub(r'\\snote\{([^}]+)\}', lambda m: 'Supplementary Note '+labels[m.group(1)][0], s)
s=re.sub(r'\\ref\{([^}]+)\}', lambda m: labels[m.group(1)][0], s)
s=re.sub(r'\\label\{[^}]+\}','',s)
s=re.sub(r'\\path\{([^}]*)\}', r'\\texttt{\1}', s)
s=re.sub(r'\\begin\{equation\}.*?\\end\{equation\}', lambda m: '\n\n\\begin{center}ESG = Pr(denied | erased) − Pr(denied | control edit)\\end{center}\n\n', s, flags=re.S)
def math(m):
    t=m.group(1)
    for k,v in [(r'\ge','≥'),(r'\le','≤'),(r'\alpha','α'),(r'\beta','β'),('{,}',','),(r'\,',' '),(r'\mathrm',''),(r'\text','')]:
        t=t.replace(k,v)
    t=t.replace(r'\ast','*'); t=re.sub(r'\^\{([^}]*)\}', r'\\textsuperscript{\1}', t)
    t=re.sub(r'(?<![A-Za-z])-(?=[\d.])','−',t)
    t=re.sub(r'\bp\b', r'\\textit{p}', t)
    t=re.sub(r'\bk\b', r'\\textit{k}', t); t=re.sub(r'\bn\b', r'\\textit{n}', t); t=re.sub(r'\bD\b', r'\\textit{D}', t)
    t=t.replace('<',r' \textless{} ').replace('>',r' \textgreater{} ')
    return re.sub(r'  +',' ',t)
s=re.sub(r'(?<!\\)\$([^$]+)\$', math, s)
# floats
fig=[0]; tab=[0]
def figcap(m):
    fig[0]+=1; return m.group(0).replace(r'\caption{', r'\caption{\textbf{Fig. %d.} '%fig[0],1)
s=re.sub(r'\\begin\{figure\}.*?\\end\{figure\}', figcap, s, flags=re.S)
def tabcap(m):
    tab[0]+=1; t=m.group(0).replace(r'\caption{', r'\caption{\textbf{Table %d.} '%tab[0],1)
    t=re.sub(r'\\begin\{adjustbox\}\{[^}]*\}|\\end\{adjustbox\}','',t)
    t=re.sub(r'\\parbox\[b\]\{[^}]*\}\{\\centering ([^{}]*)\}', r'\1', t)
    t=re.sub(r'\\shortstack\{((?:[^{}]|\{[^{}]*\})*)\}', lambda q: q.group(1).replace(r'\\',' ').replace('{}',''), t)
    t=re.sub(r'\\cmidrule\([a-z]*\)\{[^}]*\}','',t)
    cap=t.index('\\begin{tabular}'); t=t[:cap]+re.sub(r'\\texttt\{([^{}]*)\}', r'\1', t[cap:])
    t=re.sub(r'@\{\}','',t); t=re.sub(r'L\{[^}]*\}','l',t)
    t=re.sub(r'\\\\\[2pt\]', r'\\\\', t)
    t=re.sub(r'\\(footnotesize|small|centering)\b|\\setlength\{\\tabcolsep\}\{[^}]*\}|\\renewcommand\{\\arraystretch\}\{[^}]*\}','',t)
    return t
s=re.sub(r'\\begin\{table\}.*?\\end\{table\}', tabcap, s, flags=re.S)
s=re.sub(r'\\includegraphics\[[^]]*\]\{figures/([^}.]+)(\.pdf)?\}', r'\\includegraphics[width=\\textwidth]{figures/\1.png}', s)
# title block
i=s.index(r'\begin{center}'); j=s.index(r'\end{center}')+len(r'\end{center}')
head=s[i:j]; s=s[:i]+s[j:]
title=re.search(r'\\LARGE (.*?)\\par',head).group(1)
authors=re.search(r'\{\\large (.*?)\\par\}',head,re.S).group(1)
aff=re.search(r'\{\\small\s*(.*?)\\par\}',head,re.S).group(1)
aff='\n\n'.join(l for l in aff.split('\n') if l.strip())
s=s.replace(r'\newpage','').replace('{\\raggedright\n','').replace('\\par}\n','\n')
ab_i=s.index(r'\begin{abstract}'); ab_j=s.index(r'\end{abstract}')
abstract=s[ab_i+len(r'\begin{abstract}'):ab_j].replace(r'\noindent','')
s=s[:ab_i]+s[ab_j+len(r'\end{abstract}'):]
out=r'''\documentclass{article}
\usepackage{graphicx,booktabs,amsmath}
\begin{document}
\begin{center}{\Large\textbf{%s}}\end{center}

%s

%s

\section{Abstract}
%s
%s
\end{document}
'''%(title,authors,aff,abstract,s)
open(sys.argv[1],'w').write(out)
print(fig[0],'figures',tab[0],'tables')
