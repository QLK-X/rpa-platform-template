# DESIGN.md — UI 设计规范

> 本文档定义项目的视觉设计系统。所有 UI 代码必须遵循此规范，确保风格统一。
> 框架：PySide6 (Qt6) ｜ 风格：Linear / Notion 风格简约大气 ｜ 主题：浅色

---

## 1. 设计原则

- **克制**：不加多余装饰，每个元素都有存在的理由
- **层级清晰**：通过字号、灰度、间距区分信息层级，而非粗体和色块
- **一致性**：所有页面使用同一套间距、圆角、色彩体系
- **留白优先**：宁可多留白，不要塞满内容

---

## 2. 色彩系统

### 2.1 基础色（背景与文字）

| 变量名 | 色值 | 用途 |
|--------|------|------|
| `bg-primary` | `#FFFFFF` | 主内容区背景 |
| `bg-secondary` | `#F8F8F7` | 侧边栏、次级面板背景 |
| `bg-tertiary` | `#F0F0EE` | 输入框背景、hover 状态底色 |
| `bg-hover` | `#EBEBEA` | 列表项 hover 底色 |
| `text-primary` | `#1A1A1A` | 正文、标题 |
| `text-secondary` | `#6B6B6B` | 次要说明文字 |
| `text-tertiary` | `#9B9B9B` | 占位符、提示文字 |
| `border-default` | `#E5E5E3` | 默认边框、分割线 |
| `border-light` | `#F0F0EE` | 极淡边框 |

### 2.2 强调色（仅用于状态和交互反馈，克制使用）

| 变量名 | 色值 | 用途 |
|--------|------|------|
| `accent-blue` | `#2E75B6` | 主操作按钮、选中状态、链接 |
| `accent-blue-light` | `#E6F1FB` | 蓝色标签底色 |
| `accent-green` | `#1D9E75` | 成功状态 |
| `accent-green-light` | `#E1F5EE` | 成功标签底色 |
| `accent-amber` | `#BA7517` | 警告状态 |
| `accent-amber-light` | `#FAEEDA` | 警告标签底色 |
| `accent-red` | `#E24B4A` | 错误/危险状态 |
| `accent-red-light` | `#FCEBEB` | 错误标签底色 |

### 2.3 使用规则

- 整个界面以黑白灰为主，强调色面积不超过界面的 5%
- 强调色仅用于：主操作按钮、状态标签、选中态指示器、链接
- 禁止使用渐变色、霓虹色、高饱和背景色

---

## 3. 排版

### 3.1 字体

```python
# 系统字体栈，按平台自动回退
FONT_FAMILY = '-apple-system, "Segoe UI", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif'

# 等宽字体（用于代码、数据展示）
FONT_MONO = '"JetBrains Mono", "Cascadia Code", "SF Mono", "Consolas", monospace'
```

### 3.2 字号层级

| 层级 | 字号 | 字重 | 用途 |
|------|------|------|------|
| H1 页面标题 | 20px | 600 (SemiBold) | 页面主标题，每页仅一个 |
| H2 区域标题 | 16px | 600 | 区域/卡片标题 |
| H3 小标题 | 14px | 600 | 分组标题、表头 |
| Body 正文 | 14px | 400 (Regular) | 正文内容、列表项 |
| Caption 辅助 | 12px | 400 | 次要信息、时间戳、标签 |
| Tiny 微小 | 11px | 400 | 徽标计数、极次要提示 |

### 3.3 行高

- 标题：1.3
- 正文：1.6
- 紧凑列表项：1.4

---

## 4. 间距系统

使用 4px 为基础单位的间距体系：

| 名称 | 值 | 用途 |
|------|-----|------|
| `spacing-xs` | 4px | 图标与文字间距、紧凑元素内间距 |
| `spacing-sm` | 8px | 相关元素组内间距 |
| `spacing-md` | 12px | 列表项内边距、按钮内边距 |
| `spacing-lg` | 16px | 区域之间的间距 |
| `spacing-xl` | 24px | 大区块之间、页面内边距 |
| `spacing-2xl` | 32px | 页面顶部留白 |

### 间距原则

- 相关内容靠近（8-12px），无关内容拉远（16-24px）
- 侧边栏内边距：12px 水平，8px 垂直
- 主内容区内边距：24px
- 列表项垂直间距：2px（紧凑）或 4px（宽松）

---

## 5. 圆角

