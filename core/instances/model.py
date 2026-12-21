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
        if "--alias" not in arguments and "-a" not in arguments:
            arguments.extend(["--alias", "-".join(self.name.split())])

        return [str(self.server), "-m", str(self.weights[0]), *arguments]
