#!/usr/bin/env python3
"""LOF v7.0 — FTP Deploy"""
import json,re,ssl,time,os,threading,sys
from concurrent.futures import ThreadPoolExecutor,as_completed
from http.server import HTTPServer,SimpleHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.request import Request,urlopen,HTTPError,URLError
from urllib.parse import parse_qs,urlparse
from datetime import datetime

class TS(ThreadingMixIn,HTTPServer):daemon_threads=True
PORT=int(os.environ.get("PORT",8080));CTX=None
S={"data":[],"meta":{},"prices":{},"navs":{},"pinfo":{},"limits":{},"sizes":{},"idxchg":{},"closed":{},"ut":"","ready":False,"errors":[]}

def init():
    global CTX
    try:
        CTX=ssl.create_default_context()
        CTX.check_hostname=False
        CTX.verify_mode=ssl.CERT_NONE
    except:
        CTX=None

def http(url,ref="https://finance.sina.com.cn/",t=12):
    r=Request(url)
    r.add_header("User-Agent","Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36")
    r.add_header("Referer",ref)
    try:
        with urlopen(r,timeout=t,context=CTX)as resp:return resp.read()
    except:
        # 回退: 无SSL
        try:
            with urlopen(r,timeout=t)as resp:return resp.read()
        except Exception as e:
            S["errors"].append(f"HTTP:{url[:60]}:{e}")
            raise
def dc(raw):
    for e in("utf-8","gbk","gb2312","latin-1"):
        try:return raw.decode(e)
        except:continue
    return raw.decode("utf-8",errors="replace")
def wd():return datetime.now().weekday()<5
def mh():return wd()and 9<=datetime.now().hour<15
def st():return datetime.now().hour>=21

def cf(ft,n):
    t=(ft+n).upper()
    if any(x in t for x in["QDII","跨境","海外","标普","纳斯达克","全球"]):return"LOF跨境基金"
    if"指数"in ft or"指数"in n:return"LOF指数基金"
    if"债券"in ft:return"LOF债券基金"
    if"期货"in t:return"LOF期货基金"
    if"封闭"in ft or"定开"in ft or"封闭"in n or"定开"in n:return"LOF封闭基金"
    if"股票"in ft:return"LOF股票基金"
    if"混合"in ft:return"LOF混合基金"
    if"FOF"in t:return"LOF-FOF基金"
    return"LOF其他基金"

def ti(n,ft):
    import re as _r
    for p,l in[("沪深300","沪深300"),("中证\\s*[\\S]{1,8}","中证"),("创业板","创业板"),("科创","科创"),("纳斯达克\\s*100","纳指100"),("纳斯达克","纳指"),("标普","标普"),("恒生","恒生"),("上证","上证"),("深证","深证"),("银行","银行"),("证券|券商","证券"),("军工|国防","军工"),("医药|医疗|生物医药|创新药|中药","医药"),("白酒|食品饮料|消费","消费"),("新能源|光伏|风电|碳中和","新能源"),("芯片|半导体|集成电路","芯片"),("AI|人工智能|计算机|软件","AI科技"),("红利|高股息","红利"),("央企|国企","央企")]:
        if _r.search(p,n):return l
    if"债"in ft:return"债券"
    if"混合"in ft:return"混合"
    return"—"

IDX={"沪深300":"s_sh000300","中证":"s_sh000905","创业板":"s_sz399006","科创":"s_sh000688","银行":"s_sz399986","证券":"s_sz399975","军工":"s_sz399967","医药":"s_sz399989","消费":"s_sh000932","新能源":"s_sh000941","芯片":"s_sh990001","AI科技":"s_sz399363","红利":"s_sh000015","央企":"s_sh000861","上证":"s_sh000001","深证":"s_sz399001","纳指100":"gb_ixic","纳指":"gb_ixic","标普":"gb_inx"}