| 元素 | 圆角 |
|------|------|
| 按钮、输入框、下拉框 | 6px |
| 卡片、面板、弹窗 | 8px |
| 标签(Tag/Badge) | 4px |
| 头像、状态指示点 | 50%（圆形） |
| 窗口整体 | 10px（如果使用无边框窗口） |

---

## 6. 边框与分割

- **默认边框**：`1px solid #E5E5E3`
- **淡边框**：`1px solid #F0F0EE`（用于列表项之间）
- **分割线**：使用 `1px solid #E5E5E3`，不要用 2px 或更粗
- **阴影**：仅在弹窗和下拉菜单使用 → `0 4px 12px rgba(0, 0, 0, 0.08)`
- **禁止**：不使用浮雕、内阴影、发光效果

---

## 7. 布局结构

### 7.1 经典工具类布局

```
┌──────────────────────────────────────────────┐
│  标题栏 (如使用无边框窗口，32px 高)            │
├────────────┬─────────────────────────────────┤
│            │  页面标题 + 操作按钮              │
│  侧边栏     ├─────────────────────────────────┤
│  220px     │                                 │
│  固定宽度   │  主内容区                        │
│            │  （列表/表格/表单/详情）            │
│            │                                 │
│            ├─────────────────────────────────┤
│            │  底部状态栏 (可选)                 │
└────────────┴─────────────────────────────────┘
```

### 7.2 尺寸规范

| 元素 | 尺寸 |
|------|------|
| 侧边栏宽度 | 220px（固定） |
| 侧边栏导航项高度 | 32px |
| 顶部标题栏高度 | 48-52px |
| 底部状态栏高度 | 36px |
| 最小窗口尺寸 | 900 × 600px |
| 建议默认窗口 | 1200 × 800px |

---

## 8. QSS 样式模板

以下是核心组件的 QSS 代码，直接在项目中使用。

### 8.1 全局基础样式

```css
/* ========== 全局基础 ========== */
QWidget {
    font-family: -apple-system, "Segoe UI", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    color: #1A1A1A;
    background-color: #FFFFFF;
}

QMainWindow {
    background-color: #FFFFFF;
}
```

### 8.2 侧边栏

```css
/* ========== 侧边栏 ========== */
#Sidebar {
    background-color: #F8F8F7;
    border-right: 1px solid #E5E5E3;
    min-width: 220px;
    max-width: 220px;
}

#Sidebar QLabel#AppTitle {
    font-size: 15px;
    font-weight: 600;
    color: #1A1A1A;
    padding: 16px 16px 8px 16px;
}

#Sidebar QPushButton.NavItem {
    text-align: left;
    padding: 6px 12px;
    border: none;
    border-radius: 6px;
    background-color: transparent;
    color: #6B6B6B;
    font-size: 13px;
}

#Sidebar QPushButton.NavItem:hover {
    background-color: #EBEBEA;
    color: #1A1A1A;
}

#Sidebar QPushButton.NavItem[active="true"] {
    background-color: #FFFFFF;
    color: #1A1A1A;
    font-weight: 500;
    border: 1px solid #E5E5E3;
}

#Sidebar QLabel.SectionLabel {
    font-size: 11px;
    font-weight: 600;
    color: #9B9B9B;
    padding: 16px 16px 4px 16px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}
```

### 8.3 按钮

```css
/* ========== 主操作按钮 ========== */
QPushButton.Primary {
    background-color: #1A1A1A;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 16px;
    font-size: 13px;
    font-weight: 500;
    min-height: 32px;
}

QPushButton.Primary:hover {
    background-color: #333333;
}

QPushButton.Primary:pressed {
    background-color: #000000;
}

QPushButton.Primary:disabled {
    background-color: #E5E5E3;
    color: #9B9B9B;
}

/* ========== 次要按钮 ========== */
QPushButton.Secondary {
    background-color: transparent;
    color: #6B6B6B;
    border: 1px solid #E5E5E3;
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 13px;
    min-height: 32px;
}

QPushButton.Secondary:hover {
    background-color: #F8F8F7;
    color: #1A1A1A;
    border-color: #D0D0CE;
}

/* ========== 文字按钮（无边框） ========== */
QPushButton.Ghost {
    background-color: transparent;
    color: #6B6B6B;
    border: none;
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 13px;
}

QPushButton.Ghost:hover {
    background-color: #F0F0EE;
    color: #1A1A1A;
}

/* ========== 危险操作按钮 ========== */
QPushButton.Danger {
    background-color: transparent;
    color: #E24B4A;
    border: 1px solid #F09595;
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 13px;
    min-height: 32px;
}

QPushButton.Danger:hover {
    background-color: #FCEBEB;
}
```

