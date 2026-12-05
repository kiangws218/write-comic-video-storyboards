from pathlib import Path
from collections import Counter
import json,re,hashlib,argparse
from datetime import datetime,timezone,timedelta

BASE=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--date',default=datetime.now(timezone(timedelta(hours=8))).date().isoformat());DATE=parser.parse_args().date
chapters=[]
for folder in sorted(BASE.glob('第*话'),key=lambda p:int(re.search(r'\d+',p.name)[0])):
    rec=folder/'上色/制作记录';summary=rec/'校验结果.json';evidence=rec/'审查台账依据.json'
    if summary.exists():
        s=json.loads(summary.read_text('utf-8-sig'))
        src=rec/'黑白例外.json'
        exceptions=json.loads(src.read_text('utf-8-sig')) if src.exists() else []
        mapping=rec/'正式单格映射.json'
        mapped=json.loads(mapping.read_text('utf-8-sig')) if mapping.exists() else []
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [summary,src,mapping] if p.exists()}
        skipped=s.get('user_skipped_panels',[])
    elif evidence.exists():
        e=json.loads(evidence.read_text('utf-8'));chapters.append(e['chapter']);continue
    else:
        continue
    n=int(re.search(r'\d+',folder.name)[0]);items=[]
    for ex in exceptions:
        source=ex.get('source','');job=ex['id'];match=re.search(r'(\d{2}_\d{3})',source or job)
        assert match,(folder,ex)
        panel=match[1];canonical=f'第{n}話_{panel}';kind=ex.get('kind','tool_blocked')
        assert kind in {'tool_blocked','content_restriction_not_submitted'},kind
        err=ex.get('tool_error','');clean=err.replace('\\"','"').replace('\\n','\n')
        stage=re.search(r'"moderation_stage"\s*:\s*"([^"]+)"',clean)
        category=re.search(r'"categories"\s*:\s*\[\s*"([^"]+)"',clean)
        label=re.search(r'safety_violations=\[([^\]]+)\]',clean)
        request_id=re.search(r'request ID ([a-f0-9-]{36})',clean)
        record=next((r for r in mapped if r.get('id')==panel or r.get('delivery_name')==canonical+'.png'),None)
        if record:
            assert 'monochrome' in record['status'],(canonical,record['status'])
        items.append({'chapter':n,'panel_id':panel,'canonical_id':canonical,'source_file':source,'delivery_file':ex.get('delivery_name',canonical+'.png'),'page':int(panel[:2]),'processing_job_id':job,'classification':kind,'submitted_to_image_tool':kind=='tool_blocked','reason':ex.get('reason',''),'tool_stage':stage[1] if stage else None,'tool_category':category[1] if category else None,'tool_label':label[1] if label else None,'tool_request_id':request_id[1] if request_id else None,'tool_error':err or None,'status':'retained_original_monochrome','scope_note':'该插画分段被拦截，最终整格保留原黑白。' if job!=panel else '整格保留原黑白。'})
    items.sort(key=lambda r:r['panel_id']);assert len({r['canonical_id'] for r in items})==len(items)
    counts=Counter(r['classification'] for r in items)
    chapter={'chapter':n,'completed_date':s.get('completed_date'),'review_related_uncolored_total':len(items),'tool_blocked_count':counts['tool_blocked'],'content_restriction_not_submitted_count':counts['content_restriction_not_submitted'],'items':items,'non_review_user_skipped_panels':skipped,'source_record_paths':[str(p.relative_to(BASE).as_posix()) for p in [summary,src,mapping] if p.exists()],'source_record_sha256':source_hashes}
    chapters.append(chapter)
    evidence.write_text(json.dumps({'updated_date':DATE,'chapter':chapter},ensure_ascii=False,indent=2),'utf-8')

