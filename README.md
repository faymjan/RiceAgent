# Rice Agent · Knowledge-Enhanced Multi-Agent System

**From domain knowledge to controlled tool execution and traceable results.**  
**从领域知识到可控的专业工具执行与可追溯结果。**

Core Team Member · Agent & System Integration / 核心成员 · 智能体与系统集成

[Related Smart Rice platform / 关联数字稻田平台](https://shhrice.cn/)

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
