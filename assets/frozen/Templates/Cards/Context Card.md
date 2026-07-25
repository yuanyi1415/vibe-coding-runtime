# Context Card

> **制作者**：Lead（每 RUC 启动时自动生成）
> **防爆炸规则**：只引用来源的 heading 或 lines 范围，不复制全文。总量控制在 6k tokens 以内。

---

## 基础

| 字段 | 内容 |
|---|---|
| Card ID | `<CC-xxx>` |
| RUC ID | `<RU-xxx>` |
| Owner 角色 | `<backend / frontend / tester / ...>` |
| 写入范围 | `<绝对路径>` |

## 必需材料

| # | 来源 | 定位 | 用途 |
|---|---|---|---|
| 1 | `<path>` | `heading:<标题>` 或 `lines:<起>-<止>` | RUC 合同与验收标准 |
| 2 | `<path>` | `heading:<标题>` | 上游设计/架构结论 |
| 3 | `<path>` | `heading:<标题>` | 依赖 RUC 的 RUR/交付物 |

## 可选参考

| # | 来源 | 定位 | 用途 |
|---|---|---|---|
| 1 | `<path>` | `heading:<标题>` | 相关基准片段 |

## 验证命令

```bash
# 用于测试/验证的关键命令
<命令>
```

---

> 本卡由 Runtime 生成，路径：`<绝对路径>`，哈希：`<hash>`