def s1():
    print("[1]列表",flush=True);m={}
    r=http("http://fund.eastmoney.com/js/fundcode_search.js",ref="http://fund.eastmoney.com/")
    for f in json.loads(re.search(r"var r = (\[.*?\]);",dc(r),re.DOTALL).group(1)):
        c,n,ft=f[0],f[2],f[3]if len(f)>3 else""
        # LOF判断 OR 交易所封闭基金
        is_lof="LOF"in n.upper()or"LOF"in ft.upper()
        is_closed_ex=("封闭"in ft or"定开"in ft or"封闭"in n or"定开"in n) and (c.startswith("16")or c.startswith("50")or c.startswith("506"))
        if not is_lof and not is_closed_ex:continue
        if c.startswith("16"):mk="sz"
        elif c.startswith("50")or c.startswith("506"):mk="sh"
        else:continue
        cat=cf(ft,n);m[c]={"name":n,"type":ft,"cat":cat,"track":ti(n,ft),"mkt":mk,"sym":f"{mk}{c}","qdii":cat=="LOF跨境基金"}
    print(f"  {len(m)}只",flush=True);return m

def s1b(meta):
    """腾讯自选股API: 获取场内交易名称"""
    print("[1b]腾讯名称",flush=True)
    syms=[v["sym"]for v in meta.values()]
    for i in range(0,len(syms),50):
        batch=syms[i:i+50]
        try:
            for l in dc(http(f"http://qt.gtimg.cn/q={','.join(batch)}",ref="https://gu.qq.com/")).split("\n"):
                l=l.strip()
                if not l or"~"not in l:continue
                parts=l.split('"')[1].split("~")if'"'in l else l.split("~")
                if len(parts)<3:continue
                code=parts[2] if len(parts)>2 else""
                name=parts[1] if len(parts)>1 else""
                if code and name and code in meta:meta[code]["name"]=name
        except:pass
        time.sleep(0.03)
    # Print sample names
    cnt=sum(1 for v in meta.values()if"LOF"in v.get("name",""))
    print(f"  {cnt}个场内名称",flush=True)

def s2(meta):
    print("[2]行情",flush=True);p={}
    syms=[meta[c]["sym"]for c in meta]
    for i in range(0,len(syms),30):
        b=syms[i:i+30]
        try:
            for l in dc(http(f"https://hq.sinajs.cn/list={','.join(b)}")).split(";"):
                l=l.strip()
                if not l or"="not in l:continue
                m=re.match(r'var hq_str_(\w+)=\"(.*?)\"',l)
                if not m:continue
                c,f=m.group(1)[2:],m.group(2).split(",")
                if len(f)<30:continue
                try:
                    px=float(f[3])if f[3]else 0
                    pv=float(f[2])if f[2]else 0
                    # 盘前/停牌时价格可能为0, 用昨收展示
                    if px<=0:px=pv
                    if px<=0:continue
                    cg=round(float(f[32])if len(f)>32 and f[32]else 0,2)
                    if cg==0 and pv>0:cg=round((px-pv)/pv*100,2)
                    sl=[];bl=[]
                    for j in range(5):
                        vi,pi=10+j*2,11+j*2
                        if pi<len(f):
                            try:vp=float(f[pi]);vv=int(float(f[vi]))if f[vi]else 0;sl.append([vp,vv])if vp>0 else None
                            except:pass
                    for j in range(5):
                        vi,pi=20+j*2,21+j*2
                        if pi<len(f):
                            try:vp=float(f[pi]);vv=int(float(f[vi]))if f[vi]else 0;bl.append([vp,vv])if vp>0 else None
                            except:pass
                    p[c]={"price":px,"prev":pv,"chg":cg,"vol":float(f[8])if f[8]else 0,"amt":round(float(f[9])/10000000,2)if f[9]else 0,"hi":float(f[4])if len(f)>4 and f[4]else 0,"lo":float(f[5])if len(f)>5 and f[5]else 0,"op":float(f[1])if f[1]else 0,"sl":sl,"bl":bl}
                except:continue
        except:pass
        time.sleep(0.02)
    print(f"  {len(p)}条",flush=True);return p

def _nv(c):
    try:
        m=re.search(r"jsonpgz\((.*)\)",dc(http(f"https://fundgz.1234567.com.cn/js/{c}.js",ref="https://fund.eastmoney.com/",t=8)))
        if m:
            d=json.loads(m.group(1));gs=float(d.get("gsz",0))or 0
            if gs>0:return(c,{"est":gs,"last":float(d.get("dwjz",0))or 0,"nd":d.get("jzrq",""),"et":d.get("gztime","")})
    except:pass
    return(c,None)

