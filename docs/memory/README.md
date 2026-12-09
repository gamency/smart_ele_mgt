# memory/ — 过程审计线

> 每阶段 run 一条记录,append-only。阶段边界由 orchestrator 写入。
> 格式:`## YYYY-MM-DD · 阶段N · runID` + 参与 agent / 输入引用 / 输出引用 / 耗时 / token(粗粒度,token-meter)。

(尚无记录——V2 基建刚落地,首个 run 从阶段 5/7 开始记)
