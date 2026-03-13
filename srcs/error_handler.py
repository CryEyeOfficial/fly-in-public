from typing import Any
import sys
from enum import Enum
import shutil  # to get terminal size
import os
import select


class ErrorType(Enum):
    """Enum Class for ErrorHandler Class Error Types.

    The purpose of this enum is to easily add and handle
    different error types in the ErrorHandler Class
    """
    KVP = "kvp"
    PARSING = "parsing"
    VALIDATION = "validation"
    STD_ERR = "std_err"
    MODULE_ERR = "module_err"
    WARNING = "warn"


class ErrorHandler:
    """Collect, format, and report multiple errors and warnings in a stage.

    This class allows errors and warnings to be accumulated instead of
    failing fast on the first exception. Entries are categorized by type
    and printed in a structured, colorized format to stderr.

    The handler supports:
    - Key-value parsing errors (KVP)
    - Parsing errors (PARSING)
    - Validation errors (VALIDATION)
    - Standard and module-level errors (STD_ERR, MODULE_ERR)
    - Non-fatal warnings (WARNING)

    Warnings are tracked separately from errors and never cause an exit
    on their own unless `warning_is_error=True` is passed to
    `handle_errors`. When only warnings are present and `print_warn=True`,
    a 5-second countdown is shown before the terminal is cleared.

    When both errors and warnings are present, all are printed together
    and the error count drives the exit behaviour.

    Note that the Class was built in a way to be easily upgradable with
    new error types !
    """
    def __init__(self, stage: str) -> None:
        """Initialize an error handler for a specific processing stage.

        Args:
            stage (str): Name of the execution stage (e.g. "Parsing",
                "Validation") used for contextual error reporting.
        """
        self.errors: dict[str, Any] = {et.value: [] for et in ErrorType}
        self.stage: str = stage
        self.errors_occured: bool = False
        self.warning_occured: bool = False

    def add_error(self, type: ErrorType, content: Any) -> None:
        """Add an error entry to the handler.

        Errors are stored under their corresponding error category and marked
        as occurred. Unknown error types are ignored.

        Args:
            type (ErrorType): The category of the error.
            content (Any): Error payload associated with the category.
                The expected structure depends on the error type.
        """
        type_ = type.value
        if type_ not in self.errors:
            return
        self.errors[type_].append(content)
        if type != ErrorType.WARNING:
            self.errors_occured = True
        else:
            self.warning_occured = True

    @staticmethod
    def print_warning(msg: str, prefix: str = "[WARNING]") -> None:
        """Print a generic warning message to stderr.

        The message is printed in yellow with an optional prefix.

        Args:
            msg (str): Warning message to display.
            prefix (str, optional): Prefix shown before the message.
                Defaults to "[WARNING]".
        """
        print(f"\033[33m{prefix}\033[0m {msg}\033[0m", file=sys.stderr)

    @staticmethod
    def print_error(msg: str, prefix: str = "[ERROR]") -> None:
        """Print a generic error message to stderr.

        The message is printed in red with an optional prefix.

        Args:
            msg (str): Error message to display.
            prefix (str, optional): Prefix shown before the message.
                Defaults to "[ERROR]".
        """
        print(f"\033[31m{prefix}\033[33m {msg}\033[0m", file=sys.stderr)

    @staticmethod
    def print_kvp_errors(errors: list[tuple[int, str]]) -> None:
        """Print key-value pair parsing errors.

        Each error is printed with its line number and offending content.

        Args:
            errors (list[tuple[int, str]]): A list of tuples containing:
                - Line number where the error occurred
                - The invalid line content
        """
        for line_no, line in errors:
            print(f"\033[31m[KVP ERR]\033[0m Line {line_no}: "
                  f"\033[33m{line}\033[0m",
                  file=sys.stderr)

    @staticmethod
    def print_validation_errors(errors: list[tuple[str, str]]) -> None:
        """Print validation errors associated with configuration fields.

        Args:
            errors (list[tuple[str, str]]): A list of tuples containing:
                - The configuration key
                - A human-readable validation error message
        """
        for key, msg in errors:
            print(f"\033[31m[Validation ERR]\033[0m Key '{key}': "
                  f"\033[33m{msg}\033[0m",
                  file=sys.stderr)

    def handle_errors(self, exit_p: bool = True,
                      print_warn: bool = False,
                      warning_is_error: bool = False) -> None:
        """Print all collected errors and warnings, then optionally exit.

        Errors and warnings are grouped by category and printed in a
        formatted, colorized report to stderr. Behaviour depends on what
        was accumulated:

        - Errors only / errors + warnings: prints a combined summary and
          exits with code 1 if `exit_p` is True.
        - Warnings only (with `print_warn=True`): prints warnings, shows
          a 5-second countdown (skippable by pressing Enter), clears
          the terminal, then exits with code 1 if `warning_is_error`
          and `exit_p` are both True.
        - Nothing to report (and `print_warn=False`): returns immediately.

        Args:
            exit_p (bool, optional): Whether to exit after reporting
                errors. Defaults to True.
            print_warn (bool, optional): Whether to display and act on
                accumulated warnings. If False, warnings are silently
                skipped. Defaults to False.
            warning_is_error (bool, optional): When True, a warning-only
                report exits with code 1 (requires `exit_p=True`).
                Defaults to False.

        Returns:
            None

        Raises:
            SystemExit: If errors occurred and `exit_p` is True, or if
                only warnings occurred and both `warning_is_error` and
                `exit_p` are True.
        """
        total_errors = 0
        total_warn = 0
        width = shutil.get_terminal_size(fallback=(80, 24)).columns
        if ((not print_warn and not warning_is_error)
           and not self.errors_occured):
            return
        if self.errors_occured or (self.warning_occured and warning_is_error):
            os.system("clear")
            print(f"\033[33mError Handler report for {self.stage}\033[0m",
                  file=sys.stderr)
            for i in range(width):
                print("-", end="", file=sys.stderr)
        elif self.warning_occured and print_warn:
            os.system("clear")
            print(f"\033[36mError Handler report for {self.stage}\033[0m",
                  file=sys.stderr)
            for i in range(width):
                print("-", end="", file=sys.stderr)
        for error_type, entries in self.errors.items():  # to get k and v
            if not entries:
                continue
            match error_type:
                case "kvp":
                    self.print_kvp_errors(entries)
                    total_errors += len(entries)
                case "parsing":
                    for msg in entries:
                        self.print_error(msg, "[PARSING ERR]")
                        total_errors += 1
                case "validation":
                    self.print_validation_errors(entries)
                    total_errors += len(entries)
                case "std_err":
                    for msg in entries:
                        self.print_error(msg, "[STD ERR]")
                        total_errors += 1
                case "module_err":
                    for msg in entries:
                        self.print_error(msg, "[MODULE ERR]")
                        total_errors += 1
                case "warn":
                    for msg in entries:
                        self.print_warning(msg)
                        total_warn += 1
                case _:  # like the final else in a bunch of else if (basecase)
                    self.print_error(f"Unknown error type: {error_type}")
                    total_errors += len(entries)
        if total_errors > 0 or (total_warn > 0 and warning_is_error):
            for i in range(width):
                print("-", end="", file=sys.stderr)
            error = f"\033[31m{total_errors} Errors "
            if total_warn > 0:
                plural = "s"
                if total_warn <= 1:
                    plural = ""
                error += f"and {total_warn} Warning{plural} "
            end = f"in {self.stage} Stage. Exiting...\033[0m"
            error += end
            print(error, file=sys.stderr)
            if exit_p:
                sys.exit(1)
        elif total_warn > 0 and print_warn:
            line = ""
            for i in range(width):
                line += "-"
            print(line, file=sys.stderr)
            for i in range(5, 0, -1):
                print(f"\r\033[33m{total_warn} Non-Fatal "
                      f"Warnings in {self.stage} Stage."
                      f" Clearing Terminal in {i} second{'s' if i > 1 else ''}"
                      f"\033[0m --- \033[32m(Skip with 'Enter')\033[0m\033[K",
                      file=sys.stderr, flush=True, end="")
                # do wait her now offer exit :)
                r = select.select([sys.stdin], [], [], 1)[0]
                if r:
                    # clear stdin.
                    sys.stdin.read(1)
                    break
            os.system("clear")
            if warning_is_error and exit_p:
                sys.exit(1)
