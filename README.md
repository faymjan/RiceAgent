# Rice Agent · Knowledge-Enhanced Multi-Agent System

**From domain knowledge to controlled tool execution and traceable results.**  
**从领域知识到可控的专业工具执行与可追溯结果。**

Core Team Member · Agent & System Integration / 核心成员 · 智能体与系统集成

[Related Smart Rice platform / 关联数字稻田平台](https://shhrice.cn/)

[![Stars](https://img.shields.io/github/stars/faymjan/rice-agent-public?style=for-the-badge)](https://github.com/faymjan/rice-agent-public/stargazers) [![Forks](https://img.shields.io/github/forks/faymjan/rice-agent-public?style=for-the-badge)](https://github.com/faymjan/rice-agent-public/network/members) [![Issues](https://img.shields.io/github/issues/faymjan/rice-agent-public?style=for-the-badge)](https://github.com/faymjan/rice-agent-public/issues) [![PRs](https://img.shields.io/github/issues-pr/faymjan/rice-agent-public?style=for-the-badge)](https://github.com/faymjan/rice-agent-public/pulls) ![License: see repo](https://img.shields.io/badge/license-see%20repo-lightgrey?style=for-the-badge)

> **For developers | 面向开发者**：一个具体的「Agent 工程化」参考——JSON Schema 工具契约、意图路由、RAG 证据校验、任务生命周期与结果追溯，超越玩具级 Demo。
> A concrete agent-engineering reference: JSON Schema tool contracts, intent routing, RAG with evidence checks, task lifecycle and result provenance — beyond toy demos.

## Project overview | 项目概览

Rice Agent explores how domain-specific knowledge retrieval, large language models, agent workflows, and professional algorithm services can be combined for smart rice production. The focus is not just conversational answers, but structured task execution and evidence-aware result delivery.

Rice Agent 面向水稻智慧生产，将领域知识检索、智能体编排与专业算法服务组织为可执行的业务流程，关注结构化任务接入、执行状态、结果追溯与证据约束。

## Core capabilities | 核心能力

- Domain knowledge retrieval and RAG / 领域知识检索与 RAG
- Intent routing and registered tool invocation / 意图路由与注册工具调用
- JSON Schema tool contracts and input validation / 工具契约与输入校验
- Algorithm-task submission, lifecycle management and result ingestion / 算法任务提交、生命周期及结果接入
- Result provenance, evidence checks and controlled failure handling / 结果来源、证据校验与异常处理

## Architecture | 架构概览

```mermaid
flowchart TD
    U[User] --> FE[Vue frontend]
    FE --> BE[FastAPI application]
    BE --> D[Agent decision and routing]
    D --> K[Domain knowledge retrieval]
    D --> T[Tool contract and eligibility]
    T --> A[Professional algorithm services]
    A --> R[Task results and artifacts]
    K --> V[Evidence and response validation]
    R --> V
    V --> FE
```

**Stack:** Python · FastAPI · Vue 3 · Vite · TypeScript · Milvus / RAG · JSON Schema · Algorithm services

## My role | 本人贡献

I worked on translating business scenarios into agent workflows, defining structured tool contracts, organizing input validation and task states, handling cancellation and exceptions, and coordinating cross-module integration and validation.

我参与业务场景与 Agent 工作流拆解、JSON Schema 工具契约设计、输入校验与任务状态规则、取消与异常处理、结果追溯及跨模块联调验证。将 AI 能力与实际业务对象、专业算法和工程验收要求相结合。

## Engineering & validation | 工程与验证

The project documents backend/frontend testing workflows, authentication-contract checks, and product-level tool audits. Verification records are scoped to the tested environments and modules.

项目包含前后端测试流程、认证契约校验及工具审计记录。测试结论以对应环境和模块为准，不将局部测试等同于完整生产链路验收。

## Ecosystem | 系统协同

Rice Agent focuses on knowledge and agent orchestration; Smart Rice focuses on business workflows and GIS; Rice Algorithms provides professional algorithm services. / 三者分别承担知识与智能体编排、业务与 GIS 应用、专业算法服务职责。


---

## About this snapshot | 关于本快照

- **Source commit / 来源提交**: `0161c49f94d56363e71bde12aed592b6598e6379`
- **Source note / 来源说明**: 与 origin/main 及远端 HEAD 一致（0161c49）。
- **Type / 类型**: 独立脱敏源码快照（de-identified source snapshot），不含原仓 Git 历史、refs、Actions 或发布资产。原研发仓保持 Private。
- **Removed / 已剔除**: 真实环境文件（`.env`）、知识库原始 PDF/TIF、向量数据、真实业务/用户数据、内部截图、运维日志与受限科研资产。保留少量 UI 图标/背景素材（非数据）。
- **Scope / 范围**: 展示本人在系统集成、流程编排、工具契约、结果验证与算法服务规范化中的个人贡献；研究相关指标仅代表特定条件下的可复现记录，不代表科学有效性或生产农艺处方。
- **IP notice / 权属说明**: 源码公开由仓库所有者本人授权用于求职作品集展示；如涉及学校、导师或项目合作方的权属/专利约定，由作者自行确认并承担相应责任。

This snapshot is a portfolio showcase, not a production deployment source. / 本快照用于求职展示，不作为生产部署来源。

## Why this project matters / 值得关注的原因

- **Tool contracts / 工具契约**：以 JSON Schema 定义工具输入输出，把「模型说了什么」转成「系统可执行、可校验的任务」。
- **Controlled execution / 受控执行**：覆盖任务提交、状态流转、取消与异常处理、结果来源校验，展示 Agent 落地时的工程边界。
- **Ecosystem design / 生态分工**：与 Smart Rice（业务/GIS）、Rice Algorithms（算法服务）协同，体现知识与编排层的职责划分。

## Screenshots & live demo / 界面与在线演示

> This is a **de-identified source snapshot**. It intentionally contains no screenshots with real business/user data, and none are fabricated here. The architecture is illustrated by the Mermaid diagram above; use the live entry to see the real product UI.
> 本仓库是**脱敏源码快照**，按合规要求不含含真实业务/用户数据的截图，也不在此伪造演示画面。架构见上方 Mermaid 图，真实界面请通过在线入口查看。

- **Related live platform / 关联在线平台**: https://shhrice.cn/
- **Run locally / 本地运行**: see *Quick start* above; use only the included synthetic samples / 仅使用内置合成样例。

## Contributing / 贡献指南

Contributions and discussions are welcome:

- **Issues**: report a reproducible bug, ask a question, or propose an improvement. Please do **not** paste real credentials, personal data, or restricted research assets. / 提交可复现的问题、提问或改进建议；请勿粘贴真实凭据、个人信息或受限科研资产。
- **Forks**: fork freely for learning, adaptation, or experiments. This is the most welcome form of reuse. / 欢迎自由 Fork 用于学习、改造与实验。
- **Pull requests**: small, focused fixes to this snapshot are welcome. Keep changes consistent with the de-identified scope. / 欢迎针对本快照的小型、聚焦修复，保持脱敏范围一致。
- Related original research repositories remain **private** with full history; they are not part of this snapshot. / 原始科研仓保持完整历史与私有状态，不在本快照范围内。

## Support this project / 支持项目

If this project helps you, please **⭐ Star** the repo and consider forking it for your own experiments. Stars and issues are the main signal that keeps this project maintained — no fake engagement is used or requested. / 如果本项目对你有帮助，欢迎 **⭐ Star** 并 Fork 用于自己的实践；Star 与 Issue 是维持项目维护的主要信号，本项目不使用也不要求任何虚假互动。

## License / 许可

No open-source license is granted for this snapshot. Source is published as a portfolio showcase; research/third-party rights must be confirmed by the author. See *About this snapshot*.
中文：本快照未授予开源许可证，仅用于作品集展示；再使用需作者许可，第三方/科研成果权属由作者自行确认。

---

*Bilingual README · Maintained by [@faymjan](https://github.com/faymjan) · Star ⭐ if useful*
