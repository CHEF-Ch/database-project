"""Rebuild presentation ER assets (diagram edition 2.0, application v1.0)."""
from pathlib import Path
import re, html, json, heapq
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/07-ER模型/Chen/2.0'
OUT.mkdir(parents=True, exist_ok=True)
FONT = 'C:/Windows/Fonts/msyh.ttc'
C = {'商品':'#2563A6','订单':'#207563','库存':'#B66A25','会员':'#8056A3','员工':'#526677'}
DATA = {
'P':('商品','item_product','商品',['PK product_id','name + size [UQ]','unit_price / sale_status']),
'M':('原料 / 加料','item_material','商品',['PK material_id','stock_qty / reserved_qty','material_kind / safety_stock']),
'R':('配方','item_recipe','商品',['PK,FK product_id + material_id','qty（每杯标准用量）']),
'A':('加料选项','item_addon_option','商品',['PK,FK product_id + material_id','addon_price / addon_qty','addon_status']),
'O':('订单','shop_order','订单',['PK order_id','FK member_id? / employee_id','order_status / total_amount']),
'I':('订单明细','order_item','订单',['PK,FK order_id + PK item_line','FK product_id / qty','size / unit_price（快照）']),
'IA':('加料明细','order_item_addon','订单',['PK,FK order_id + item_line','PK,FK material_id / qty','addon_price（快照）']),
'OP':('平台订单信息','order_platform','订单',['PK,FK order_id','platform_order_no [UQ]','commission_rate / amount']),
'S':('库存流水','inv_stock_log','库存',['PK stock_log_id','FK material_id / employee_id','FK order_id? / restock_id?']),
'RS':('补货单','inv_restock','库存',['PK restock_id / FK employee_id','supplier_name / restock_status']),
'RI':('补货明细','inv_restock_item','库存',['PK,FK restock_id + material_id','qty']),
'MM':('会员','member_member','会员',['PK member_id / phone [UQ?]','points / balance（快照）']),
'PL':('积分流水','member_point_log','会员',['PK point_log_id / FK member_id','FK order_id? / point_type / points']),
'BL':('储值流水','member_balance_log','会员',['PK balance_log_id / FK member_id','FK order_id? / balance_type / amount']),
'CR':('券规则','mkt_coupon_rule','会员',['PK coupon_rule_id','threshold_amount / discount_amount','valid_from / valid_to']),
'MC':('会员持券','mkt_member_coupon','会员',['PK member_coupon_id','FK member_id / coupon_rule_id','FK used_order_id? / coupon_status']),
'E':('员工','staff_employee','员工',['PK employee_id','job_title / employ_status']),
}
# Source entity multiplicity is written next to its endpoint, in crow-foot convention.
EDGES=[('P','R','1','0..N','R1a'),('M','R','1','0..N','R1b'),('P','A','1','0..N','R2a'),('M','A','1','0..N','R2b'),('E','O','1','0..N','R3'),('MM','O','0..1','0..N','R4'),('O','I','1','0..N','R5'),('P','I','1','0..N','R6'),('I','IA','1','0..N','R7a'),('M','IA','1','0..N','R7b'),('O','OP','1','0..1','R8'),('M','S','1','0..N','R9'),('O','S','0..1','0..N','R10'),('RS','S','0..1','0..N','R11'),('E','S','1','0..N','R12'),('E','RS','1','0..N','R13'),('RS','RI','1','0..N','R14a'),('M','RI','1','0..N','R14b'),('MM','PL','1','0..N','R15'),('O','PL','0..1','0..N','R16'),('MM','BL','1','0..N','R17'),('O','BL','0..1','0..N','R18'),('MM','MC','1','0..N','R19a'),('CR','MC','1','0..N','R19b'),('O','MC','0..1','0..1','R20')]
REL_NAMES={'R1a':'定义配方','R1b':'使用原料','R2a':'提供加料','R2b':'选用原料','R3':'经办订单','R4':'会员下单','R5':'包含明细','R6':'订购商品','R7a':'选择加料','R7b':'加料用料','R8':'平台扩展','R9':'库存变动','R10':'销售扣料','R11':'补货入库','R12':'经办流水','R13':'经办补货','R14a':'包含明细','R14b':'补货原料','R15':'产生积分','R16':'计分来源','R17':'余额变动','R18':'消费退款','R19a':'会员持有','R19b':'按规则发券','R20':'锁定核销'}

