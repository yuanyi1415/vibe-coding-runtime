# RUC Result 声明

> **发送者**：PM / Architect / Tester(设计) / Tech Writer → **接收者**：Runtime（submit_ruc_result）
> **触发时机**：设计/测试设计/交付类 RUC 完成后
> **注意**：只会 path 和哈希，不内嵌产物内容。

---

## 声明

```yaml
ruc_id: "<RU-xxx>"
ruc_kind: "design / test_design / delivery"
owner_role: "product-manager / architect / tester / technical-writer"
revision: <1>
evidence_path: "<产出物绝对路径>"
evidence_hash: "<sha256>"
submitted_at: "<time>"
```

## 产出摘要

| 项目 | 内容 |
|---|---|
| RUC 目标 | `<源自 RUC Contract>` |
| 交付物 | `<文件名>` |
| 交付物路径 | `<绝对路径>` |
| 是否含未决项 | `是 / 否` |

## 自检清单

- [ ] 产物路径与哈希已固定
- [ ] 产物引用均为绝对路径
- [ ] 未引用原始 RUC 合同外的推测内容

---

> 本声明由 Runtime 的 `submit_ruc_result` 登记。Lead 和下游通过产物路径读取实际内容。
