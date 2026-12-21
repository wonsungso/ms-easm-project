#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
root_dir="$(cd -- "$script_dir/.." && pwd)"
config_file="$script_dir/setup.json"
repository_mode=false
if [[ -f "$script_dir/verify_permissions.py" ]]; then
  config_file="$root_dir/.easm-agent/setup.json"
  repository_mode=true
  if [[ -v EASM_AGENT_STATE_DIR ]]; then
    case "$EASM_AGENT_STATE_DIR" in
      /*|[A-Za-z]:[\\/]*) config_file="${EASM_AGENT_STATE_DIR%/}/setup.json" ;;
      *) printf '%s\n' 'EASM_AGENT_STATE_DIR must be an absolute path.' >&2; exit 1 ;;
    esac
  fi
fi
python_command="${EASM_AGENT_PYTHON:-python3}"
command="${1:-help}"
if [[ $# -gt 0 ]]; then
  shift
fi

case "$command" in
  login) mode="--login" ;;
  plan) mode="--dry-run" ;;
  apply) mode="--apply" ;;
  verify) mode="--verify" ;;
  cleanup-plan|cleanup-apply|report-reader) mode="" ;;
  help|-h|--help)
    printf '%s\n' \
      'Customer: bash setup.sh <login|plan|apply|report-reader|cleanup-plan|cleanup-apply> [options]' \
      'MS repository: bash scripts/setup.sh <login|plan|apply|verify> [options]' \
      "Default config: $config_file (no secrets)." \
      'Defaults: Reader, Cost Management Reader, Log Analytics Reader, Security Reader,' \
      '  Foundry read-only DataActions, and the three required Graph application roles.' \
      'Optional: --agent365-reader grants CopilotPackages.Read.All with administrator consent.' \
      'Options: --config-file FILE, --certificate-path FILE, --projects-file FILE.' \
      'login: human administrator device-code login; SP authentication is separate.' \
      'report-reader: prepare the two secret-free delegated read-only apps; writes report-reader.json and' \
      '  copilot-evaluation-reader.json next to setup.json for the EASM operator.' \
      'plan: no Azure calls. apply: explicit role changes. verify: read-only SP checks.' \
      'cleanup-plan: read-only deletion preview (Azure diagnostic/reader apps, AWS stacks/StackSet, Snowflake SQL).' \
      'cleanup-apply: delete recorded EASM diagnostic/reader apps and AWS EASM stacks, and generate Snowflake cleanup SQL.'
    exit 0
    ;;
  *)
    printf 'Unknown command: %s\n' "$command" >&2
    exit 1
    ;;
esac

if [[ "$command" == verify && "$repository_mode" == false ]]; then
  printf '%s\n' 'verify must run in the MS repository with the diagnostic certificate, not in the customer folder.' >&2
  exit 1
fi

for argument in "$@"; do
  case "$argument" in
    --apply|--login|--verify|--dry-run|--what-if)
      printf 'Choose the mode with the subcommand, not %s.\n' "$argument" >&2
      exit 1
      ;;
  esac
done

if [[ "$command" == cleanup-plan || "$command" == cleanup-apply ]]; then
  cleanup_options=(--include-connected)
  if [[ "$command" == cleanup-apply ]]; then
    cleanup_options+=(--apply)
  fi
  exec "$python_command" "$script_dir/cleanup_account.py" \
    --config-file "$config_file" --result-file "$(dirname -- "$config_file")/cleanup-result.json" \
    "${cleanup_options[@]}" "$@"
fi

if [[ "$command" == report-reader ]]; then
  tenant_id="$("$python_command" -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8-sig"))["tenant_id"])' "$config_file")"
  exec "$python_command" "$script_dir/setup_report_reader.py" \
    --tenant-id "$tenant_id" --apply --include-copilot-evaluations \
    --output "$(dirname -- "$config_file")/report-reader.json" "$@"
fi

exec "$python_command" "$script_dir/setup_account.py" \
  --config-file "$config_file" \
  --result-file "$config_file" "$mode" "$@"
