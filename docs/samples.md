# Fixin examples and reproducibility · 示例与复核

The [demo waveform](../examples/waveform.csv) and generated inputs are synthetic. They exercise software behavior and do not count as lab evidence. Public measurement checks below use separately obtained data. No external research files are bundled.

## 试用波形

[waveform.csv](../examples/waveform.csv) 是按 `2 × sin(2π × 1000 × t)` 生成的理想电压波形。时间以秒计，电压以伏计。采样率为 32 kSa/s，共 256 点，覆盖 8 个周期，未重复末端。导入后应得到 4 V 的峰峰值、约 1.4142 V 的有效值及 1 kHz 的主频。可用 [waveform_csv()](../scripts/samples.py) 重建文件。

假设信号发生器在标称 50 Ω 的条件下设为 2 Vpp，而导出数据的峰峰值为 4 V。请核对输入阻抗、外接终端和仪器设置。单凭这个 CSV 无法确定接线、负载或故障原因。

## 生成测试输入

在仓库根目录安装开发依赖后运行以下命令。输出目录必须为空或尚未创建。

```sh
.venv/bin/python scripts/samples.py --out .local/demo-inputs
```

用 `--kind image`、`--kind data` 或 `--kind voice` 可以只生成一类。每次运行会写入一份 `manifest.json`，逐条列出文件名、SHA-256、仪器类别、难度和预期值。散列用于核对本轮输入，图像编码和工作簿元数据可能随依赖版本变化。

| 输入 | 数量 | 内容 | 适用范围 |
| --- | ---: | --- | --- |
| 模拟屏幕 | 100 | 80 张清晰读数，20 张缩小、倾斜并模糊的读数 | 检查型号、单位和数值提取。简化排版无法覆盖真实仪器的反光、多通道和菜单 |
| 测量文件 | 40 | CSV、制表符 TXT、JSON、XLSX 各 10 份 | 包含谐波、非均匀采样、标定偏差、尖峰和短序列 |
| 模拟日志 | 10 | 带时间戳的错误码、重复事件和无错误行 | 核查错误码和行数。模拟事件没有关联实机维修结论 |
| 朗读文本 | 50 | 25 对中英文文本，包含口误纠正、正负号和前缀 | 可用作转写后处理的输入或朗读稿。文件本身不含录音 |

这些样本用于开发回归测试。同一模板生成的输入相互关联，不能用来推断真实实验室的准确率。不要将预期值传给诊断器，或把演示题当成实测案例提交审核。

## 公开实测数据复核

**数值分析。** [Zenodo 23364335 v1.0](https://zenodo.org/records/23364335) 中的 IECO-MPPT 实验提供了由示波器记录换算出的电压和电流。取 `01_original_oscilloscope/` 下的 9 对 CSV，共 33,870 个样本。排除后续重设时间轴、调整启动电流或生成的曲线。在本地自行取得该页面的原始 ZIP 后运行以下命令，无需解压。

```sh
.venv/bin/python scripts/sample_public.py /path/to/IECO_MPPT_Fig11_Zenodo_Ready.zip
```

脚本仅接受已核对散列的版本，直接读取 CSV，不运行压缩包里的脚本。18 份文件通过了样本数、列名、单位、按样本等权的均值、含直流的有效值及峰峰值复核。参考值用 Python 标准库独立计算，数值容许相对差为 `1e-7`。时间间隔不均匀，18 份均跳过 FFT 并给出提醒。这项检查不验证实验结论。

**真实仪器截图。** [Zenodo 21126488 v1](https://zenodo.org/records/21126488) 收录 Siglent 示波器的 Twin-Coil 实验。逐张对照压缩包 `raw/` 下 11 张 PNG 和本机 Apple Vision 识别结果。全部图片右上角显示相同的 170.999 kHz，该值均出现在提取的频率候选中。其他显示读数存在漏负号和通道归属不清，例如 `twin_coil_3/png/SDS00009.png` 的 −52.0 V 被识别为 52.0 V。必须对照原图复核每个值。这是同一界面的单字段抽查，不能据此计算整屏准确率。

另见[三类仪器的厂商核对资料](samples-sources.md)。外部资料请按各来源的许可和引用要求使用。
