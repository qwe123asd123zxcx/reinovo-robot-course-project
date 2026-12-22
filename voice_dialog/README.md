# 元宝机器人中文语音对话系统（voice_dialog）

在 REINOVO 元宝机器人上实现的中文人机对话系统，与 `robot_face_recognition/` 并列放在
`~/桌面/实验项目/` 下。系统复用机器人已有的语音唤醒、AIUI 语音识别、语音合成和导航能力，
新增中文意图理解、自然语言回复、当前位置查询、地点导航和服务项目介绍。

## 功能

- **中文语音交互**：麦克风录音 → 唤醒词“元宝” → 中文语音识别 → 回复语音合成。
- **唤醒**：使用机器人自带的 `/awake` 离线唤醒服务，唤醒词“元宝”；唤醒后 15 秒内可连续追问。
- **意图理解**：规则 + 同义词 + 上下文，支持：
  - 查询当前位置：“你在哪”“当前位置”“这是哪里”
  - 导航：“导航到前门”“带我去洗手间”“前门怎么走”“取消导航”
  - 服务查询：“有什么服务”“介绍一下人脸识别”“导览讲解收费吗”
  - 地点介绍：“前门在哪”“后门呢”“远吗”
  - 模式切换：“切换模式”“导航模式”“控制模式”“闲聊模式”
  - 底盘控制：“前进”“后退”“左转”“右转”“停下”
  - 状态/时间/闲聊：“电量还有多少”“现在几点”“你好”“今天天气怎么样”
- **自然语言回复**：地点、导航、服务等用多套中文模板生成，避免机械重复；开放闲聊使用
  AIUI 云端语义回答，回答不通顺时回退到本地话术。
- **导航与定位**：读取 `move_base` 动作服务器和 `/amcl_pose`，支持发送导航目标、取消导航、
  到达播报；没有导航时明确提示，而不是假装成功。
- **底盘状态**：订阅 `/car_data` 读取电压、温度、湿度（有底盘节点时）。
- **文本测试模式**：没有麦克风也可以键盘输入测试 NLU/NLG。

## 目录结构

```
voice_dialog/
├── scripts/
│   ├── dialog_node.py     # 主节点：录音、ASR、NLU、导航、NLG、TTS
│   ├── dialog_nlu.py      # 中文意图理解（可离线测试）
│   ├── dialog_nlg.py      # 中文自然语言生成
│   ├── audio_io.py        # arecord 录音 + 能量 VAD
│   ├── test_dialog.py     # NLU/NLG 离线测试
│   ├── env.sh             # ROS 环境
│   ├── start_mapping.sh   # 启动建图
│   ├── save_map.sh        # 保存地图并设为项目当前地图
│   ├── start_navigation.sh# 用项目地图启动导航
│   ├── set_initial_pose.sh# 设置初始位姿
│   ├── annotate_place.sh  # 标注地点
│   ├── start_teleop_keyboard.sh  # 键盘遥控（手柄备用）
│   └── test_joystick.sh   # 检查手柄轴/按键
├── config/
│   ├── positions.yaml     # 可导航地点、别名、坐标、介绍
│   └── services.yaml      # 服务项目、别名、介绍、收费
├── maps/                  # 建图脚本保存的 pgm/yaml，active_map.yaml 为当前地图
├── launch/
│   └── voice_dialog.launch
├── package.xml
├── CMakeLists.txt
├── run_dialog.sh          # 语音对话一键启动（推荐）
└── README.md
```

## 运行环境

- Ubuntu 16.04 + ROS Kinetic，Python 2.7
- 机器人已有工作区 `~/bobac2_ws `（目录名结尾带空格）及语音包：
  `awake`、`ifly_package`、`speech_synthesis`、`voice_msgs`
- 麦克风：Astra Pro USB Audio；扬声器：PCH 模拟输出
- Python 包：`rospy`、`PyYAML`、`actionlib`、`move_base_msgs`、`bobac2_msgs`
- AIUI 识别和 TTS 使用机器人原有的讯飞 appid（请在本机环境配置），需要机器人能访问讯飞服务

## 快速开始

```bash
cd ~/桌面/实验项目/voice_dialog
./run_dialog.sh
```

`run_dialog.sh` 会自动：

1. 修正带空格的工作区路径和动态库路径；
2. 把 PulseAudio 默认输入设为 Astra 麦克风、默认输出设为 PCH 扬声器；
3. 如果没有 roscore，则启动 roscore；
4. 如果没有 `/awake`、`/aiui`、`/tts` 服务，则分别启动 `awake`、AIUI、TTS；
5. 启动对话节点。

启动后先说 **“元宝”** 唤醒，然后说指令，例如：

```
元宝
导航到前门
你现在在哪里
有什么服务
介绍一下导览讲解
切换模式
导航模式
前进
取消导航
再见
```

也可以在唤醒后 15 秒内连续对话，不必每句都叫“元宝”。

### 需要导航/定位时

另开终端启动导航（会同时启动底盘、雷达、地图、AMCL、move_base）：

