# 校园跑助手 v1.3.7（完整源码直装版）

本仓库为校园跑助手 `v1.3.7` 的完整开源源码工程：支持双校区路线与规则适配、MuMu 12 动态实例及 ADB 端口自动恢复、Windows 一键部署安装器与桌面「校园跑」控制面板，以及配套 Android 应用。

使用教程：

先在电脑下载mumu模拟器并打开安卓15虚拟机，运行安装程序（一般来说会自动识别位置）然后进行安装，安装完成打开虚拟机，在虚拟机里面下载小步点并登录，运行虚拟机里面的助手（绿色图标）点击检查并运行等待运行完成 ！目前只有windows版本！

## 支持校区与规则

- **上海现代化工职业学院 · 北校区**（默认校区，`shmcvc-north`）：田径场司令台、田径场锤炼意志、田径场5号点、篮球架、田径场旗杆处；最低 2 公里（预留 2.10 公里）、配速 `3'30"`–`10'00"`/公里、步频 `50–300` 步/分钟。
- **上海工商职业技术学院 · 嘉定校区**（`shgs-jiading`）：支持独立切换与运行记录隔离（存在运动记录时禁止切换校区）。
- 最终有效次数与资格均以小步点原版应用实际确认结果为准。

## 打开方式

- **VS Code**：打开工作区 [校园跑助手-v1.3.7.code-workspace](校园跑助手-v1.3.7.code-workspace) 或直接打开仓库根目录（`.vscode/` 已配置 UTF-8 编码、Python 路径与验证/构建任务）。
- **Visual Studio**：打开解决方案 [校园跑助手-v1.3.7.sln](校园跑助手-v1.3.7.sln)（关联 [work/android-app/CampusRunnerSetup.csproj](work/android-app/CampusRunnerSetup.csproj)），可直接编辑与编译 Windows 安装器与桌面控制台。

## 一键部署与使用步骤

1. 确保目标电脑为 Windows 10/11（64 位）并已安装 MuMu 模拟器 12。
2. 双击运行 `outputs/校园跑助手-一键部署-v1.3.7-直装版.exe`。
3. 核对自动识别的安装目录与 MuMu 目录（或手动选择），点击「一键部署」。
4. 部署完成后会自动安装 Android 端应用并启动桌面「校园跑」控制面板，在面板或模拟器内选择校区即可开始或暂停任务。

## 目录结构

- `work/android-app/Setup.cs`、`SetupEnv.cs`、`CampusRunnerSetup.csproj`：Windows 一键部署向导与桌面控制面板（C# WinForms）。
- `work/android-app/bootstrap.py`、`bridge_server.py`、`runner_engine.py`、`vision_runner.py`、`checkpoint_calibration.py`、`campus_profiles.py`：本地桥接服务、运行引擎、图像识别与点位校准模块（全部以可读 `.py` 源码发布）。
- `work/android-app/src/`、`build_app.py`：Android 端 `local.xbud.runner` 源码与打包脚本。
- `work/android-app/assets/`、`north_survey.py`、`seed_north_profile.py`：校区路网图、坐标规则配置与生成脚本。
- `work/android-app/validate_app.py`、`validate_campuses.py`、`validate_release.py`：离线回归测试套件。
- `work/mumu/`：MuMu 模拟器桥接、视觉定位、路径规划与 `ui-reader` 读数组件源码。
- `outputs/`：生成的直装版 `.exe` 安装器、`.apk` 安装包与构建清单。

## 本地构建与验证

依赖 Windows 10/11 x64、Python 3.12（`numpy==2.3.5`、`pillow==13.0.0`）、Windows 简体中文 OCR、Java 11+、Android SDK（`build-tools/36.0.0`、`platforms/android-37.0`）、ECJ 3.26.0 与 .NET Framework 4.x `csc.exe`。

```powershell
E:\AndroidLab\Xiaobudian\Runner\1.3.0\runtime\python.exe work/android-app/validate_release.py
E:\AndroidLab\Xiaobudian\Runner\1.3.0\runtime\python.exe work/android-app/build_app.py
E:\AndroidLab\Xiaobudian\Runner\1.3.0\runtime\python.exe work/android-app/build_bundle.py
```
