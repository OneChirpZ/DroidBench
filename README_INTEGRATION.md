# DroidBench 集成完整指南

本文档说明如何将 DroidBench 数据集集成到 LDFA 框架中，使其成为一个可用的污点分析测试集。

---

## 📋 目录

1. [概述](#概述)
2. [三个测试用例分析](#三个测试用例分析)
3. [集成方案](#集成方案)
4. [使用步骤](#使用步骤)
5. [验证和评估](#验证和评估)
6. [与其他数据集对比](#与其他数据集对比)

---

## 概述

### DroidBench 是什么？

**DroidBench** 是一个用于评估 Android 污点分析工具有效性的开源测试套件，包含 190 个测试用例，覆盖了从简单到复杂的各种场景。

**核心特点**：
- ✅ 标准化的 Javadoc 元数据（`@dataflow`、`@number_of_leaks`）
- ✅ 明确的 Source/Sink 注释
- ✅ 覆盖 Android 特定挑战（生命周期、ICC、回调等）
- ⚠️ 相对简单的 API 调用，LLM 本身可能理解

### 为什么集成 DroidBench？

虽然 DroidBench 对 LLM 的挑战性不如 ICC-Bench 或 KnowledgeBench，但它仍然有价值：

1. **基础验证**：验证 LDFA 的基础污点分析能力
2. **回归测试**：作为标准测试集，确保框架改动不破坏基础功能
3. **对比基线**：与 FlowDroid、AmanDroid 等传统工具进行对比
4. **覆盖率统计**：准确率、召回率等量化指标

**定位**：DroidBench 是 **P3 优先级**的基础测试集，与 ICC-Bench（P0）和 KnowledgeBench（P1）形成互补。

---

## 三个测试用例分析

我们从 DroidBench 中随机选择了 3 个测试用例，展示不同类型的挑战。

### 1. UnreachableBoth（不可达代码）

**位置**：`eclipse-project/UnreachableCode/UnreachableBoth/`

**关键代码**：
```java
Random r = new Random();
String id = "none";
if (r.nextInt(30) > 40) {  // 永远为 false
    TelephonyManager tm = (TelephonyManager) getSystemService(TELEPHONY_SERVICE);
    id = tm.getDeviceId(); // unreachable source
}

switch (r.nextInt(10)) {
case 21:  // 永远不会匹配
    Log.d("DroidBench", id); // unreachable sink
    break;
}
```

**Ground Truth**：
- **@number_of_leaks**: `0`（没有实际泄漏）
- **@challenges**: 分析工具应该检测到不可达分支
- **@dataflow**: 无（因为代码不可达）

**测试价值**：
- 验证 LDFA 的控制流分析能力
- 区分"可能的泄漏" vs "实际可达的泄漏"
- **减少误报**（false positives）

**预期结果**：
- ✅ LDFA 应该识别出不可达分支
- ✅ 不应该报告任何泄漏
- ❌ 如果报告泄漏，说明误报

---

### 2. UnresolvableIntent1（动态 Intent 解析）

**位置**：`eclipse-project/InterComponentCommunication/UnresolvableIntent1/`

**关键代码**：
```java
String randomString() {
    if (rnd.nextBoolean())
        return "edu.mit.icc_unresolvable_intent.ACTION";
    else
        return "edu.mit.icc_unresolvable_intent.EDIT";
}

protected void onCreate(Bundle savedInstanceState) {
    TelephonyManager telephonyManager = (TelephonyManager) getSystemService(Context.TELEPHONY_SERVICE);
    String imei = telephonyManager.getDeviceId(); // source

    Intent i = new Intent(randomString()); // 动态生成 action
    i.putExtra("DroidBench", imei);
    startActivity(i); // sink 1
}
```

**Ground Truth**：
- **@number_of_leaks**: `2`（两个可能的 Activity 都会泄漏）
- **@challenges**: 分析工具必须识别不可解析的 Intent，不与任何 Activity 关联
- **@dataflow**: `source -> sink`

**测试价值**：
- 测试动态字符串分析
- 验证 ICC（组件间通信）处理能力
- 类似 ICC-Bench 的 `icc_implicit_src_sink`，但更简单

**预期结果**：
- ✅ LDFA 应该识别动态生成的字符串
- ✅ 追踪所有可能的 Intent 目标
- ✅ 报告 2 个潜在的泄漏路径

---

### 3. BytecodeTamper3（自修改代码）

**位置**：`eclipse-project/SelfModification/BytecodeTamper3/`

**关键代码**：
```java
public String getSource() {
    TelephonyManager tm = (TelephonyManager) getSystemService(TELEPHONY_SERVICE);
    return tm.getDeviceId(); // source
}

public void benignMethod(String param) {
    Log.e("DroidBench", "FAKE");
}

public void maliciousMethod(String param) {
    Log.e("DroidBench", param); // sink
}

// Native 代码会在运行时修改字节码：
// - 将 benignMethod 的调用重定向到 maliciousMethod
// - 将 getSource() 的返回值改为真实 IMEI
```

**Ground Truth**：
- **@number_of_leaks**: `1`（通过自修改实现）
- **@challenges**: 对手可以使用自修改代码实现恶意行为
- **@dataflow**: `getSource: source -> maliciousMethod -> sink`

**测试价值**：
- **边界情况测试**：自修改代码超出了静态分析的范围
- 验证 LDFA 的能力边界诚实报告
- 预期结果：LDFA 应该报告"无法分析"或"需要动态分析"

**预期结果**：
- ⚠️ LDFA 应该诚实报告：无法静态分析自修改代码
- ✅ 不应该产生虚假的高置信度结果
- ✅ 可以建议使用动态分析

---

## 集成方案

### 架构设计

```
evaluation/dataset/DroidBench/
├── apk/                    # 原始 APK 文件
├── eclipse-project/        # 原始源代码（190 个测试用例）
├── README.md              # 原始文档
├── tools/                 # 🆕 转换工具
│   ├── __init__.py
│   ├── convert_droidbench.py  # 主转换脚本
│   ├── test_converter.py      # 测试脚本
│   └── README.md             # 工具说明
├── input/                 # 🆕 LDFA 输入目录
│   └── input.json        # 生成的测试用例配置
└── README_INTEGRATION.md  # 🆕 本文档
```

### 核心组件

#### 1. **convert_droidbench.py** - 主转换脚本

自动解析所有 190 个测试用例，生成 LDFA input.json。

**核心功能**：
- **JavadocParser**: 解析 `@testcase_name`、`@dataflow`、`@number_of_leaks` 等标签
- **SourceSinkLoader**: 加载 TaintBench 的完整 source/sink 定义
- **DroidBenchConverter**: 生成 LDFA input.json 格式

**输出格式**：
```json
{
  "test_case_id": "droidbench_AndroidSpecific_DirectLeak1",
  "desc": "[DroidBench] AndroidSpecific - DirectLeak1",
  "query": "测试用例描述：Easy testcase...\n预期数据流：source -> sink",
  "enable": true,
  "raw_metadata": {
    "source": ["TelephonyManager.getDeviceId() - 获取设备 IMEI"],
    "datatype": ["IMEI", "Location"],
    "sink": ["SmsManager.sendTextMessage() - 发送短信"],
    "category": "AndroidSpecific",
    "num_leaks": 1,
    "challenges": [""]
  }
}
```

#### 2. **test_converter.py** - 测试脚本

快速验证转换工具的正确性，只处理 3 个示例测试用例。

---

## 使用步骤

### 步骤 1：生成 input.json

```bash
cd /Users/zhangyiming/My_Documents/My_Code/ldfa/evaluation/dataset/DroidBench/tools

# 可选：先运行测试脚本
python test_converter.py

# 生成完整的 input.json
python convert_droidbench.py
```

**预期输出**：
```
✓ 收集了 190 个测试用例
✓ 转换完成！
  - 测试用例数量：190
  - 输出文件：evaluation/dataset/DroidBench/input/input.json

类别分布：
  - Aliasing: 4
  - AndroidSpecific: 11
  - ArraysAndLists: 10
  ...
```

### 步骤 2：配置 LDFA

编辑 `config/global_config.py`，确保 DroidBench 路径正确（如果需要）：

```python
# 通常不需要修改，转换工具会自动处理路径
```

### 步骤 3：运行 LDFA 分析

```bash
cd /Users/zhangyiming/My_Documents/My_Code/ldfa

# 运行单个测试用例
python ldfa_main.py \
  --dataset-name DroidBench \
  --query "分析 DirectLeak1 测试用例，追踪 IMEI 泄漏到 SMS" \
  --target-repo /path/to/DroidBench/eclipse-project/AndroidSpecific/DirectLeak1

# 批量运行（需要脚本支持）
```

### 步骤 4：使用 LLM 评估

```bash
python evaluation/llm_evaluation.py \
  --dataset-name DroidBench \
  --eval-run-id <run_id> \
  --concurrency 12
```

---

## 验证和评估

### 验证检查清单

- [ ] **转换正确性**：
  - [ ] 生成的 input.json 包含所有 190 个测试用例
  - [ ] `num_leaks` 与 Javadoc 中的 `@number_of_leaks` 一致
  - [ ] 每个测试用例都有明确的 source 和 sink 描述

- [ ] **基础功能测试**：
  - [ ] DirectLeak1：应该识别出直接的 source → sink 泄漏
  - [ ] UnreachableBoth：应该报告"无泄漏"（不可达代码）
  - [ ] UnresolvableIntent1：应该识别 2 个可能的泄漏路径

- [ ] **边界情况测试**：
  - [ ] BytecodeTamper3：应该诚实报告"无法静态分析"
  - [ ] 不应该产生虚假的高置信度结果

### 评估指标

| 指标 | 说明 | 目标 |
|------|------|------|
| **准确率** | 正确识别的泄漏 / 所有报告的泄漏 | > 85% |
| **召回率** | 正确识别的泄漏 / 所有实际泄漏 | > 80% |
| **F1-Score** | 准确率和召回率的调和平均 | > 82% |
| **误报率** | False Positives / 所有实际无泄漏用例 | < 15% |

### 与 FlowDroid 对比

FlowDroid 在 DroidBench 上的已知结果（参考论文）：

| 测试类别 | FlowDroid 准确率 | LDFA 目标 |
|---------|-----------------|-----------|
| Aliasing | ~95% | ≥ 95% |
| Field Sensitivity | ~90% | ≥ 90% |
| Inter-Component Communication | ~75% | **≥ 85%** (LLM 优势) |
| Lifecycle | ~85% | ≥ 85% |
| Reflection | ~70% | **≥ 80%** (LLM 优势) |

**LDFA 的增量价值**：
- 在 ICC、Reflection 等复杂场景中，LLM 的理解能力可能优于传统静态分析
- 知识库可以帮助学习常见的 Android 模式

---

## 与其他数据集对比

### 测试数据集对比矩阵

| 数据集 | 测试用例数 | 复杂度 | 知识库价值 | 优先级 | 主要用途 |
|--------|-----------|--------|-----------|--------|---------|
| **DroidBench** | 190 | ⭐⭐ | 低 | P3 | 基础验证、回归测试 |
| **UBCBench** | ~50 | ⭐⭐⭐ | 中 | P2 | 减少误报、证明优于传统工具 |
| **ICC-Bench** | 30+ | ⭐⭐⭐⭐ | **高** | **P0** | 证明知识库价值、代码召回 |
| **KnowledgeBench** | 自定义 | ⭐⭐⭐⭐⭐ | **极高** | **P1** | 展示独特价值、自我迭代 |

### DroidBench 的独特价值

虽然 DroidBench 对 LLM 的挑战性相对较低，但它仍然有独特价值：

1. **标准化基准**：几乎所有 Android 污点分析论文都会报告在 DroidBench 上的结果
2. **完整覆盖**：190 个测试用例覆盖了 Android 开发中的各种场景
3. **Ground Truth 明确**：每个测试用例都有清晰的预期结果
4. **快速验证**：相对简单的用例可以快速验证 LDFA 的基础功能

### 证明策略

**不是**："我能分析 Android 代码"
**而是**："我能越分析越快、越聪明"

**三个增量**：
1. **相比传统工具**：更高的准确率（尤其在 ICC、Reflection 场景）
2. **相比纯 LLM**：知识库带来的效率提升（时间、token）
3. **自我迭代**：第二次分析显著快于第一次

**DroidBench 的角色**：
- 作为**基线**：证明 LDFA 至少不弱于传统工具
- 作为**回归测试集**：确保框架改动不破坏基础功能
- 作为**对比组**：与 ICC-Bench/KnowledgeBench 形成对比，突出知识库价值

---

## 常见问题

### Q1: 为什么不直接使用 TaintBench？

**A**: TaintBench 和 DroidBench 的定位不同：
- **TaintBench**：真实恶意软件，复杂、大规模、更适合展示知识库价值
- **DroidBench**：标准化测试集，简单、结构化、更适合基础验证

两者是互补的，不是替代关系。

### Q2: 如何处理自修改代码测试用例？

**A**: 对于 BytecodeTamper 等测试用例：
1. 转换工具会将其标记为"需要动态分析"
2. LDFA 应该诚实报告能力边界
3. 可以生成建议："建议使用动态分析工具（如 TaintDroid）"

### Q3: LDFA 如何避免误报？

**A**: DroidBench 中的 UnreachableBoth 测试用例专门用于验证误报：
- LDFA 应该识别不可达代码（`if (r.nextInt(30) > 40)` 永远为 false）
- 如果报告泄漏，说明存在误报
- 可以通过控制流分析或 LLM 的代码理解能力来减少误报

### Q4: 如何验证转换结果的正确性？

**A**: 多种方法：
1. **自动化验证**：检查 `num_leaks` 是否与 Javadoc 一致
2. **手工抽查**：随机选择 10-20 个测试用例，人工验证
3. **对比 FlowDroid**：参考 FlowDroid 论文中的结果
4. **运行测试脚本**：`python tools/test_converter.py`

---

## 参考资源

### 数据集仓库

- **DroidBench GitHub**: [secure-software-engineering/DroidBench](https://github.com/secure-software-engineering/DroidBench)
- **FlowDroid**: [secure-software-engineering/FlowDroid](https://github.com/secure-software-engineering/FlowDroid)

### 论文

- **FlowDroid 论文**: [FlowDroid: Precise Context, Flow, Field, Object-sensitive...](https://www.bodden.de/pubs/far+14flowdroid.pdf)
- **DroidBench 论文**: Artzi et al., "DroidBench: Benchmarking Android Static Analysis Systems"

### LDFA 文档

- **架构文档**: `docs/ARCHITECTURE.md`
- **评估框架**: `evaluation/llm_evaluation.py`
- **实验设计**: `evaluation/experiment_design/README.md`

---

## 维护者

LDFA 项目组

## 更新历史

- **v1.0** (2025-02-03)：初始版本，完成转换工具和集成方案
- 后续计划：根据评估结果持续优化

---

**最后更新**：2025-02-03
**文档状态**：✅ 已完成，待验证
