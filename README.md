# Fixin

Fixin is a local troubleshooting assistant for physics laboratories. It helps a student compare an instrument reading with documented cases, check the conditions behind a proposed explanation, and hand an unresolved problem to an engineer.

The interface and case summaries are in Simplified Chinese. Search supports Chinese and English terms. The pilot covers oscilloscopes, waveform generators, digital multimeters, Hall-effect measurements and Michelson interferometers.

[中文使用说明](#中文使用说明) · [Source catalog](data/SOURCES.md) · [Structured records](data/library.json)

## Try a diagnosis

Open the waveform example on the home screen with **试试这个问题**. Confirm the setup with **符合**, then select **1 MΩ**. Fixin shows the manufacturer's explanation for a reading near 4 Vpp when the generator is set to 2 Vpp under the example conditions. Repeat with **50 Ω** and compare the result. The second path asks for further review.

The waveform on the home screen is an illustration. The system does not control instruments. Check equipment limits, the applicable manual and your lab's procedures before acting on a suggested explanation.

## Run locally

Use Python 3.14. On macOS, double-click [Start Fixin.command](Start%20Fixin.command). The launcher creates a dedicated environment, installs dependencies on first run and starts the server on the loopback interface. Keep the terminal open. Use Control+C to stop it.

For a manual installation on macOS or Linux, run these commands from the repository root.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
FIXIN_PROVIDER=off .venv/bin/python -m uvicorn fixin.main:app --host 127.0.0.1 --port 8877 --no-proxy-headers
```

Open [http://127.0.0.1:8877](http://127.0.0.1:8877). The manual command starts retrieval mode. No account or paid API key is needed to try the examples.

**The first registered user becomes the administrator.** Create that account yourself before inviting colleagues. Later accounts start as users. The administrator can assign engineers under **成员管理**. Registration is open to anyone who can reach this instance. Keep this single-lab prototype on a trusted local machine.

## How the evidence works

| Record type | Count | Interpretation |
| --- | ---: | --- |
| Manual and teaching summaries | 32 | Page references to five manufacturer manuals and one university handout |
| Public questions | 57 | 44 self-identified students, 9 course-related discussions and 4 other users |
| Engineering and teaching cases | 17 | 10 requester confirmations, 5 bench comparisons and 2 teaching experiments |
| Other references | 15 | Supporting material, including manufacturer FAQs |
| Simulation records | 2 | Hall-effect examples from a separate teaching simulator |

These 123 records are curated summaries. The original reports vary in completeness. Author roles rely on public statements or attribution. The team has not independently reproduced the reported experiments. The case cards preserve the reported conditions and limitations.

The repository includes source links. Third-party PDFs, screenshots, extracted PDF text, user conversations, accounts and lab databases are excluded. Some external links may change or expire. To enable optional local PDF search, place copies you are permitted to use in `data/manuals/` using the filenames in the [catalog](data/SOURCES.md), run `.venv/bin/python scripts/manual_index.py` and restart the app. Use the editions listed in the catalog for the page numbers to match.

## Review and reuse

1. Choose the instrument and enter its actual model. Enter symptoms, measured values and setup conditions.
2. Fixin ranks related records by model and keywords. An optional language model selects among matching sources. The answer displays the stored summary and its evidence so the model cannot freely rewrite a measurement.
3. Submit a ticket to share a problem, an authorized transcript or retest notes with the lab reviewers. Add screenshots and replies in the ticket.
4. An engineer or administrator checks the draft, including applicability, actions taken and retest evidence. Sharing is off by default. A summary becomes searchable by signed-in lab members only after submitter consent and approval. Reviewers can withdraw it.

### Storage and model settings

- The macOS launcher stores its SQLite database in `~/Library/Application Support/Fixin/` and runtime files in `~/Library/Caches/Fixin/`. The manual command defaults to `.local/` inside the checkout. Use `FIXIN_DATA_DIR` to override the storage directory. The two startup methods have separate databases by default.
- The database includes the original ticket text and uploaded images. It has no application-level encryption. Remove identifiers and unpublished work before submitting a case. Review automatic redaction manually. All engineers and administrators can read lab tickets.
- The macOS launcher tries Apple Foundation Models on supported systems. Retrieval and labeled-line extraction work without a model. `FIXIN_PROVIDER=off` disables model calls.
- `FIXIN_PROVIDER=local` uses a local model service on port 8795. See [the optional MLX setup](scripts/local-model.sh). `FIXIN_PROVIDER=openai` also needs `OPENAI_MODEL` and `OPENAI_API_KEY`. External processing requires an explicit choice in the interface. Keep credentials out of the repository.

## Development

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python scripts/smoke.py
```

Tests use temporary databases. The smoke check exercises citations, private drafts, publication and withdrawal, with the local Apple model when available. Rebuild the curated seed file with `scripts/prepare.py` and the readable catalog with `scripts/catalog.py`. These scripts read research notes from `data/` and never export tickets.

## 中文使用说明

Fixin 是面向物理实验室的本地仪器排障工具。系统按型号和实验条件查找参考资料，支持工单讨论、截图上传、对话整理、工程师审核与案例撤回。

1. Mac 用户安装 Python 3.14 后，双击 `Start Fixin.command`。首次启动需要联网安装依赖。浏览器打开后，保留终端窗口。
2. 无需登录即可体验首页的信号发生器示例。先选「符合」和「1 MΩ」，再换成「50 Ω」，比较不同条件下的回答。
3. 首个注册账号拥有管理员权限，请先自行注册。其他账号默认是实验用户。管理员可在「成员管理」中指定工程师。
4. 在「仪器手册」中搜索摘要。公开仓库保留原文链接和页码。需要本地全文检索时，可按[资料索引](data/SOURCES.md)放入有权使用的 PDF，并重建索引。
5. 只提交获准使用的记录。提交人同意共享且工程师或管理员审核通过后，其他登录成员才可检索到案例摘要。公开讨论和教学仿真均有来源标记。

本版本适合单个实验室在受控电脑上试用。公开资料中的实验结果尚未由本项目独立复测。
