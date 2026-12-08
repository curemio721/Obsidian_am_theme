# Obsidian Typewriter Custom Snippets

基于 Obsidian **Typewriter** 主题的轻量 CSS 定制片段合集：

- `folder-colors.css`：左侧边栏文件夹整块分组配色（适配浅色/深色模式、紧凑子项缩进、修复选中态边界）。
- `default-font.css`：还原 Obsidian 默认系统字体（覆盖 Typewriter 自带的 iA Writer / JetBrains Mono）。
- `table.css`：修复桌面端表格被主题强行撑满 100% 宽度及未超宽出现多余横向滚动条的问题。
- `mobile-table.css`：将表格横向滚动和 `min-width: 100%` 限制在移动端（`body.is-mobile`），并保留单元格多行换行与缩进。

## 使用方法

将 `.css` 文件复制到你的 Obsidian 仓库 `.obsidian/snippets/` 目录下，然后在 **设置 → 外观 → CSS 代码片段** 中刷新并开启即可。