### 8.4 输入框

```css
/* ========== 文本输入 ========== */
QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #FFFFFF;
    border: 1px solid #E5E5E3;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 14px;
    color: #1A1A1A;
    selection-background-color: #B5D4F4;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border-color: #2E75B6;
    outline: none;
}

QLineEdit:disabled {
    background-color: #F8F8F7;
    color: #9B9B9B;
}

QLineEdit[placeholderText] {
    color: #9B9B9B;
}

/* ========== 搜索框 ========== */
QLineEdit.SearchBox {
    background-color: #F0F0EE;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 6px 10px 6px 30px; /* 左侧留出搜索图标空间 */
    font-size: 13px;
    color: #1A1A1A;
}

QLineEdit.SearchBox:focus {
    background-color: #FFFFFF;
    border-color: #E5E5E3;
}
```

### 8.5 列表与表格

```css
/* ========== 列表视图 ========== */
QListView, QListWidget {
    background-color: transparent;
    border: none;
    outline: none;
    font-size: 14px;
}

QListView::item {
    padding: 8px 12px;
    border-bottom: 1px solid #F0F0EE;
    border-radius: 0;
}

QListView::item:hover {
    background-color: #F8F8F7;
}

QListView::item:selected {
    background-color: #E6F1FB;
    color: #1A1A1A;
}

/* ========== 表格 ========== */
QTableView, QTableWidget {
    background-color: #FFFFFF;
    border: 1px solid #E5E5E3;
    border-radius: 8px;
    gridline-color: #F0F0EE;
    font-size: 13px;
    selection-background-color: #E6F1FB;
    selection-color: #1A1A1A;
}

QHeaderView::section {
    background-color: #F8F8F7;
    border: none;
    border-bottom: 1px solid #E5E5E3;
    border-right: 1px solid #F0F0EE;
    padding: 8px 12px;
    font-size: 12px;
    font-weight: 600;
    color: #6B6B6B;
    text-transform: uppercase;
}
```

### 8.6 下拉框与复选框

```css
/* ========== 下拉框 ========== */
QComboBox {
    background-color: #FFFFFF;
    border: 1px solid #E5E5E3;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 13px;
    color: #1A1A1A;
    min-height: 32px;
}

QComboBox:hover {
    border-color: #D0D0CE;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    border: 1px solid #E5E5E3;
    border-radius: 6px;
    padding: 4px;
    selection-background-color: #F0F0EE;
    selection-color: #1A1A1A;
    outline: none;
}

/* ========== 复选框 ========== */
QCheckBox {
    font-size: 14px;
    color: #1A1A1A;
    spacing: 8px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1.5px solid #D0D0CE;
    border-radius: 4px;
    background-color: #FFFFFF;
}

QCheckBox::indicator:checked {
    background-color: #2E75B6;
    border-color: #2E75B6;
}

QCheckBox::indicator:hover {
    border-color: #9B9B9B;
}
```

### 8.7 滚动条

```css
/* ========== 滚动条 ========== */
QScrollBar:vertical {
    background-color: transparent;
    width: 8px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background-color: #D0D0CE;
    border-radius: 4px;
    min-height: 40px;
}

QScrollBar::handle:vertical:hover {
    background-color: #9B9B9B;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    height: 0;
    background: none;
    border: none;
}

QScrollBar:horizontal {
    background-color: transparent;
    height: 8px;
    margin: 0;
}

QScrollBar::handle:horizontal {
    background-color: #D0D0CE;
    border-radius: 4px;
    min-width: 40px;
}

QScrollBar::handle:horizontal:hover {
    background-color: #9B9B9B;
}

QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {
    width: 0;
    background: none;
    border: none;
}
```

### 8.8 标签页（Tab）

```css
/* ========== 标签页 ========== */
QTabWidget::pane {
    border: 1px solid #E5E5E3;
    border-top: none;
    border-radius: 0 0 8px 8px;
    background-color: #FFFFFF;
}

QTabBar::tab {
    background-color: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 16px;
    font-size: 13px;
    color: #6B6B6B;
}

QTabBar::tab:selected {
    color: #1A1A1A;
    font-weight: 500;
    border-bottom-color: #1A1A1A;
}

QTabBar::tab:hover:!selected {
    color: #1A1A1A;
}
```

### 8.9 弹窗 / 对话框

