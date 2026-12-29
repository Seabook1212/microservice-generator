# Microservice Generator

面向异常检测与根因定位实验的微服务代码生成器。给定一份应用规格，目标是生成一套能够独立构建、部署到 Kubernetes、通过 API 验证的微服务系统。

**当前阶段为设计评审。** 仓库提供架构、配置与验收样例，尚未实现生成器、业务服务或部署流程。首版生成 Python / FastAPI 后端，保留独立的 API 网关，前端与浏览器测试后置。

## 从一个请求看系统

以下是 [下单规格](examples/checkout.yaml) 描述的运行关系。实线表示业务请求，虚线表示数据访问。

```mermaid
flowchart LR
    Client["API 测试或负载工具"] --> GW["Envoy 网关"]
    GW -->|"创建或查询订单"| O["orders"]
    GW -->|"查询商品"| C["catalog"]
    O -->|"并行查价格"| C
    O -->|"并行查库存"| I["inventory"]
    C -.-> Cache[("Redis")]
    C -.->|"未命中时读取"| DB[("PostgreSQL")]
    O -.->|"读写订单"| DB
    I -.->|"读取库存"| DB
```

客户端向网关提交 `POST /api/orders`，请求体为 `{"id":"A01","sku":"P01","quantity":2}`。订单服务并行获取价格、检查库存。样例商品单价 2500 分，库存 10 件，应写入一条订单并返回 201。换一个订单号并把数量改为 11，应返回 409 且不写订单。

## 如何调整应用

- **组合业务流程**　在 [checkout.yaml](examples/checkout.yaml) 中定义操作、调用顺序、参数映射、条件分支、数据库和缓存。网关只开放声明过的接口。
- **做拓扑对照**　对比 [chain.yaml](examples/chain.yaml) 和 [star.yaml](examples/star.yaml)。两份文件只改一个字段，同样的四项订单审核分别经过链式和星形调用。把 `serviceCount` 从 5 改为 3，规则总数保持不变。
- **验收生成结果**　[checkout-test.yaml](examples/checkout-test.yaml) 给出四个手写用例。除响应外，还核对追踪中的调用次数、缓存行为与数据库状态。
- **规划实验**　[checkout-run.yaml](examples/checkout-run.yaml) 描述一组正常与故障对照，复用同一应用构建和请求序列。

## 建议的第一步

先让生成器的 `POST /v1/plan` 能从下单规格推导出 **3 个服务、3 条网关路由、2 条服务间调用边、1 个数据库和 1 个缓存**。再用同一份结果生成可编辑源码、部署清单和 API 测试。生成器退出后，业务应用仍应独立运行。

[查看完整设计、接口契约、生成物目录和验收标准](docs/design.md)
