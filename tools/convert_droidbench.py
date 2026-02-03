#!/usr/bin/env python3
"""
DroidBench 到 LDFA 输入格式的转换工具

自动解析 DroidBench 测试用例的 Javadoc 和源代码，生成 LDFA 可用的 input.json
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Any, Optional, Set
from dataclasses import dataclass, field


@dataclass
class TestCaseInfo:
    """测试用例信息"""
    name: str
    category: str
    package: str
    source_file: Path
    javadoc: Dict[str, str] = field(default_factory=dict)
    source_methods: List[str] = field(default_factory=list)
    sink_methods: List[str] = field(default_factory=list)
    dataflow: str = ""
    num_leaks: int = 0
    challenges: List[str] = field(default_factory=list)
    description: str = ""


class JavadocParser:
    """解析 Javadoc 注释"""

    @staticmethod
    def parse_javadoc(java_file: Path) -> Dict[str, str]:
        """
        从 Java 文件中提取 Javadoc 注释

        Returns:
            包含 @标签映射的字典，如 {
                "@testcase_name": "DirectLeak1",
                "@description": "...",
                "@dataflow": "source -> sink",
                "@number_of_leaks": "1",
                "@challenges": "..."
            }
        """
        if not java_file.exists():
            return {}

        content = java_file.read_text(encoding='utf-8', errors='ignore')

        # 提取类级别的 Javadoc（在类声明之前）
        javadoc_pattern = r'/\*\*(.*?)\*/\s*public\s+class\s+\w+'
        match = re.search(javadoc_pattern, content, re.DOTALL)

        if not match:
            return {}

        javadoc_text = match.group(1)

        # 解析各种标签
        tags = {}
        patterns = {
            '@testcase_name': r'@testcase_name\s+(\S+)',
            '@version': r'@version\s+([^\n]+)',
            '@author': r'@author\s+([^\n]+)',
            '@author_mail': r'@author_mail\s+([^\n]+)',
            '@description': r'@description\s+(.*?)(?=@\w+|\Z)',
            '@dataflow': r'@dataflow\s+(.*?)(?=@\w+|\Z)',
            '@number_of_leaks': r'@number_of_leaks\s+(\d+)',
            '@challenges': r'@challenges\s+(.*?)(?=@\w+|\Z)',
        }

        for tag_name, pattern in patterns.items():
            tag_match = re.search(pattern, javadoc_text, re.DOTALL)
            if tag_match:
                tags[tag_name] = tag_match.group(1).strip()

        return tags

    @staticmethod
    def extract_source_sink_from_code(java_file: Path) -> tuple[List[str], List[str]]:
        """
        从代码中提取 source 和 sink 方法调用

        Returns:
            (sources, sinks): 两个字符串列表
        """
        if not java_file.exists():
            return [], []

        content = java_file.read_text(encoding='utf-8', errors='ignore')

        # 常见的 source 方法
        source_patterns = [
            r'\.getDeviceId\(\)',
            r'\.getSubscriberId\(\)',
            r'\.getSimSerialNumber\(\)',
            r'\.getLastKnownLocation\(\)',
            r'\.getLocation\(\)',
            r'\.getLatitude\(\)',
            r'\.getLongitude\(\)',
            r'\.getStringExtra\([\'"].+?[\'"]\)',
            r'\.getExtras\(\)',
            r'\.getText\(\)',
            r'onActivityResult.*Intent\s+\w+',
        ]

        # 常见的 sink 方法
        sink_patterns = [
            r'\.sendTextMessage\(',
            r'\.sendDataMessage\(',
            r'\.send\(',
            r'Log\.[diew]\(',
            r'\.write\(',
            r'\.append\(',
            r'startActivity\(',
            r'startActivityForResult\(',
            r'\.putExtra\(',
            r'\.setResult\(',
        ]

        sources = []
        sinks = []

        for pattern in source_patterns:
            if re.search(pattern, content):
                sources.append(pattern)

        for pattern in sink_patterns:
            if re.search(pattern, content):
                sinks.append(pattern)

        return sources, sinks


class SourceSinkLoader:
    """加载 Source/Sink 定义"""

    def __init__(self, sources_file: Path, sinks_file: Path):
        self.sources_file = sources_file
        self.sinks_file = sinks_file
        self.sources: Set[str] = set()
        self.sinks: Set[str] = set()
        self._load()

    def _load(self):
        """加载 source/sink 定义"""
        if self.sources_file.exists():
            self.sources = set(self.sources_file.read_text(encoding='utf-8').strip().split('\n'))
            print(f"✓ 加载了 {len(self.sources)} 个 source 定义")

        if self.sinks_file.exists():
            self.sinks = set(self.sinks_file.read_text(encoding='utf-8').strip().split('\n'))
            print(f"✓ 加载了 {len(self.sinks)} 个 sink 定义")

    def is_source(self, method_signature: str) -> bool:
        """检查是否是 source"""
        # 简化匹配：检查方法名
        method_name = method_signature.split('(')[0].split('.')[-1]
        return any(method_name in source for source in self.sources)

    def is_sink(self, method_signature: str) -> bool:
        """检查是否是 sink"""
        # 简化匹配：检查方法名
        method_name = method_signature.split('(')[0].split('.')[-1]
        return any(method_name in sink for sink in self.sinks)


class DroidBenchConverter:
    """DroidBench 转换器主类"""

    def __init__(self, droidbench_root: Path, output_dir: Path, sources_sinks_root: Path):
        self.droidbench_root = droidbench_root
        self.output_dir = output_dir
        self.eclipse_project_dir = droidbench_root / "eclipse-project"
        self.sources_sinks_root = sources_sinks_root

        # 加载 source/sink 定义
        self.source_sink_loader = SourceSinkLoader(
            sources_sinks_root / "sources.txt",
            sources_sinks_root / "sinks.txt"
        )

        # 收集所有测试用例
        self.test_cases: List[TestCaseInfo] = []

    def collect_test_cases(self) -> None:
        """收集所有测试用例"""
        if not self.eclipse_project_dir.exists():
            raise FileNotFoundError(f"Eclipse project 目录不存在: {self.eclipse_project_dir}")

        # 遍历所有类别目录
        for category_dir in sorted(self.eclipse_project_dir.iterdir()):
            if not category_dir.is_dir():
                continue

            category_name = category_dir.name

            # 遍历该类别下的所有测试用例
            for test_case_dir in sorted(category_dir.iterdir()):
                if not test_case_dir.is_dir():
                    continue

                # 查找 MainActivity.java 或其他主要 Java 文件
                java_files = list((test_case_dir / "src").rglob("*.java")) if (test_case_dir / "src").exists() else []

                if not java_files:
                    continue

                # 选择 MainActivity.java 作为主文件
                main_java = None
                for jf in java_files:
                    if "MainActivity" in jf.name:
                        main_java = jf
                        break

                if not main_java:
                    main_java = java_files[0]

                # 解析 Javadoc
                javadoc = JavadocParser.parse_javadoc(main_java)

                # 提取 source/sink
                sources, sinks = JavadocParser.extract_source_sink_from_code(main_java)

                # 构造测试用例信息
                test_case = TestCaseInfo(
                    name=test_case_dir.name,
                    category=category_name,
                    package=main_java.parent.relative_to(test_case_dir / "src").parts[0] if len(main_java.parent.relative_to(test_case_dir / "src").parts) > 0 else "unknown",
                    source_file=main_java,
                    javadoc=javadoc,
                    source_methods=sources,
                    sink_methods=sinks,
                    dataflow=javadoc.get('@dataflow', ''),
                    num_leaks=int(javadoc.get('@number_of_leaks', '0')),
                    challenges=[javadoc.get('@challenges', '')],
                    description=javadoc.get('@description', ''),
                )

                self.test_cases.append(test_case)

        print(f"✓ 收集了 {len(self.test_cases)} 个测试用例")

    def generate_ldfa_input(self) -> List[Dict[str, Any]]:
        """生成 LDFA input.json 格式"""

        ldfa_input = []

        for idx, test_case in enumerate(self.test_cases, start=1):
            # 生成查询文本
            query = self._generate_query(test_case)

            # 提取 source 和 sink 信息（从 TaintBench 格式转换为自然语言）
            sources = self._extract_sources(test_case)
            sinks = self._extract_sinks(test_case)

            test_case_item = {
                "test_case_id": f"droidbench_{test_case.category}_{test_case.name}",
                "desc": f"[DroidBench] {test_case.category} - {test_case.name}",
                "query": query,
                "enable": True,  # 默认启用
                "raw_metadata": {
                    "source": sources,
                    "datatype": ["IMEI", "Location", "Contacts", "Password", "General"],  # 根据实际内容推断
                    "sink": sinks,
                    "category": test_case.category,
                    "num_leaks": test_case.num_leaks,
                    "challenges": test_case.challenges,
                },
                "test_case_info": {
                    "name": test_case.name,
                    "category": test_case.category,
                    "package": test_case.package,
                    "source_file": str(test_case.source_file.relative_to(self.droidbench_root)),
                    "description": test_case.description,
                }
            }

            ldfa_input.append(test_case_item)

        return ldfa_input

    def _generate_query(self, test_case: TestCaseInfo) -> str:
        """生成 LDFA 查询文本"""
        query_parts = []

        # 基本描述
        if test_case.description:
            query_parts.append(f"测试用例描述：{test_case.description}")

        # 数据流信息
        if test_case.dataflow:
            query_parts.append(f"预期数据流：{test_case.dataflow}")

        # 泄漏数量
        if test_case.num_leaks > 0:
            query_parts.append(f"预期泄漏数量：{test_case.num_leaks}")

        # 挑战
        if test_case.challenges and test_case.challenges[0]:
            query_parts.append(f"挑战：{test_case.challenges[0]}")

        # 构造完整查询
        if query_parts:
            return "\n".join(query_parts)
        else:
            return f"分析 {test_case.category} 类别中的 {test_case.name} 测试用例，追踪敏感数据流。"

    def _extract_sources(self, test_case: TestCaseInfo) -> List[str]:
        """从测试用例中提取 source 信息（转换为自然语言）"""
        sources = []

        # 从 Javadoc @dataflow 提取
        if test_case.dataflow:
            # 简单解析 "source -> sink" 格式
            if 'getDeviceId' in test_case.dataflow:
                sources.append("TelephonyManager.getDeviceId() - 获取设备 IMEI")
            if 'getLastKnownLocation' in test_case.dataflow:
                sources.append("LocationManager.getLastKnownLocation() - 获取位置信息")
            if 'getExtras' in test_case.dataflow or 'getStringExtra' in test_case.dataflow:
                sources.append("Intent.getStringExtra() - 从 Intent 获取数据")

        # 如果没有从 dataflow 提取到，使用通用的 source 描述
        if not sources and test_case.source_methods:
            for method in test_case.source_methods:
                sources.append(f"检测到敏感数据源：{method}")

        return sources if sources else ["未明确指定"]

    def _extract_sinks(self, test_case: TestCaseInfo) -> List[str]:
        """从测试用例中提取 sink 信息（转换为自然语言）"""
        sinks = []

        # 从 Javadoc @dataflow 提取
        if test_case.dataflow:
            if 'sendTextMessage' in test_case.dataflow:
                sinks.append("SmsManager.sendTextMessage() - 发送短信")
            if 'Log.' in test_case.dataflow or 'log' in test_case.dataflow.lower():
                sinks.append("android.util.Log.*() - 日志输出")
            if 'write(' in test_case.dataflow:
                sinks.append("FileOutputStream.write() - 写入文件")
            if 'startActivity' in test_case.dataflow:
                sinks.append("startActivity() - 组件间通信")

        # 如果没有从 dataflow 提取到，使用通用的 sink 描述
        if not sinks and test_case.sink_methods:
            for method in test_case.sink_methods:
                sinks.append(f"检测到潜在泄漏点：{method}")

        return sinks if sinks else ["未明确指定"]

    def convert(self) -> None:
        """执行转换"""
        print("=" * 100)
        print("DroidBench → LDFA 转换工具")
        print("=" * 100)

        # 1. 收集测试用例
        print("\n[步骤 1/3] 收集测试用例...")
        self.collect_test_cases()

        # 2. 生成 LDFA input
        print("\n[步骤 2/3] 生成 LDFA input.json...")
        ldfa_input = self.generate_ldfa_input()

        # 3. 写入文件
        print("\n[步骤 3/3] 写入文件...")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_file = self.output_dir / "input.json"

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(ldfa_input, f, ensure_ascii=False, indent=2)

        print(f"\n✓ 转换完成！")
        print(f"  - 测试用例数量：{len(ldfa_input)}")
        print(f"  - 输出文件：{output_file}")

        # 统计信息
        categories = {}
        for item in ldfa_input:
            category = item['raw_metadata']['category']
            categories[category] = categories.get(category, 0) + 1

        print(f"\n类别分布：")
        for category, count in sorted(categories.items()):
            print(f"  - {category}: {count}")


def main():
    """主函数"""
    # 路径配置
    tools_dir = Path(__file__).parent
    project_root = tools_dir.parents[3]  # 回到 ldfa 根目录
    droidbench_root = project_root / "evaluation" / "dataset" / "DroidBench"
    output_dir = droidbench_root / "input"
    sources_sinks_root = project_root / "evaluation" / "dataset" / "TaintBench"

    print(f"项目根目录：{project_root}")
    print(f"DroidBench 目录：{droidbench_root}")
    print(f"输出目录：{output_dir}")
    print(f"Source/Sink 定义：{sources_sinks_root}")

    # 创建转换器
    converter = DroidBenchConverter(
        droidbench_root=droidbench_root,
        output_dir=output_dir,
        sources_sinks_root=sources_sinks_root
    )

    # 执行转换
    converter.convert()


if __name__ == "__main__":
    main()
