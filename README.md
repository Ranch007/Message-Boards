# 博客评论标题同步

博客部署时把源提交写入 giscus-revision.txt。博客部署任务确认新版本上线后，使用专用部署密钥向 blog-published 分支推送通知。同步任务从 main 读取脚本和进度，并独立核对线上版本。无定时轮询。失败时可从 Actions 手动运行 Sync giscus titles。

脚本比较 revision.txt 和已上线版本的 Markdown 标题。只处理 content/post 与 content/page 中采用 YAML 的 index*.md，忽略草稿和关闭评论的页面。移动文件时依赖 Git 的重命名识别。请将标题与目录变更放在同一提交，避免同时大幅重写正文。

仅更新 Announcements 下由 giscus 创建且唯一匹配旧标题的讨论。标题同步不会更新讨论正文，不创建或删除讨论。重名和冲突会跳过并在 Actions 记录警告，此时需手动核对原讨论编号和标题。接口失败会保留旧版本，后续运行自动重试。不要手动重置 revision.txt 到不相关的提交。

Decode giscus discussion URLs 工作流监听新讨论创建事件（discussion: created）及手动触发，将 Announcements 下由 giscus 创建的讨论正文中的 URL 百分号编码（如中文路径 %E7%9C%8B...）解码为可读中文，同时保留原始可点击链接与末尾的 sha1 注释，无定时轮询。

工作流使用当前仓库自动签发的令牌。discussions: write 用于更新标题，contents: write 用于保存进度。博客仓库只通过公开地址读取，不执行其代码。通知密钥具有本仓库 Git 写权限，私钥保存在博客仓库 GISCUS_NOTIFY_KEY 中。

本地测试使用 Python 3.12，安装 PyYAML==6.0.3 后运行 python -B test_sync_discussions.py。测试使用临时 Git 仓库和模拟 API，不会写入线上讨论。
