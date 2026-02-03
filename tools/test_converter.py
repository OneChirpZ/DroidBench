#!/usr/bin/env python3
"""
DroidBench 转换工具测试脚本

快速测试转换功能，只处理前 3 个测试用例
"""

import json
from pathlib import Path
import sys

# 添加 tools 目录到 Python 路径
tools_dir = Path(__file__).parent
sys.path.insert(0, str(tools_dir))

from convert_droidbench import DroidBenchConverter, JavadocParser, TestCaseInfo


def test_javadoc_parser():
    """测试 Javadoc 解析器"""
    print("=" * 100)
    print("测试 1: Javadoc 解析器")
    print("=" * 100)

    # 测试 DirectLeak1
    test_file = (
        tools_dir.parent /
        "eclipse-project/AndroidSpecific/DirectLeak1/src/de/ecspride/MainActivity.java"
    )

    if not test_file.exists():
        print(f"❌ 测试文件不存在: {test_file}")
        return False

    javadoc = JavadocParser.parse_javadoc(test_file)

    print(f"\n✓ 解析文件: {test_file.name}")
    print(f"  - @testcase_name: {javadoc.get('@testcase_name')}")
    print(f"  - @description: {javadoc.get('@description')}")
    print(f"  - @dataflow: {javadoc.get('@dataflow')}")
    print(f"  - @number_of_leaks: {javadoc.get('@number_of_leaks')}")
    print(f"  - @challenges: {javadoc.get('@challenges')}")

    return True


def test_source_sink_extraction():
    """测试 Source/Sink 提取"""
    print("\n" + "=" * 100)
    print("测试 2: Source/Sink 提取")
    print("=" * 100)

    # 测试 UnreachableBoth
    test_file = (
        tools_dir.parent /
        "eclipse-project/UnreachableCode/UnreachableBoth/src/edu/wayne/cs/MainActivity.java"
    )

    if not test_file.exists():
        print(f"❌ 测试文件不存在: {test_file}")
        return False

    sources, sinks = JavadocParser.extract_source_sink_from_code(test_file)

    print(f"\n✓ 分析文件: {test_file.name}")
    print(f"  - 发现 {len(sources)} 个 source: {sources}")
    print(f"  - 发现 {len(sinks)} 个 sink: {sinks}")

    return True


def test_converter_with_samples():
    """测试转换器（只处理 3 个示例）"""
    print("\n" + "=" * 100)
    print("测试 3: 转换器（3 个示例）")
    print("=" * 100)

    project_root = tools_dir.parents[3]
    droidbench_root = project_root / "evaluation" / "dataset" / "DroidBench"
    output_dir = tools_dir.parent / "input_test"  # 使用测试输出目录
    sources_sinks_root = project_root / "evaluation" / "dataset" / "TaintBench"

    # 创建转换器
    converter = DroidBenchConverter(
        droidbench_root=droidbench_root,
        output_dir=output_dir,
        sources_sinks_root=sources_sinks_root
    )

    # 只收集测试用例，不全部转换
    converter.collect_test_cases()

    print(f"\n✓ 收集到 {len(converter.test_cases)} 个测试用例")

    # 选择 3 个代表性测试用例
    sample_cases = [
        ("AndroidSpecific", "DirectLeak1"),
        ("UnreachableCode", "UnreachableBoth"),
        ("InterComponentCommunication", "UnresolvableIntent1"),
    ]

    selected_cases = []
    for category, name in sample_cases:
        for test_case in converter.test_cases:
            if test_case.category == category and test_case.name == name:
                selected_cases.append(test_case)
                break

    print(f"\n选择了 {len(selected_cases)} 个示例测试用例：")
    for tc in selected_cases:
        print(f"  - [{tc.category}] {tc.name}")
        print(f"    预期泄漏: {tc.num_leaks}")
        print(f"    数据流: {tc.dataflow}")

    # 手动生成这几个测试用例的 LDFA input
    converter.test_cases = selected_cases
    ldfa_input = converter.generate_ldfa_input()

    # 写入测试文件
    output_dir.mkdir(parents=True, exist_ok=True)
    test_output_file = output_dir / "input_test.json"

    with open(test_output_file, 'w', encoding='utf-8') as f:
        json.dump(ldfa_input, f, ensure_ascii=False, indent=2)

    print(f"\n✓ 测试输出文件: {test_output_file}")

    # 显示第一个测试用例的完整结构
    if ldfa_input:
        print(f"\n示例测试用例结构 ({ldfa_input[0]['test_case_id']}):")
        print(json.dumps(ldfa_input[0], ensure_ascii=False, indent=2))

    return True


def main():
    """主函数"""
    print("\n" + "🔧" * 50)
    print("DroidBench 转换工具测试")
    print("🔧" * 50 + "\n")

    results = []

    # 运行测试
    try:
        results.append(("Javadoc 解析器", test_javadoc_parser()))
    except Exception as e:
        print(f"❌ Javadoc 解析器测试失败: {e}")
        results.append(("Javadoc 解析器", False))

    try:
        results.append(("Source/Sink 提取", test_source_sink_extraction()))
    except Exception as e:
        print(f"❌ Source/Sink 提取测试失败: {e}")
        results.append(("Source/Sink 提取", False))

    try:
        results.append(("转换器", test_converter_with_samples()))
    except Exception as e:
        print(f"❌ 转换器测试失败: {e}")
        results.append(("转换器", False))

    # 输出结果
    print("\n" + "=" * 100)
    print("测试结果汇总")
    print("=" * 100)

    for name, success in results:
        status = "✅ 通过" if success else "❌ 失败"
        print(f"{name}: {status}")

    all_passed = all(success for _, success in results)

    if all_passed:
        print("\n✅ 所有测试通过！可以运行完整的转换：")
        print(f"  cd {tools_dir}")
        print(f"  python convert_droidbench.py")
    else:
        print("\n❌ 部分测试失败，请检查错误信息")

    return all_passed


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