def s3(codes):
    print(f"[3]净值({len(codes)})",flush=True);nv={};dn=0
    with ThreadPoolExecutor(max_workers=4)as ex:
        for f in as_completed([ex.submit(_nv,c)for c in codes]):
            c,d=f.result()
            if d:nv[c]=d
            dn+=1
            if dn%100==0:print(f"  {dn}/{len(codes)}({len(nv)}OK)",flush=True)
    print(f"  {len(nv)}条",flush=True);return nv

def _pi(c):
    try:
        d=json.loads(http(f"https://api.fund.eastmoney.com/f10/lsjz?fundCode={c}&pageIndex=1&pageSize=1",ref="https://fundf10.eastmoney.com/"))
        r=d["Data"]["LSJZList"][0]
        return(c,{"sg":r.get("SGZT","—"),"sh":r.get("SHZT","—"),"ln":float(r.get("DWJZ",0)),"ld":r.get("FSRQ","")})
    except:return(c,None)

def s4(codes):
    print(f"[4]申赎({len(codes)})",flush=True);pi={};dn=0
    with ThreadPoolExecutor(max_workers=5)as ex:
        for f in as_completed([ex.submit(_pi,c)for c in codes]):
            c,d=f.result()
            if d:pi[c]=d
            dn+=1
            if dn%100==0:print(f"  {dn}/{len(codes)}({len(pi)}OK)",flush=True)
    print(f"  {len(pi)}条",flush=True);return pi

def _lm(c):
    try:
        t=dc(http(f"https://fundf10.eastmoney.com/jjfl_{c}.html",ref="https://fund.eastmoney.com/",t=8))
        m=re.search(r"日累计申购限额.*?([\d,]+\.?\d*)\s*([万亿]?元)",t,re.DOTALL)
        if m:return(c,m.group(1).replace(",","")+m.group(2))
    except:pass
    return(c,"")

def s5(sgi):
    codes=[c for c,v in sgi.items()if"限制"in v.get("sg","")]
    if not codes:return{}
    print(f"[5]限额({len(codes)})",flush=True);lm={};dn=0
    with ThreadPoolExecutor(max_workers=5)as ex:
        for f in as_completed([ex.submit(_lm,c)for c in codes]):
            c,l=f.result()
            if l:lm[c]=l
            dn+=1
            if dn%20==0:print(f"  {dn}/{len(codes)}({len(lm)}OK)",flush=True)
    print(f"  {len(lm)}条",flush=True);return lm

def _sz(c):
    try:
        t=dc(http(f"https://fundf10.eastmoney.com/jbgk_{c}.html",ref="https://fund.eastmoney.com/",t=8))
        r={}
        m=re.search(r"净资产规模.*?([\d,.]+[万亿]?(?:元|亿))",t,re.DOTALL)
        if m:r["asset"]=m.group(1)
        m2=re.search(r"份额规模.*?([\d,.]+[万亿]?(?:份|亿))",t,re.DOTALL)
        if m2:r["share"]=m2.group(1)
        if r:return(c,r)
    except:pass
    return(c,{})

def s6(codes):
    print(f"[6]规模({min(len(codes),200)})",flush=True);sz={};dn=0
    with ThreadPoolExecutor(max_workers=5)as ex:
        for f in as_completed([ex.submit(_sz,c)for c in list(codes)[:200]]):
            c,d=f.result()
            if d:sz[c]=d
            dn+=1
            if dn%50==0:print(f"  {dn}/min(200,{len(codes)})({len(sz)}OK)",flush=True)
    print(f"  {len(sz)}条",flush=True);return sz

