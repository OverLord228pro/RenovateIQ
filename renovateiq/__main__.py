import argparse
import json
from pathlib import Path

from pydantic import ValidationError

from .contracts import ProjectRequest
from .workflow import run_project


def main():
    parser = argparse.ArgumentParser(description="Сквозной запуск RenovateIQ")
    parser.add_argument("--request", type=Path, required=True, help="Входные данные проекта JSON")
    parser.add_argument("--mode", choices=("offline", "live"), required=True)
    parser.add_argument("--output", type=Path, help="Файл отчёта UTF-8")
    args = parser.parse_args()
    try:
        request = ProjectRequest.model_validate_json(args.request.read_text(encoding="utf-8-sig"))
        report = run_project(request, mode=args.mode)
        result = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            args.output.write_text(result + "\n", encoding="utf-8")
        else:
            print(result)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(map(str, issue['loc'])) or 'запрос'} — {issue['msg']}"
            for issue in error.errors(include_input=False)
        )
        parser.exit(2, f"Некорректный вход: {details}\n")
    except (OSError, ValueError) as error:
        parser.exit(2, f"Ошибка RenovateIQ: {error}\n")


if __name__ == "__main__":
    main()
