from pathlib import Path
from dataclasses import dataclass, field


Arguments = dict[str, str | int | float | bool | None] | list


def argument_list(arguments: Arguments) -> list[str]:
    if isinstance(arguments, list):
        return list(map(str, arguments))

    result = []
    for key, value in arguments.items():
        if value is False or value is None:
            continue
        result.append(key)
        if value is not True:
            result.append(str(value))
    return result


@dataclass
class Model:
    name: str
    weights: list[Path]
    server: Path
    arguments: Arguments = field(default_factory=dict)
    notes: dict = field(default_factory=dict)

    @property
    def command(self) -> list[str]:
        if not self.weights:
            raise ValueError(f"No weights for {self.name}")

        arguments = argument_list(self.arguments)
        if not any(arg.partition("=")[0] in ("--alias", "-a") for arg in arguments):
            arguments.extend(["--alias", "-".join(self.name.split())])

        return [str(self.server), "-m", str(self.weights[0]), *arguments]

    @property
    def launch_arguments(self) -> list[str]:
        """Effective launch arguments for display: flag and value joined,
        --alias excluded, flags without values kept as-is."""
        arguments = argument_list(self.arguments)
        result = []
        index = 0
        while index < len(arguments):
            token = arguments[index]
            if token.startswith(("--alias=", "-a=")):
                index += 1
                continue
            if token in ("--alias", "-a"):
                index += 2
                continue
            if index + 1 < len(arguments) and (
                not arguments[index + 1].startswith("-") or arguments[index + 1][1:].isdigit()
            ):
                result.append(f"{token} {arguments[index + 1]}")
                index += 2
            else:
                result.append(token)
                index += 1
        return result
