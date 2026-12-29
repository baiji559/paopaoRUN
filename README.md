[![License](https://img.shields.io/badge/License-MIT%20%2B%20NO%20CLAUDE-red)](LICENSE)

# 校园跑助手 v1.3.15（轻量源码直装版）

本仓库为校园跑助手 `v1.3.15` 的完整开源源码工程：支持双校区路线与围墙避障路由、MuMu 12 动态实例及 ADB 端口自动恢复、Windows 一键部署安装器（轻量直装版，体积小于 60 MB）与桌面「校园跑」控制面板，以及配套 Android 应用。

使用教程：

先在电脑下载mumu模拟器并打开安卓15虚拟机，运行安装程序（一般来说会自动识别位置）然后进行安装，安装完成打开虚拟机，在虚拟机里面下载小步点并登录，运行虚拟机里面的助手（绿色图标）点击检查并运行等待运行完成 ！目前只有windows版本！

## 支持校区与规则

- **上海现代化工职业学院 · 北校区**（默认校区，`shmcvc-north`）：田径场司令台、田径场锤炼意志、田径场5号点、篮球架、田径场旗杆处；最低 2 公里（预留 2.10 公里）、配速 `3'30"`–`10'00"`/公里、步频 `50–300` 步/分钟。
- **上海工商职业技术学院 · 嘉定校区**（`shgs-jiading`）：支持独立切换与运行记录隔离（存在运动记录时禁止切换校区）。
- 最终有效次数与资格均以小步点原版应用实际确认结果为准。

## 打开方式

- **VS Code**：打开工作区 [校园跑助手-v1.3.7(open).code-workspace](校园跑助手-v1.3.7%28open%29.code-workspace) 或直接打开仓库根目录。两种方式都使用 `.vscode/` 的设置。
- **Visual Studio**：打开解决方案 [校园跑助手-v1.3.7.sln](校园跑助手-v1.3.7.sln) 编辑与编译 Windows 安装器。首次打包请运行 `build_bundle.py`，生成解决方案所需的 `work/android-app/build/payload.zip`。

## 小步点主版和分身

首页点击“选择并开始跑步”，选中主版或分身后自动执行环境检查与跑步流程。上方的小步点选择按钮可以单独切换实例。后台按 Android 用户授权、启动和读取所选应用，各实例的校区、暂停进度和成绩分别保存。已选实例可在设置中启用打开助手时自动运行。

## VS Code 编辑和调试

打开现有工作区文件 `校园跑助手-v1.3.7(open).code-workspace`。默认解释器已配置为本机 E 盘 Python 3.12，Python 调试扩展已安装。

- 按 F5，选择“调试源码后台（38262）”，可以直接在 `bridge_server.py`、`runner_engine.py`、`vision_runner.py` 等源码中设断点。调试数据位于 `E:/AndroidLab/Xiaobudian/dev/campus-runner-open/data`，后台地址为 `http://127.0.0.1:38262`。
- 选择“调试离线回归”可以逐步调试识别和校区测试。
- 按 Ctrl+Shift+B 构建直装安装器。任务菜单还提供单独构建 Android APK、本地读数组件和运行回归检查。
- 成品位于本项目的 `outputs/`，构建暂存位于 E 盘。中文源码路径可直接构建。

Python 业务代码以明文 `.py` 文件发布，修改后可直接调试。Android 界面源码位于 `work/android-app/src/`，Windows 界面源码位于 `work/android-app/Setup.cs`。这两个界面修改后使用构建任务生成成品。

本版修复了中文识别冷启动超时、从准备页启动失败、运行初期 30 秒空闲自动暂停、补足里程同点位崩溃与嘉定校区体育场围墙绕行路由问题，并将安装包精简到 60 MB 以内（移除冗余第三方 APK 与未使用的 Tcl/Tk/SQLite/测试库；如需打入原版 APK，可设置 `XBUD_BUNDLE_ORIGINAL_APK=1`）。

安装器只有在本机完整部署成功后才自动进入控制面板。上次安装失败、文件缺失或从其他电脑复制的目录会进入安装向导；可以使用 `--setup` 强制打开安装向导。

## 一键部署与使用步骤

1. 确保目标电脑为 Windows 10/11（64 位）并已安装 MuMu 模拟器 12。
2. 双击运行 `outputs/校园跑助手-一键部署-v1.3.15-直装版.exe`（安装包小于 60 MB，需自行在模拟器内下载安装小步点并登录）。
3. 核对自动识别的安装目录与 MuMu 目录（或手动选择），点击「一键部署」。
4. 部署完成后会自动安装 Android 端应用、自动清理旧版 `Runner/<旧版本>` 目录与同目录下旧版安装器（保留 `Runner/data` 历史数据与配置），并启动桌面「校园跑」控制面板。

## 目录结构

- `work/android-app/Setup.cs`、`SetupEnv.cs`、`CampusRunnerSetup.csproj`：Windows 一键部署向导与桌面控制面板（C# WinForms）。
- `work/android-app/bootstrap.py`、`bridge_server.py`、`runner_engine.py`、`vision_runner.py`、`checkpoint_calibration.py`、`campus_profiles.py`：本地桥接服务、运行引擎、图像识别与点位校准模块（全部以可读 `.py` 源码发布）。
- `work/android-app/src/`、`AndroidManifest.xml`、`res/`：Android 控制端源码和资源。
- `work/android-app/assets/`、`north_survey.py`、`seed_north_profile.py`：校区路网图、坐标规则配置与生成脚本。
- `work/android-app/validate_app.py`、`validate_campuses.py`、`validate_release.py`：离线回归测试套件。
- `work/mumu/`：MuMu 模拟器桥接、视觉定位、路径规划与 `ui-reader` 读数组件源码。
- `work/apk_build.py`：两个 Android APK 共用的编译、签名和校验流程。
- `outputs/`：生成的直装版 `.exe` 安装器、`.apk` 安装包与构建清单。

## 本地构建与验证

依赖 Windows 10/11 x64、Python 3.12（依赖见 `requirements.txt`）、Windows 简体中文 OCR、Java 11+、Android SDK（`build-tools/36.0.0`、`platforms/android-37.0`）、ECJ 3.26.0 与 .NET Framework 4.x `csc.exe`。在工作区根目录运行：

```powershell
python work/android-app/validate_release.py
python work/android-app/build_app.py
python work/mumu/build_ui_reader.py
python work/android-app/build_bundle.py
```

`build_bundle.py` 会先从当前源码构建和校验两个 APK，再生成 Windows 安装器和 SHA-256 清单。回归测试使用本机回环地址和 Windows OCR，并在报告中列出缺少素材的历史截图用例。

默认工具路径沿用 `E:\AndroidLab\Xiaobudian`。可以通过 `XBUD_BUILD_ROOT` 设置工具目录，或单独指定 `JAVA_HOME`、`ANDROID_SDK_ROOT`、`XBUD_ECJ_JAR`、`XBUD_APK_KEY`、`XBUD_APK_CERT`。安装器额外使用便携 Python 目录和本地原版 APK，可用 `XBUD_PYTHON_RUNTIME`、`XBUD_ORIGINAL_APK` 指定。
