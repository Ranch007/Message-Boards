# 博客评论标题同步

博客部署时把源提交写入 giscus-revision.txt。此仓库每十分钟检查一次，另可从 Actions 手动运行 Sync giscus titles。定时任务可能排队。无需个人访问令牌。

脚本比较 revision.txt 和已上线版本的 Markdown 标题。只处理 content/post 与 content/page 中采用 YAML 的 index*.md，忽略草稿和关闭评论的页面。移动文件时依赖 Git 的重命名识别。请将标题与目录变更放在同一提交，避免同时大幅重写正文。

仅更新 Announcements 下由 giscus 创建且唯一匹配旧标题的讨论。不会更新讨论正文，不创建或删除讨论。重名和冲突会跳过并在 Actions 记录警告，此时需手动核对原讨论编号和标题。接口失败会保留旧版本，后续运行自动重试。不要手动重置 revision.txt 到不相关的提交。

工作流使用当前仓库自动签发的令牌。discussions: write 用于更新标题，contents: write 用于保存进度。博客仓库只通过公开地址读取，不执行其代码。公开仓库长期无活动时 GitHub 可能暂停定时任务，可在 Actions 中重新启用。

本地测试使用 Python 3.12，安装 PyYAML==6.0.3 后运行 python -B test_sync_discussions.py。测试使用临时 Git 仓库和模拟 API，不会写入线上讨论。
