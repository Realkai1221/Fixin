"""A local, deterministic report for observations the user has reviewed."""

import re

# Each hypothesis is conditional on the *first* cited catalogue entry. Do not
# infer a fault from the presence of a keyword in an upload or secondary hit.
# Entries pair a documented explanation with what to compare in a retest.
_CUES = {
    "d40ec71719c88f": ("实际负载与发生器标称负载不同，可能改变分压。",
                       "对照有效负载、设定峰峰值和实测峰峰值，记录实测与设定的比值。"),
    "f91239962cf83d": ("触发模式可能在播放一次后等待下一次触发。",
                       "对照运行模式、触发次数与实际播放次数。"),
    "f11677f66f4981": ("运行状态与通道输出状态可能不同。",
                       "分别记录运行、总输出和目标通道的状态及对应读数。"),
    "bbac69c23e6db2": ("探头实际衰减比与通道设置可能不一致。",
                       "对照同一信号下的探头标记、通道倍率和电压读数。"),
    "b7b36e6fd59516": ("偏低的频率读数可能与采样混叠有关。",
                       "记录时基与频率读数，注明触发源是否与观测信号一致。"),
    "04d1cddb609051": ("正常模式下可能尚未出现有效触发。",
                       "记录触发源、边沿、电平及画面刷新情况。"),
    "8df3481c62084c": ("波形可能超出了垂直显示范围。",
                       "对照每格电压、波形边界与自动测量显示。"),
    "a8116d853cd547": ("分区表、文件系统或读取等待时间可能影响识别。",
                       "记录分区表、文件系统、容量、等待时长及识别结果。"),
    "f44b5318b45c7b": ("两线法的读数可能包含引线压降的影响。",
                       "记录测量方式及对应的电阻读数和单位。"),
    "50a9adf0793d47": ("连接处的热电势可能造成读数偏差。",
                       "记录偏置补偿状态及对应的电阻读数和单位。"),
}

_REVIEW = {
    "image": ("图片", "对照原图核实通道、单位、小数点及倍率。"),
    "series": ("数据", "核对选列、坐标单位与采集条件，保留原始数据。"),
    "log": ("日志", "对照原始时间顺序，区分首条错误和后续提示。"),
    "voice": ("语音", "核对转写中的型号、数字、正负号与单位。"),
}


def build_report(q, answer, *, unsafe=False):
    """Keep observations separate from evidence, instructions and retest results."""
    report = {
        "observations": [f"{_REVIEW[o.source][0]} · {o.summary}" for o in q.observations],
        "causes": [], "missing": [], "checks": [], "verification": [], "warnings": [],
    }
    if any(re.search(r"合成示例|合成数据|\bsynthetic\b", o.summary, re.I) for o in q.observations):
        report["warnings"].append("包含合成示例，不能作为实机复测证据。")
    if unsafe:
        report["warnings"].append("涉及安全风险，暂停排查并交由现场负责人处理。")
        return report

    for source in dict.fromkeys(o.source for o in q.observations):
        report["checks"].append(_REVIEW[source][1])
    if not q.model.strip():
        report["missing"].append("请确认仪器的具体型号。")

    kind = answer["kind"]
    if kind == "ask":
        report["missing"].append({
            "setup": "波形、标称负载与幅度比。",
            "load": "计入外接终端后的实际有效负载。",
            "origin": "读数来自仿真还是实机。",
        }.get(answer["prompt"]["key"], "请确认上方追问中的实验条件。"))
    elif kind == "comparison":
        report["warnings"].append("相似案例的结果尚未在当前装置上验证。")
    elif kind == "guide" and answer["sources"]:
        primary = answer["sources"][0]
        if primary["kind"] == "simulation":
            report["warnings"].append("仿真结果仅适用于对应模型与参数，不能作为实机验证。")
        cue = _CUES.get(primary["id"])
        if cue and primary["kind"] in {"manual", "reference"}:
            report["causes"].append(cue[0])
            report["verification"].append(cue[1])
        else:
            report["verification"].append("按首条依据的适用条件，对照原始记录与复测结果，注明差异。")
    else:
        report["warnings"].append("现有资料不足以确认原因，请交由工程师复核。")
    return report
