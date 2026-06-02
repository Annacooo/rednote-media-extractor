from __future__ import annotations

import argparse
from pathlib import Path

from .cleaner import light_clean_text
from .core import extract
from .utils import read_inputs
from .webapp import run_web
from .xhs_downloader import setup_downloader


def main() -> None:
    parser = argparse.ArgumentParser(prog="rednote-extractor")
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract_parser = subparsers.add_parser("extract", help="批量提取图片文字和视频文字稿")
    extract_parser.add_argument("items", nargs="*", help="小红书帖子链接、图片/视频 URL、本地图片/视频或文件夹")
    extract_parser.add_argument("--input-file", help="批量输入文件，每行一个链接或路径")
    extract_parser.add_argument("--output-dir", help="输出目录，默认 outputs/<时间>")
    extract_parser.add_argument("--downloader-path", default="tools/XHS-Downloader", help="XHS-Downloader 路径")
    extract_parser.add_argument("--install-downloader", action="store_true", help="缺少下载器时自动安装")
    extract_parser.add_argument("--cookie", help="小红书 Cookie，可选")
    extract_parser.add_argument("--proxy", help="代理地址，可选，例如 http://127.0.0.1:7890")
    extract_parser.add_argument("--min-score", type=float, default=0.3, help="OCR 最低置信度")
    extract_parser.add_argument("--whisper-model", default="tiny", help="视频转文字模型，默认 tiny，可改 base/small")

    setup_parser = subparsers.add_parser("setup-downloader", help="安装或更新小红书下载器")
    setup_parser.add_argument("--path", default="tools/XHS-Downloader", help="安装目录")

    web_parser = subparsers.add_parser("web", help="启动本地 Web 界面")
    web_parser.add_argument("--host", default="127.0.0.1")
    web_parser.add_argument("--port", type=int, default=8787)
    web_parser.add_argument("--downloader-path", default="tools/XHS-Downloader")

    clean_parser = subparsers.add_parser("clean", help="轻度清洗粘贴文本或文稿")
    clean_parser.add_argument("text", nargs="*", help="需要清洗的文字")
    clean_parser.add_argument("--input-file", help="从文本文件读取")
    clean_parser.add_argument("--output-file", help="保存清洗结果")

    args = parser.parse_args()

    if args.command == "setup-downloader":
        setup_downloader(Path(args.path))
        print(f"XHS-Downloader 已安装：{Path(args.path).resolve()}")
        return

    if args.command == "web":
        run_web(host=args.host, port=args.port, downloader_path=Path(args.downloader_path))
        return

    if args.command == "clean":
        if args.input_file:
            source_text = Path(args.input_file).read_text(encoding="utf-8")
        else:
            source_text = " ".join(args.text)
        if not source_text.strip():
            parser.error("请提供需要清洗的文字，或使用 --input-file。")
        cleaned = light_clean_text(source_text)
        if args.output_file:
            Path(args.output_file).write_text(cleaned, encoding="utf-8")
            print(f"已保存：{Path(args.output_file).resolve()}")
        else:
            print(cleaned)
        return

    if args.command == "extract":
        inputs = read_inputs(args.items, args.input_file)
        if not inputs:
            parser.error("请提供至少一个链接、图片路径、文件夹，或 --input-file。")
        result = extract(
            inputs=inputs,
            output_dir=Path(args.output_dir) if args.output_dir else None,
            downloader_path=Path(args.downloader_path),
            install_downloader=args.install_downloader,
            cookie=args.cookie,
            proxy=args.proxy,
            min_score=args.min_score,
            whisper_model=args.whisper_model,
        )
        print(f"完成：{result.markdown_path.resolve()}")
        print(f"TXT：{result.txt_path.resolve()}")
        print(f"Word：{result.docx_path.resolve()}")
        print(f"结构化结果：{result.json_path.resolve()}")
        if result.warnings:
            print("提醒：")
            for warning in result.warnings:
                print(f"- {warning}")
