"""管理员离线安装及复核受管策略制品。"""

from argparse import ArgumentParser
from pathlib import Path

from app.core.config import get_settings
from app.domain.strategy_versions import StrategyPackageError
from app.infrastructure.strategy_packages import StrategyPackages
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    install = actions.add_parser("install", help="校验并安装受信任的策略源码和清单")
    install.add_argument("--manifest", type=Path, required=True)
    install.add_argument("--source", type=Path, required=True)
    verify = actions.add_parser("verify", help="重新解析已安装入口并核对固定身份")
    verify.add_argument("--artifact-id", required=True)
    args = parser.parse_args()
    packages = StrategyPackages(get_settings().strategy_package_root)
    gateway = get_quant_gateway()
    try:
        if args.action == "install":
            receipt = packages.install(gateway, args.manifest, args.source)
        else:
            receipt = packages.inspect(args.artifact_id)
            with packages.load(gateway, receipt):
                pass
    except (OSError, StrategyPackageError) as error:
        message = str(error) if isinstance(error, StrategyPackageError) else "请核对受管目录权限。"
        parser.exit(1, f"策略制品验真失败。{message}\n")
    print(receipt.artifact_id)


if __name__ == "__main__":
    main()