# ====== 封闭基金开放日和费率 ======
def _clo(c):
    """获取封闭基金预估开放赎回日、赎回费率规则"""
    try:
        # jjjz page: 预估开放赎回时间
        t=dc(http(f"http://fundf10.eastmoney.com/jjjz_{c}.html",ref="https://fundf10.eastmoney.com/",t=8))
        open_date="";fee_rules=[]
        # 提取预估开放赎回日期: 格式 "2027年07月15日15:00~"
        m=re.search(r"预估开放赎回时间[：:].*?(\d{4})年(\d{2})月(\d{2})日",t,re.DOTALL)
        if not m:
            # Try broader match
            m=re.search(r"预估开放.*?(\d{4})年(\d{2})月(\d{2})日",t,re.DOTALL)
        if m:open_date=f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        # jjfl page: 赎回费率表
        t2=dc(http(f"https://fundf10.eastmoney.com/jjfl_{c}.html",ref="https://fund.eastmoney.com/",t=8))
        fee_table=re.findall(r"(?:小于|小于等于|大于等于|大于)\s*(\d+)\s*(?:天|个?月|年).*?(\d+\.?\d*%)",t2,re.DOTALL)
        seen_days=set()
        for days,fee in fee_table[:10]:
            try:d=int(days)
            except:continue
            if d in seen_days:continue  # deduplicate
            seen_days.add(d)
            fee_rules.append({"days":d,"fee":fee})
        # max_fee: try direct match first, then derive from rules (highest fee)
        max_fee=""
        m3=re.search(r"最高赎回费率.*?([\d.]+%)",t2,re.DOTALL)
        if m3:max_fee=m3.group(1)
        elif fee_rules:
            max_fees=[float(f["fee"].replace("%",""))for f in fee_rules]
            if max_fees:max_fee=f"{max(max_fees):.2f}%"
        if open_date or fee_rules or max_fee:
            return(c,{"open_date":open_date,"fee_rules":fee_rules,"max_fee":max_fee})
    except:pass
    return(c,{})

def s7(codes):
    """封闭基金数据采集：开放日+费率"""
    closed_codes=[c for c in codes if S["meta"].get(c,{}).get("cat")=="LOF封闭基金"]
    if not closed_codes:return{}
    print(f"[7]封闭基金({len(closed_codes)})",flush=True);cl={};dn=0
    with ThreadPoolExecutor(max_workers=5)as ex:
        for f in as_completed([ex.submit(_clo,c)for c in closed_codes]):
            c,d=f.result()
            if d.get("open_date"):cl[c]=d
            dn+=1
            if dn%10==0:print(f"  {dn}/{len(closed_codes)}({len(cl)}OK)",flush=True)
    print(f"  {len(cl)}条",flush=True);return cl

def calc_annualized(open_date_str,premium_rate,fee_rules):
    """年化收益率 = (折溢价率 - 赎回费率) / 距开放天数 * 365"""
    if not open_date_str:return 0
    try:
        od=datetime.strptime(open_date_str,"%Y-%m-%d")
        days_left=(od-datetime.now()).days
        if days_left<=0:return 0
        # Find applicable fee based on holding days
        best_fee=1.5  # default worst case
        for fr in fee_rules:
            rule_days=fr.get("days",0)
            if days_left>=rule_days:
                try:best_fee=min(best_fee,float(fr["fee"].replace("%","")))
                except:pass
        # Annualized: (|discount| - fee%) / days * 365
        # For discount (negative premium), we buy cheap and redeem at NAV
        discount=abs(premium_rate) if premium_rate<0 else 0
        annualized=(discount-best_fee)/days_left*365
        return round(annualized,2)
    except:return 0

def fidx():
    ch={};syms=list(set(IDX.values()))
    for i in range(0,len(syms),20):
        try:
            for l in dc(http(f"https://hq.sinajs.cn/list={','.join(syms[i:i+20])}")).split(";"):
                l=l.strip();pm=re.match(r'var hq_str_(\w+)=\"(.*?)\"',l)
                if not pm:continue
                s,f=pm.group(1),pm.group(2).split(",")
                if len(f)<4:continue
                try:
                    cg=float(f[2])if s.startswith("gb_")else float(f[3])if f[3]else 0
                    ch[s]=round(cg,2)
                except:pass
        except:pass
        time.sleep(0.03)
    return ch