def detail(c):
    lines=[f'## 第{c["chapter"]}话','',f'共 **{c["review_related_uncolored_total"]}格**：工具实际拦截{c["tool_blocked_count"]}格；内容限制未提交{c["content_restriction_not_submitted_count"]}格。','', '| 正式漫画格编号 | 分类 | 工具返回或依据 | 当前处理 |','|---|---|---|---|']
    for r in c['items']:
        if r['classification']=='content_restriction_not_submitted':
            cat='内容限制，未提交工具';reason='制作时依据内容限制保留；没有实际工具审查结果。'
        else:
            cat='工具实际拦截';terms=[]
            if r['tool_stage']:terms.append({'input':'输入阶段','output':'输出阶段'}.get(r['tool_stage'],r['tool_stage']))
            if r['tool_label']:terms.append('工具标签 '+r['tool_label'])
            if r['tool_category']:terms.append('返回分类 '+r['tool_category'])
            reason='；'.join(terms) if terms else '现有记录确认工具拦截，未留存阶段和分类。'
        note=r['scope_note']
        if r['processing_job_id']!=r['panel_id']:note+=f' 处理子段：{r["processing_job_id"]}。'
        lines.append(f'| {r["canonical_id"]} | {cat} | {reason} | {note} |')
    if c['non_review_user_skipped_panels']:
        lines+=['','用户主动跳过，**不计入上述审查未上色数量**：'+ '、'.join(c['non_review_user_skipped_panels'])+'。用户说明现成彩稿在另一台电脑，本轮条漫仅用原黑白占位。']
    lines+=['',f'逐条原文件名、交付文件名、实际请求子段、原始错误及证据SHA-256见[审查台账依据.json](第{c["chapter"]}话/上色/制作记录/审查台账依据.json)。','']
    return lines

all_items=[i for c in chapters for i in c['items']]
total={'review_related_uncolored_total':len(all_items),'tool_blocked_count':sum(c['tool_blocked_count'] for c in chapters),'content_restriction_not_submitted_count':sum(c['content_restriction_not_submitted_count'] for c in chapters)}
data={'schema_version':1,'updated_date':DATE,'scope':'已核实完成上色并有交付/制作依据的各话；未完成话数不记为零。只统计最终仍未上色的漫画格，不统计人设试稿或最终已成功的历史失败请求。','counting_unit':'原始正式漫画格；分段请求按所属原格计一次。','totals':total,'chapters':chapters}
(BASE/'上色审查未完成台账.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')
lines=['# 漫画上色审查未完成台账','',f'更新：{DATE}。覆盖已核实完成的'+ '、'.join(f'第{c["chapter"]}话' for c in chapters)+'。','', '统计的是**最终因审查或内容限制仍未上色的原始漫画格**。分段请求只按原格计一次；网络失败、纯文字/转场、已有彩稿、人设试稿不计入。未完成或只有源素材的话数不记作“零格”。','', '“工具实际拦截”有Image调用记录；“内容限制未提交”是制作时直接保留，不能表述为工具已经审查。工具分类只是返回标签，不另推测具体判定理由。','', '| 话数 | 工具实际拦截 | 内容限制未提交 | 审查相关未上色合计 |','|---|---:|---:|---:|']
for c in chapters:lines.append(f'| 第{c["chapter"]}话 | {c["tool_blocked_count"]} | {c["content_restriction_not_submitted_count"]} | {c["review_related_uncolored_total"]} |')
lines += [f'| 合计 | {total["tool_blocked_count"]} | {total["content_restriction_not_submitted_count"]} | {total["review_related_uncolored_total"]} |','']
for c in chapters:lines+=detail(c)
lines+=['## 后续维护','', '每完成或修订一话，更新该话的黑白例外与交付校验记录，再运行 `python comic-workspace/coloring/tools/更新未上色审查台账.py`。没有审查相关未上色格的已完成话数也必须明确登记0格。补齐彩稿后应从“当前未上色”清单移除，并在制作记录保留历史原因，不因曾被拦截而永久计入。','']
(BASE/'上色审查未完成台账.md').write_text('\n'.join(lines),'utf-8')
for c in chapters:
    dest=BASE/f'第{c["chapter"]}话/上色/制作记录/审查未上色台账.md';dest.parent.mkdir(parents=True,exist_ok=True)
    text='\n'.join([f'# 第{c["chapter"]}话审查未上色台账','',f'更新：{DATE}。','',*detail(c)[2:]])
    text=text.replace(f'(第{c["chapter"]}话/上色/制作记录/审查台账依据.json)','(审查台账依据.json)')
    dest.write_text(text,'utf-8')
print(json.dumps({'chapters':[c['chapter'] for c in chapters],**total},ensure_ascii=True))
