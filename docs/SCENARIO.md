# 公益骑行活动的适配踏板借用套件的操作演示

在工程根目录对新库运行 `python3 -m service --db state/demo.sqlite3 demo`。输出逐步列出结构化响应。使用 `python3 -m service actions` 获取其余操作，`recommend-pedal-kit` 是一个可单独调用的业务入口。按下表准备前置状态后，再执行该动作。

| 步骤 | 动作 | 核对字段或状态 |
| --- | --- | --- |
| 1 | `stage-pedal-supply` | `accepted`、`quarantined` |
| 2 | `open-pedal-supply` | `epoch`、`revision` |
| 3 | `inspect-depot-interfaces` | `epoch` |
| 4 | `recommend-pedal-kit` | `status`、`epoch`、`watermark` |
| 5 | `reserve-pedal-kit` | `active`、`commitment_id`、`epoch` |
| 6 | `post-stock-quarantine` | `watermark` |
| 7 | `inspect-pedal-reservation` | `review_required`、`impediments` |
| 8 | `reserve-pedal-kit` | HTTP 409 |
| 9 | `recommend-pedal-kit` | `status`、`watermark` |
| 10 | `release-pedal-reservation` | `active` |
| 11 | `post-stock-quarantine` | `watermark` |
| 12 | `recommend-pedal-kit` | `status`、`watermark` |
