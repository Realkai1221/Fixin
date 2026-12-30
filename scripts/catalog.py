"""Generate a human-readable inventory for the seed corpus only."""
from collections import Counter
import json
from pathlib import Path

data = Path(__file__).resolve().parents[1]/"data"
rows = json.loads((data/"library.json").read_text())
labels = {"scope":"示波器", "awg":"信号发生器","dmm":"数字万用表","hall":"霍尔测量","michelson":"迈克尔逊干涉仪"}
students = [r for r in rows if r["kind"]=="question" and r["author_role"]=="student"]
cases = [r for r in rows if r["kind"]=="case"]
summary = Counter(r["outcome"] for r in cases)
lines = [
    "# Fixin 首批公开资料",
    "",
    "本索引仅列出有出处的手册与讲义、学生自述问题、工程和教学案例。点击标题可核对来源。实验室的账号、工单和附件不在这里。",
    "",
    "资料按原文整理为中文摘要。学生身份依据发帖人的自述，可能涉及课程准备、仿真、项目或实操。专业身份依据原帖、厂商署名、作者简介或机构页面。各实验条件和结果只适用于原文所述装置。没有进行独立实机复测。",
    "",
    "## 按仪器分布", "",
    "| 仪器方向 | 学生自述问题 | 工程或教学案例 | 手册或讲义摘要 |",
    "| --- | ---: | ---: | ---: |",
]
for key, name in labels.items():
    totals = [sum(r["instrument"]==key for r in group) for group in (students,cases,[r for r in rows if r["kind"]=="manual"])]
    lines.append(f"| {name} | {totals[0]} | {totals[1]} | {totals[2]} |")
lines += ["", "## 原始文档", ""]
docs = {r.get("document",r["instrument"]):r for r in rows if r["kind"]=="manual"}
for doc,r in docs.items():
    lines.append(f"- [{r['source_title']}]({r['source_url']}) · 可选本地文件名 `{doc}.pdf`")
lines += [
    "", f"## 专业案例共 {len(cases)} 条", "",
    f"其中 {summary['requester']} 条有提问人确认，{summary['bench']} 条为工程对照，{summary['teaching']} 条为教学实验。提问人确认可能只说明问题已解决。实验室内部审核状态单独保存。", "",
]
def media(r):
    items = []
    if r.get("image") and (data / r["image"].lstrip("/")).is_file():
        items.append(f"[{r['media_kind']}]({r['image'].lstrip('/')})")
    elif r.get("media_status")=="image":
        items.append(f"[{r['media_kind']}]({r['media_url']})")
    if r.get("comparison_url"):
        items.append(f"[对照波形]({r['comparison_url']})")
    return " · ".join(items)

for outcome, group in (("requester","提问人反馈有效"),("bench","工程师对照测试"),("teaching","教学实验")):
    lines += ["### " + group, ""]
    for r in cases:
        if r["outcome"]!=outcome:
            continue
        lines += [f"#### [{r['title']}]({r['source_url']})", "",
                  f"**{r['model']}**　{r['conditions']}", "", r["answer"], "",
                  "**证据与限制**　" + r["evidence"], "",
                  "**身份依据**　" + r["role_basis"] + (f" [核对身份]({r['role_url']})" if r.get("role_url") else ""), ""]
        if media(r):
            lines += [media(r), ""]
lines += [f"## 学生自述问题共 {len(students)} 条", "",
          "标题链接指向原始讨论。表格仅记录原作者公开的信息，缺少复测结果时保持空缺或明确写明限制。", ""]
for key,name in labels.items():
    lines += [f"### {name}", "", "| 问题 | 实验条件 | 反馈与缺口 | 附图 |", "| --- | --- | --- | --- |"]
    for r in students:
        if r["instrument"]!=key:
            continue
        lines.append(f"| [{r['title']}]({r['source_url']}) | {r['conditions']} | {r['evidence'] or '无明确复测记录'} | {media(r)} |")
    lines += [""]
lines += ["## 其他信息", "",
          "完整[结构化数据](library.json)还包含其他公开提问、参考资料与两条仿真。每条资料保留编号、来源、型号信息、条件和局限。原图和手册的权利归原作者或发布方所有。仓库只收录摘要、出处和链接，未附第三方手册或图片。", ""]
(data/"SOURCES.md").write_text("\n".join(lines),encoding="utf-8")
