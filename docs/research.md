# 查找和收录补充资料

## 已有重要网页时

1. 工程师或管理员登录后，从「工程师后台」进入[知识管理](http://127.0.0.1:8877/#curator)。新增资料时选择「网页资料」，填写仪器类别、标题和公开的 HTTPS 链接即可保存草稿。
2. 审核发布前，核对原文和版本，用自己的话补齐适用型号、问题现象、适用条件、资料摘要及证据与局限。已发布的补充资料可供本实验室登录成员检索。

**手动收录无需外网或检索密钥。** Fixin 不会抓取该网址的内容。请使用已经核对过的资料，去掉登录凭据、分享令牌和跟踪参数。打开原文时，浏览器会另行访问外部网站。已有获准使用的手册文件，可改从[手册与文件](http://127.0.0.1:8877/#documents)上传。

## 需要寻找资料时

1. 打开[联网检索](http://127.0.0.1:8877/#research)，也可在排障结果下方展开「继续查找文献和网页」。查干涉仪的振动问题可在 Crossref 试 `Michelson interferometer vibration`。查探头倍率可在 Stack Exchange 电子工程站试 `oscilloscope probe attenuation`。
2. 检查单行关键词，保留 2 至 160 个字符。删去姓名、序列号、密钥和未公开实验数据。自动检测可能漏掉敏感内容。核对目标域名与发送预览，勾选本次同意后点「联网检索」。修改关键词或切换来源要重新确认。
3. 每次最多显示 6 条线索。先看原文、型号、固件和测量条件。**二级文献、三级网页只说明出处，不能证明某种修复方法在本机有效。** 登录后可选「加入工单」，先编辑带有标题和链接的工单，核对实验条件与对话内容再提交。工程师或管理员也可选择「创建待审草稿」，补充核查意见后再发布。

| 来源 | 能找到什么 | 接收关键词的域名 |
| --- | --- | --- |
| [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/) | 按标题查文献，结果可通过 DOI 追溯 | `api.crossref.org` |
| [Europe PMC](https://www.ebi.ac.uk/training/events/analysing-publications-and-funding-europe-pmc-rest-api/) | 侧重生命科学及相关测量，包含预印本 | `www.ebi.ac.uk` |
| [Stack Exchange](https://api.stackexchange.com/docs/advanced-search) | 电子工程或物理社区已有答复的问题链接，需自行核对答复 | `api.stackexchange.com` |
| [Brave Search](https://api-dashboard.search.brave.com/documentation/services/web-search) | 可选的通用网页搜索，仅供当次查看，不提供工单或收录操作 | `api.search.brave.com` |

如需对照厂商资料，先查[本地资料索引](../data/SOURCES.md)。也可按型号在 [Tektronix 与 Keithley 下载中心](https://www.tek.com/en/support/datasheets-manuals-software-downloads) 或 [PASCO 手册库](https://www.pasco.com/support/product-documents) 查找原文。

## 管理员设置与隐私

- 启动服务前设置 `FIXIN_RESEARCH=off` 可关闭联网检索。模型开关 `FIXIN_PROVIDER=off` 与此独立。默认可使用前三种来源，无需密钥。
- 打开检索页只读取本机配置。每次检索只联系所选来源的固定接口，发送确认过的关键词和必要参数。服务商可看到出口 IP，也可能记录查询。Fixin 不自动附上问题原文、对话、附件或账号资料。
- 检索结果仅临时显示。为避免重复请求，服务器在内存中短暂保留 Stack Exchange 查询的哈希值。检索历史不写入数据库。另行提交的工单与保存的资料会留在本机数据库中。
- Brave Search 需要在服务端环境中设置 `FIXIN_BRAVE_API_KEY` 并登录使用。请先核对套餐费用、[使用与存储条款](https://api-dashboard.search.brave.com/documentation/resources/terms-of-service) 和实验室的数据政策。不要把密钥写入网页、工单或仓库。
- 搜索为空时可缩短关键词或换用英文。服务限流时按提示等待。[Stack Exchange 的限流规则](https://api.stackexchange.com/docs/throttle)按出口 IP 共享部分配额，同一查询至少间隔一分钟。引用时保留[来源标识](https://stackoverflow.com/legal/api-terms-of-use)和原帖链接。检索超时或网络不可用时，可继续查本地资料或开工单。系统不会自动把查询转发到其他来源。
