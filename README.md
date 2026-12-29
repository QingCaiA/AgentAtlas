# AgentAtlas

AgentAtlas 把研究记录和当时的原文一起保存为本地快照。

摘录里只写了“集合 `A` 到自身的单射 `f` 一定是双射”。原文有没有写“有限”？回到当时的版本，就能核对这个关键条件。

## 在独立目录试读快照

示例只需 Python 3.11+ 标准库，本地运行，无需大模型账号、Lean，也无需先装 MathAtlas。克隆后进入项目目录。

```bash
git clone https://github.com/QingCaiA/AgentAtlas.git
cd AgentAtlas
```

运行演示，它把 `A-DEMO` 写入 `.local/demo`，和实际默认库目录互不干扰。

```bash
python -X utf8 demo.py
```

先看记录里的 `limits`，再读同一版本的原文。

```bash
python -X utf8 atlas.py --home .local/demo query study --id A-DEMO
python -X utf8 atlas.py --home .local/demo query source --id A-DEMO
```

原文第 3 行写明了有限性。第 5 行的非负整数后继函数 `n ↦ n+1` 只反驳去掉有限性后的断言。

打开本机只读工作台浏览快照，按 `Ctrl+C` 停止。

```bash
python -X utf8 atlas.py --home .local/demo serve --readonly --open
```

![AgentAtlas 只读工作台中的示例快照](docs/demo.png)

快照保留了当时的依据。导入记录或生成候选都不能证明数学结论。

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