def sn(code,est,last,settled,sdate,qdii,nd):
    if qdii:return est,"est"
    if mh():return est,"est"
    today=datetime.now().strftime("%Y-%m-%d")
    if st()and sdate==today and settled>0:return settled,"settled"
    if not wd()and settled>0:return settled,"settled"
    return est,"est"

def merge(prices,navs,meta,pinfo,limits,sizes):
    rs=[]
    for c in prices:
        p,n,m=prices[c],navs.get(c),meta.get(c,{})
        pi=pinfo.get(c,{})
        if not n:continue
        un,nt=sn(c,n["est"],n["last"],pi.get("ln",0),pi.get("ld",""),m.get("qdii",False),n.get("nd",""))
        pr=round((p["price"]-un)/un*100,2)
        dp={"sells":[],"buys":[]}
        for sp,sv in p.get("sl",[]):dp["sells"].append({"price":sp,"vol":sv,"amount":round(sp*sv/10000,2),"premium":round((sp-un)/un*100,2)})
        for bp,bv in p.get("bl",[]):dp["buys"].append({"price":bp,"vol":bv,"amount":round(bp*bv/10000,2),"premium":round((bp-un)/un*100,2)})
        sg=pi.get("sg","—");sl=limits.get(c,"")
        sd=sl if sl else(sg if"限制"not in sg else sg)
        sz=sizes.get(c,{})
        fs="";ss2=""
        if sz.get("asset"):fs=sz["asset"]
        if sz.get("share"):fs+=" | "+sz["share"];ss2=sz["share"]
        # 封闭基金特有字段
        is_closed=m.get("cat")=="LOF封闭基金"
        cinfo=S.get("closed",{}).get(c,{})
        open_date=cinfo.get("open_date","")
        fee_rules=cinfo.get("fee_rules",[])
        max_fee=cinfo.get("max_fee","")
        ann_ret=calc_annualized(open_date,pr,fee_rules) if is_closed and open_date else 0
        days_to_open=0
        if open_date:
            try:days_to_open=(datetime.strptime(open_date,"%Y-%m-%d")-datetime.now()).days
            except:pass
        idx_sym=IDX.get(m.get("track",""),"")
        ic=S.get("idxchg",{}).get(idx_sym,0)
        rs.append({"code":c,"name":m.get("name",""),"type":m.get("type",""),"category":m.get("cat",""),"tracking":m.get("track","—"),"index_change":ic,"market":m.get("mkt",""),"is_qdii":m.get("qdii",False),"price":round(p["price"],3),"net_value":round(un,4),"est_net":round(n["est"],4),"nav_type":nt,"premium_rate":pr,"change_pct":p["chg"],"amount_wan":p["amt"],"vol":p["vol"],"sg_status":sd,"sg_status_raw":sg,"sh_status":pi.get("sh","—"),"sg_limit":sl,"fund_size":fs,"share_scale":ss2,"nav_date":n.get("nd",""),"est_time":n.get("et",""),"est_nav_chg":round((n["est"]-n["last"])/n["last"]*100,2)if n["last"]>0 else 0,"actual_nav_chg":round((pi.get("ln",0)-n["last"])/n["last"]*100,2)if n["last"]>0 and pi.get("ln",0)>0 else 0,"depth":dp,"is_closed":is_closed,"open_date":open_date,"days_to_open":days_to_open,"redemption_fee":max_fee,"fee_rules":fee_rules,"annualized_return":ann_ret})
    rs.sort(key=lambda x:-x["amount_wan"])
    return rs