```css
/* ========== 对话框 ========== */
QDialog {
    background-color: #FFFFFF;
    border-radius: 8px;
}

/* ========== 工具提示 ========== */
QToolTip {
    background-color: #1A1A1A;
    color: #FFFFFF;
    border: none;
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 12px;
}

/* ========== 右键菜单 ========== */
QMenu {
    background-color: #FFFFFF;
    border: 1px solid #E5E5E3;
    border-radius: 8px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
    font-size: 13px;
    color: #1A1A1A;
}

QMenu::item:selected {
    background-color: #F0F0EE;
}

QMenu::separator {
    height: 1px;
    background-color: #F0F0EE;
    margin: 4px 8px;
}
```

### 8.10 进度条

**核心原则：百分比文字必须在进度条外部独立显示，严禁放在进度条内部。**

进度条高度仅 6px，无法容纳文字。百分比数字放在进度条上方右侧，与标签形成左右对称布局。

#### 布局结构（强制）

```
┌─ 标签（左）──────────────────── 百分比（右）─┐
│  任务进度                              35%   │
├──────────────────────────────────────────────┤
│  ████████████░░░░░░░░░░░░░░░  （6px 高度条） │
└──────────────────────────────────────────────┘
```

#### QSS 样式

```css
/* ========== 进度条 ========== */
QProgressBar {
    background-color: #F0F0EE;
    border: none;
    border-radius: 4px;
    height: 6px;
    text-align: center;
    font-size: 0; /* 隐藏内置百分比文字，改用外部 QLabel 显示 */
}

QProgressBar::chunk {
    background-color: #2E75B6;
    border-radius: 4px;
}

/* 进度条标签（左侧） */
QLabel.ProgressLabel {
    font-size: 12px;
    color: #6B6B6B;
}

/* 进度条百分比（右侧） */
QLabel.ProgressValue {
    font-size: 12px;
    font-weight: 600;
    color: #185FA5;
}
```

#### Python 实现参考

```python
def create_progress_section(self) -> QWidget:
    """创建进度条区域：标签 + 百分比 + 进度条，三者分离"""
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)

    # 第一行：标签（左） + 百分比（右）
    header = QHBoxLayout()
    self.progress_label = QLabel("任务进度")
    self.progress_label.setProperty("class", "ProgressLabel")

    self.progress_value = QLabel("0%")
    self.progress_value.setProperty("class", "ProgressValue")
    self.progress_value.setAlignment(Qt.AlignRight)

    header.addWidget(self.progress_label)
    header.addWidget(self.progress_value)
    layout.addLayout(header)

    # 第二行：进度条（纯色条，不显示文字）
    self.progress_bar = QProgressBar()
    self.progress_bar.setRange(0, 100)
    self.progress_bar.setValue(0)
    self.progress_bar.setTextVisible(False)  # 关键：禁用内置文字
    self.progress_bar.setFixedHeight(6)
    layout.addWidget(self.progress_bar)

    return container

def update_progress(self, value: int):
    """更新进度：同时更新进度条和外部百分比文字"""
    self.progress_bar.setValue(value)
    self.progress_value.setText(f"{value}%")
```

#### 禁止事项

- **禁止** `setTextVisible(True)` — 6px 高度无法显示文字，会被裁切
- **禁止**在 QProgressBar 内部叠加 QLabel 来显示百分比
- **禁止**使用红色/绿色填充整条进度条背景来表示状态（仅 chunk 颜色可变）
- 进度完成时 chunk 颜色可切换为 `accent-green`（`#1D9E75`），但不是必须的

---

## 9. 状态标签 (Tag / Badge)

状态标签使用圆角矩形，浅色底 + 同色系深色文字：

```python
# Python 工具函数
def create_status_tag(status: str) -> dict:
    """返回状态标签的样式配置"""
    styles = {
        "进行中": {"bg": "#E6F1FB", "text": "#185FA5", "label": "进行中"},
        "已完成": {"bg": "#E1F5EE", "text": "#0F6E56", "label": "已完成"},
        "待处理": {"bg": "#F0F0EE", "text": "#6B6B6B", "label": "待处理"},
        "紧急":   {"bg": "#FAEEDA", "text": "#854F0B", "label": "紧急"},
        "错误":   {"bg": "#FCEBEB", "text": "#A32D2D", "label": "错误"},
    }
    return styles.get(status, styles["待处理"])
```