class Canvas:
 def __init__(self,w,h,title,sub):
  self.w,self.h=w,h; self.parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">']; self.im=Image.new('RGB',(w,h),'#F7F9FB'); self.d=ImageDraw.Draw(self.im); self.rect(0,0,w,h,'#F7F9FB'); self.text(40,45,title,30,'#18332F'); self.text(40,82,sub,17,'#526677')
 def rect(self,x,y,w,h,fill,stroke=None):
  self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke or fill}"/>'); self.d.rectangle((x,y,x+w,y+h),fill=fill,outline=stroke)
 def text(self,x,y,s,size=18,color='#233642'):
  self.parts.append(f'<text x="{x}" y="{y}" font-family="Microsoft YaHei" font-size="{size}" fill="{color}">{html.escape(s)}</text>'); self.d.text((x,y-size),s,font=ImageFont.truetype(FONT,size),fill=color)
 def line(self,pts,color='#718495',width=2):
  self.parts.append(f'<polyline points="{" ".join(f"{x},{y}" for x,y in pts)}" fill="none" stroke="{color}" stroke-width="{width}"/>'); self.d.line(pts,fill=color,width=width)
 def node(self,k,x,y,w=290,ref=False):
  name,table,domain,fields=DATA[k]; h=140; col=C[domain]; self.rect(x,y,w,h,'#FFFFFF',col); self.rect(x,y,w,5,col); self.text(x+12,y+31,name+(' · 引用' if ref else ''),21,col); self.text(x+12,y+54,table,15,'#526677')
  for i,f in enumerate(fields): self.text(x+12,y+80+i*22,f,14)
  return x,y,w,h
 def edge(self,a,b,ma,mb,r,offset=0):
  if hasattr(self,'obstacles'):
   return self.routed_edge(a,b,ma,mb,r,offset)
  x,y,w,h=a; xx,yy,ww,hh=b
  if abs(xx-x)>abs(yy-y):
   p=(x+w,y+h/2+offset) if xx>x else (x,y+h/2+offset); q=(xx,yy+hh/2+offset) if xx>x else (xx+ww,yy+hh/2+offset); mid=(p[0]+q[0])/2; pts=[p,(mid,p[1]),(mid,q[1]),q]
  else:
   p=(x+w/2+offset,y+h) if yy>y else (x+w/2+offset,y); q=(xx+ww/2+offset,yy) if yy>y else (xx+ww/2+offset,yy+hh); mid=(p[1]+q[1])/2; pts=[p,(p[0],mid),(q[0],mid),q]
  # Route distant horizontal edges below the entities, avoiding intervening boxes.
  if abs(xx-x)>650:
   p=(x+w/2+offset,y+h); q=(xx+ww/2+offset,yy+hh); lane=690+offset*2
   pts=[p,(p[0],lane),(q[0],lane),q]
  self.line(pts)
  def endpoint_label(pt,box,label):
   bx,by,bw,bh=box; px,py=pt
   if px<=bx: self.text(px-43,py-8,label,13)
   elif px>=bx+bw: self.text(px+6,py-8,label,13)
   elif py<=by: self.text(px+5,py-12,label,13)
   else: self.text(px+5,py+23,label,13)
  endpoint_label(p,a,ma); endpoint_label(q,b,mb)
  midseg=max(zip(pts,pts[1:]),key=lambda pair:abs(pair[0][0]-pair[1][0])+abs(pair[0][1]-pair[1][1]))
  self.text((midseg[0][0]+midseg[1][0])/2+6,(midseg[0][1]+midseg[1][1])/2-8,r,13,'#526677')
 def routed_edge(self,a,b,ma,mb,r,offset):
  def ports(box):
   x,y,w,h=box
   os=[ [0,28,-28,52,-52][min(self.port_use.get((box,j),0),4)] for j in range(4)]
   return [((x,y+h/2+os[0]),(x-28,y+h/2+os[0])),((x+w,y+h/2+os[1]),(x+w+28,y+h/2+os[1])),((x+w/2+os[2],y),(x+w/2+os[2],y-28)),((x+w/2+os[3],y+h),(x+w/2+os[3],y+h+28))]
  pa,pb=ports(a),ports(b)
  xs={22,1345}; ys={110,775}
  for box in self.obstacles:
   x,y,w,h=box; xs.update([x-28,x+w+28]); ys.update([y-28,y+h+28])
  for p,q in pa+pb: xs.add(q[0]); ys.add(q[1])
  xs=sorted(xs); ys=sorted(ys)
  def clear(p,q):
   for x,y,w,h in self.obstacles:
    if p[0]==q[0] and x<p[0]<x+w and max(min(p[1],q[1]),y)<min(max(p[1],q[1]),y+h): return False
    if p[1]==q[1] and y<p[1]<y+h and max(min(p[0],q[0]),x)<min(max(p[0],q[0]),x+w): return False
   return True
  best=None
  for ep,st in pa:
   for eq,en in pb:
    if not clear(ep,st) or not clear(eq,en): continue
    queue=[(0,st)]; dist={st:0}; prev={}
    while queue:
     cost,p=heapq.heappop(queue)
     if cost!=dist[p]: continue
     if p==en: break
     ix=xs.index(p[0]); iy=ys.index(p[1]); ns=[]
     if ix: ns.append((xs[ix-1],p[1]))
     if ix+1<len(xs): ns.append((xs[ix+1],p[1]))
     if iy: ns.append((p[0],ys[iy-1]))
     if iy+1<len(ys): ns.append((p[0],ys[iy+1]))
     for q in ns:
      if not clear(p,q): continue
      key=tuple(sorted([p,q])); nc=cost+abs(p[0]-q[0])+abs(p[1]-q[1])+self.used.get(key,0)*65
      if nc<dist.get(q,1e99): dist[q]=nc; prev[q]=p; heapq.heappush(queue,(nc,q))
    if en not in dist: continue
    if best is None or dist[en]<best[0]:
     path=[en]
     while path[-1]!=st: path.append(prev[path[-1]])
     best=(dist[en],[ep]+list(reversed(path))+[eq])
  pts=best[1]
  for box,pp,end in [(a,pa,pts[0]),(b,pb,pts[-1])]:
   side=next(j for j,(ep,_) in enumerate(pp) if ep==end); key=(box,side); self.port_use[key]=self.port_use.get(key,0)+1
  for p,q in zip(pts[1:-1],pts[2:-1]):
   key=tuple(sorted([p,q])); self.used[key]=self.used.get(key,0)+1
  # Collapse collinear segments so relation labels sit in the open corridors.
  simple=[pts[0]]
  for p,q in zip(pts[1:-1],pts[2:]):
   a0=simple[-1]
   if (a0[0]==p[0]==q[0]) or (a0[1]==p[1]==q[1]): continue
   simple.append(p)
  simple.append(pts[-1]); self.line(simple)
  for end,near,label in [(pts[0],pts[1],ma),(pts[-1],pts[-2],mb)]:
   dx=near[0]-end[0]; dy=near[1]-end[1]
   lx=end[0]+(7 if dx>0 else -42 if dx<0 else 6); ly=end[1]+(-8 if dx else 23 if dy>0 else -12)
   self.rect(lx-2,ly-14,38,18,'#F7F9FB'); self.text(lx,ly,label,13)
  p,q=max(zip(simple,simple[1:]),key=lambda z:abs(z[0][0]-z[1][0])+abs(z[0][1]-z[1][1]))
  lx=(p[0]+q[0])/2-12 if p[1]==q[1] else (p[0]+q[0])/2+5; ly=(p[1]+q[1])/2-6
  label=REL_NAMES.get(r,r)
  if p[1]==q[1]:
   lx=(p[0]+q[0])/2-len(label)*6.5; ly=p[1]-6 if p[1]<min(box[1] for box in self.obstacles) else p[1]+22
  self.rect(lx-2,ly-14,len(label)*13+4,18,'#F7F9FB'); self.text(lx,ly,label,13,'#526677')
 def save(self,name):
  (OUT/(name+'.svg')).write_text(''.join(self.parts)+'</svg>',encoding='utf-8'); self.im.save(OUT/(name+'.png'))

