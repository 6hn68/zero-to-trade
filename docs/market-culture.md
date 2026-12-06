# 各国客户文化：出处清单

网页「各国客户文化」一段（`index.html#culture`）里的每一条，都能在下面找到出处。上标编号 S1–S26 对应本页的来源表。

写法规矩：

- 只用打开过原文的页面：政府、使领馆和商务部门、官方公报、银行、律所、通讯社。只在搜索摘要里看到的，不用。
- 写的是公开来源里的常见情况，不代表每一位客户。以对方的实际做法为准。
- 查不到可靠来源的，不写，列在本页最后。
- 查阅时间：2026-12-06。trade.gov 页面标的 Published 是建页日期，正文会持续更新，表里注明了正文里能看到的最新年份。

## 1. 海湾：沙特、阿联酋、卡塔尔

- 沟通：先寒暄几分钟再谈事；你要守时，邮件回得快。沙特客户常要见几次面才谈生意。[S3][S6]
- 工作日：
  - 阿联酋政府：2022-01-01 起周一到周四全天、周五上午，周六周日休；沙迦政府周五到周日休。[S2]
  - 阿联酋私企：工作周一般周一到周五，以对方公司为准。[S3]
  - 阿联酋斋月：私营部门每天少上 2 小时。[S1]
  - 沙特政府和金融机构：2013-06-29 起周五周六休。[S5]
  - 沙特私企：劳动法只规定每周休 1 天，默认周五。[S4][S5]
  - 卡塔尔：公私部门周日到周四上班，周五周六休。[S8]
- 决策：信任先于生意，大事往往见几次面才定；称呼要带头衔。[S3][S6]
- 付款（只有沙特的来源）：常见信用证、预付、托收和赊账；合同和单据签齐再开工，预付或信用证最稳。[S7]
- 避雷：别打听对方的妻子，问“家人好”；名片和礼物用右手递；坐着别让鞋底对着人；对方上茶或咖啡别拒绝。[S3][S6]

对应到脚本：`scripts/followup_plan.py` 已按国家分周末（2026-12-06 起）——`--market uae` 周六+周日、周五可排但注明政府只上半天；`--market saudi`、`--market qatar` 周五+周六。科威特、巴林、阿曼没找到可靠出处，没有单列，仍用默认 `--market gcc`（周五+周六），给这几国客户排跟进时以对方实际工作日为准。

## 2. 尼日利亚（西非）

- 沟通：称呼要带头衔，包括传统头衔；先礼节后随意，很多生意在 WhatsApp 上谈。[S9]
- 工作日：一般周一到周五 8:00–16:00；北方部分办公室周五早下班；周一、周五上午不好约。[S9]
- 决策：重要交易要当面谈，之后常有跟进拜访；约好的会要再确认。[S9]
- 付款：每笔进口都要在授权银行登记 Form M（普通货有效期 180 天，设备 365 天）[S11]；美国商务部建议收到保兑的不可撤销信用证再发货，报价用 CIF；奈拉 2023 年 6 月起浮动。[S10]
- 避雷：伪造银行单据的骗局常见，信用证和汇款凭证要独立核实。[S10]

## 3. 巴西（拉美）

- 沟通：节奏慢、看重当面关系；会议常用葡萄牙语，带翻译；插话通常表示感兴趣。[S13]
- 工作日：办公时间约 9:00–18:00，电话选 10–12 点或 15–17 点；1、2、7 月难约高层，狂欢节后回到工作状态。[S13]
- 决策：希望每次都和同一个团队打交道，在意售后。[S13]
- 付款：起步多用信用证或托收[S12]；进口商要先在税务局开通 Radar 资格[S14]；小公司常见每 6 个月 5 万或 15 万美元的进口上限（DHL 页面转述官方规定，属二手）。[S15]
- 避雷：别送贵重礼物；别拿巴西和其他拉美国家作类比。[S13]

## 4. 俄语区：哈萨克斯坦、俄罗斯

