"""Documentation guards for the public CLI manual (M3.3f).

Pins the public CLI pages to the real implemented command so the manual
cannot document nonexistent flags or show stale example output:

* every ``--flag`` mentioned in ``docs/cli/*.md`` exists in the real
  argparse parser, and the command reference documents every parser flag;
* every ``annotater <subcommand>`` invocation in the CLI docs, README and
  QUICKSTART names a real parser subcommand (currently only ``annotate``);
* the documented stdout example is executed against the real CLI and its
  expected output is compared exactly;
* the documented file+provenance example is executed against the real CLI;
  its real generated record is validated against the shipped
  ``annotater-run-record/1`` schema and compared (digests, parameters,
  engine, statistics, output) with the committed example record.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import shlex
import shutil
from importlib import resources
from pathlib import Path

import jsonschema
import pytest

from streamlit_app import cli
from streamlit_app.core.engine_registry import engine_available

ROOT = Path(__file__).resolve().parents[1]
CLI_DOCS = sorted((ROOT / "docs" / "cli").glob("*.md"))
COMMAND_REFERENCE = ROOT / "docs" / "cli" / "command-reference.md"
SUBCOMMAND_SCAN_DOCS = CLI_DOCS + [
    ROOT / "README.md",
    ROOT / "QUICKSTART.md",
    ROOT / "docs" / "index.md",
    ROOT / "docs" / "getting-started" / "quick-start.md",
]
SCHEMA_RESOURCE = "annotater_run_record_v1.schema.json"
SCHEMA_ID = "annotater-run-record/1"

FLAG_RE = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
# Same-line invocation `annotater <lowercase-bare-word>`: horizontal
# whitespace only (so prose line breaks and markdown bullets are not joined),
# and a lowercase bare word only (so backticked prose like "`annotater` CLI"
# has no whitespace after the word, flags start with '-', and paths start
# with '.'/'/' or are preceded by the subcommand).  Only the token directly
# after `annotater` is checked against the real parser subcommands.
INVOCATION_SUBCOMMAND_RE = re.compile(
    r"(?<![\w/-])annotater[ \t]+([a-z][a-z0-9_-]*)\b"
)

STDOUT_EXAMPLE_RE = re.compile(
    r"<!-- cli-stdout-example: (?P<name>[a-z0-9-]+) -->\n"
    r"```bash\n(?P<command>.*?)\n```\n"
    r"<!-- cli-stdout-expected: (?P=name) -->\n"
    r"```text\n(?P<expected>.*?)\n```\n"
    r"<!-- /cli-stdout-example -->",
    re.S,
)

FILE_EXAMPLE_RE = re.compile(
    r"<!-- cli-file-example: (?P<name>[a-z0-9-]+) -->\n"
    r"```bash\n(?P<command>.*?)\n```\n"
    r"<!-- cli-file-record: (?P=name) -->\n"
    r"```json\n(?P<record>.*?)\n```\n"
    r"<!-- /cli-file-example -->",
    re.S,
)


def _all_docs_text() -> str:
    return "\n".join(path.read_text("utf-8") for path in CLI_DOCS)


def _parser_flags() -> set[str]:
    flags: set[str] = set()

    def walk(parser: argparse.ArgumentParser) -> None:
        for action in parser._actions:
            flags.update(
                option
                for option in action.option_strings
                if option.startswith("--")
            )
            if isinstance(action, argparse._SubParsersAction):
                for subparser in action.choices.values():
                    walk(subparser)

    walk(cli._build_parser())
    return flags


def _parser_subcommands() -> set[str]:
    subcommands: set[str] = set()
    for action in cli._build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            subcommands.update(action.choices)
    return subcommands


def _documented_flags(text: str) -> set[str]:
    return set(FLAG_RE.findall(text))


def _argv(command: str) -> list[str]:
    tokens = shlex.split(command.replace("\\\n", " "))
    assert tokens and tokens[0] == "annotater", tokens
    return tokens[1:]


def _run_cli_inproc(argv: list[str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = cli.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def test_every_documented_cli_flag_exists_in_the_real_parser():
    documented = _documented_flags(_all_docs_text())
    real = _parser_flags()
    assert documented, "no CLI flags documented"
    assert documented <= real, (
        f"documented flags that do not exist in the CLI parser: "
        f"{sorted(documented - real)}"
    )


def test_every_documented_cli_subcommand_exists_in_the_real_parser():
    real = _parser_subcommands()
    assert real == {"annotate"}, real
    seen: set[str] = set()
    problems: list[str] = []
    for path in SUBCOMMAND_SCAN_DOCS:
        for lineno, line in enumerate(
            path.read_text("utf-8").splitlines(), start=1
        ):
            for match in INVOCATION_SUBCOMMAND_RE.finditer(line):
                token = match.group(1)
                seen.add(token)
                if token not in real:
                    problems.append(
                        f"{path.relative_to(ROOT)}:{lineno}: "
                        f"`annotater {token}` is not a real CLI subcommand "
                        f"(real: {sorted(real)})"
                    )
    assert not problems, "\n".join(problems)
    assert "annotate" in seen, (
        "guard scanned no real `annotater annotate` invocation; check the "
        "regex still matches documented examples"
    )


def test_command_reference_documents_every_real_parser_flag():
    real = _parser_flags()
    documented = _documented_flags(COMMAND_REFERENCE.read_text("utf-8"))
    assert real <= documented, (
        f"parser flags missing from docs/cli/command-reference.md: "
        f"{sorted(real - documented)}"
    )


def test_documented_stdout_example_matches_real_cli_output():
    matches = STDOUT_EXAMPLE_RE.findall(_all_docs_text())
    assert matches, "no documented stdout CLI example found"
    name_to_command = {
        name: (command, expected) for name, command, expected in matches
    }
    assert "quickstart" in name_to_command
    command, expected = name_to_command["quickstart"]
    argv = _argv(command)
    # Run from the repository root, where data/examples/ resolves.
    import os

    previous = os.getcwd()
    os.chdir(ROOT)
    try:
        code, stdout, stderr = _run_cli_inproc(argv)
    finally:
        os.chdir(previous)
    assert code == 0, stderr
    assert stderr == ""
    assert stdout == expected + "\n"


def test_documented_provenance_example_runs_and_record_matches(tmp_path, monkeypatch):
    if not engine_available("bedtools"):
        pytest.skip("bedtools binary unavailable; documented example uses --engine bedtools")
    matches = FILE_EXAMPLE_RE.findall(_all_docs_text())
    assert matches, "no documented file/provenance CLI example found"
    name_to_example = {
        name: (command, record) for name, command, record in matches
    }
    assert "provenance" in name_to_example
    command, embedded_text = name_to_example["provenance"]
    embedded = json.loads(embedded_text)

    schema = json.loads(
        resources.files("streamlit_app.core")
        .joinpath(SCHEMA_RESOURCE)
        .read_text("utf-8")
    )
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$id"] == SCHEMA_ID
    jsonschema.Draft202012Validator(schema).validate(embedded)
    assert embedded["schema"] == SCHEMA_ID
    docs_text = _all_docs_text()
    assert SCHEMA_RESOURCE in docs_text
    assert "importlib.resources" in docs_text

    # Run the documented command in an isolated working directory that
    # mirrors the repository's data/examples layout.
    shutil.copytree(ROOT / "data" / "examples", tmp_path / "data" / "examples")
    monkeypatch.chdir(tmp_path)
    argv = _argv(command)
    code, stdout, stderr = _run_cli_inproc(argv)
    assert code == 0, stderr
    assert stdout == ""
    assert stderr == ""
    result_path = tmp_path / "result.tsv"
    record_path = tmp_path / "run.json"
    assert result_path.is_file() and record_path.is_file()

    actual = json.loads(record_path.read_text("utf-8"))
    jsonschema.Draft202012Validator(schema).validate(actual)

    # Input digests in the committed example match the repository files.
    import hashlib

    for role, relpath in (
        ("query", "data/examples/example_coordinates.bed"),
        ("annotation", "data/examples/example_annotations.gff3"),
    ):
        digest = hashlib.sha256((ROOT / relpath).read_bytes()).hexdigest()
        assert embedded["inputs"][role]["sha256"] == digest
        assert actual["inputs"][role]["sha256"] == digest
    assert embedded["output"]["sha256"] == hashlib.sha256(
        result_path.read_bytes()
    ).hexdigest()
    assert actual["output"]["sha256"] == hashlib.sha256(
        result_path.read_bytes()
    ).hexdigest()
    assert embedded["output"]["bytes"] == len(result_path.read_bytes())

    # The committed record is the real generated record of this command;
    # runtime versions and elapsed time are environment-specific, while the
    # scientific/publication fields must agree with the executed command.
    ignored = {"annotater", "runtime", "statistics"}
    for key in embedded:
        if key in ignored:
            continue
        assert actual[key] == embedded[key], key
    assert embedded["statistics"] == {
        **actual["statistics"],
        "elapsed_seconds": embedded["statistics"]["elapsed_seconds"],
    }
    assert actual["engine"] == {
        "requested": "bedtools",
        "executed": "bedtools",
        "label": "Bedtools",
    }