def panel(name,title,positions,ids,notes):
 c=Canvas(1380,930,title,'图稿 2.0 · 对应项目 v1.0 | PK 主键 · FK 外键 · ? 可空 | 两端数字采用乌鸦脚端点读法')
 boxes={k:(xy[0],xy[1],290,140) for k,xy in positions.items()}
 c.obstacles=list(boxes.values()); c.used={}; c.port_use={}
 for n,(a,b,ma,mb,r) in enumerate(EDGES):
  if r in ids: c.edge(boxes[a],boxes[b],ma,mb,r,(n%3-1)*14)
 for k,xy in positions.items(): c.node(k,*xy,ref=k in ['E'])
 for i,note in enumerate(notes): c.text(40,850+i*26,note,17)
 c.save(name)

def main():
 src=(ROOT/'docs/07-ER模型/Zeng/ER图.md').read_text(encoding='utf-8')
 code=re.search(r'```mermaid\n(.*?)```',src,re.S)[1]
 code=code.replace('staff_employee ||--|{','staff_employee ||--o{').replace('经办(1..N)','经办(0..N)')
 code=code.replace('item_product ||--|{ item_recipe','item_product ||--o{ item_recipe').replace('shop_order ||--|{ order_item','shop_order ||--o{ order_item').replace('inv_restock ||--|{ inv_restock_item','inv_restock ||--o{ inv_restock_item').replace('(1..N,业务min=1)','(0..N;业务至少1)')
 names={v[1]:v[0] for v in DATA.values()}
 for table,cn in names.items(): code=code.replace(table+' {',table+'["'+cn+' / '+table+'"] {')
 (OUT/'ER图2.0.mmd').write_text(code,encoding='utf-8')
 panel('订单与商品原料','订单与商品原料：用关联实体承载配方和加料',{'P':(50,130),'R':(500,130),'M':(1000,130),'I':(50,440),'A':(500,440),'IA':(1000,440)},['R1a','R1b','R2a','R2b','R6','R7a','R7b'],['配方、加料选项、加料明细分别承载不同的多对多联系。','图中标数据库结构允许的基数；可下单商品必须有配方，由业务层检查。'])
 panel('会员优惠券与流水','会员优惠券与流水：业务快照与审计记录分开',{'MM':(50,130),'CR':(500,130),'MC':(1000,130),'PL':(50,470),'O':(500,470),'BL':(1000,470)},['R4','R15','R16','R17','R18','R19a','R19b','R20'],['R20：一张订单最多关联一张当前锁定或核销的券；退券会清空关联，历史追溯留 v2.0。','积分和余额是当前快照；流水记录每次变动，和订单在同一事务内更新。'])
 panel('库存与经办关系','库存与经办：销售扣料和补货入库统一留痕',{'E':(50,130),'RS':(500,130),'RI':(1000,130),'O':(50,470),'S':(500,470),'M':(1000,470)},['R9','R10','R11','R12','R13','R14a','R14b'],['员工可尚未经办业务，因此员工对应订单、流水、补货单均为 0..N。','库存流水数量保存绝对值，方向由 IN / SALE / LOSS / GAIN / SHORT 表达。'])
 panel('订单结构与平台信息','订单结构：订单头、单内明细与平台扩展',{'E':(50,150),'O':(500,150),'OP':(1000,150),'I':(500,490)},['R3','R5','R8'],['R5：结构允许空订单头；下单服务保证至少一条明细，并在一个事务内写入。','平台信息依附订单；只有平台渠道有该扩展记录。'])
 c=Canvas(1600,1220,'奶茶店数据库 · ER 总览','图稿 2.0 / 项目 v1.0 · 上方主线 + 下方17实体索引；同名表示同一实体，全部关系见分域图')
 boxes={k:c.node(k,x,130,w=345) for k,x in [('MM',40),('O',430),('I',820),('P',1210)]}
 for a,b,ma,mb,label in [('MM','O','0..1','0..N','会员下单'),('O','I','1','0..N','包含明细'),('I','P','0..N','1','订购商品')]:
  c.edge(boxes[a],boxes[b],ma,mb,''); c.text((boxes[a][0]+boxes[b][0]+345)/2-35,315,label,17)
 groups=[('商品与原料',['P','M','R','A'],40,370),('订单与员工',['O','I','IA','OP','E'],430,370),('会员与优惠券',['MM','CR','MC','PL','BL'],820,370),('库存与补货',['RS','RI','S'],1210,370)]
 for title,keys,x,y in groups:
  c.text(x,y,title,23,C[DATA[keys[0]][2]])
  for j,k in enumerate(keys):
   cn,table,dom,fields=DATA[k]; yy=y+25+j*145; c.rect(x,yy,345,125,'#FFFFFF',C[dom]); c.text(x+14,yy+30,cn,22,C[dom]); c.text(x+14,yy+58,table,17); c.text(x+14,yy+88,fields[0],14)
 c.text(40,1180,'主线仅抽取核心外键；商品与原料、库存流水、券与会员账的完整基数见四张分域图。',20)
 c.save('ER总览')
 # Full image is a panel atlas; repeated entities are explicitly references, not new entities.
 names=['订单与商品原料','会员优惠券与流水','库存与经办关系','订单结构与平台信息']
 atlas=Image.new('RGB',(2760,1860),'white')
 for i,name in enumerate(names): atlas.paste(Image.open(OUT/(name+'.png')),((i%2)*1380,(i//2)*930))
 atlas.save(OUT/'ER图2.0-完整分域图.png')
 edge_rows='\n'.join(f'| {r} | {DATA[a][0]} | {ma} | {DATA[b][0]} | {mb} |' for a,b,ma,mb,r in EDGES)
 (OUT/'README.md').write_text('''# Chen ER 图 2.0（对应应用 v1.0）

本目录是展示图稿第二版，不是下一阶段数据库模型。基于 Zeng 版关系与键标识，加入中文名、分域配色和分图展示；原版不变。

- `ER图2.0.mmd`：完整可编辑 Mermaid 乌鸦脚源，17实体、25条外键。
- `ER总览.svg/png`：上方抽取会员—订单—明细—商品主线，下方为17实体分域索引；同名代表同一实体，并非完整关系图。
- `ER图2.0-完整分域图.png`：四张分域关系图拼版；跨域实体会重复出现，均代表同一张表。
- 四张同名 SVG/PNG：分域讲解用，SVG保留可编辑文字和线条。

## 基数口径

统一画数据库结构允许的基数。员工可未经办任何记录，改为0..N；商品配方、订单明细和补货明细的业务min=1单独说明。图中不声称这些最小参与由外键强制。端点数字描述该端实体相对于另一端记录的数量，例如商品端1、配方端0..N表示一条配方对应一个商品，一个商品可对应零到多条配方。

完整字段见数据字典；展示字段省略类型与大部分时间属性。复合PK/FK按源表解释，不表示每个列组合都是一条独立外键。

## 25 条关系核对

| 编号 | 实体A | A端 | 实体B | B端 |
|---|---|---|---|---|
'''+edge_rows+'\n\n生成脚本：`scripts/build_showcase.py`。新增基数解释以本目录为准，旧版图和旧映射清单保留历史口径。\n',encoding='utf-8')

if __name__=='__main__': main()
