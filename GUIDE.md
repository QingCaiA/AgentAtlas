# AgentAtlas 进阶指南

跑完 `demo.py` 后，建议先在演示库里熟悉只读查询，再按预览与核实流程接入日常库。

## 核对演示库状态

在空演示库首次运行 `demo.py` 后，依次查看当前 `rev`、核对 `A-DEMO` 第一版原文，并查看可能为空的候选问题列表。

```bash
python -X utf8 atlas.py --home .local/demo query overview
python -X utf8 atlas.py --home .local/demo query source --id A-DEMO --rev 1
python -X utf8 atlas.py --home .local/demo query questions --id A-DEMO --compact
```

## 本地送审包

先预览研究记录和附件范围，再将选定快照的送审材料写入一个新文件。下面使用独立演示库，输出文件名不能与已有文件重复。

```bash
python -X utf8 atlas.py --home .local/demo query reviewpack --id A-DEMO --compact
python -X utf8 atlas.py --home .local/demo review-pack --id A-DEMO --out A-DEMO.zip
python -X utf8 atlas.py review-check A-DEMO.zip
```

`TRACE.md` 列出证据位置，`INVENTORY.md` 说明附件收录情况。先查缺件、歧义和版本差异，再对照原文件核验结论。压缩包可能含有原文和未公开材料，请留在本地。

`review-check` 支持第 2 版送审包，无需连接源库，也不会解包执行代码。返回 `PASS` 表示包内记录通过一致性检查，不能据此认证来源、确认所有依赖均已收录或判定证明正确。旧包请从对应快照重新导出。

## 复查候选与证明调用

```bash
python -X utf8 atlas.py --home .local/demo query agenda --mode active
python -X utf8 atlas.py --home .local/demo query proofpaths --mode effects --compact
```

候选查询可改用 `--mode review` 查看待复核项。证明调用查询中，`effects` 用于查看前提记录，`shared` 用于对照共同调用，`boundaries` 用于查看反例适用范围。查询结果取决于该版本已收录的材料，演示库中部分结果可以为空。

## 初始化并预览导入

日常库与演示目录彼此独立，导入过程只读取源库。接入日常库前先初始化，再从指定源库执行预览。

```bash
python -X utf8 atlas.py init
python -X utf8 atlas.py sync --source ../math-atlas/vault/research.db
```

预览输出会列出 `added`、`edited`、`removed`、`review_required`，并给出源库文件的 SHA-256 摘要 `incoming` 与本地版本 `rev`。

## 应用变更与核对记录

核实无误后，在同一条 `sync` 命令后追加 `--apply` 执行导入，也可同时加上 `--sha` 与 `--rev` 限定为刚才预览到的值。若结果包含修订或删除，必须先人工复核，确认允许接受时再额外加上 `--accept-revisions`。日常维护中可用下面命令核对本机事件记录，这一步只能检查记录完整性，无法验证数学真伪。

```bash
python -X utf8 atlas.py query verify
```

## 安全边界

请勿分享 `.local/`、导出的资料包或带临时凭证的工作台链接。高级 Lean 工具需要自备匹配的受信环境与源码，默认不会执行。

[返回首页](README.md)
