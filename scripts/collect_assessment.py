"""관리자 읽기 증적과 진단 SP 수집을 한 번에 실행한다."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Thread
from time import monotonic

from azure.core.exceptions import AzureError
from azure.identity import CertificateCredential
from pydantic import ValidationError

from easm_agent.azure import verify_identity
from easm_agent.models import AdminEvidenceExport, load_settings
from easm_agent.report import RUN_PATTERN, latest_raw, load_result
from scripts.certificate_path import resolve_certificate_path
from scripts.setup_account import AzureCLI
from scripts.temporary_certificate import TemporaryCertificate

ROOT = Path(__file__).resolve().parents[1]
Runner = Callable[[list[str], dict[str, str] | None], int]
FRESH_ADMIN_SOURCES = {
    "powerplatform.environments", "powerplatform.dlp_policies", "microsoft365.purview_audit_license",
}


def run_child(command: list[str], environment: dict[str, str] | None = None) -> int:
    return subprocess.run([sys.executable, *command], cwd=ROOT, env=environment, check=False).returncode


@contextmanager
def collection_progress() -> Iterator[None]:
    finished = Event()
    started = monotonic()

    def heartbeat() -> None:
        while not finished.wait(15):
            elapsed = int(monotonic() - started)
            print(f"  수집 프로세스 실행 중... 경과 {elapsed}초 - API 조회·평가·보고서 생성", flush=True)

    worker = Thread(target=heartbeat, name="collection-progress")
    worker.start()
    try:
        yield
    finally:
        finished.set()
        worker.join()


def retain_admin_sources(paths: list[Path], directory: Path) -> list[Path]:
    retained = []
    for index, path in enumerate(paths):
        export = AdminEvidenceExport.model_validate_json(path.read_text(encoding="utf-8-sig"))
        reads = [read for read in export.reads if read.source not in FRESH_ADMIN_SOURCES]
        if not reads:
            continue
        if len(reads) == len(export.reads):
            retained.append(path)
            continue
        target = directory / f"retained-admin-{index}.json"
        target.write_text(export.model_copy(update={"reads": reads}).model_dump_json(indent=2), encoding="utf-8")
        retained.append(target)
    return retained


def export_admin_evidence(
    root: Path, tenant: str, directory: Path, runner: Runner = run_child,
    *, previous_admin_files: list[Path] | None = None, evaluation_client_id: str | None = None,
    evaluation_cli: Path | None = None, evaluation_project: Path | None = None,
    conditional_access_client_id: str | None = None,
    require_complete: bool = False,
) -> dict[str, list[str]]:
    directory.mkdir(parents=True, exist_ok=True)
    if (evaluation_cli is None) != (evaluation_project is None):
        raise ValueError("평가 CLI 읽기에는 실행 파일과 연결된 프로젝트를 함께 지정하세요.")
    extra = ["--include-evaluations"]
    if evaluation_client_id:
        extra += ["--evaluation-client-id", evaluation_client_id]
    if evaluation_cli:
        extra += ["--evaluation-cli", str(evaluation_cli), "--evaluation-project", str(evaluation_project)]
    files: dict[str, list[str]] = {
        "admin_evidence_files": [str(path) for path in retain_admin_sources(previous_admin_files or [], directory)],
    }
    for script, key, options in (
        ("export_copilot_inventory.py", "copilot_inventory_files", ["--approved", *extra]),
        ("export_report_evidence.py", "report_evidence_files", [
            "--approved", "--conditional-access",
            *(["--client-id", conditional_access_client_id] if conditional_access_client_id else []),
        ]),
        ("export_admin_environments.py", "admin_evidence_files", []),
        ("export_dlp_policies.py", "admin_evidence_files", ["--approved"]),
        ("export_purview_license.py", "admin_evidence_files", []),
    ):
        target = directory / (script.removesuffix(".py") + ".json")
        labels = {
            "export_copilot_inventory.py": "Copilot 인벤토리·기존 평가",
            "export_report_evidence.py": "조건부 접근",
            "export_admin_environments.py": "Power Platform 환경",
            "export_dlp_policies.py": "DLP 정책",
            "export_purview_license.py": "Purview Audit 라이선스",
        }
        print(f"  관리자 읽기: {labels[script]} - 인증 안내가 나오면 로그인을 완료하세요.", flush=True)
        status = runner([
            str(root / "scripts" / script), "--tenant-id", tenant,
            "--output", str(target), *options,
        ], None)
        if status not in (0, 2) or not target.is_file():
            raise RuntimeError(f"관리자 읽기 내보내기 실패: {script}. 진단 SP·수동 값으로 대체하지 않습니다.")
        if status == 2 and require_complete:
            raise RuntimeError(
                f"관리자 읽기 미완료: {labels[script]}. 사용자 읽기 권한·동의·라이선스와 "
                f"내보내기 사유를 확인하세요: {target}. 진단 SP 수집은 시작하지 않았습니다."
            )
        files.setdefault(key, []).append(str(target))
    return files


def output_files(output: Path) -> list[Path]:
    if not output.exists():
        return []
    if output.is_symlink():
        raise ValueError("출력 폴더의 링크는 자동 정리하지 않습니다.")
    paths = []
    for entry in output.iterdir():
        if entry.name.startswith("~$"):
            raise ValueError("출력 Excel·PPT가 열려 있습니다. 닫은 뒤 다시 정리하세요.")
        if entry.is_symlink():
            raise ValueError("출력 폴더의 링크는 자동 정리하지 않습니다.")
        if entry.is_dir() and RUN_PATTERN.fullmatch(entry.name):
            children = list(entry.iterdir())
            if any(child.name.startswith("~$") for child in children):
                raise ValueError("출력 Excel·PPT가 열려 있습니다. 닫은 뒤 다시 정리하세요.")
            if any(child.is_symlink() or not child.is_file() or child.suffix not in (".xlsx", ".pptx", ".json")
                   for child in children):
                raise ValueError("기존 실행 폴더에 보고서 외 파일이 있어 자동 정리하지 않습니다.")
            paths.extend(children)
        elif entry.is_file() and entry.suffix in (".xlsx", ".pptx", ".json"):
            paths.append(entry)
        else:
            raise ValueError("출력 폴더에 보고서 외 항목이 있어 자동 정리하지 않습니다.")
    return paths


def run_collection(args: argparse.Namespace, root: Path = ROOT, runner: Runner = run_child) -> int:
    setup = json.loads(args.setup_file.read_text(encoding="utf-8-sig"))
    for key in ("tenant_id", "client_id", "principal_id"):
        setup[key] = str(uuid.UUID(setup[key]))
    current = AzureCLI().run("account", "show")
    if current["tenantId"].casefold() != setup["tenant_id"]:
        raise ValueError("관리자 Azure CLI 로그인 테넌트가 setup.json과 다릅니다. 해당 테넌트에 로그인하세요.")
    if args.temporary_certificate and args.certificate_path:
        raise ValueError("기존 인증서와 일회성 인증서 옵션은 함께 사용할 수 없습니다.")
    settings = load_settings(args.config)
    evaluation_client = args.evaluation_client_id or settings.evaluation_client_id
    evaluation_reader_path = root / ".easm-agent" / "copilot-evaluation-reader.json"
    if evaluation_client is None and evaluation_reader_path.is_file():
        evaluation_reader = json.loads(evaluation_reader_path.read_text(encoding="utf-8"))
        if str(uuid.UUID(evaluation_reader["tenant_id"])) != setup["tenant_id"]:
            raise ValueError("로컬 평가 읽기 앱의 테넌트가 진단 설정과 다릅니다.")
        evaluation_client = str(uuid.UUID(evaluation_reader["evaluation_client_id"]))
    conditional_access_client = args.conditional_access_client_id or settings.conditional_access_client_id
    reader_path = root / ".easm-agent" / "report-reader.json"
    if conditional_access_client is None and reader_path.is_file():
        reader = json.loads(reader_path.read_text(encoding="utf-8"))
        if str(uuid.UUID(reader["tenant_id"])) != setup["tenant_id"]:
            raise ValueError("로컬 보고서 읽기 앱의 테넌트가 진단 설정과 다릅니다.")
        conditional_access_client = str(uuid.UUID(reader["conditional_access_client_id"]))
    evaluation_cli = args.evaluation_cli or settings.evaluation_cli
    evaluation_project = args.evaluation_project or settings.evaluation_project
    if (evaluation_cli is None) != (evaluation_project is None):
        raise ValueError("평가 CLI 읽기에는 실행 파일과 연결된 프로젝트를 함께 지정하세요.")
    if args.require_complete and (not evaluation_client or not conditional_access_client):
        raise ValueError(
            "완료 필수 모드에는 조건부 접근·Copilot 평가 위임 읽기 앱이 모두 필요합니다. "
            "승인된 관리자가 scripts.setup_report_reader --apply --include-copilot-evaluations로 준비하세요."
        )
    if args.clean_output and args.output_dir.resolve() in {
        root.resolve(), Path.home().resolve(), Path(args.output_dir.anchor).resolve(),
    }:
        raise ValueError("저장소·홈·파일 시스템 루트는 출력 정리 대상으로 사용할 수 없습니다.")
    previous = output_files(args.output_dir) if args.clean_output else []
    directory = root / ".easm-agent" / "collection" / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(parents=True, exist_ok=False)
    collection_output = directory / "reports" if args.require_complete else args.output_dir
    previous_source = latest_raw(collection_output)
    print("[1/4] 관리자 API 읽기 증적 준비. Azure 수집은 진단 SP로 분리합니다.", flush=True)
    files = export_admin_evidence(
        root, setup["tenant_id"], directory, runner, previous_admin_files=settings.admin_evidence_files,
        evaluation_client_id=evaluation_client,
        evaluation_cli=evaluation_cli, evaluation_project=evaluation_project,
        conditional_access_client_id=conditional_access_client,
        require_complete=args.require_complete,
    )
    values = settings.model_dump(mode="json")
    values.update(files)
    values.update({
        "report_evidence_files": [
            *map(str, settings.report_evidence_files), *files.get("report_evidence_files", []),
        ],
        "tenant_id": setup["tenant_id"], "expected_principal_id": setup["principal_id"],
        "subscriptions": setup.get("subscription_ids") or settings.subscriptions,
        "agent365_registry": not args.skip_agent365,
        "evaluation_client_id": evaluation_client,
        "conditional_access_client_id": conditional_access_client,
        "evaluation_cli": str(evaluation_cli) if evaluation_cli is not None else None,
        "evaluation_project": str(evaluation_project) if evaluation_project is not None else None,
    })
    config = directory / "collection.json"
    config.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8")
    with ExitStack() as stack:
        print("[2/4] 진단 SP 인증서 준비·인증 확인 중...", flush=True)
        if args.temporary_certificate:
            environment = stack.enter_context(TemporaryCertificate(setup))
        else:
            certificate = args.certificate_path or resolve_certificate_path(root)
            password = os.environ.get("AZURE_CLIENT_CERTIFICATE_PASSWORD")
            if password is None:
                print("[입력 대기] Step 2 인증서 암호를 입력하세요. 입력 문자는 화면에 표시되지 않습니다.",
                      flush=True)
                password = getpass.getpass("Step 2 인증서 암호 (암호가 없으면 Enter): ")
            credential = stack.enter_context(CertificateCredential(
                tenant_id=setup["tenant_id"], client_id=setup["client_id"],
                certificate_path=str(certificate), password=password or None,
            ))
            verify_identity(credential, setup["tenant_id"], setup["principal_id"])
            environment = os.environ.copy()
            for key in ("AZURE_CLIENT_SECRET", "AZURE_FEDERATED_TOKEN_FILE"):
                environment.pop(key, None)
            environment.update({
                "AZURE_TENANT_ID": setup["tenant_id"], "AZURE_CLIENT_ID": setup["client_id"],
                "AZURE_CLIENT_CERTIFICATE_PATH": str(certificate),
                "AZURE_CLIENT_CERTIFICATE_PASSWORD": password, "PYTHONIOENCODING": "utf-8",
            })
        command = ["-m", "easm_agent.cli", "collect", "--config", str(config),
                   "--output-dir", str(collection_output)]
        if args.criteria:
            command += ["--criteria", str(args.criteria)]
        if args.report_cost_history or args.require_complete:
            command.append("--report-cost-history")
        print("[3/4] 진단 SP 수집 시작 - API 조회·평가·보고서 생성 중 15초마다 경과시간을 표시합니다.",
              flush=True)
        with collection_progress():
            status = runner(command, environment)
        if status not in (0, 2):
            raise RuntimeError("진단 SP 수집 실패. 기존 출력은 삭제하지 않았습니다.")
    print("[4/4] 새 결과 파일·해시 검증 중...", flush=True)
    source = latest_raw(collection_output)
    if source is None or source == previous_source:
        raise RuntimeError("새 수집 결과 JSON을 찾을 수 없습니다.")
    result = load_result(source.parent)
    collection = result["collection"]
    if collection["facts"].get("collection_startup_failed"):
        raise RuntimeError("진단 인증·범위 확인에 실패했습니다. 기존 출력은 삭제하지 않았습니다.")
    for item in result["manifest"]["files"]:
        path = source.parent / item["path"]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise RuntimeError("새 보고서 파일·검증 해시가 일치하지 않습니다.")
    report_directory = source.parent
    if args.require_complete:
        issues = sorted({f"{issue['collector']}:{issue['reason']}" for issue in collection["issues"]})
        requested = {str(uuid.UUID(sid)) for sid in (setup.get("subscription_ids") or settings.subscriptions)}
        actual = set(collection["subscriptions"])
        if not actual or actual != set(collection["completed_subscriptions"]) or (requested and actual != requested):
            issues.append("대상 구독 수집 미완료")
        if not any(row["kind"] == "cost_history" and row["complete"] for row in collection["report_evidence"]):
            issues.append("월별 비용 이력 미완료")
        if status == 2 or issues:
            print(f"부분 수집 - 공식 출력 미반영: {', '.join(issues) or '수집 미완료'}. "
                  f"확인용 결과: {report_directory}", file=sys.stderr)
            return 2
        args.output_dir.mkdir(parents=True, exist_ok=True)
        destination = args.output_dir / report_directory.name
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("같은 실행 이름의 출력 폴더가 있어 새 결과를 반영하지 않았습니다.")
        report_directory = Path(shutil.move(str(report_directory), str(destination)))
    if args.clean_output and status == 0:
        for path in previous:
            if path.parent != report_directory:
                path.unlink()
        for parent in {path.parent for path in previous}:
            if parent != args.output_dir and parent != source.parent and not any(parent.iterdir()):
                parent.rmdir()
    label = "통합 수집 완료" if status == 0 else "부분 수집 - 기존 결과 유지"
    print(f"{label}: {report_directory}. 새 평가 실행·리소스 배포·역할 변경은 수행하지 않았습니다.", flush=True)
    return status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup-file", type=Path, default=ROOT / ".easm-agent" / "setup.json")
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "custom-config.yaml")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output")
    parser.add_argument("--certificate-path", type=Path)
    parser.add_argument("--temporary-certificate", action="store_true",
                        help="승인된 진단 앱 소유 관리자만 일회성 인증서 추가·종료 후 정리")
    parser.add_argument("--clean-output", action="store_true", help="새 결과 검증 후 기존 보고서만 삭제")
    parser.add_argument("--report-cost-history", action="store_true", help="현재 Azure AI 리소스의 월별 비용 이력 추가 조회")
    parser.add_argument("--require-complete", action="store_true",
                        help="위임 읽기 앱·월별 비용 이력을 필수로 하고 검증된 완료 결과만 출력 폴더에 반영")
    parser.add_argument("--skip-agent365", action="store_true")
    parser.add_argument("--criteria", type=Path)
    parser.add_argument("--evaluation-client-id")
    parser.add_argument("--conditional-access-client-id", type=lambda value: str(uuid.UUID(value)),
                        help="별도 승인된 Graph 관리자 위임 읽기 앱 - AgentIdentity.Read.All·Policy.Read.All")
    parser.add_argument("--evaluation-cli", type=Path)
    parser.add_argument("--evaluation-project", type=Path)
    args = parser.parse_args(argv)
    try:
        return run_collection(args)
    except ValidationError as exc:
        locations = [str(error["loc"]) for error in exc.errors(include_input=False)]
        print("통합 수집 설정·증적 형식 오류: " + ", ".join(locations), file=sys.stderr)
        return 1
    except AzureError as exc:
        print(f"통합 수집 인증·API 오류: {type(exc).__name__}. 기존 인증·권한을 확인하세요.", file=sys.stderr)
        return 1
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        print(f"통합 수집 중단: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