对应 QSS：
```css
QLabel.TagBlue   { background: #E6F1FB; color: #185FA5; padding: 2px 8px; border-radius: 4px; font-size: 11px; }
QLabel.TagGreen  { background: #E1F5EE; color: #0F6E56; padding: 2px 8px; border-radius: 4px; font-size: 11px; }
QLabel.TagGray   { background: #F0F0EE; color: #6B6B6B; padding: 2px 8px; border-radius: 4px; font-size: 11px; }
QLabel.TagAmber  { background: #FAEEDA; color: #854F0B; padding: 2px 8px; border-radius: 4px; font-size: 11px; }
QLabel.TagRed    { background: #FCEBEB; color: #A32D2D; padding: 2px 8px; border-radius: 4px; font-size: 11px; }
```

---

## 10. 图标规范

- **风格**：线性图标（Outline），线宽 1.5px，与 Lucide / Feather 风格一致
- **尺寸**：16×16px（导航和列表项）、20×20px（工具栏）、24×24px（页面标题旁）
- **颜色**：默认 `#6B6B6B`，激活态 `#1A1A1A`
- **推荐图标库**：[Lucide Icons](https://lucide.dev/)，导出为 SVG 后通过 QIcon 使用
- **禁止**：彩色图标、填充图标（Filled）、emoji

---

## 11. 动效与交互

### 允许的动效

| 场景 | 动效 | 时长 |
|------|------|------|
| hover 背景色变化 | 渐变过渡 | 150ms |
| 面板展开/收起 | 高度渐变 | 200ms ease-out |
| 弹窗出现 | opacity 0→1 | 150ms |
| 页面切换 | 无动画，直接切换 | — |

### 禁止的动效

- 弹跳、抖动、旋转
- 页面切换滑动
- 元素飞入飞出
- 任何超过 300ms 的动画

---

## 12. 代码使用方式

### 12.1 加载全局样式表

```python
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

# 加载全局 QSS
stylesheet_path = Path(__file__).parent / "styles" / "global.qss"
app.setStyleSheet(stylesheet_path.read_text(encoding="utf-8"))
```

### 12.2 给组件设置类名

```python
# 使用 setProperty 设置 QSS 类名
button = QPushButton("新建任务")
button.setProperty("class", "Primary")  # 对应 QPushButton.Primary

label = QLabel("进行中")
label.setProperty("class", "TagBlue")   # 对应 QLabel.TagBlue

sidebar = QWidget()
sidebar.setObjectName("Sidebar")        # 对应 #Sidebar
```

### 12.3 项目文件结构建议

```
my_app/
├── DESIGN.md              ← 本文件（设计规范）
├── CLAUDE.md              ← Claude Code 项目指令
├── main.py                ← 应用入口
├── styles/
│   └── global.qss         ← 全局样式表（从本文档 §8 提取）
├── assets/
│   └── icons/             ← SVG 图标文件
├── ui/
│   ├── main_window.py     ← 主窗口
│   ├── sidebar.py         ← 侧边栏组件
│   └── components/        ← 可复用 UI 组件
└── core/                  ← 业务逻辑
```

---

## 13. 设计走查清单

每次新增或修改 UI 时，对照以下清单检查：

- [ ] 字号只使用规范中的 6 个层级（20/16/14/12/11px）
- [ ] 颜色只使用规范中定义的色值，无自定义颜色
- [ ] 圆角使用正确（按钮 6px、卡片 8px、标签 4px）
- [ ] 间距使用 4px 倍数（4/8/12/16/24/32）
- [ ] 边框粗细为 1px，颜色为 #E5E5E3 或 #F0F0EE
- [ ] 主操作按钮每个视图最多 1 个
- [ ] 强调色面积不超过 5%
- [ ] 无渐变、阴影（弹窗除外）、发光效果
- [ ] 图标使用线性风格，16px 尺寸
- [ ] 留白充足，内容不拥挤


## 14. UI选项的处理**：UI中的各个选项，需要确定必填和非必填选项，对未填必填项的提交进行提示。
### 视觉标记
- 必填字段标签前加红色 `*` 号（色值 #E24B4A）
- 选填字段标签文字本身注明"（可选）"或"（不填则...）"

### 提交校验
- 点击提交按钮时，按字段从上到下顺序逐项校验
- 任意必填项为空，弹出 `QMessageBox.warning` 提示并中断，不启动后台任务
- 禁止对必填项使用静默兜底（如 `or "默认值"`），应替换为校验弹框

### 判断标准
新增 UI 字段时，按以下标准决定是否必填：
- 缺失会导致后台任务直接报错 → 必填
- 有合理默认值且缺失不影响运行 → 选填
- 功能上不可或缺但技术上不报错 → 与用户确认后决定