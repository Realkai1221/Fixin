"""Describe provenance separately from relevance or evidence of a successful fix."""

_LEVELS = {1: "一级", 2: "二级", 3: "三级", None: "未分级"}

# Publication paths in the bundled collection. A forum on a vendor's domain
# or a staff badge alone does not make a discussion an official publication.
_MANUALS = (
    "https://download.tek.com/manual/",
    "https://www.tek.com/en/-/media/files/",
    "https://cdn.pasco.com/product_document/",
)
_PUBLICATIONS = (
    "https://www.tek.com/en/support/faqs/",
    "https://www.lakeshore.com/docs/default-source/product-downloads/",
    "https://www.ti.com/lit/an/",
)
_ARTICLES = (
    "https://www.analog.com/en/resources/technical-articles/",
    "https://www.analog.com/en/resources/analog-dialogue/articles/",
)


def _profile(row: dict) -> tuple[int | None, str, str, str]:
    kind = row.get("kind")
    if kind == "simulation":
        return None, "仿真", "仅适用于教学仿真，不能推断实体仪器的故障。", "无实机复测"
    if kind == "approved":
        # workflow.published only exposes shared, reviewed ticket summaries.
        evidence = row.get("evidence")
        if isinstance(evidence, str) and evidence.strip():
            return 1, "实验室审核", "实验室审核了原案例，请核对适用范围。", "原案例附复测说明，本次仍需验证"
        return None, "待核实", "审核案例缺少可查的复测证据。", "复测记录缺失"

    # Publishing a link or file does not certify its instructions or results.
    if kind in ("curated", "document"):
        origin = row.get("origin")
        if origin == "paper":
            return 2, "文献线索", "已收录为文献，请核对原文的方法和实验条件。", "复测情况待核实"
        if kind == "curated" and origin == "web":
            return 3, "网络线索", "已收录为网页参考，请核对作者和原始证据。", "复测情况待核实"
        if origin == "manual":
            return None, "手册线索", "补充手册的发布方、型号和版本仍需核对。", "复测情况待核实"
        return None, "补充资料", "仅供查阅，来源和适用范围仍需核对。", "复测情况待核实"

    url = row.get("source_url")
    if not isinstance(url, str) or not url.startswith(("https://", "http://")):
        return None, "待核实", "缺少可追溯的原始出处。", "复测情况待核实"
    if kind == "manual":
        if url.startswith(_MANUALS):
            return 1, "厂商手册", "资料来自厂商发布的手册，请核对型号和版本。", "手册未验证本次实验"
        if url.startswith("https://kestrel.nmt.edu/~krm/TEACHING/"):
            return 2, "高校讲义", "资料来自高校实验讲义，适用范围受教学装置限制。", "讲义未验证本次实验"
    if kind == "reference":
        if row.get("author_role") == "manufacturer" and url.startswith(_PUBLICATIONS):
            return 1, "厂商资料", "厂商发布的技术答疑或应用资料，请核对原文条件。", "原文示例未验证本次实验"
        return 3, "公开讨论", "公开回复仅供参考，答复者身份不能保证结论适用。", "请核对原帖的反馈和限制"
    if kind == "question":
        return 3, "公开提问", "公开提问可供比对现象，不能据此确认故障。", "解决效果待核实"
    if kind == "case":
        outcome = row.get("outcome")
        if outcome == "teaching" and row.get("author_role") == "instructor" and url.startswith(
            ("https://www.its.caltech.edu/", "https://www.cs.cmu.edu/")
        ):
            return 2, "教学研究", "原文记录了教学实验的装置和观测结果。", "仅有原实验的测量记录"
        if outcome == "bench" and url.startswith(_ARTICLES):
            return 2, "技术文章", "工程师在技术文章中报告了台架对照结果。", "仅有原台架的对照记录"
        if outcome == "bench":
            return 3, "论坛案例", "公开讨论中有工程师报告的台架对照。", "未见独立复测记录"
        if outcome == "requester":
            return 3, "论坛案例", "提问者反馈处理有效，适用范围限于原帖条件。", "提问者自报，缺少独立复测"
    return None, "待核实", "现有信息不足以判定资料来源。", "复测情况待核实"


def decorate(row: dict) -> dict:
    """Attach a fresh profile without changing the stored source or trusting old labels."""
    tier, label, reason, retest = _profile(row)
    return {**row, "trust": {
        "tier": tier, "label": f"{_LEVELS[tier]} · {label}", "reason": reason, "retest": retest,
    }}
