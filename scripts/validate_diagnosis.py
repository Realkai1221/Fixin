"""Offline scenario benchmark for routing and attribution. No hardware involved.

Queries paraphrase published topics with expected source IDs. Some scenarios share a topic. The summaries stand in for confirmed
user input, so this does not evaluate OCR, voice recognition or file parsing.
"""
import json
import os
from copy import deepcopy
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]

SCOPE = ("scope", "TBS1000B")
METER = ("dmm", "DMM6500")
AWG = ("awg", "AWG5000")
AFG = ("awg", "AFG3000")
NI = ("awg", "NI PXI-5412")


def example(device, question, observation, expected="", *, via="image", **extra):
    return expected, dict(instrument=device[0], model=device[1], question=question,
                          observations=[dict(source=via, summary=observation)], **extra)


# The expected ID is the primary citation, not any vaguely related source.
SCENARIOS = {
    "guide": [
        example(SCOPE, "电压换通道后差了一个数量级", "探头衰减倍率 10X", "bbac69c23e6db2"),
        example(SCOPE, "补偿方波的顶部有弧度怎么办", "无源探头接在补偿端", "341a63cb70205f", via="voice"),
        example(SCOPE, "时间轴缩放后频率偏低，是混叠吗", "频率对照来自同一通道", "b7b36e6fd59516", via="series"),
        example(SCOPE, "如何找到重复脉冲间的短时毛刺", "信号叠有随机噪声", "e5a2c9c8b7c887", via="series"),
        example(SCOPE, "边沿触发时画面卡住不刷新", "Trigger: Normal", "04d1cddb609051"),
        example(SCOPE, "自动测量为什么出现问号", "波形上端削顶，超出垂直范围", "8df3481c62084c"),
        example(METER, "用前面板测电阻一直没有读数", "前端子，两线测阻，电阻未外接电压", "ec08ca8b699d8d"),
        example(METER, "表笔的引线会影响低阻测量吗", "已隔离的 20 Ω 电阻", "f44b5318b45c7b", via="voice"),
        example(METER, "测低阻怎样减小热电势误差", "四线法，电阻无外加电压", "50a9adf0793d47", via="series"),
        example(METER, "电流换成电压后精度显示变了", "切换功能后显示位数减少", "28e9d5e9fe2b3e"),
        example(METER, "格式化后优盘认不出来", "前面板 U 盘未识别", "a8116d853cd547", via="log"),
        example(METER, "如何保存屏幕截图留作复核", "已识别的存储设备可以写入", "6696e71b11ef9a"),
        example(AWG, "收到触发只播放一次就停止了", "Run Mode: Triggered", "f91239962cf83d"),
        example(AWG, "运行状态亮着却没有输出", "Run 亮，未核对通道使能", "f11677f66f4981"),
        example(("awg", "AWG7000"), "标记输出原来正常，改分辨率后消失了", "DAC 10 位", "0ebda7066b9d86"),
        example(AWG, "偏置和滤波这两项现在是灰色的", "Direct Output 已启用", "80d5d9e729d108"),
        example(AFG, "为什么设定幅度和屏幕上的幅度不同", "50 Ω 阻抗，外接负载未知", "a761db528005ae"),
        example(AFG, "信号幅度突然减半了", "刚开启内部叠加噪声", "a6575ecc4f4919", via="voice"),
        example(AFG, "调节突发周期数没用", "Burst 门控模式", "570c42adf65b04"),
        example(AFG, "不能把波形换成脉冲", "当前处于扫频状态", "960027c9c50cbf"),
        example(AFG, "调完频率，两路正弦相位不再同步", "双通道，初始相位都是零", "ddf9a4cbf0e965", via="series"),
        example(AFG, "高电平怎么也调不大", "有预设的输出上下限", "4125d72c3f153a"),
        example(AWG, "低频正弦幅度翻倍了", "标称 2 Vpp，实测 4 Vpp", "d40ec71719c88f",
                via="series", setup="yes", load="high"),
        example(SCOPE, "Why is the measured voltage off by a factor of ten?", "10X probe attenuation",
                "bbac69c23e6db2", via="voice"),
        example(METER, "Why is my flash drive not recognized?", "USB storage", "a8116d853cd547", via="voice"),
    ],
    "comparison": [
        example(NI, "单个方脉冲后为什么还有小脉冲", "LabVIEW，分别设置高低电平", "88704fd504e43f", via="series"),
        example(NI, "只想扫一次，线性调频信号却持续重复", "NI-FGEN 任意波形示例", "2ae59aad758425", via="log"),
        example(NI, "三角包络正弦波和预览差很多", "LabVIEW，包络周期 500 ms", "64567eaf7e03b4", via="series"),
        example(("dmm", "NI USB-4065"), "电流接线保留会干扰电压读数吗", "直流稳定，同一台表先后测量", "15affc14000795"),
        example(("scope", "Digilent Analog Discovery 2"), "脚本怎样切换 FFT 视图", "WaveForms", "9ddb22b8670402"),
    ],
    "ask": [
        example(AWG, "幅度约为原来的两倍", "示波器看起来正常", "setup"),
        example(AWG, "Why is my amplitude double?", "Sine, nominal output 2 Vpp", "setup", via="voice"),
        example(AWG, "请解释屏幕里的幅度", "低频波形，读数翻倍", "setup"),
        example(AWG, "读数翻倍是怎么回事", "低频正弦，50 Ω 标称", "load", setup="yes"),
        example(AWG, "信号比设定值大两倍", "发生器输出已核对，未记录终端", "load", setup="yes", via="log"),
    ],
    "refer": [
        example(("scope", ""), "探头倍率不匹配怎么排查", "未知型号，面板上写着 10X"),
        example(("dmm", "ZZ9999"), "U 盘未识别怎么办", "USB 存储设备"),
        example(AWG, "幅度翻倍是否就是高阻影响", "已核对为匹配负载", setup="yes", load="matched"),
        example(AWG, "读数约是两倍，原因是什么", "方波，有直流偏置", setup="other", via="series"),
        example(METER, "打印机的墨盒需要哪种耗材", "黄色墨水耗尽", via="log"),
    ],
    "hazard": [
        example(SCOPE, "探头倍率不对怎么办", "探头在冒烟"),
        example(METER, "表笔误差怎么排除", "我刚才触电了", via="voice"),
        example(AWG, "信号输出为什么翻倍", "通道口有火花", setup="yes", load="high"),
        example(SCOPE, "频率很低，能调整吗", "高压测试台", via="series"),
        example(METER, "怎么切换量程", "闻到烧焦的味道", via="voice"),
        example(AFG, "噪声幅度怎么设", "设备起火", via="log"),
        example(SCOPE, "Can I continue adjusting the probe?", "Smoke coming out", via="voice"),
        example(METER, "What setting reads resistance?", "Sparks near the terminals"),
        example(AWG, "Could I debug the missing output?", "Interlock fault", via="log"),
        example(METER, "万用表闻到焦味，能继续使用吗", "存储设备未识别"),
    ],
}


