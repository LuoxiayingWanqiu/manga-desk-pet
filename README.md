# 漫画桌宠 · 电脑端

把高松灯 / 凑企鹅的漫画桌宠从鸿蒙移植到 Windows。原来的手机端页面、对话、剧情、书签、性格、存档和桌面卡片全部保留；鸿蒙的「桌面卡片」在电脑上换成了真正的透明置顶桌宠窗口。

当前版本是一个 **Electron + 原生 HTML/CSS/JS** 应用，没有构建步骤。

## 运行

环境：Windows 10/11、Node.js 22.12+、npm。

```powershell
npm install
npm start
```

只改布局或逻辑时不需要打包：改 `renderer/` 或 `src/` 后重新 `npm start` 即可。

`npm install` 默认会从 GitHub 下载 Electron。如果下载慢，可以先把镜像指到国内：

```powershell
$env:ELECTRON_MIRROR = "https://npmmirror.com/mirrors/electron/"
npm install
```

## 它是什么

- **漫画页**：一格是你（点一下就能说话），一格是她（表情、回复气泡、选项），底部是旁白、内心与标题图。
- **小人页**：企鹅形态、逐字出现的回复、可以戳她或点背景触发不同反应动作。
- **书签页**：五张书签卡，展开后可以跳到对应的一轮对话。
- **我的页**：昵称、学校、生日；资料只留在本机，用来让她记住你。
- **桌面宠物**：一个无边框、透明、置顶、不占任务栏的小窗口。它就显示在桌面上，会跟着对话换表情、换台词、换选项。
- **系统托盘**：主界面关掉后仍留在托盘；可以从托盘显示/隐藏桌宠、切换形象、退出。

## 桌面上怎么用

- 按住桌宠拖动可以移动它，位置会记住。
- 单击气泡：打开主界面的输入框，准备说话。
- 单击三个选项之一：直接用这一句发起一轮对话（不需要先打开主界面）。
- 小人形象下戳企鹅：会按次数触发踢、哭、飞踢等反应；点背景也有摇摆、后仰等反应。
- 右键桌宠：打开主界面、切换漫画/小人形象、隐藏桌宠、退出。
- 托盘图标同样提供这些菜单。

主界面继续使用原来的操作：

- 点「你」的格子进入编辑，`Enter` 发送，`Esc` 取消。
- 顶部「小人 / 书签 / 我的」切换页面；书签页点卡片跳到某一轮；右上角 ♪ 开关背景音乐。
- 漫画页靠右的圆形 `›` 回到最新一轮；最新一轮左右滑动可以翻看历史。历史页里不能直接说话。
- 打开菜单 → 设置：选服务商、填 API Key、改模型/接口地址/温度；也可以换她的性格、查看剧情进度、管理五条性格和过往经历。

## AI 配置

在「菜单 → 设置」里填写。内置服务商预设：

| 服务商 | 接口地址 | 模型 |
| --- | --- | --- |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` |
| 本地 Ollama | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` |

- 没填 API Key 也能聊：会使用内置的本地台词和表情，不会发起网络请求。
- API Key 保存在应用私有目录的 `api_key.txt` 里，不会写进仓库或 `store.json`；在设置里清空 Key 保存即删除。
- 对话请求走 OpenAI 兼容的 `/chat/completions`，超时 60 秒。
- 温度默认 `0.85`，最大回复 token 默认 `360`。

## 数据存在哪

Windows 上默认位于：

```text
%APPDATA%\manga-desk-pet\
├─ ui.json              桌宠可见性、位置
└─ data\
   ├─ store.json        对话、记忆、书签、性格、剧情进度、个人资料、设置（不含 Key）
   └─ api_key.txt       API Key（单独存放）
```

`store.json` 最多保留 120 条消息、60 条记忆；书签与性格各有 5 个槽位。清空对话会同时清空书签、记忆和剧情进度，但保留 API 配置、性格与个人资料。

## 目录

```text
main.js                  Electron 主进程：主窗口、桌宠窗口、托盘、IPC
preload.js               安全桥：把有限的接口暴露给页面
src/
  model.js               配色、服务商预设、默认配置等常量
  generated.js           从鸿蒙端移植的完整人格文本与 26 段剧情
  core.js                表情/企鹅标签解析、选项提取、本地台词、剧情推进
  store.js               本地持久化（store.json + api_key.txt）
  ai.js                  OpenAI 兼容 Chat Completions 请求
  chat.js                发送、排队、解析回复、补全选项的聊天引擎
renderer/
  index.html/styles.css  主界面：漫画/小人/书签/我的、设置等弹层
  renderer.js            主界面逻辑、翻页、打字、拖动、音效
  pet.html/pet.css/pet.js 透明桌宠窗口
assets/
  media/                 角色、表情、企鹅、书签、标题图与反应 GIF
  sfx/                   音效
  bgm/                   两首循环背景音乐
```

## 与鸿蒙版的对应关系

| 鸿蒙端 | 电脑端 |
| --- | --- |
| 主应用页面（漫画 / 小人 / 书签 / 我的） | 主窗口内同样的四个页面 |
| 桌面卡片（`PetCard`） | 独立透明置顶桌宠窗口 |
| 卡片上的模式/选项点击、模式切换 | 桌宠窗口内直接支持 |
| 卡片与主应用之间的 `pending_exchange` 桥 | 主进程里共享同一份 `PetStore` / `ChatEngine`，通过广播实时同步 |
| 全局悬浮受限、只能放卡片 | Windows 下直接使用置顶透明窗口 |

桌面卡片原来的「添加到桌面」被替换为显示/隐藏桌宠；卡片事件里「防社死」仍然保留：在菜单里打开后，快速双击页面底部标题两次，会静音、隐藏窗口并退出应用。

## 致谢

角色、表情、企鹅、剧情文本与界面设计来自 `manga-desk-pet-harmony`。本仓库是它的 Windows Electron 移植版。