- 沟通：哈萨克斯坦客户说话不那么直接，关系要慢慢建；商务中俄语用得很广，最好请专业翻译。[S16]
- 工作日：一般 9:00–18:00，银行周一到周五营业；节日落在周二或周四时可能连休四天。[S16]
- 决策：回复慢、偶尔取消约会，要有耐心。[S16]
- 付款与手续：哈萨克斯坦报关单要用哈萨克语或俄语，供货合同必交，外国公司必须通过当地持牌报关行。[S17]
- 避雷（俄罗斯）：2024 年 6 月起美国扩大二级制裁，为受制裁俄方主体服务的外国银行自己也可能被制裁[S18]；俄中付款常被冻结或退回，中间商费用上升。[S19][S20] 跟俄罗斯客户谈付款前，先查对方和对方银行在不在制裁名单上。

## 5. 印尼（东南亚）

- 沟通：表达间接，很少直接说“不”；谈完书面确认。[S21]
- 工作日：企业周一到周五 9:00–17:00，周五 12:00–13:00 礼拜；斋月工时缩短，开斋节前后约两周效率低、物流紧。[S21]
- 决策：先有信任才谈生意，决策慢，常要多人一致同意。[S21]
- 付款：信用证是最常用的方式之一，也有电汇、预付、赊账；企业每月购汇超过 2.5 万美元要出示交易凭证。[S22]
- 避雷：轮胎属 SNI 强制认证，海外轮胎厂（含卡客车胎）要满足专门条件[S23]；递东西用右手。[S21]

## 6. 土耳其

- 沟通：好客，私人关系重要；正式谈前先聊一会儿；对方上茶或咖啡就接受。[S24]
- 工作日：一般周一到周五 8:30–17:30；开斋节约 3.5 天、宰牲节约 4.5 天，日期每年不同。[S24]
- 决策：很多高管商务英语够用，但全国英语普及率不高。谁来拍板没找到可靠来源，不写。[S24]
- 付款：传统用不可撤销、保兑的信用证，长期合作后才可能改 D/P 或 D/A；多以美元或欧元计价。[S25]
- 避雷：Resmî Gazete 2024-02-06 公告 2024/1 号，对中国产轮胎继续征 CIF 价 60% 的反倾销税，覆盖 4011.20.90 中负荷指数超过 121 的客车和卡车胎，以及 4011.70、4011.80、4011.90 中的部分轮胎；公告日起 5 年失效（2029-02-06），到期前启动期终复审则继续有效到复审结束。[S26]

## 来源表

