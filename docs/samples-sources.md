# 用厂商资料核对仪器读数

下表适合在手边有仪器截图、导出文件或日志时逐项比对。各链接指向泰克或吉时利官网的英文 PDF，已于 2026-12-30 核对。页码从 PDF 封面起算，若阅读器没有跳转，可按图号、表号或小节名查找。

| 仪器 | 厂商原文与位置 | 可以核对什么 |
| --- | --- | --- |
| Tektronix TBS1000B / TBS1000B-EDU 示波器 | [用户手册 Rev. A，第 47 页，自动测量示例](https://download.tek.com/manual/TBS1000B-and-TBS1000B-EDU-Oscilloscope-User-Manual-Rev-A.pdf#page=47) | 屏幕示例给出通道 1 的频率、周期与峰峰值。可检查识别结果是否把每格电压误当成峰峰值。 |
| 同系列示波器 | [第 114 页，Save Waveform](https://download.tek.com/manual/TBS1000B-and-TBS1000B-EDU-Oscilloscope-User-Manual-Rev-A.pdf#page=114) | 该版手册说明每条 CSV 波形有 2,500 个点。时间以触发时刻为零点，检查导入时能否保留触发前的负时间。 |
| Tektronix AWG5000 波形发生器 | [快速入门，第 32 页，Settings 窗口](https://download.tek.com/manual/071207801.pdf#page=32) | 通道 1 的幅度设为 1.000 Vpp，偏置为 0.000 V。旁边还有标记输出电平。核对时应区分各字段，并将设定值与外部仪器实测值分开记录。 |
| Tektronix AWG5000 / AWG7000 | [编程手册 Rev. A，第 155 页，表 3-6](https://download.tek.com/manual/AWG5000-and-AWG7000-Programmer-Manual-077006105-RevA.pdf#page=155) | 日志中的 `-221` 表示设置冲突，`-222` 表示数据超出范围。比对时保留负号和出错命令，单个错误码不足以确定根因。 |
| Keithley DMM6500 数字万用表 | [功耗记录应用笔记，第 4 页，图 1 和图 2](https://download.tek.com/document/1KW-61357-0_DMM6500_Datalogging_Application_Note_080318.pdf#page=4) | 图 1 展示 CSV 片段，数据列前有缓冲区元数据。绘制电压随时间变化的曲线时，横轴用第二列相对时间，纵轴用第一列读数。图 2 展示屏幕光标读数。 |
| 同型号数字万用表 | [参考手册 Rev. B，第 134 页，Using the event log](https://download.tek.com/manual/DMM6500-901-01B_Sept_2019_Ref.pdf#page=134) | 事件包含时间、代码、类型和描述。核对错误、警告与普通信息是否被分开记录，并留意仪器的日志显示筛选条件。 |

这些链接只供人工查阅。不同固件的字段和导出格式可能变化，必要时请在副本中整理列名与单位，保留原始记录。厂商示例没有计入 Fixin 的性能评估或实机复测。仓库只收录链接与核对说明，尚未确认原文、截图或数据的再分发许可。
