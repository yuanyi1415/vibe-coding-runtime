# Context Snapshot

> Runtime 上下文快照。

```yaml
snapshot:

ruc:

task:

summary:

references:

context_card:
  path:
  content_hash:
  estimate_tokens:
  sources:
    # - path: /absolute/path
    #   locator: heading:<标题> | lines:<起>-<止>
    #   excerpt_hash:

created_at:
```

## 使用规则

创建：

Task 完成后；

Execution Plan 更新后；

长上下文切换前。

作用：

恢复上下文。

减少 Token。

禁止：

人工编辑。
