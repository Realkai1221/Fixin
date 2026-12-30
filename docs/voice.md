# 在 Fixin 中听写与朗读

打开「仪器排障」，点「语音」，选择普通话或英语。可以输入一段文字试用单位整理。只有点开始听写才会请求麦克风权限。

1. 如果显示「开始本机听写」，可录制 1 到 30 秒。点击「停止并转写」或等待 30 秒自动转写。录音只传给这台电脑的 Fixin 进程。录音时取消或切换标签页会丢弃本段。已开始的转写即使取消也可能在本机处理完毕，结果会被丢弃。
2. 浏览器支持本地听写时，也可能显示「开始听写」。如果需要语言包，会单独提供安装按钮。安装操作可能联网。安装完成后需要再次点击开始。
3. 将原文与转换建议逐项比较。例如，`two volts peak-to-peak` 可整理成 `2 Vpp`，`two volts` 只会整理成 `2 V`。特别检查负号、小数点、量程、单位前缀和峰峰值。可以修改原文或取消勾选转换建议。
4. 点击「核对描述」，再确认用于排查的摘要。继续听写会追加到原文。单条不超过 900 字。提交工单时，确认过的文字可能进入工单，请先删除敏感信息。
5. 回答旁出现「朗读回答」时，可主动播放文字。请对照屏幕核验读数和公式，语音可能读错单位。

如果当前语言无法在本机处理，可换一种语言或键入文字。系统听写是独立的输入方式，使用前请自行核查系统的数据处理选项。

## Local processing and verification

- On loopback, the open panel queries `GET /api/dictation` for installed Mac languages. The Mac path requires a compatible browser microphone recorder and audio decoder, macOS 26 or newer, the Swift helper and an installed language. A completed clip is decoded in memory to 16 kHz signed little-endian mono PCM and posted to the same loopback origin. No file is written by Fixin. Set `FIXIN_DICTATION=off` to disable this helper.
- The browser path requires explicit support for [on-device Web Speech recognition](https://webaudio.github.io/web-speech-api/#dom-speechrecognition-processlocally), including an available local language pack. Read-aloud is offered only for a matching voice flagged as local. Browser and operating system support vary.
- Run `node --test tests/voice*.mjs` with Node 24. These tests use simulated microphone, recognizer and playback events. They check cancellation, local routing, PCM conversion, transcript review and measurement formatting. They do not measure recognition accuracy or audible playback.
- For a device check, use a non-sensitive phrase such as “one kilohertz, two volts peak to peak.” Confirm the mic indicator is off before starting and after stopping. Check the raw transcript and unit proposal against the actual words. Repeat with permission denied, then cancel while recording. The latter two runs should submit no clip. Check that the answer remains usable without a local voice.