| 编号 | 机构 / 标题 | 链接 | 页面日期 |
|---|---|---|---|
| S1 | 阿联酋人力资源与本土化部 MOHRE：斋月私营部门每天减 2 小时 | <https://www.mohre.gov.ae/en/media-center/news/12/2/2026/reduction-of-working-hours-for-private-sector-employees-by-two-hours-daily-during-the-holy-month-of> | 2026-02 |
| S2 | 阿联酋政府平台 u.ae：Working hours in the public sector | <https://u.ae/en/information-and-services/jobs/Sector-of-employment/working-in-uae-government-sector/working-hours-in-the-public-sector> | 2022-01-01 生效 |
| S3 | 美国商务部 trade.gov：United Arab Emirates – Business Travel | <https://www.trade.gov/country-commercial-guides/united-arab-emirates-business-travel> | 建页 2020，正文含 2022 后内容 |
| S4 | 沙特人力资源与社会发展部 HRSD：劳动法条文（第 98、104 条） | <https://www.hrsd.gov.sa/en/%D8%B4%D8%B1%D9%88%D8%B7-%D8%A7%D9%84%D8%B9%D9%85%D9%84-%D9%88%D8%B8%D8%B1%D9%88%D9%81%D9%87> | 未标日期 |
| S5 | Arab News：It's a Friday-Saturday weekend | <https://www.arabnews.com/node/455923/amp> | 2013-06 |
| S6 | trade.gov：Saudi Arabia – Business Travel | <https://www.trade.gov/country-commercial-guides/saudi-arabia-business-travel> | 未记日期 |
| S7 | trade.gov：Saudi Arabia – Trade Financing | <https://www.trade.gov/country-commercial-guides/saudi-arabia-trade-financing> | 2022-02 |
| S8 | Al Tamimi & Co 律所：State of Qatar/QFC 2025 Roundup | <https://www.tamimi.com/news/state-of-qatar-qatar-financial-centre-2025-roundup-what-employers-need-to-know/> | 2026-02 |
| S9 | trade.gov：Nigeria – Business Travel | <https://www.trade.gov/country-commercial-guides/nigeria-business-travel> | 建页 2021，含 2025 假期表 |
| S10 | trade.gov：Nigeria – Trade Financing | <https://www.trade.gov/country-commercial-guides/nigeria-trade-financing> | 建页 2021，含 2024-12 内容 |
| S11 | FCMB 银行：Trade Service（Form M） | <https://www.fcmb.com/business-banking/trade-service.php> | 未标日期 |
| S12 | trade.gov：Brazil – Trade Financing | <https://www.trade.gov/country-commercial-guides/brazil-trade-financing> | 建页 2021，含 2024 数据 |
| S13 | export.gov 旧站：Brazil – Business Travel | <https://legacy.export.gov/article?id=Brazil-Business-Travel> | 未标日期 |
| S14 | 巴西税务局 Receita Federal：Habilitação via Sistema Habilita | <https://www.gov.br/receitafederal/pt-br/assuntos/aduana-e-comercio-exterior/manuais/habilitacao/habilitacao-via-portal-habilita> | 未标日期 |
| S15 | DHL：Radar Siscomex in Brazil | <https://www.dhl.com/discover/en-br/logistics-advice/radar-siscomex-brazil> | 2026-10 |
| S16 | trade.gov：Kazakhstan – Business Travel | <https://www.trade.gov/country-commercial-guides/kazakhstan-business-travel> | 建页 2019，含 2025 内容 |
| S17 | trade.gov：Kazakhstan – Import Requirements and Documentation | <https://www.trade.gov/country-commercial-guides/kazakhstan-import-requirements-and-documentation> | 建页 2019 |
| S18 | Morrison Foerster 律所：The United States Imposes New Sanctions | <https://www.mofo.com/resources/insights/240618-the-united-states-imposes-new-sanctions> | 2024-06 |
| S19 | 路透稿（The Daily Star 转载）：Russia payment hurdles with China partners intensify | <https://www.thedailystar.net/business/global-economy/news/russia-payment-hurdles-china-partners-intensify-3692291> | 2024-09 |
| S20 | 彭博稿（The Edge Malaysia 转载）：Russia's push to replace dollar with China's yuan collapses | <https://theedgemalaysia.com/node/825261> | 2026-11 |
| S21 | trade.gov：Indonesia – Business Travel | <https://www.trade.gov/knowledge-product/indonesia-business-travel> | 建页 2019，含 2025 内容 |
| S22 | trade.gov：Indonesia – Trade Financing | <https://www.trade.gov/country-commercial-guides/indonesia-trade-financing> | 建页 2020，含 2023 数据 |
| S23 | 印尼法规库 peraturan.go.id：工业部长令 2026 年第 24 号（修订第 9/2025 号轮胎 SNI 强制令） | <https://peraturan.go.id/files/permenperin-no-24-tahun-2026.pdf> | 2026 |
| S24 | trade.gov：Turkey – Business Travel | <https://www.trade.gov/knowledge-product/turkey-business-travel> | 建页 2019 |
| S25 | trade.gov：Turkey – Trade Financing | <https://www.trade.gov/country-commercial-guides/turkey-trade-financing> | 建页 2020 |
| S26 | 土耳其官方公报 Resmî Gazete：进口不公平竞争防止公告 2024/1 | <https://www.resmigazete.gov.tr/eskiler/2024/02/20240206-3.htm> | 2024-02-06 |

## 查不到可靠来源、所以没写的

1. 科威特、巴林、阿曼的周末（所以跟进脚本没单列这三国，仍按默认 gcc 周五+周六），卡塔尔、科威特斋月私企工时。
2. 阿联酋的付款习惯（付款栏只写了沙特）。
3. 俄罗斯本土的沟通习惯，以及“合同必须用俄语”。
4. 巴西周末是哪两天、进口许可（LI）和新申报单（DUIMP）细节。
5. 土耳其谁来拍板、要不要层层审批。
6. 印尼轮胎 SNI 的具体税号范围和生效日。
7. 土耳其轮胎反倾销是否已启动期终复审（离 2029 年还早，到时要重新查）。
