# Git 问题解决记录

## 1. 两台电脑同步同一个分支时发生冲突

### 现象与原因

在 VS Code 点击 **同步更改（Sync Changes）** 后，本地分支和远端分支都已有对方还没有的提交。如果两边改了同一段代码或同一个依赖文件，Git 就可能要求手动处理冲突。IDEA 和 VS Code 都调用 Git，界面上的更新策略和冲突处理方式可能不同。

本项目的 `feature/langchain-version` 遇到过这种情况。两边各自修改了依赖，合并提交 `2855b03` 中的 `uv.lock` 出现重复和缺失条目。

### 日常流程

开始写代码前，从项目根目录检查工作区和分支。

```powershell
git status -sb
git pull --ff-only
```

`--ff-only` 只允许快进更新。本地和远端已经分叉时，它会报错并停下来，由你决定怎么处理。若要设置当前仓库的默认行为，可以执行 `git config --local pull.ff only`。

结束工作或换电脑前，检查并提交这次修改，再推送。换到另一台电脑时再执行 `git pull --ff-only`。如果暂时不想提交，先保留在原机器上，或使用单独的工作分支。未提交的改动不会随 `git push` 同步。

```powershell
git status -sb
git push
```

### 分叉后先看两边改了什么

```powershell
git fetch
git status -sb
git log --oneline --left-right "HEAD...@{u}"
```

`@{u}` 是当前分支所跟踪的远端分支。日志里的 `<` 表示只在本地的提交，`>` 表示只在远端的提交。上游还没设置时，先确认应跟踪哪个远端分支。

如果工作区干净，且本地独有的提交都还没分享出去，可以把它们接到远端最新提交之后。

```powershell
git rebase '@{u}'
```

如果发生冲突，在 VS Code 的源代码管理面板打开冲突文件，进入 **合并编辑器（Merge Editor）**。对照两边的修改，编辑最终结果并保存。在暂存之前用 `git diff --name-only --diff-filter=U` 查看哪些文件仍处于冲突状态。

```powershell
git add -- 要标记为已解决的文件
git rebase --continue
```

把命令里的文件名换成实际路径。如果还有下一组冲突，重复处理。这次变基需要取消时，用 `git rebase --abort`。如果团队选择合并策略，或已有其他人基于你的本地提交开展工作，先遵循团队的分支约定。对进行中的合并，解决冲突并暂存后用 `git merge --continue` 完成。

## 2. 合并后 `uv sync` 报锁文件解析错误

### 本次报错

```text
error: Failed to parse `uv.lock`
  Caused by: Dependency `sniffio` has missing `source` field but has more than one matching package
```

本次锁文件里有 9 个完全重复的包条目，包括两条同版本、同来源的 `sniffio 1.3.1`。去重后还发现 `deepagents` 引用的 `langchain-anthropic` 和 `langchain-google-genai` 缺少对应的包条目。报错首先出现在 `sniffio`，给该引用补一个 `source` 无法修好整棵依赖树。

### 先核对依赖声明

`pyproject.toml` 声明项目直接依赖和版本范围。`uv.lock` 记录 `uv` 解析出的具体版本及其依赖关系。先确认 `pyproject.toml` 里保留了两边需要的依赖，然后根据锁文件状态选一条路径。

#### A. 锁文件还能解析

```powershell
uv lock
uv sync --locked
```

`uv lock` 会按当前声明重新校验锁文件，并尽量复用已有版本。

#### B. 锁文件已损坏，有一份已知完整的历史版本

```powershell
git log --oneline -- uv.lock
$knownGood = 'f3944cd'
git restore --source=$knownGood --worktree -- uv.lock
uv lock
uv sync --locked
```

`f3944cd` 是本次用过的历史提交。以后排查时换成当次合并前确认完整的提交。`git restore` 会覆盖工作区里的 `uv.lock`，有需要保留的内容时先备份。此命令的路径限定为 `uv.lock`，当前的 `pyproject.toml` 继续作为重新解析的依据。

#### C. 锁文件已损坏，从头生成

```powershell
$backup = "uv.lock.$(Get-Date -Format 'yyyyMMdd-HHmmss').bak"
Move-Item -LiteralPath .\uv.lock -Destination $backup
uv lock
uv sync --locked
```

从头解析可能选择版本范围内更新的依赖，所以要检查锁文件差异，并运行受影响的示例或测试。备份文件留在 Git 之外。

### 收尾检查

```powershell
git status -sb
git diff HEAD -- pyproject.toml uv.lock
```

确认 `uv sync --locked` 成功后，暂存修好的文件。若仍在合并或变基中，按第 1 节对应的命令继续。调整依赖时，把 `pyproject.toml` 和相应的 `uv.lock` 更新一起提交。本次修复后已验证原始的 `uv sync` 命令成功，LangChain、Deep Agents 和 FastAPI 应用入口也能正常导入。