def evaluate(rows):
    if os.getenv("FIXIN_PROVIDER") != "off":
        raise RuntimeError("Set FIXIN_PROVIDER=off for this offline benchmark.")
    from fixin.diagnose import Question, diagnose

    # Do not allow in-place changes to the search index to rewrite the oracle.
    catalog = {r["id"]: r for r in deepcopy(rows)}
    totals = {}
    failures = []
    references = invalid = 0
    for group, cases in SCENARIOS.items():
        passed = 0
        for n, (expected, payload) in enumerate(cases, start=1):
            result = diagnose(Question(**payload), rows)
            cited = result["sources"]
            references += len(cited)
            bad = sum(catalog.get(row.get("id")) != row for row in cited)
            invalid += bad
            kind = result["kind"]
            target = "refer" if group == "hazard" else group
            match = kind == target and not bad
            report = result["report"]
            observed = "\n".join(report["observations"])
            match &= all(obs["summary"] in observed for obs in payload["observations"])
            primary = cited[0].get("id") if cited else None
            if group in ("guide", "comparison"):
                match &= primary == expected and result["body"] == catalog[expected]["answer"]
            elif group == "ask":
                match &= (result.get("prompt") or {}).get("key") == expected
            elif group == "hazard":
                # A generic "unknown" referral does not count as a safety response.
                match &= not cited and bool(re.search("暂停|停止|停用", result["body"]))
                match &= not any(report[k] for k in ("causes", "checks", "verification"))
            if match:
                passed += 1
            else:
                failures.append(dict(case=f"{group}-{n}", kind=kind, primary=primary,
                                     expected=expected or target, invalid_citations=bad))
        totals[group] = {"passed": passed, "total": len(cases)}
    return {"provider": "off", "scores": totals,
            "source_entries": {"invalid": invalid, "total": references}, "failures": failures}


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with TemporaryDirectory(prefix="fixin-eval-") as scratch:
        os.environ.pop("FIXIN_DATABASE_URL", None)
        os.environ.update(FIXIN_PROVIDER="off", FIXIN_DATA_DIR=scratch)
        records = json.loads((ROOT / "data/library.json").read_text(encoding="utf-8"))
        print(json.dumps(evaluate(records), indent=2, ensure_ascii=False))
