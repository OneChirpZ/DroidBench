# DroidBench 集成指南

本目录包含将 DroidBench 数据集集成到 LDFA 框架的工具和配置。

## 目录结构

```
DroidBench/
├── apk/                    # 原始 APK 文件
├── eclipse-project/        # 原始源代码
├── tools/                 # 转换工具
│   ├── convert_droidbench.py  # 主转换脚本
│   ├── test_converter.py      # 测试脚本
│   └── README.md             # 本文件
├── input/                 # LDFA 输入目录（自动生成）
│   └── input.json        # LDFA 测试用例配置
└── README_INTEGRATION.md  # 集成说明文档
```

## 快速开始

### 1. 生成 LDFA input.json

```bash
cd /Users/zhangyiming/My_Documents/My_Code/ldfa/evaluation/dataset/DroidBench/tools
python convert_droidbench.py
```

这将：
- 扫描所有 190 个 DroidBench 测试用例
- 解析 Javadoc 注释和源代码
- 生成 `input/input.json` 文件

### 2. 运行 LDFA 评估

```bash
cd /Users/zhangyiming/My_Documents/My_Code/ldfa
python ldfa_main.py \
  --dataset-name DroidBench \
  --query-file evaluation/dataset/DroidBench/input/input.json \
  --target-repo <目标代码库路径>
```

### 3. 使用 LLM 评估

```bash
python evaluation/llm_evaluation.py \
  --dataset-name DroidBench \
  --eval-run-id <run_id>
```

## 转换工具说明

### convert_droidbench.py

主转换脚本，包含以下功能：

1. **JavadocParser**: 解析测试用例的 Javadoc 注释
   - 提取 `@testcase_name`、`@description`、`@dataflow` 等标签
   - 支持 DroidBench 标准注释格式

2. **SourceSinkLoader**: 加载 Source/Sink 定义
   - 从 TaintBench 的 `merged_sources.txt` 和 `merged_sinks.txt` 加载
   - 支持方法签名级别的匹配

3. **DroidBenchConverter**: 转换器主类
   - 收集所有测试用例信息
   - 生成 LDFA input.json 格式
   - 自动分类和统计

### 生成的 input.json 格式

```json
[
  {
    "test_case_id": "droidbench_AndroidSpecific_DirectLeak1",
    "desc": "[DroidBench] AndroidSpecific - DirectLeak1",
    "query": "测试用例描述：Easy testcase: The value of a source is directly sent to a sink\n预期数据流：source -> sink\n预期泄漏数量：1",
    "enable": true,
    "raw_metadata": {
      "source": ["TelephonyManager.getDeviceId() - 获取设备 IMEI"],
      "datatype": ["IMEI", "Location"],
      "sink": ["SmsManager.sendTextMessage() - 发送短信"],
      "category": "AndroidSpecific",
      "num_leaks": 1,
      "challenges": [""]
    },
    "test_case_info": {
      "name": "DirectLeak1",
      "category": "AndroidSpecific",
      "package": "de.ecspride",
      "source_file": "eclipse-project/AndroidSpecific/DirectLeak1/src/de/ecspride/MainActivity.java",
      "description": "Easy testcase: The value of a source is directly sent to a sink"
    }
  }
]
```

## 三个测试用例示例

### 1. UnreachableBoth（不可达代码）

**特点**：
- Source 和 Sink 都在不可达分支中
- 预期泄漏数量：0
- 测试控制流分析能力

**验证点**：
- LDFA 应该识别出 `if (r.nextInt(30) > 40)` 永远为 false
- 不应该报告误报

### 2. UnresolvableIntent1（动态 Intent）

**特点**：
- 使用随机字符串生成 Intent action
- 预期泄漏数量：2（两个可能的 Activity）
- 测试动态字符串分析

**验证点**：
- LDFA 应该识别动态生成的字符串
- 追踪所有可能的 Intent 目标

### 3. BytecodeTamper3（自修改代码）

**特点**：
- Native 代码在运行时修改字节码
- 预期泄漏数量：1
- 测试静态分析边界

**验证点**：
- LDFA 应该诚实报告"无法分析"或"需要动态分析"
- 不应该产生虚假的高置信度结果

## 与其他数据集的对比

| 数据集 | 复杂度 | 测试用例数 | 知识库价值 | 优先级 |
|--------|--------|-----------|-----------|--------|
| **DroidBench** | ⭐⭐ | 190 | 低 | P3 |
| **UBCBench** | ⭐⭐⭐ | ~50 | 中 | P2 |
| **ICC-Bench** | ⭐⭐⭐⭐ | 30+ | **高** | **P0** |
| **KnowledgeBench** | ⭐⭐⭐⭐⭐ | 自定义 | **极高** | **P1** |

**DroidBench 的价值**：
- 验证基础污点分析能力
- 作为回归测试集
- 与其他数据集形成对比

## 集成检查清单

- [x] 创建转换工具 `convert_droidbench.py`
- [ ] 生成 `input/input.json` 文件
- [ ] 配置 `config/global_config.py` 中的 DroidBench 路径
- [ ] 运行 3 个示例测试用例
- [ ] 验证评估结果
- [ ] 与 FlowDroid 结果对比
- [ ] 编写评估报告

## 常见问题

### Q: 为什么使用 TaintBench 的 source/sink 定义？

A: TaintBench 的定义更加完整和标准化，包含了大量 Android API 的签名。DroidBench 主要关注特定的测试场景，而 TaintBench 覆盖了真实恶意软件中的实际使用情况。

### Q: 如何处理自修改代码测试用例？

A: 对于 BytecodeTamper 等测试用例，转换工具会将其标记为"需要动态分析"。在评估时，LDFA 应该诚实报告能力边界。

### Q: 如何验证转换结果的正确性？

A: 可以：
1. 检查生成的 input.json 中的 `num_leaks` 是否与 Javadoc 一致
2. 运行几个简单的测试用例（如 DirectLeak1）
3. 与 FlowDroid 的已知结果对比

## 参考资源

- **DroidBench GitHub**: [secure-software-engineering/DroidBench](https://github.com/secure-software-engineering/DroidBench)
- **FlowDroid 论文**: [FlowDroid: Precise Context, Flow, Field, Object-sensitive...](https://www.bodden.de/pubs/far+14flowdroid.pdf)
- **LDFA 架构文档**: `docs/ARCHITECTURE.md`
- **评估框架**: `evaluation/llm_evaluation.py`

## 维护者

LDFA 项目组

## 更新历史

- v1.0 (2025-02-03)：初始版本，创建转换工具和集成指南
