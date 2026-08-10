from pathlib import Path


class FilesystemService:
    def browse(self, raw_path: str | None) -> tuple[Path, list[Path]]:
        path = self._resolve(raw_path)
        directories = sorted(
            (item for item in path.iterdir() if item.is_dir()),
            key=lambda item: item.name.casefold(),
        )
        return path, directories

    @staticmethod
    def _resolve(raw_path: str | None) -> Path:
        path = Path(raw_path).expanduser() if raw_path else Path.home()
        resolved = path.resolve()
        if not resolved.is_dir():
            raise NotADirectoryError(str(resolved))
        return resolved
