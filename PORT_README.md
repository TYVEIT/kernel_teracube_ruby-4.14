# k39tv1 / MT6739 开源内核移植（xh-4.14 分支）

基于 Teracube `kernel_teracube_ruby-4.14`（Linux **4.14.141**，`ruby-t-oss`）移植到
t960_39_P / k39tv1_64_bsp（MT6739）设备。原设备固件是 4.4.146，本分支把它升到 4.14。

## 为什么能用这棵 4.14 树

| 项目 | 本树 | 设备 | 结论 |
|---|---|---|---|
| 平台 | `CONFIG_MACH_MT6739=y` | MT6739 | 一致 |
| defconfig | `k39tv1_64_bsp_defconfig` | k39tv1_64_bsp | 同名同平台 |
| combo | `CONSYS_6739` | CONSYS_6739 | 一致，WiFi/BT/GPS 用内核原生源码（1110 文件），不再依赖 4.4 的 vendor ko |
| 触控 | GT1151 | GT1151 | 一致 |

## 本分支改动

### 面板驱动
- 新增 `drivers/misc/mediatek/lcm/jd9365_boe_vdo_wxga_hnh/`
  - 参数来自原厂 4.4 `boot.img` 的反汇编：480x854、BURST VDO、2-lane、PLL 200，
    时序 v[4/25/25] h[10/50/50]（"wxga" 是参考设计遗留命名，实际 480x854）
  - 36 条 init 表逐字节还原自厂商内核（记录 0xAC=delay / 0xAD=end）
  - 已注册进 `mt65xx_lcm_list.c/.h`（条件宏 `JD9365_BOE_VDO_WXGA_HNH`，由
    `CUSTOM_KERNEL_LCM` 自动生成）
- `k39tv1_64_bsp_port_defconfig`：LCM 改为新驱动，480x854

### 加速度计
- 本树已自带完整 mir3da 驱动（MTK 原生，i2c 0x26/0x27，与原厂一致）
- 修复仓库 bug：`accelerometer/Makefile` 用 `CONFIG_MTK_MIR3DA`，但 Kconfig 定义的是
  `CONFIG_SENSORS_MIR3DA`，符号不一致导致无法启用——已统一为 `CONFIG_SENSORS_MIR3DA`
- `port_defconfig` 启用 `CONFIG_SENSORS_MIR3DA=y`

### 内核日志（针对"无 recovery / 无串口 / 怕卡开机"）
- `init/main.c` 的 `start_kernel()` 最前面加 `[PORT]` 启动标识：打印分支名、面板、
  加速度计和编译时间。日志进 MTK ram_console + pstore（保留内存，断电不丢）。
- pstore 全套已启用：`CONFIG_PSTORE/_CONSOLE/_PMSG/_RAM=y` + `CONFIG_MTK_RAM_CONSOLE=y`
- `port_tools/dump_bootlog.sh`：把持久日志导出到 `/cache/port_bootlog.txt`

### 屏幕日志（fbcon，像 Linux 桌面一样把 printk 打到屏幕上）
- 已启用 `CONFIG_VT=y` + `CONFIG_FRAMEBUFFER_CONSOLE=y`（原厂 defconfig 关了 VT）
- 机制：mtkfb 调 `register_framebuffer()` → fbcon 自动 `do_fbcon_takeover()` 接管
  console（`fbcon_is_default=1`），**无需改 cmdline**，framebuffer 初始化后的
  printk 直接显示在屏幕上（开机 logo 之后）
- 注意：**早期启动日志**（含 `[PORT]` 标识）在 framebuffer 初始化之前，屏幕上
  看不到——那部分靠下面的 pstore/ram_console 兜底

**卡开机时怎么取日志**：
1. 长按电源强制重启（保留内存不丢）
2. 刷回能开机的内核（或能进系统的状态）
3. 执行 `sh dump_bootlog.sh`，然后 `adb pull /cache/port_bootlog.txt`
4. 看 `[PORT]` 标识和最后几行，判断卡在哪

如果 pstore 因 bootloader 未注入 `chosen:ram_console` 地址而没数据，`/proc/last_kmsg`
仍是 MTK 的兜底（早期 console 一直写保留 RAM）。

调试建议：如果屏幕花屏/白屏看不到文字，可在 cmdline 加 `fbcon=map:0`
映射到 mtkfb，或 `logo.nologo` 去掉开机 logo。

## 编译

```
# 环境：NDK r19c clang 8.0.2 + aarch64-linux-gnu- 工具链（/tmp/android-ndk-r19c）
sh port_tools/build.sh          # 输出到 ./out，自动处理老内核的 -Werror 兼容问题
sh port_tools/build.sh /tmp/out # 自定义输出目录
```

build 脚本会临时去掉 MTK Makefile 里泄漏的裸 `-Werror`（老代码配新 clang 的兼容
问题），编译后自动还原，工作树保持干净。

## 刷入

4.14 的 boot 头是 **v2**（与 4.4 的 v1 不同），需要用原厂 4.14 固件的签名尾和布局
打包——不能直接用 4.4 的模板。拿到目标 4.14 设备的原 boot 后，用模板替换 kernel 区。

## 已知限制

- 摄像头：设备无摄像头，未移植
- GP/Sensor 走内核原生驱动，需上机确认 i2c probe 成功（看 `[PORT/GSENSOR]` 日志）
- 面板 init 表已字节级还原，但 4.14 的 DSI 发送 API 与 4.4 略有差异，首次上机留意花屏/不亮
