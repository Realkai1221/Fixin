"""Paired read-aloud prompts with ordered quantity targets. No audio or lab reports."""
from pathlib import Path


# Quantities refer to what the speaker says, including an initial reading if corrected.
# Each language describes the same situation. Preserve unit prefixes and sign.
CLEAN = [
    ("awg", ["1 kHz", "2 Vpp", "4 Vpp"],
     "信号发生器设为一千赫兹、两伏峰峰值，为什么测到了四伏峰峰值？",
     "I set the generator to one kilohertz and two volts peak to peak. Why do I see four volts peak to peak?"),
    ("scope", ["500 mV/div"],
     "示波器设到五百毫伏每格后，波形顶部被截掉了。",
     "The top of the trace is cut off at five hundred millivolts per division on the scope."),
    ("dmm", ["10 kΩ"],
     "测十千欧姆的电阻时，万用表读数一直在跳。",
     "My multimeter reading jumps when I measure a ten kilohm resistor."),
    ("awg", ["50 Ω"],
     "发生器的负载显示五十欧姆。这个数值代表什么？",
     "The generator load says fifty ohms. What does this value represent?"),
    ("scope", ["2 ms/div"],
     "示波器时基是两毫秒每格，方波一直向右移动。",
     "At two milliseconds per division my square wave keeps drifting to the right on the scope."),
    ("dmm", ["3.3 V"],
     "我用万用表测三点三伏的参考源，应该记录几位小数？",
     "How many decimal places should I record for a three point three volt reference on the multimeter?"),
    ("awg", ["200 Hz"],
     "函数发生器切到两百赫兹后，三角波的幅度变了。",
     "My triangle wave changed amplitude when I set the function generator to two hundred hertz."),
    ("scope", ["20 µs"],
     "示波器上的脉冲只有二十微秒，怎么查看完整脉冲？",
     "The pulse on the scope is only twenty microseconds long. How do I see the whole pulse?"),
    ("dmm", ["5 mA"],
     "数字万用表显示五毫安，末位数字不稳定。",
     "My digital multimeter shows five milliamps and the last digit flickers."),
    ("awg", ["1 MHz"],
     "发生器输出一兆赫兹的方波，为什么边沿不够陡？",
     "Why are the edges of my generator's one megahertz square wave rounded?"),
    ("scope", ["1 MΩ"],
     "示波器输入阻抗显示一兆欧姆，这会影响幅度吗？",
     "The oscilloscope input reads one megohm. Could that affect the amplitude?"),
    ("dmm", ["80 µA"],
     "万用表测到八十微安，换量程后读数变了。",
     "I measured eighty microamps on the meter. The reading changed after a range change."),
    ("awg", ["100 mV"],
     "波形发生器的直流偏置是一百毫伏，输出却没有平移。",
     "The waveform generator offset is one hundred millivolts but the output hasn't shifted."),
    ("scope", ["40 ns"],
     "示波器显示上升时间为四十纳秒，为什么每次都不同？",
     "The oscilloscope shows a rise time of forty nanoseconds. Why does it change each time?"),
    ("dmm", ["12 mΩ"],
     "万用表的两线读数是十二毫欧姆，这包括表笔电阻吗？",
     "My meter reads twelve milliohms in two-wire mode. Does that include the lead resistance?"),
]

# Mixed units, signed decimals, spoken corrections and reordered qualifiers.
CHALLENGE = [
    ("awg", ["-0.25 V", "1.5 Vpp"],
     "发生器偏置为负零点二五伏，幅度为一点五伏峰峰值，波形怎么偏了？",
     "The generator offset is minus zero point two five volts and the amplitude is one point five volts peak-to-peak. Why is the trace shifted?"),
    ("scope", ["20 mV", "-20 mV"],
     "示波器触发电平是二十毫伏，抱歉，是负二十毫伏，还是没触发。",
     "My scope trigger level is twenty millivolts, sorry, negative twenty millivolts. It still won't trigger."),
    ("dmm", ["0.08 mA", "80 µA"],
     "万用表先显示零点零八毫安，换挡后显示八十微安，读数变了吗？",
     "The meter showed zero point zero eight milliamps, then eighty microamps on another range. Did the reading change?"),
    ("awg", ["2 Vpp", "0.71 Vrms"],
     "信号发生器上峰峰值是两伏，有效值是零点七一伏，为什么不同？",
     "The generator shows a peak-to-peak voltage of two volts and an RMS voltage of zero point seven one volts. Why are they different?"),
    ("scope", ["2.5 µs/div", "50 mV/div"],
     "示波器横轴每格二点五微秒，纵轴每格五十毫伏，怎么读周期？",
     "My scope uses two point five microseconds per division horizontally and fifty millivolts per division vertically. How do I read the period?"),
    ("dmm", ["-15 µV", "10 µV"],
     "万用表的读数从负十五微伏漂到十微伏，可能是什么原因？",
     "Why does my multimeter drift from minus fifteen microvolts to ten microvolts?"),
    ("awg", ["1.25 kHz", "1250 Hz"],
     "发生器上是一点二五千赫兹，计数器上是一千二百五十赫兹，需要校准吗？",
     "The generator reads one point two five kilohertz and the counter reads one thousand two hundred fifty hertz. Do they need calibration?"),
    ("scope", ["0.5 ms", "2 kHz"],
     "示波器测到周期零点五毫秒，频率两千赫兹。这两个结果一致吗？",
     "I get a period of zero point five milliseconds and a frequency of two kilohertz on the scope. Do these agree?"),
    ("dmm", ["1 MΩ", "1 mΩ"],
     "表格写的是一兆欧姆，万用表显示一毫欧姆。是单位抄错了吗？",
     "My table says one megohm but the meter shows one milliohm. Did I copy the wrong unit?"),
    ("awg", ["250 mVpp", "50 Ω", "1 MΩ"],
     "发生器设了二百五十毫伏峰峰值，标称负载五十欧姆，实际输入一兆欧姆，这能解释读数吗？",
     "The generator is set to two hundred fifty millivolts peak to peak for fifty ohms. Does an actual input of one megohm explain my reading?"),
]


def generate(out: Path) -> list[dict]:
    """Write one prompt per UTF-8 file. Adjacent files form a translation pair."""
    rows = []
    for subset, pairs in (("clean", CLEAN), ("challenge", CHALLENGE)):
        for instrument, measurements, zh, en in pairs:
            for language, prompt in (("zh-CN", zh), ("en-US", en)):
                name = f"voice-{len(rows) + 1:03}.txt"
                (out / name).write_text(prompt + "\n", encoding="utf-8")
                rows.append(dict(file=name, subset=subset, instrument=instrument,
                                 language=language, expected={"measurements": list(measurements)}))
    return rows
