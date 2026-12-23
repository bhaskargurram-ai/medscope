import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np
plt.rcParams.update({"font.size":8,"font.family":"DejaVu Sans","axes.spines.top":False,"axes.spines.right":False})
labels=["Specialists","9 commercial\n(pooled)","MedScope-\n4B","MedScope-\n4B-N"]
named=([28.9,40.4,0.0,5.3],[20.0,19.1,12.0,16.0]); gen=([61.8,66.7,23.5,17.6],[4.5,17.2,0.0,0.0])
f,axes=plt.subplots(1,2,figsize=(7.2,2.9),sharey=True)
for ax,(e,n),title,note in zip(axes,(named,gen),("a  Question names the finding","b  Generic \u201cany abnormality\u201d question"),
    ("19 erased / 25 never-lesion images\nerased minus never-lesion:\nspecialists +8.9 points (\u22128.9 to 27.5)\ncommercial +21.2 points (4.1 to 38.6)",
     "17 erased / 11 never-lesion images\nerased minus never-lesion:\nspecialists +57.2 points (34.8 to 79.4)\ncommercial +49.5 points (29.8 to 67.7)")):
    x=np.arange(4); w=0.36
    b1=ax.bar(x-w/2,e,w,color="#E07B39",label="erased image"); b2=ax.bar(x+w/2,n,w,color="#9aa0a6",label="never-lesion image")
    for b in list(b1)+list(b2): ax.text(b.get_x()+b.get_width()/2,b.get_height()+1.5,f"{b.get_height():.0f}",ha="center",fontsize=7)
    ax.set_xticks(x); ax.set_xticklabels(labels,fontsize=7.5); ax.set_ylim(0,100); ax.set_title(title,loc="left",fontsize=9,fontweight="bold")
    ax.text(0.98,0.97,note,transform=ax.transAxes,ha="right",va="top",fontsize=6.6,color="#333333")
axes[0].set_ylabel("Finding reported (%)"); axes[1].legend(frameon=False,fontsize=7,loc="center right",bbox_to_anchor=(1.0,0.58))
f.tight_layout(); f.savefig("figs/fig3_readers.pdf"); 
