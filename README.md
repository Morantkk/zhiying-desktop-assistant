# 基于 YOLOv5 与 MediaPipe 的桌面机械臂助手

KFC 队参赛作品。智影灵析将末端照明、视觉跟踪和机械臂动作结合起来，面向桌面阅读、物品整理和趣味互动。我的工作包括视觉任务与机械臂的联动、动作编排，以及台灯控制和中文指令交互。

[观看完整实机演示（59 秒，MP4）](docs/project-demo.mp4)

## 快速开始

以原机具备 ROS Melodic 和 Python 依赖的 Linux 环境为基础，需有原机可用的 `Arm_Lib`、OpenCV、Flask 以及视觉模块所需依赖。将源码部署至设备上的新目录。已有的 `build` 和 `devel` 含原机绝对路径，请从两份工作区的 `src` 重新构建，例如使用 Git 跟踪的源码或仅复制两份 `src`。

从工程根目录执行以下命令。若使用 ROS 容器，台灯 GPIO 控制还需要该容器能够访问实际板卡 GPIO，优先沿用能运行原整机程序并支持所用 GPIO 库的系统环境。

```bash
source /opt/ros/melodic/setup.bash
(cd robotics_ws && catkin_make)
source robotics_ws/devel/setup.bash
(cd vision_ws && catkin_make)
source vision_ws/devel/setup.bash
cd robot_app
python3 YahboomArm.py
```

已有原厂整机服务占用摄像头或 6500 端口时，先停止那个实例。独立安装 OLED systemd 服务时，按部署目录设置 `yahboom_oled.service` 的 `ExecStart`。

使用百度手势识别时，在启动前设置 `BAIDU_GESTURE_APP_ID`、`BAIDU_GESTURE_API_KEY` 和 `BAIDU_GESTURE_SECRET_KEY`。

## 功能实现

### 运动层 · 机械臂动作

亚博提供机械臂硬件和关节角度读写接口。我调用这些接口，将跳舞等预设动作编排为一系列关节角度和执行时间。抓取任务可调用 ROS 逆运动学服务，将目标位置转换为关节角度，再分步执行接近、夹取和移动。

<img src="docs/feature-dance.png" alt="设计说明书图 4，机械臂执行跳舞动作" width="280">

*设计说明书图 4 · 机械臂动作演示*

### 视觉层 · 目标定位与桌面抓取

视觉流程将摄像头画面转换为机械臂可以执行的任务。颜色跟踪和色块抓取使用 OpenCV 的 HSV 阈值与轮廓定位，并通过桌面标定把图像位置映射到抓取坐标。垃圾识别代码已接入 YOLOv5，加载专用 ONNX 权重后可输出类别和位置，供分类抓取使用。跟踪时，根据目标中心与画面中心的偏差调整关节，末端灯也随之改变照射方向。

<img src="docs/feature-grasp.png" alt="设计说明书图 5，机械臂夹取桌面上的笔" width="280">

*设计说明书图 5 · 桌面物品夹取演示*

**启用 YOLOv5 垃圾识别。** 用现有 16 类垃圾的标注数据训练 YOLOv5 检测模型，类别索引顺序须与 [garbage.txt](vision_ws/src/arm_garbage_identify/model_data/garbage.txt) 一致。使用 [Ultralytics YOLOv5 导出工具](https://github.com/ultralytics/yolov5/blob/master/export.py) 导出单张 640×640、固定尺寸、FP32 的检测模型，输出为 `[1, N, 21]`，在工程中由 OpenCV DNN 执行推理和按类别去重。

```bash
python export.py --weights best.pt --include onnx --imgsz 640 --batch-size 1 --opset 12 --simplify
export GARBAGE_YOLOV5_ONNX=/path/to/best.onnx
```

也可以将权重放在 `vision_ws/src/arm_garbage_identify/model_data/garbage_yolov5.onnx`。整机和 ROS 示例共用该检测器，运行 ROS 示例时需保留同一工程下的 `vision_ws`。当前目录提供的是原 YOLOv4 的 `.h5` 权重，YOLOv5 专用权重需要单独提供。未配置时，垃圾识别画面会提示模型不可用。

### 灯光指令层 · 智能照明

网页按钮或中文文本指令进入灯光接口，控制器将指令映射到冷白、暖光两路 GPIO 输出。白光和暖光各开启一路，高亮同时开启两路，关灯关闭两路。语音模块输出的转写文本可调用同一接口。

<img src="docs/feature-lighting.png" alt="设计说明书图 3，机械臂末端灯照亮书页" width="280">

*设计说明书图 3 · 末端照明演示*

### 灯光接线与指令测试

将白光、暖光通道接到两路 LED 驱动器的控制输入。GPIO 只输出控制信号，灯珠供电由与额定电流匹配的驱动电路承担。高亮档假设驱动电路允许两路同时开启。确认实际接线和极性后，在启动整机程序前配置以下环境变量。

| 环境变量 | 值 |
| --- | --- |
| `DESK_LAMP_WHITE_PIN` | 白光通道的 BOARD 物理引脚号 |
| `DESK_LAMP_WARM_PIN` | 暖光通道的 BOARD 物理引脚号 |
| `DESK_LAMP_GPIO` | 默认 `jetson`，使用 Jetson.GPIO。支持 RPi.GPIO 的环境可设为 `rpi` |
| `DESK_LAMP_ACTIVE_LOW` | 默认 `0`，高电平有效。低电平有效设为 `1` |

两路引脚均未配置时，机械臂服务可独立运行。访问 `http://设备IP:6500/` 可切换关灯、白光、暖光和高亮。语音模块如果能输出转写文本，可以由其调用同一接口。

```bash
curl http://127.0.0.1:6500/api/lamp
curl -X POST http://127.0.0.1:6500/api/lamp \
  -H 'Content-Type: application/json' \
  -d '{"command":"把灯换成白光"}'
```

照射位置需要结合末端灯的安装角度校准。设计说明书里的语音识别、模型对话和按场景自动调光需要对应的实机模块或进一步接入。