def fh(code,topn=10):
    """持仓: 东财页面提取列表 + 东财个股API(A股)/新浪(美股) + 贡献度"""
    try:
        t=dc(http(f"http://fundf10.eastmoney.com/FundArchivesDatas.aspx?type=jjcc&code={code}&topline={topn}&year=&month=",ref="http://fundf10.eastmoney.com/"))
        m=re.search(r'var apidata=\{ content:\"(.*?)\}',t,re.DOTALL)
        if not m:return[]
        ct=m.group(1).replace('\\\\\"','\"').replace('\\\\n','\n')
        hs=[]
        for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',ct,re.DOTALL)[2:]:
            tds=re.findall(r'<td[^>]*>(.*?)</td>',tr,re.DOTALL)
            if len(tds)<8:continue
            sc=re.sub(r'<[^>]+>','',tds[1]).strip()
            sn2=re.sub(r'<[^>]+>','',tds[2]).strip()
            sw=re.sub(r'<[^>]+>','',tds[6]).strip()
            if not sc:continue
            if sc.isdigit()and len(sc)==6:
                mk="A";secid=f"{'0'if sc.startswith(('0','3'))else'1'}.{sc}"
            elif sc.isalpha():mk="US";secid=f"gb_{sc.lower()}"
            else:continue
            hs.append({"code":sc,"name":sn2,"weight":sw,"mkt":mk,"secid":secid,"price":0,"change_pct":0,"contrib":0})
        if hs:
            # A股: 新浪sh/sz
            a_stocks={"sh"+h["code"]:h for h in hs if h["mkt"]=="A"and h["code"].startswith(("6","5"))}
            a_stocks.update({"sz"+h["code"]:h for h in hs if h["mkt"]=="A"and h["code"].startswith(("0","3"))})
            syms=list(a_stocks.keys())
            for i in range(0,len(syms),20):
                try:
                    for l in dc(http(f"https://hq.sinajs.cn/list={','.join(syms[i:i+20])}")).split(";"):
                        pm=re.match(r'var hq_str_(\w+)=\"(.*?)\"',l.strip())
                        if not pm:continue
                        s,f=pm.group(1),pm.group(2).split(",")
                        if len(f)<33:continue
                        try:
                            pv=float(f[3])if f[3]else 0;pv2=float(f[2])if f[2]else 0
                            if pv<=0:pv=pv2
                            ch=round(float(f[32])if f[32]else 0,2)
                            if ch==0 and pv2>0:ch=round((pv-pv2)/pv2*100,2)
                        except:continue
                        h=a_stocks.get(s)
                        if h:h["price"]=round(pv,2);h["change_pct"]=round(ch,2)
                except:pass
                time.sleep(0.03)
            # 美股: 新浪gb_ (东财持仓接口)
            us_syms=[h["secid"]for h in hs if h["mkt"]=="US"]
            for i in range(0,len(us_syms),10):
                try:
                    for l in dc(http(f"https://hq.sinajs.cn/list={','.join(us_syms[i:i+10])}")).split(";"):
                        pm=re.match(r'var hq_str_(\w+)=\"(.*?)\"',l.strip())
                        if not pm:continue
                        s,f=pm.group(1),pm.group(2).split(",")
                        if len(f)<4:continue
                        try:pv=round(float(f[1]),2)if f[1]else 0;ch=round(float(f[2]),2)if f[2]else 0
                        except:continue
                        for h in hs:
                            if h.get("secid")==s:h["price"]=pv;h["change_pct"]=ch
                except:pass
                time.sleep(0.03)
        for h in hs:
            try:w=float(h["weight"].replace("%",""))
            except:w=0
            h["contrib"]=round(w*h["change_pct"]/100,4)
        hs.sort(key=lambda x:-float(x["weight"].replace("%","")or 0))
        return hs
    except:return[]

def fhistory(code,days=60):
    try:
        d=json.loads(http(f"https://api.fund.eastmoney.com/f10/lsjz?fundCode={code}&pageIndex=1&pageSize={days}",ref="https://fundf10.eastmoney.com/"))
        records=[]
        for r in d.get("Data",{}).get("LSJZList",[]):
            if not r.get("DWJZ"):continue
            nav=float(r["DWJZ"])
            chg=float(r.get("JZZZL","0")or 0)
            records.append({"date":r["FSRQ"],"nav":nav,"change_pct":chg,
                "sg_status":r.get("SGZT",""),"sh_status":r.get("SHZT","")})
        return records
    except:return[]

