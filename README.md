# AgentAtlas

AgentAtlas 为研究记录保存本地版本快照。每个版本都可以回查当时的记录和原文，便于核对结论的适用范围、查阅修订历史和追溯引用依据。

## 数据来源与版本管理

[MathAtlas](https://github.com/QingCaiA/math-atlas) 负责登记和检索研究资料。需要保留多次修订的记录时，AgentAtlas 从该资料库单向导入数据，不改写源库。

- 导入前可预览新增、修订和删除的记录。涉及修订或删除时需先复核。
- 导入后可按研究编号和版本查询原文，或通过本机只读工作台浏览快照。
- 事件日志用于核对记录的完整性。数学结论仍需根据原文和证明单独核验。
- 可按研究编号查看主张、证据位置和附件范围，生成本地送审包。离线检查会核对包内清单、文件摘要和行号。

[导入与版本查询指南](GUIDE.md)

## 快速开始

独立演示需要 Python 3.11 或更高版本，只使用标准库，无需安装 MathAtlas、Lean 或登录大模型服务。

```bash
git clone https://github.com/QingCaiA/AgentAtlas.git
cd AgentAtlas
```

以下命令将演示记录 `A-DEMO` 写入 `.local/demo`，与默认库隔离。

```bash
python -X utf8 demo.py
```

按编号查询记录和同一版本的原文。

```bash
python -X utf8 atlas.py --home .local/demo query study --id A-DEMO
python -X utf8 atlas.py --home .local/demo query source --id A-DEMO
python -X utf8 atlas.py --home .local/demo query reviewpack --id A-DEMO --compact
```

演示记录讨论有限集合到自身的单射必为双射。原文第 3 行明确了集合的有限性，与 `limits` 字段对应。第 5 行的反例只针对去掉有限性后的断言。

第三条命令预览送审材料，不写出压缩包。导出和离线检查见[送审包指南](GUIDE.md#本地送审包)。

打开本机只读工作台浏览快照，按 `Ctrl+C` 停止。

```bash
python -X utf8 atlas.py --home .local/demo serve --readonly --open
```

![AgentAtlas 只读工作台中的示例快照](docs/demo.png)

## 接入 MathAtlas 本地库

如果两个仓库放在同一父目录下，且已有 `../math-atlas/vault/research.db`，先建默认库，再预览待导入内容。默认库与 `.local/demo` 不同，后续查询去掉 `--home .local/demo`。

```bash
python -X utf8 atlas.py init
python -X utf8 atlas.py sync
```

遇到修订或删除，先按[进阶用法](GUIDE.md)复核。首次导入确认无误后，再执行下面的命令。同步只单向读取，不会回写 MathAtlas。`.local/` 属于私有数据，请勿上传。

```bash
python -X utf8 atlas.py sync --apply
```

本地建档检索可看 [MathAtlas](https://github.com/QingCaiA/math-atlas)，符号条件试算可看 [MathModules](https://github.com/QingCaiA/MathModules)。
