# Fixin 首批公开资料

本索引仅列出有出处的手册与讲义、学生自述问题、工程和教学案例。点击标题可核对来源。实验室的账号、工单和附件不在这里。

资料按原文整理为中文摘要。学生身份依据发帖人的自述，可能涉及课程准备、仿真、项目或实操。专业身份依据原帖、厂商署名、作者简介或机构页面。各实验条件和结果只适用于原文所述装置。没有进行独立实机复测。

## 按仪器分布

| 仪器方向 | 学生自述问题 | 工程或教学案例 | 手册或讲义摘要 |
| --- | ---: | ---: | ---: |
| 示波器 | 17 | 9 | 6 |
| 信号发生器 | 10 | 5 | 10 |
| 数字万用表 | 12 | 1 | 6 |
| 霍尔测量 | 2 | 0 | 5 |
| 迈克尔逊干涉仪 | 3 | 2 | 5 |

## 原始文档

- [Tektronix AWG5000 and AWG7000 Series Quick Start User Manual (071-2481-03)](https://download.tek.com/manual/071248103web.pdf) · 可选本地文件名 `awg5000.pdf`
- [Tektronix AFG3000 Series Arbitrary Function Generators Quick Start User Manual (077-0957-00)](https://download.tek.com/manual/AFG3000-Quick-Start-User-Manual_0.pdf) · 可选本地文件名 `awg.pdf`
- [Keithley Model DMM6500 6½-Digit Multimeter User’s Manual (DMM6500-900-01 Rev. B, August 2019)](https://www.tek.com/en/-/media/files/dmm6500-900-01b_user_aug_2019.pdf) · 可选本地文件名 `dmm.pdf`
- [New Mexico Tech · Hall Effect Experiment](https://kestrel.nmt.edu/~krm/TEACHING/srlab/manuals/hall_new.pdf) · 可选本地文件名 `hall.pdf`
- [PASCO Precision Interferometer Instruction Manual and Experiment Guide (012-07137D)](https://cdn.pasco.com/product_document/Precision-Interferometer-OS-9255A-Manual.pdf) · 可选本地文件名 `michelson.pdf`
- [TBS1000B and TBS1000B-EDU Series Digital Storage Oscilloscopes User Manual (077-0886-01)](https://download.tek.com/manual/TBS1000B-User-Manual-077088601_2.pdf) · 可选本地文件名 `scope.pdf`

## 专业案例共 17 条

其中 10 条有提问人确认，5 条为工程对照，2 条为教学实验。提问人确认可能只说明问题已解决。实验室内部审核状态单独保存。

### 提问人反馈有效

#### [单个方脉冲之后多出一个小脉冲](https://forums.ni.com/t5/LabVIEW/Making-A-Single-Clean-Square-Pulse-with-FGEN/td-p/3218926)

**NI PXI-5412**　LabVIEW 与 NI-FGEN，原程序分别设置高、低电平。

NI 应用工程人员建议把完整脉冲定义为一段任意波形，使用 Single 触发，使该段波形只输出一遍，并提供了示例程序。

**证据与限制**　提问者采纳后明确反馈问题解决。附图是修改前的波形，未见修改后的定量结果。

**身份依据**　NI 社区标识为厂商员工，答复签名注明射频无线应用工程岗位。

[脉冲现象示意图](https://forums.ni.com/ni/attachments/ni/170/934934/1/pulseChar.png)

#### [线性调频信号扫完后不断重复](https://forums.ni.com/t5/Signal-Generators/Chirp-Signal-Using-NI-FGEN-Arbitrary-Waveform-Mode/td-p/3652663)

**NI PXI-5412**　LabVIEW，基于 NI-FGEN 任意波形示例，已知每段波形的样本数和持续时间。

NI 研发工程师指出连续触发会循环播放缓存，建议将该任务配置为单次触发。

**证据与限制**　发帖者采纳并报告单次播放生效。原帖未提供复测截图或时间误差。

**身份依据**　NI 社区身份标识及回帖签名均指向 NI 软件研发工程岗位。

#### [三角包络正弦波的实测波形与程序预览不一致](https://forums.ni.com/t5/Signal-Generators/NI-FGEN-user-defined-wave/td-p/3814220)

**NI PXI-5412**　LabVIEW，自定义任意波形，包络周期 500 ms。曾比较标准正弦输出和自编程序在不同频率下的表现。

NI 应用工程师建议通过改变时基、频率并对比自编程序与示例排查。提问者最终定位到用于构造正弦与三角波的两个 VI 采样率过低，修正后恢复。

**证据与限制**　提问者反馈输出符合预期，给出的是排查期间的示波器图，未报告调整后的具体采样率或定量误差。

**身份依据**　NI 应用工程师的排查答复被采纳，最终原因与恢复情况由提问者补充。

[故障排查期间的示波器波形](https://forums.ni.com/t5/image/serverpage/image-id/231527i9F60CD6AF3B36923/image-size/medium?v=v2&px=400)

#### [AD2 平均采样在峰值频率对齐时停滞](https://forum.digilent.com/topic/28872-ad2-averaging-trigger-peak-frequency-phase-alignment/)

**Digilent Analog Discovery 2**　CH1 触发脉冲宽约 50 ns，CH2 的 3 MHz 信号延后约 70 μs，重复频率约 10 kHz。

工程师建议在该版 WaveForms 中将 Scope.Trigger.Phase.text 设为 Xing，让平均采集按触发交点而非频谱峰值相位对齐。

**证据与限制**　发帖人确认隐藏选项有效，未提供恢复后的采集速率或频率精度数据。

**身份依据**　Digilent 论坛管理员在 8958 号主题 2018 年 2 月 9 日的回复中明确称本帖答复的同一技术版主为工程师。 [核对身份](https://forum.digilent.com/topic/8958-electronics-explorer-scope-input-sensitivity/)

[用户采集界面截图](https://media.invisioncic.com/f319528/monthly_2024_04/Capture.PNG.c97be609b00cc538f481c713a5881f76.PNG)

#### [AD3 用短自定义波形触发时只能采集一次](https://forum.digilent.com/topic/26690-analog-discovery-3-software-compatibility-problem-with-analog-discovery-2-software/)

**Digilent Analog Discovery 3**　WaveForms SDK 以 W1 的自定义波形触发两路模拟输入，自定义样点少于当时设备缓冲区的一半。

工程师说明该版短波形可能仅在启动时产生触发。建议改用可持续触发的第二路输出，或将输出运行时间限制为一个周期并重复。

**证据与限制**　发帖人确认第一轮建议奏效，未说明具体采用哪一项。工程师随后讨论了软件版本差异，不能推广至所有版本。

**身份依据**　Digilent 论坛管理员在 8958 号主题 2018 年 2 月 9 日的回复中明确称本帖答复的同一技术版主为工程师。 [核对身份](https://forum.digilent.com/topic/8958-electronics-explorer-scope-input-sensitivity/)

[工程师引用的输出时序状态图](https://media.invisioncic.com/f319528/monthly_2023_09/image.png.26086a4a6a158425685bbb92e6f65d70.png)

#### [示波器与自定义输出启动时序不一致](https://forum.digilent.com/topic/22717-synchronizing-the-scope-and-wavegen/)

**Digilent WaveForms SDK**　单次采集，302 点，采样率约 170.5 Sa/s，发生器按采集时长生成一周期信号。

工程师建议让输入采集由第一路模拟输出启动触发，先准备输入缓冲，再启动波形输出。

**证据与限制**　发帖人报告增加 0.1 秒等待后工作正常。这个等待时间仅是本例结果，未给出通用下限。

**身份依据**　Digilent 论坛管理员在 8958 号主题 2018 年 2 月 9 日的回复中明确称本帖答复的同一技术版主为工程师。 [核对身份](https://forum.digilent.com/topic/8958-electronics-explorer-scope-input-sensitivity/)

[用户提供的目标与实测波形对照](https://media.invisioncic.com/f319528/monthly_2022_02/image.thumb.png.3de801663905b59dadf0afc8e35c6a80.png)

#### [AD3 正弦波与数字时钟重启后相位不一致](https://forum.digilent.com/topic/32317-consistent-phase-synchronization-of-awg-with-digital-pattern-on-ad3-in-waveforms/)

**Digilent Analog Discovery 3**　模拟正弦输出和推挽数字时钟均为 70 Hz。初步同步后用户仍观察到每秒约 1 μs 的漂移。

工程师建议先准备数字图样，再通过波形发生器触发，并补充图样和波形发生器中自动运行与重复触发的配置。

**证据与限制**　用户先确认初始相位已解决，进一步修改设置后反馈工作正常。没有给出修改后长时间漂移的量化结果。

**身份依据**　Digilent 论坛管理员在 8958 号主题 2018 年 2 月 9 日的回复中明确称本帖答复的同一技术版主为工程师。 [核对身份](https://forum.digilent.com/topic/8958-electronics-explorer-scope-input-sensitivity/)

[工程师的同步设置截图](https://media.invisioncic.com/f319528/monthly_2025_07/image.thumb.png.fa270b7af249c82979adca44ea8a82af.png)

#### [脚本无法切换示波器 FFT 视图](https://forum.digilent.com/topic/18940-script-to-enable-or-disable-fft-display-in-scope/)

**Digilent Analog Discovery 2**　使用 WaveForms 脚本批量采集，需要选择性开启 FFT 视图。

工程师指出 FFT.Window 管理的是频谱窗函数。旧版可在两个示波器视图之间切换，后续测试版提供 Scope.window.toggleFFT() 操作视图。

**证据与限制**　发帖人确认测试版可控制 FFT 窗口。该记录不证明其他脚本问题同时解决，也未报告性能基准。

**身份依据**　Digilent 论坛管理员在 8958 号主题 2018 年 2 月 9 日的回复中明确称本帖答复的同一技术版主为工程师。 [核对身份](https://forum.digilent.com/topic/8958-electronics-explorer-scope-input-sensitivity/)

#### [调制包络需要去掉固定的直流项](https://forum.digilent.com/topic/25368-amplitude-modulation-parameters/)

**Digilent WaveForms**　目标是使调制包络中的常数项为零，保留调制信号和载波的乘积。

工程师指出可调整 AM 模块自身的 Offset。该设置作用于调制项，应与最终输出的直流偏移区分。

**证据与限制**　提问者确认调整后获得所需结果并附截图。原帖没有报告载波抑制度或测量误差。

**身份依据**　Digilent 论坛管理员在 8958 号主题 2018 年 2 月 9 日的回复中明确称本帖答复的同一技术版主为工程师。 [核对身份](https://forum.digilent.com/topic/8958-electronics-explorer-scope-input-sensitivity/)

[用户确认有效后上传的截图](https://media.invisioncic.com/f319528/monthly_2023_03/image.thumb.png.b76a5b37aef561e43147ff644c1e8dd9.png)

#### [NI-SCOPE 设定 50 条记录却读到超过 100 条](https://forums.ni.com/t5/High-Speed-Digitizers/Number-of-record-in-NI-scope/m-p/3258604)

**NI-SCOPE，具体硬件未说明**　8 个通道，每条记录 50,000 个采样点，配置 50 条记录。

NI 应用工程师依据采集状态图说明，完成全部记录后采集应停止，完成状态不会继续写入板载存储。发帖人据此排查自己的采集程序并找到代码错误。

**证据与限制**　提问者将答复标为已采纳，并在后续回复中确认问题解决。未公开触发该故障的代码行、修复细节和复测读数。

**身份依据**　NI 官方社区的回复署名注明高级应用工程师，账号有 NI 员工标识。

### 工程师对照测试

#### [USB-4065 留着电流接线时，电压读数会受影响吗？](https://forums.ni.com/t5/Digital-Multimeters-DMMs-and/USB-4065-current-and-voltage-measurement/td-p/1113906)

**NI USB-4065**　直流电压、电流稳定，使用同一台表顺序测量。

NI 应用工程师与研发组测试发现，保留电流输入连接也会影响电压测量精度。其建议是按对应模式隔离非测量输入，接线变更需遵守设备操作规程。

**证据与限制**　工程师报告了对照测试结果，提问者采纳。原帖没有给出偏差大小或独立复测记录。

**身份依据**　采纳回复带 NI 员工标识，签名为负责数字万用表的应用工程师。

#### [ADC 时钟波形出现异常过冲和振铃](https://www.analog.com/en/resources/technical-articles/short-ground-leads-make-better-scope-photos.html)

**DC1925A 演示板，示波器型号未说明**　同一块演示板 R1 左端，分别观察 10 MHz 和 100 MHz 时钟，初次测量使用长接地引线。

工程师保持信号与测点一致，将标准接地引线换成接到附近参考地的短、低电感连接，比较两种接法的波形。

**证据与限制**　原文图 2、3 与图 5、6 显示，缩短接地回路后，振铃幅度下降、振铃周期缩短，上升沿变快。属于工程师在演示板上的对照试验。

**身份依据**　Analog Devices 原文作者简介列有集成电路设计与应用工程师经历。

#### [正确接地后高速放大器输出仍有明显振铃](https://www.analog.com/en/resources/analog-dialogue/articles/hgh-speed-time-domain-measurements.html)

**Tektronix P6204 及 10 pF 无源探头**　在同一个高速放大器输出端，用两支不同输入电容的 10× 探头对照，保持高速接地条件。

工程师用输入电容为 1.7 pF 的有源探头复测，检查 10 pF 探头增加的容性负载是否改变放大器响应。

**证据与限制**　原文图 14、15 报告过冲由 1300 mV 降至 600 mV，振铃持续时间从 12 ns 缩至 5 ns。结果属于这套放大器和探头组合。

**身份依据**　Analog Devices 原文作者简介明确其担任过高速放大器应用工程师。

[对照波形](https://www.analog.com/media/en/training-seminars/seminar-materials/time_domain.pdf#page=6)

#### [10× 无源探头更换示波器通道后方波失真](https://www.analog.com/en/resources/analog-dialogue/articles/lab-skills-for-switch-mode-power-supply-eval-part-1.html?contentZone=true)

**10× 可调补偿无源探头**　使用示波器内置校准方波源，比较同一探头在不同通道上的补偿状态。

工程师指出通道输入电容存在差异。对支持调节的探头，使用当前通道的校准方波检查补偿，使边沿接近方形并尽量消除过冲和圆角。

**证据与限制**　原文图 4 展示校准方波正常、过阻尼和欠阻尼三种示波器截图，可用于比对。属于技术文章中的实测示例，无客户工单或独立实验室复测记录。

**身份依据**　Analog Devices 文章的作者简介明确列有高级产品应用工程师。

#### [双通道相减得到的栅极峰值与隔离探头不一致](https://www.analog.com/en/resources/technical-articles/low-volt-gan-converter-gate-drive-and-measure.html?contentZone=true)

**LTC7891 测试电路，示波器型号未说明**　文中高侧开关节点变化率超过 30 V/ns，振铃约 300 MHz，对照双通道相减与光隔离探头测量。

工程师比较共模残余、探头电容及两通道匹配情况，并用隔离探头作为参照。该例中低电容探头的测量结果更接近参照值。此类测量应由具备资质的人员复核。

**证据与限制**　原文图 3、5、6 的对照中，双通道相减仍有 2.7 Vpp 共模残余，门极信号约 7 Vpp。高阻无源探头所得峰值低了 17% 至 30%。未给出独立实验室复现。

**身份依据**　Analog Devices 原文作者简介列有应用工程师及高级应用经理。

### 教学实验

#### [迈克尔逊干涉仪的微小位移信号被环境噪声淹没](https://www.its.caltech.edu/~atomic/1pdf_archiveAJPIASvol_83iss_5409_1a.pdf#page=7)

**Caltech 自建桌面迈克尔逊干涉仪**　氦氖激光、带伺服锁定的压电反射镜和光电探测器。此装置的低频环境噪声明显。

教学团队比较了不同调制频率，在本装置上选用约 600 Hz，先做同步触发平均，再用相敏检测积分 10 秒。两种读出方式通过重叠的可测区间核对比例。

**证据与限制**　论文图 7 给出位移与调制幅度的实测曲线。最小调制幅度下，10 秒平均的位移噪声低于 1 pm，文中给出的绝对测量准确度约为 5%。结果仅限该教学装置。

**身份依据**　加州理工学院本科实验教学论文，作者描述亲自设计和指导的实验，第一作者的学校目录职位为物理学教授。

#### [白光干涉条纹难以寻找，如何定位零光程差](https://www.cs.cmu.edu/~byl/publications/phys410%20lab1%20report.pdf#page=11)

**Cornell PHYS 410 迈克尔逊干涉仪**　带测微螺杆的教学干涉仪，先用汞光源寻找接近零光程差的位置，再观察白光。

实验组比较了局域条纹的弯曲方向和颜色次序，在两者发生反转的附近改用白光，缓慢改变可动镜的位置，寻找白光条纹。

**证据与限制**　实验 1c 在本台测微螺杆读数 16.600 ± 0.005 mm 处找到零光程差，并观察到中央暗纹及两侧彩色条纹。该刻度只对应原装置。报告给出观测结果，未提供独立复测。

**身份依据**　康奈尔大学课程实验报告列指导教授为共同作者，末页明确致谢其指导。记录反映师生联合实验，未指明操作由哪位作者完成。

## 学生自述问题共 44 条

标题链接指向原始讨论。表格仅记录原作者公开的信息，缺少复测结果时保持空缺或明确写明限制。

### 示波器

| 问题 | 实验条件 | 反馈与缺口 | 附图 |
| --- | --- | --- | --- |
| [两个开关的动作间隔怎么测](https://electronics.stackexchange.com/questions/323955/how-to-set-the-tektronix-oscilloscope-for-pre-triggering) | 两个开关分别接入两个通道，要测量先后动作的时差。 | 无明确复测记录 |  |
| [输入 2 Vpp，示波器读数却大了十倍](https://electronics.stackexchange.com/questions/704013/signal-gets-amplified-in-oscilloscope) | 大学实验室，输入信号为 2 Vpp，原帖附有示波器画面和电路图。 | 无明确复测记录 | [示波器波形截图](https://i.sstatic.net/Gu8Ie.png) |
| [模拟示波器的微调旋钮何时可以偏离校准位置](https://electronics.stackexchange.com/questions/155674/questions-about-advanced-use-of-oscilloscope) | 仪器实验课准备，面板有垂直灵敏度与扫描速度的微调旋钮。 | 无明确复测记录 |  |
| [500 kHz 方波测起来近似锯齿波](https://electronics.stackexchange.com/questions/27877/error-caused-by-scope-or-function-generator) | 4 V CMOS 输出，500 kHz，初始采用带鳄鱼夹的 BNC 连接，之后比较多种测量配置。 | 提问者报告直接换探头测信号源时效果未变，接入反相器后在共栅节点复测有改善。原帖未确定唯一原因。 |  |
| [开关稳压器的实测纹波远高于预期](https://electronics.stackexchange.com/questions/73927/noise-problem-with-buck-boost-switching-regulator) | 测试对象为 LTC3536 供电电路，比较有载与空载，改变输入电压和输出电容。 | 作者报告将输出电容从 22 µF 改为 220 µF 后，输入高于 4.3 V 时纹波约为 200 mV，低于该值时仍超过 2 V。 | [电源尖峰波形截图](https://i.sstatic.net/kGnYB.jpg) |
| [用示波器测压摆率时无法确定时间误差](https://electronics.stackexchange.com/questions/557924/what-is-the-uncertainty-of-the-analog-discovery-oscilloscope) | 电压跟随器，读取两点的电压和时间间隔。 | 无明确复测记录 |  |
| [手动解压驱动后 LabVIEW 仍找不到示波器](https://forums.ni.com/t5/LabVIEW/Drivers-MSO58/td-p/4172836) | LabVIEW 2020，试过编辑面板、编译和重启。 | 提问者贴出安装相关附图，未报告按回复建议配置后的结果。 | [驱动安装问题原帖附图](https://forums.ni.com/ni/attachments/ni/170/1205824/2/1.png) |
| [μ 子衰变实验怎样仅记录双脉冲的时间差](https://forums.ni.com/t5/LabVIEW/LabVIEW-SignalExpress-How-can-I-automate-measuring-the-time/td-p/2655157) | 光电倍增管接示波器，每秒触发 5–15 次，10 μs 窗内的双脉冲每分钟约 1–2 次。SignalExpress 每段导出 2500 个点。 | 学生已能导出波形，准备按五分钟分批处理，未公布双脉冲识别效果。 |  |
| [示波器通过 GPIB 读取测量值返回 9.9E37](https://forums.ni.com/t5/LabVIEW/Driver-for-Tektronix-420-produces-9-9E37-as-measurement/td-p/139215) | LabVIEW 7 Express，GPIB，四项测量并行读取。 | 学生报告高亮执行下仍有一项错误，未公布改为顺序读取后的结果。 |  |
| [示波器显示电机控制脉冲宽度忽长忽短](https://forums.ni.com/t5/Digital-I-O/Generating-a-PWM-using-USB-6008/m-p/421654) | LabVIEW 7.0 和 NI-DAQmx 数字输出，软件以毫秒定时切换电平，信号送入直流电机控制器。 | 学生附示波器截图，后续反馈测试示例程序时失真减轻，但电机仍只偶尔动作。 | [PWM 波形截图](https://forums.ni.com/ni/attachments/ni/70/5527/1/092606_12123.jpg) |
| [示波器连续采集数次后出现 VISA 读取超时](https://forums.ni.com/t5/LabVIEW/Error-1074000000-occurred-at-an-unidentified-location-and-Error/td-p/3315987) | LabVIEW 2014 SP1，以太网 VICP 通信。报错 -1074000000 和 -1073807339。 | 学生回报调整循环后不再报错，加入条件前约每 0.5 秒存一次。之后仅在条件满足时写入，未给出逐次触发比对。 |  |
| [厂商软件驱动已安装，LabVIEW NXG 仍找不到示波器](https://forums.ni.com/t5/LabVIEW/How-to-download-Owon-SDS1022-Oscilliscope-Driver-software/td-p/4127230) | 远程实验课。学生安装了厂商 DSO 与 Ultrawave 软件包，尝试在 NXG 中识别 USB 设备。 | 学生确认重新下载的文件与随附光盘一致，后续仍报告 LabVIEW 看不到设备，未有连接成功记录。 |  |
| [自制示波器的 FPGA 采样速度远高于主机刷新速度](https://forums.ni.com/t5/LabVIEW/spartan-3e-poor-performance-oscilloscope/td-p/906718) | 已初始化板上 PGA 和 ADC。学生报告 FPGA 程序约 9 μs，主机程序约 350–400 ms，希望每秒至少刷新 25 次。 | 提问者明确说明误按了采纳答案按钮。未报告连续采集的样本完整性或实际刷新率。 |  |
| [两通道相减后能显示波形，却无法读出有效值](https://www.reddit.com/r/AskElectronics/comments/1s9tt7i/ee_student_hantek_dso2d15_doesnt_seem_to_have_the/) | 学生习惯在学校的 MDO3024 上读取运算波形的数值，在家中 DSO2D15 上只能找到物理通道的测量选项。 | 提问者和教授曾一起查找选项。后续表示考虑手工计算，未报告找到所需菜单。 |  |
| [混合信号仪器的排线稍受碰撞就脱落](https://forum.digilent.com/topic/26477-2x15-flywire-assembly-has-poor-connection/) | 为课程实验台测试 2×15 排线，同一台设备连接 BNC 转接板时固定牢靠。 | 学生提供插合状态照片和转接板比较结果。其他用户的更换或插接反馈不能作为这名提问者的复测。 | [排线和接口接合状态照片](https://media.invisioncic.com/f319528/monthly_2023_08/Screenshot2023-08-02135623.png.b8b8ffbbf583a2005118c43873007135.png) |
| [交流阻抗匹配实验该采用哪个探头阻抗值](https://forum.digilent.com/topic/18292-impedance-for-analog-discover-2-itself/) | 学生查阅仪器资料后，仍不确定 WaveForms 阻抗分析器如何处理输入负载，后续又追问 Wavegen 的源阻抗。 | 学生复述并追问了 43 pF 和 1.04 MΩ 的软件假设值。没有实际测得该机阻抗的记录。 |  |
| [看到话筒电压波形后如何确定声级阈值](https://forum.arduino.cc/t/school-project-sound-meter/429231) | 高中编程项目使用 Arduino、话筒和指示灯。老师演示了示波器波形，学生使用声级计选定约 75 dB 的目标阈值。 | 学生确认已有声级计并理解需要进行比较实验，未公布比较结果或达标判据。 |  |

### 信号发生器

| 问题 | 实验条件 | 反馈与缺口 | 附图 |
| --- | --- | --- | --- |
| [RC 低通实验里为什么要选高阻负载？](https://electronics.stackexchange.com/questions/425268/high-output-impedance-from-voltage-source-to-a-low-pass-filter) | 本科低通滤波实验，函数发生器驱动 RC 网络。 | 无明确复测记录 |  |
| [发生器设 3 Vpp，示波器却读出 32.2 Vpp](https://electronics.stackexchange.com/questions/754665/why-is-the-value-set-on-function-generator-different-than-the-one-measured-in-ds) | 发生器设为 3.000 Vpp，示波器显示峰峰值 32.2 V。原帖附两张仪器图。 | 无明确复测记录 | [原帖仪器照片](https://i.sstatic.net/isIH2j8z.jpg) |
| [短脉冲驱动 LED 时如何判断终端反射和限流需求？](https://electronics.stackexchange.com/questions/522148/protecting-leds-driven-by-pulse-generator-via-coax-cable) | RG58 同轴线，脉冲幅度 2–5 V，目标宽度 10 ns，重复频率 1 kHz。 | 发帖人报告 LED 可以发光，未提供加入保护措施后的实测数据。 |  |
| [Keysight 软件能发现 33522A，NI MAX 却找不到 GPIB 接口](https://forums.ni.com/t5/Instrument-Control-GPIB-Serial/communication-with-agilent-33522A/td-p/3284646) | LabVIEW 2015，两台设备使用 GPIB 互连，通过 USB–GPIB 接口连接电脑。 | 发帖人反馈已下载驱动，Keysight Connection Expert 能识别仪器。未报告在 NI MAX 中恢复通信的测试。 | [原帖系统连接示意图](https://forums.ni.com/ni/attachments/ni/140/72201/1/example.jpg) |
| [电脑识别 TGA12100，LabVIEW 发现不了目标发生器](https://forums.ni.com/t5/Instrument-Control-GPIB-Serial/waveform-generators/m-p/1631768/highlight/true) | 仪器通过 USB 接入联网集线设备，电脑安装了 NI-DAQmx。 | 发帖人尝试设备发现后只找到两台既有仪器，LXI 工具也未发现目标设备。未报告后续连接成功。 |  |
| [NI ELVIS 的函数发生器如何在程序里调节占空比？](https://forums.ni.com/t5/Multifunction-DAQ/Duty-Cycle-Control-on-NI-ELVIS-Function-Generator/td-p/856892) | LabVIEW，原先仅安装传统 NI-DAQ。进一步测试涉及电机负载。 | 发帖人测得电机从直流电源起动时约需 70 mA，示例的计数器在 1 kHz、99% 占空比下带负载约 29.747 mA，未报告电机最终正常运行。 | [答主提供的 LabVIEW 程序框图](https://forums.ni.com/ni/attachments/ni/250/46707/1/DutyCycle%20BD.JPG) |
| [发生器输出方波，LabVIEW 数字采集后无法算出占空比](https://forums.ni.com/t5/LabVIEW/Pulse-measurements/m-p/282279) | LabVIEW 数字采集，方波发生器接 Dev1/PFI3，拟用已知信号测试 PWM 采集。 | 发帖人随后报告表格已能显示占空比，但程序其他部分卡住。拆分循环后部分问题缓解，未给出占空比误差。 |  |
| [两台函数发生器同时接入时，直流通道叠加了交流波形](https://forums.ni.com/t5/LabVIEW/Analoge-inputs-ELVIS-quot-crosstalk-quot/m-p/3620992) | 两台函数发生器与独立直流电源，NI DAQ Assistant 多通道采集，原帖附 AI0、AI2、AI4 的对比波形。 | 发帖人改用较低采样率的 myDAQ 后未观察到串扰，ELVIS II+ 换通道后仍有该现象。不同采样条件限制了比较。 | [原帖三通道测量截图](https://forums.ni.com/ni/attachments/ni/170/1016066/1/Elvis%20measurements%20AI0%20sine%20AI2%20triangle%20AI4%20DC%202V.JPG) |
| [采集卡输出的正弦波加负载后削顶](https://electronics.stackexchange.com/questions/621236/daq-analog-output-signal-becomes-distorted-when-connected-to-resistor-why) | 1 kHz，设定 2 Vpp，输出更新率 900 kHz，比较直接测量与 470 Ω 负载。 | 提问者给出两组示波器截图，改变频率和幅度后仍观察到现象，未报告最终修复。 | [接入负载后的示波器波形](https://i.sstatic.net/ACrIO.jpg) |
| [同一发生器在示波器和万用表上的倍率不同](https://www.reddit.com/r/ElectricalEngineering/comments/171p9ba) | 电路课首次使用任意函数发生器和示波器。提问者另用万用表与发生器显示的峰峰值作比较，未注明万用表模式。 | 学生报告在多个电压设定下观察到相同比例，未见调整设置后的复测。 |  |

### 数字万用表

| 问题 | 实验条件 | 反馈与缺口 | 附图 |
| --- | --- | --- | --- |
| [台式万用表间歇返回乱码](https://forums.ni.com/t5/LabVIEW/Problems-when-reading-from-TTi-1908P-5-1-2-Digital-Dual/td-p/4013135) | VISA 读写，同一套程序查询另一台电源时结果稳定；尝试清除缓冲区也报错。 | 提问者回帖说明修改与结果。附件记录修改前的异常，未公布修改后的连续读取次数或原始数据。 | [异常返回值截图](https://forums.ni.com/ni/attachments/ni/170/1147637/1/Screenshot%20of%20Garbage%20Reads.JPG) |
| [多通道采集运行一段时间后读取超时](https://forums.ni.com/t5/LabVIEW/Erreur-de-timeout-sur-Visa-Write/m-p/1127105) | 三组传感器按电压、电流、电压顺序轮询，每 5 秒一轮，超时设为 20 秒。帖子标题提到 Write，正文错误信息指向 Read。 | 无明确复测记录 | [LabVIEW 通信程序框图](https://forums.ni.com/ni/attachments/ni/170/497407/2/erreurprogramme.jpg) |
| [手动选测点并采集一百次电压](https://forums.ni.com/t5/Digital-Multimeters-DMMs-and/How-can-I-measure-the-variable-voltages-with-the-DMM-and-Switch/m-p/1945171) | PXIe-1065 机箱，搭配矩阵开关和 LabVIEW，需要手动切换不同测量位置。 | 提问者采纳了回复，表示将尝试；帖子未给出实际采样结果。 |  |
| [一台万用表能否同步采集温度和电压](https://forums.ni.com/t5/LabVIEW/Can-labview-programming-take-different-measurement/td-p/3892435) | 一台台式万用表，通过 LabVIEW 编程控制，测量两种物理量。 | 发帖者采纳了答复，未发布同步精度或测试数据。 |  |
| [电阻挡标注的上下限如何理解](https://electronics.stackexchange.com/questions/108404/range-in-a-multimeter) | 首次实验预习，需要根据手动量程旋钮记录各挡的范围。 | 无明确复测记录 | [万用表量程面板照片](https://i.sstatic.net/a1yAn.jpg) |
| [实验讲义要求用电压挡测电阻](https://electronics.stackexchange.com/questions/372291/how-to-measure-resistance-with-a-multimeter) | 电子工程入门实验，学生在搭电路之前选择电阻，讲义未说明是否给定电流。 | 无明确复测记录 |  |
| [学生自制虚拟万用表的电流读数错误](https://forums.ni.com/t5/LabVIEW/current-measurement-with-usb-6009/td-p/1279148) | 学生论文项目，以 LabVIEW 和 USB-6009 模拟万用表，曾尝试电流采集示例程序。 | 帖子标为已解决；原提问者没有提供校准或复测结果。 |  |
| [仿真中 1 kΩ 电阻读成 1 GΩ](https://forums.ni.com/t5/Multisim-and-Ultiboard/1G-Ohm-multimeter-reading-with-only-1k-ohm-resistence/td-p/2352920) | 从串联电路作业切换到并联电路作业，电路中有直流电源、电阻和接地端。 | 发帖者在回复中自行指出两处问题并附上电路文件，未报告修改后的电阻读数。 |  |
| [低温实验的万用表两线测量如何接入分线盒](https://electronics.stackexchange.com/questions/90471/bnc-splitter-which-separates-ground-and-signal) | 物理实验室的稀释制冷机样品，使用香蕉插头的万用表做两线电阻测量。 | 无明确复测记录 |  |
| [铜线温度实验通电后电阻读数反而下降](https://electronics.stackexchange.com/questions/535979/how-do-i-set-up-a-circuit-in-order-to-help-me-measure-the-resistance-of-a-1-mete) | 高中温度实验，1 m 铜线、万用表、红外相机。提问中提到电源面板的高压标记，实际输出未确认。 | 提问者只报告初次异常，后续表示将与学校确认设备。 |  |
| [交流开关关闭后仍出现干扰和异常表读数](https://electronics.stackexchange.com/questions/715631/mystery-of-the-50hz-artifact-generated-with-a-turned-off-smart-plug-and-a-laptop) | 神经科学实验的同步信号研究，Tapo P110 智能插座和笔记本电源，万用表型号未说明。 | 提问者给出多组状态的电压与干扰对照，未报告独立验证的根因。 | [开关关闭后干扰增强的测量图](https://i.sstatic.net/Jf1pCyI2.png) |
| [无线充电线圈的交流电压在零和非零之间跳变](https://electronics.stackexchange.com/questions/453708/reading-voltage-from-coil-on-top-of-qi-wireless-charger) | 线圈直接接交流电压挡，附近没有与充电板握手的接收设备。 | 回帖者在另一块充电板上观察到周期性探测脉冲。提问者没有报告本装置复测结果。 |  |

### 霍尔测量

| 问题 | 实验条件 | 反馈与缺口 | 附图 |
| --- | --- | --- | --- |
| [直流线圈的磁场记录出现约 50 秒的周期波动](https://physics.stackexchange.com/questions/433304/sinewave-in-dc-powersupply) | 直流供电，观察到的波形周期约 50 秒。当地电网频率为 50 Hz，两者的关联尚未确定。 | 提问者表示换电源未消除现象，计划补测。未见补测数据或故障器件的确认。 |  |
| [霍尔转速实验该数脉冲还是测相邻脉冲的间隔](https://forum.arduino.cc/t/hall-effect-sensor-question/73573) | 连续旋转舵机带动转盘，盘底有一块磁体，目标量是每分钟转数。属于霍尔开关测速应用。 | 发帖人说明已搭建机械装置，没有给出传感器波形或与转速标准的对照数据。 |  |

### 迈克尔逊干涉仪

| 问题 | 实验条件 | 反馈与缺口 | 附图 |
| --- | --- | --- | --- |
| [教学干涉仪已经出现条纹，怎样得到圆环？](https://www.reddit.com/r/Physics/comments/17x5xop/) | 大学量子光子学实验室自搭装置，氦氖激光器、开普勒望远镜、分光立方体、两面反射镜和短焦投影透镜。镜子距分光器约 15 cm。 | 发帖者已看到原配置的条纹，没有提供两种改法的对照结果。 |  |
| [干涉仪选镜时缺少前表面镀层厚度](https://www.reddit.com/r/Optics/comments/grp4ww/) | 电气工程学生的干涉仪搭建项目，原帖给出前表面镜的商品链接，未说明具体干涉仪结构。 | 无明确复测记录 |  |
| [迈克尔逊光谱实验中怎样估计实际分辨率](https://physics.stackexchange.com/questions/116467/resolution-in-a-fourier-transform-spectroscopy-setup) | 氦氖激光与钠灯同时进入干涉仪，双探测器采样，移动反射镜，重采样后进行 FFT。 | 提问者展示校正和光谱图，在评论中确认理解该区别，并说明实验已结束、无法补测。 | [钠灯与参考激光光谱图](https://i.sstatic.net/XYq15.png) |

## 其他信息

完整[结构化数据](library.json)还包含其他公开提问、参考资料与两条仿真。每条资料保留编号、来源、型号信息、条件和局限。原图和手册的权利归原作者或发布方所有。仓库只收录摘要、出处和链接，未附第三方手册或图片。