class LH(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin","*");self.send_header("Cache-Control","no-cache");super().end_headers()
    def do_OPTIONS(self):self.send_response(204);self.end_headers()
    def jr(self,obj,code=200):
        b=json.dumps(obj,ensure_ascii=False).encode();self.send_response(code);self.send_header("Content-Type","application/json;charset=utf-8");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        p=self.path.split("?")[0];q=parse_qs(urlparse(self.path).query)
        if p=="/api/lof/list":
            d=S["data"]
            sort=q.get("sort",["amount_desc"])[0];rev=q.get("order",["desc"])[0]=="desc"
            f={"amount":"amount_wan","premium":"premium_rate","change":"change_pct","price":"price","net_value":"net_value","code":"code"}.get(sort,"amount_wan")
            if f=="code":d=sorted(d,key=lambda x:x[f],reverse=rev)
            else:d=sorted(d,key=lambda x:-(x.get(f,0))if rev else x.get(f,0))
            self.jr({"success":True,"data":d,"count":len(d),"ready":S["ready"],"update_time":S["ut"],"total_funds":len(S["meta"]),"nav_mode":{"is_market":mh(),"is_settled":st(),"is_workday":wd()}})
        elif p=="/api/lof/detail":
            c=q.get("code",[""])[0]
            dt=next((d for d in S["data"]if d["code"]==c),None)
            if not dt:self.jr({"success":False,"error":"not found"},404);return
            dt["nav_history"]=fhistory(c,60);self.jr({"success":True,"data":dt})
        elif p=="/api/lof/holdings":self.jr({"success":True,"data":fh(q.get("code",[""])[0],int(q.get("top",["10"])[0]))})
        elif p=="/health":
            self.jr({"status":"ok","ready":S["ready"],"meta":len(S["meta"]),"data":len(S["data"]),
                "update":S["ut"],"errors":S["errors"][-5:],"python":sys.version[:30],"cwd":os.getcwd()})
        # ══ Admin API ══
        else:
            if self.path=="/":self.path="/index.html"
            super().do_GET()
    def log_message(self,fmt,*args):
        if"/api/"not in str(args):super().log_message(fmt,*args)

if __name__=="__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)));init()
    print("="*40);print("  A股LOF v6.0");print("="*40)
    # Server first
    hd=TS(("",PORT),LH);threading.Thread(target=hd.serve_forever,daemon=True).start()
    print(f"  http://localhost:{PORT}");import sys;sys.stdout.flush()
    # Data load
    S["meta"]=s1();s1b(S["meta"]);S["prices"]=s2(S["meta"]);S["navs"]=s3(list(S["prices"].keys()))
    S["pinfo"]=s4(list(S["prices"].keys()));S["limits"]=s5(S["pinfo"])
    S["idxchg"]=fidx()
    S["closed"]=s7(list(S["prices"].keys()))
    S["data"]=merge(S["prices"],S["navs"],S["meta"],S["pinfo"],S["limits"],{})
    S["ut"]=datetime.now().strftime("%Y-%m-%d %H:%M:%S");S["ready"]=True
    print(f"  就绪:{len(S['data'])}条");sys.stdout.flush()
    def bg():
        sz=s6(list(S["prices"].keys()))
        S["sizes"].update(sz);S["data"]=merge(S["prices"],S["navs"],S["meta"],S["pinfo"],S["limits"],S["sizes"])
        S["ut"]=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[后台]规模:{len(sz)}");sys.stdout.flush()
    threading.Thread(target=bg,daemon=True).start()
    # 实时刷新
    def rt():
        time.sleep(60)
        cyc=0
        while True:
            try:
                cyc+=1
                np=s2(S["meta"])
                if np:S["prices"]=np
                # NAVs every 3 cycles (3min)
                if cyc%3==0:
                    nn=s3(list(S["prices"].keys()))
                    if nn:S["navs"].update(nn)
                # Index every 5 cycles
                if cyc%5==0:S["idxchg"]=fidx()
                # Re-merge
                nd=merge(S["prices"],S["navs"],S["meta"],S["pinfo"],S["limits"],S["sizes"])
                if nd:S["data"]=nd
                S["ut"]=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                print(f"[实时] 数据:{len(S['data'])}条",flush=True)
            except Exception as e:print(f"[实时] 失败:{e}",flush=True)
            time.sleep(60)
    threading.Thread(target=rt,daemon=True).start()
    try:
        while True:time.sleep(3600)
    except KeyboardInterrupt:print("\nBye");hd.shutdown()
