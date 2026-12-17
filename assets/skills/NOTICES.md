# 内置技能的方法来源

内置技能是本产品自己写的规则文字。其中 4 个借鉴了公开技能的做法：读过上游的规则文字后，用自己的话重新写，只取方法，不复制原文、提示词、脚本、模板和素材。下面每个上游一节。许可证原文存在 `licenses/` 目录里。

核对日期都是 2026-12-17（GitHub 仓库页面和仓库里的 LICENSE 文件）。

## CyberPPT

- 仓库：https://github.com/crazyykhllc-bit/CyberPPT
- 许可：MIT（`licenses/CyberPPT.LICENSE`，原文 https://github.com/crazyykhllc-bit/CyberPPT/blob/main/LICENSE，Copyright (c) 2026 CyberPPT contributors）
- 用在：`consulting-report`（咨询风格报告）
- 借鉴的方法：全篇按"情境、冲突、解决"组织；事实、数字、判断都要能追到资料来源，资料里没有的标成缺口、不用常识补；内容页信息密度高，用主体加侧栏写依据。
- 没有迁移：证据表文件、内容脑暴和多条故事线的流程、8 张固定样张、逐页图片生成蓝图、PPTX 还原和各类门禁脚本、版式和素材。

## Mck-ppt-design-skill

- 仓库：https://github.com/likaku/Mck-ppt-design-skill
- 许可：Apache-2.0（`licenses/Mck-ppt-design-skill.LICENSE`，原文 https://github.com/likaku/Mck-ppt-design-skill/blob/main/LICENSE；上游的 NOTICE 文件也一并保存为 `licenses/Mck-ppt-design-skill.NOTICE`，Copyright 2024-2026 Kaku Li）
- 用在：`consulting-report`（咨询风格报告）
- 借鉴的方法：每页标题是一句完整的结论；每页写出处；按时长估页数（约一分钟一页）。
- 没有迁移：MckEngine（python-pptx 封装）和 62 种版式、五阶段流程里的门禁脚本、经验库、品牌规范和示例文件。

## academic-pptx-skill

- 仓库：https://github.com/Gabberflast/academic-pptx-skill
- 许可：两处说法不一致，如实记下：
  - 仓库根目录的 `LICENSE` 是 MIT（`licenses/academic-pptx-skill.LICENSE`，原文 https://github.com/Gabberflast/academic-pptx-skill/blob/main/LICENSE，Copyright (c) 2026 Gabberflast），GitHub 也识别为 MIT；
  - `SKILL.md` 的头部写的是 `license: Proprietary. LICENSE.txt has complete terms`，而仓库里没有 `LICENSE.txt`。
  - 我们按仓库的 MIT 许可处理，并且只借鉴方法、不复制任何文字。
- 用在：`academic-talk`（学术汇报）
- 借鉴的方法：先分清是讲论证还是面向外行的讲述（默认讲论证）；研究问题尽早出现；只读各页标题就能读懂整个论证；一页一个要点、一个结果一页；内容页正文很少；白底、全篇一种无衬线字体、不用装饰图标和整页背景图；借来的图和数据都标出处，最后有参考文献页；结果页图在左、解读在右。
- 没有迁移：依赖的 PPTX 技能和 PptxGenJS、markitdown 检查流程、`slide_patterns.md` 里的版式样例、附带的 PDF。

## thesis-defense-pptx-skill

- 仓库：https://github.com/zouchenzhen/thesis-defense-pptx-skill
- 许可：Apache-2.0（`licenses/thesis-defense-pptx-skill.LICENSE`，原文 https://github.com/zouchenzhen/thesis-defense-pptx-skill/blob/main/LICENSE；NOTICE 保存为 `licenses/thesis-defense-pptx-skill.NOTICE`，Copyright 2026 zouchenzhen）。仓库里的 `COMMERCIAL.md` 写明商业使用按 Apache-2.0，不另加限制。
- 用在：`thesis-defense`（论文答辩）
- 借鉴的方法：有论文原文时先读原文，不凭题目生成；只用论文里出现过的图或用户同意的图；用户给了学校模板时以模板为准；答辩必讲的研究问题和动机、方法、实验设置、基线和指标、主要结果、局限和后续工作不能缺；宁可删字分页，也不缩小字号。
- 没有迁移：PowerPoint COM 克隆模板页的脚本、导出图片和溢出检查脚本、文字扫描脚本、示例论文和模板。

## ppt-agent-skill

- 仓库：https://github.com/Akxan/ppt-agent-skill
- 许可：MIT（`licenses/ppt-agent-skill.LICENSE`，原文 https://github.com/Akxan/ppt-agent-skill/blob/main/LICENSE，Copyright (c) 2025 sunbigfly）
- 用在：`bento-grid`（便当网格）
- 借鉴的方法：由内容决定版面、每页用卡片承载内容；用卡片大小区分主次，避免所有卡片等大等高；卡片有 3 张以上时类型要多样，至少一张是数据卡片；页与页之间疏密有变化。
- 没有迁移：26 种风格的定义和风格画廊、7 种布局的坐标表、HTML 转 SVG 和 PPTX 的脚本、图表库、卡片动画和其他素材。

## 没有借鉴的

调研过但这一版没有借鉴的：AGPL-3.0 的 guizang-ppt-skill 和 dashi-ppt-skill、禁止商用的 jinba-consulting-pptx-skill、模板来自稻壳等渠道的 GordenPPTSkill；ppt-master、Anthropic 官方 pptx、frontend-slides、html-ppt-skill 这一版不改写（原因见 `docs/todolist-v0.3.2.md`）。