```bash
source /opt/ros/kinetic/setup.bash
source "$HOME/bobac2_ws /devel/setup.bash"
export ROS_PACKAGE_PATH="$HOME/bobac2_ws /src:$ROS_PACKAGE_PATH"
roslaunch bobac2_navigation bobac2_nav_2d.launch
```

只测试底盘控制时，启动：

```bash
roslaunch bobac2_base bobac2_base.launch
```

> 注意：工作区目录名结尾有一个空格，直接 `source ~/bobac2_ws/devel/setup.bash` 会找不到；
> 请使用上面的带引号写法，或直接用 `run_dialog.sh`。

## 文本 / 离线测试

没有麦克风时：

```bash
cd ~/桌面/实验项目/voice_dialog
./run_dialog.sh --text --no-speak
```

输入中文句子即可查看意图和回复，输入“退出”结束。

不启动 ROS，仅测试语义理解：

```bash
python scripts/test_dialog.py
```

## 建图、标注地点、设置起始位置

脚本都在 `scripts/` 下，已带好 ROS 环境，可直接运行。

### 1. 建图

先确认没有导航/建图在运行，然后：

```bash
cd ~/桌面/实验项目/voice_dialog/scripts
./start_mapping.sh gmapping
```

会用底盘、雷达、手柄、gmapping 和 RViz。用手柄遥控机器人走完场地，
建图完成后按 Ctrl+C 结束建图进程。

手柄控制方式：
- 左摇杆上下：前进 / 后退
- 右摇杆左右：左转 / 右转

如果启动时看到：

```
Couldn't open joystick force feedback!
```

这是 Xbox 手柄不支持力反馈的提示，**不影响遥控**，可以忽略。如果摇杆没有反应，
先在另一个终端运行 `./test_joystick.sh`，拨动摇杆观察 Axes 是否变化；没有手柄时可用
键盘遥控：

```bash
./start_teleop_keyboard.sh
```

键盘按键：`i` 前进、`,` 后退、`j` 左转、`l` 右转、`k` 停止。

### 2. 保存地图

另开一个终端：

```bash
cd ~/桌面/实验项目/voice_dialog/scripts
./save_map.sh lab_map
```

- 地图保存到 `voice_dialog/maps/lab_map.pgm` 和 `lab_map.yaml`；
- 同时复制为 `maps/active_map.yaml`，**项目导航只使用这张地图**；
- 地图名建议用英文/数字。

### 3. 用项目地图启动导航

```bash
./start_navigation.sh
```

只会加载 `maps/active_map.yaml`，启动底盘、雷达、map_server、AMCL、move_base 和 RViz。
脚本内部会生成 `~/.ros/voice_dialog/nav_my_map.launch`，避免中文项目路径导致
`roslaunch` 包搜索报错。现有的 `bobac2_nav_2d.launch` 默认加载 `demo.yaml`，
不要用它来测试新建的地图。

### 4. 设置机器人起始位置

在 RViz 中用 **2D Pose Estimate**，或运行：

```bash
./set_initial_pose.sh --x -3.328 --y 5.905 --yaw-deg 32.5
```

参数是地图坐标系下的 `x, y` 和朝向。发布后请在 RViz 中确认激光与地图对齐。
新地图的起点坐标需要重新确定，不能直接套用旧地图的数值。

### 5. 在当前地图上标注地点

把机器人开到目标位置，然后：

```bash
./annotate_place.sh --name 会议室 --aliases 会议室,会议间 --desc "这里是会议室"
```

脚本会自动读取当前地图位姿，把地点写入 `config/positions.yaml`；
也可以不带参数，按提示交互输入。未启动定位时会提示先启动建图或导航。

标注完成后重启 `../run_dialog.sh` 即可使用新地点。

> 建图和导航不要同时运行；建图结束后先保存地图，再启动导航。新地图建立后，
> 原来的地点坐标会失效，需要重新标注。

## 配置

- `config/positions.yaml`：地点名、用户可能说的别名、地图坐标、朝向、介绍语。
  默认地点来自机器人当前地图：起点、红绿灯、前门、后门、洗手台。
- `config/services.yaml`：服务项目、别名、介绍、收费、使用方式。

修改 YAML 后不需要重新编译，重启节点即可生效。

## 主要实现说明

### 语音链路

```
麦克风 (arecord + 能量VAD)
   → /awake 唤醒检测（“元宝”）
   → /aiui 中文识别 + 云端闲聊语义
   → 本地 NLU 意图理解
   → 导航 / 底盘 / 位置 / 服务 / 闲聊处理
   → 本地 NLG 或 AIUI 回答
   → /tts 合成 → aplay 播放
```

说明：AIUI 在识别时可能把句首的“元宝”过滤掉，因此不能只靠识别文本判断唤醒，
系统会先调用 `/awake` 对同一段录音做唤醒判断；15 秒追问窗口内则直接识别。

### 意图与回复

`dialog_nlu.py` 的优先级大致为：导航状态/取消 → 模式切换 → 休眠 → 底盘控制 →
服务/地点详情 → 当前位置 → 导航 → 服务列表 → 自我介绍/能力 → 时间/状态/感谢/问候 → 闲聊。
地点和服务都支持别名和轻微口误模糊匹配，并支持“带我去那里”“后门呢”这类上下文追问。

`dialog_nlg.py` 为每种意图准备多套中文说法；导航成功、到达、失败、取消、距离、
服务介绍、状态等都有独立话术。开放聊天优先使用 AIUI 的 `nlp_str`，过滤“没听懂”类回答后
再回退到本地话术。

### 导航与位置

- 当前位置：优先 `/amcl_pose`（地图定位），回退 `/odom`（里程计）。地图定位时会把坐标
  映射到最近的地点，回答“我在前门附近”；只有里程计时会明确说明“导航定位未启动”。
- 导航：`actionlib` 客户端连接 `move_base`，从 `positions.yaml` 读取目标坐标和朝向；
  到达/失败通过回调语音播报。`move_base` 未启动时提示先启动导航，不会误报成功。
- 底盘控制：发布 `/cmd_vel`，前进/后退约 2 秒，左转/右转约 1 秒，结束后自动归零；
  导航进行中会拒绝手动控制，避免冲突。

## 主要接口

| 类型 | 名称 | 说明 |
| --- | --- | --- |
| Service | `/awake` | 唤醒检测 |
| Service | `/aiui` | 中文识别 + 云端语义 |
| Service | `/tts` | 中文语音合成 |
| Action | `/move_base` | 导航目标 |
| Topic | `/amcl_pose` | 地图定位 |
| Topic | `/odom` | 里程计（无定位时回退） |
| Topic | `/cmd_vel` | 底盘速度控制 |
| Topic | `/car_data` | 电压、温度、湿度 |

## 常见问题

- **手柄没有反应**：
  - 先确认底盘节点在运行：`rosnode list | grep bobac2_base_node`；
  - 如果它启动即退出并提示 `libmodbus.so.5: cannot open shared object file`，说明底盘驱动库路径没加载；
    `env.sh` 已加入 `bobac2_base/modbus/lib`，重新用 `./start_mapping.sh` 启动即可；
  - 底盘正常时 `/car_data` 约 50Hz、`/cmd_vel` 有 `/bobac2_kinematics` 订阅；
  - 用 `./test_joystick.sh` 检查 `/dev/input/js0`，拨动摇杆时 Axes 必须有变化；
  - `Couldn't open joystick force feedback!` 是正常提示，不影响控制；
  - 左摇杆上下控制前后，右摇杆左右控制转向；
  - 仍不可用时用 `./start_teleop_keyboard.sh` 键盘遥控。
- **RViz 只有网格、没有雷达/地图**：
  - 原因是工作区目录名带空格，`$(find ...)` 的 RViz 配置路径被拆开，RViz 退回了默认配置；
  - `start_mapping.sh`/`start_navigation.sh` 现在通过无空格软链接单独启动 RViz，已能正常显示
    LaserScan 和 Map；
  - `env.sh` 已自动从无效的 `DISPLAY` 回退到机器人本机 `:0`。
- **没有声音/听不到**：常见原因是 PulseAudio 把模拟输出静音或音量调得很低。`run_dialog.sh`
  现在会自动取消静音、把音量调到 100% 并切到 `analog-output-lineout`。手动检查：
  `pactl list sinks` 看模拟输出的“静音/音量/活动端口”，
  `pactl set-sink-mute 1 0 && pactl set-sink-volume 1 100%`。
  如果扬声器实际接在耳机口，执行：
  `pactl set-sink-port 1 analog-output-headphones`。
  播放测试：`aplay -D default ~/.ros/source/AIUI/audio/tts.wav`。
- **唤醒不灵敏**：靠近机器人、正常音量说“元宝”；可检查 `/tmp/voice_dialog_awake.log`。
- **识别为空**：检查机器人是否能访问讯飞服务，查看 `/tmp/voice_dialog_aiui.log`。
- **导航不可用**：确认 `move_base` 和 AMCL 已启动；`rosservice list | grep move_base`。
- **中文路径导致 roslaunch 报 ascii 错误**：项目目录含中文，直接 `roslaunch` 可能失败；
  使用 `./run_dialog.sh`（内部直接运行 Python 节点）即可。
- **麦克风阈值**：默认自动校准；环境噪声大时可用 `--mic-threshold 500` 固定阈值。

## 与课程指导书的关系

课程指导书中的 `voice_integrated_application` 采用“唤醒 → 固定模式（闲聊/控制/导航）”
的流程，本设计保留其核心语音服务，但把交互改为更自然的“一次唤醒、连续对话”：
- 复用 `/awake`、`/aiui`、`/tts` 和 `move_base`，不重复实现底层语音能力；
- 新增本地中文 NLU/NLG、当前位置查询、地点介绍、服务项目介绍、距离回答；
- 支持“元宝，导航到前门”这类一句话完成唤醒 + 指令，减少机械的模式切换。
